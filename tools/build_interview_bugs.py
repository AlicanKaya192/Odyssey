"""Mülakat provasının "Hatalı satırı bul" maddelerini üretir (`app/core/interview_bugs.py`).

Kod izlemeyle aynı alıştırmalar ve aynı tek değişiklikler
(`build_interview_traces.py`); her mutant **çalıştırılıyor**. Madde olur:

- mutant bir `function` durumunda doğru çözümden farklı döndürüyor, ikisi de
  hata değil (gözlenen hata: çağrı, beklenen, gelen);
- gözlenen hata iki çalıştırmada aynı (rastgele pivotlu quick-sort gibi
  kararsız kod atılıyor);
- mutant `traces.json`'da kullanılmamış; çağrı mümkünse izleme maddelerinin
  çağrısı değil (biri ötekinin cevabını söylemesin);
- değişiklik gösterilen kodda tek bir satırı değiştiriyor;
- üç çeldirici satır var: gösterilen kodda, değiştirilebilir bir düğüm taşıyan
  (hata orada da olabilirdi), `def`/`import` olmayan satırlar. **Savunulabilir
  satır çeldirici olamaz:** o satırdaki tek bir değişiklik mutantın gösterilen
  çağrısını `expected`'a döndürüyorsa (iki değişiklikli kod çalıştırılarak)
  o satır da "doğru" bir cevap olurdu.

Alıştırma başına en çok `PER_EXERCISE` madde (farklı satırlar). Çıktı
`content/interview/bugs.json`. `--dogrula` dosyadaki her maddeyi yeniden
çalıştırıp denetliyor (gelen gerçek mi, çeldiriciler hâlâ savunulamaz mı).

Kullanım: build_interview_bugs.py [modül ...] [--isci N] [--dogrula]
"""

from __future__ import annotations

import ast
import builtins
import json
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))
sys.path.insert(0, str(KOK / "tools"))

from app.core import interview_bugs as ib  # noqa: E402
from app.core import interview_trace as it  # noqa: E402
from build_interview_traces import (MAX_CALL, MAX_CODE_LINES, MAX_CODE_WIDTH,  # noqa: E402
                                    MAX_MUTANTS, MAX_OPTION, NEGATIVE_ZERO, _call, _run, jobs)

PER_EXERCISE = 2
# Alıştırma başına bu kadar aday üretilip set düzeyinde dengeleniyor (`_balance_set`).
CANDIDATES = 5
# Dengede bir konumun sayısı en az olanınkini en çok bu kadar geçebilir.
BALANCE_SLACK = 2
DECOYS = 3
SKIPPED_PREFIXES = ("def ", "import ", "from ", "class ")


def _traced(chapter: str, section: str, exercise: str) -> tuple[set, set]:
    """İzleme maddelerinin bu alıştırmadaki mutantları ve çağrıları."""
    mutantlar, cagrilar = set(), set()
    for e in it._load(str(KOK / "content" / it.TRACES_FILE)):
        if (e["chapter"], e["section"], e["exercise"]) == (chapter, section, exercise):
            mutantlar.add((e["index"], e["kind"], e["param"]))
            cagrilar.add(e["call"])
    return mutantlar, cagrilar


def _changed_lines(original: list[str], tree: ast.Module | None) -> list[int]:
    if tree is None:
        return []
    yeni = ib.display_code(tree).splitlines()
    if len(yeni) != len(original):
        return []
    return [i + 1 for i, (a, b) in enumerate(zip(original, yeni)) if a != b]


class _Exercise:
    """Bir alıştırmanın çözümü, durumları ve mutantlarının satırları."""

    def __init__(self, chapter: str, section: str, exercise: str) -> None:
        self.key = (chapter, section, exercise)
        self.folder = KOK / "content" / chapter / section / "exercises" / exercise
        raw = json.loads((self.folder / "exercise.json").read_text(encoding="utf-8"))
        self.source = (self.folder / "solution.py").read_text(encoding="utf-8")
        self.cases = [(c["name"], case["args"]) for c in raw.get("checks", [])
                      if c.get("type") == "function" for case in c.get("cases", []) if "args" in case]
        self.tree = ast.parse(self.source)
        kod = ib.display_code(self.tree)
        self.lines = kod.splitlines()
        self.body = ib.body_lines(kod)
        # Gösterilen koddaki her tek değişiklik ve değiştirdiği satır (gösterilmeyen
        # satırdaki değişiklik hiçbir satırı değiştirmiyor, listeye girmiyor).
        self.line_of: dict[tuple, int] = {}
        for m in it.mutations(self.tree):
            satir = _changed_lines(self.lines, it.mutate(self.source, *m))
            if len(satir) == 1:
                self.line_of[m] = satir[0]

    def plausible_lines(self) -> list[int]:
        """Hatanın olabileceği satırlar (değiştirilebilir düğüm taşıyan, tekrarsız)."""
        gorulen, sonuc = set(), []
        for n in sorted(set(self.line_of.values()) & self.body):
            metin = self.lines[n - 1].strip()
            if metin.startswith(SKIPPED_PREFIXES) or metin in gorulen:
                continue
            gorulen.add(metin)
            sonuc.append(n)
        return sonuc

    def defensible(self, mutant: tuple, line: int, case: tuple, expected: str) -> bool | None:
        """`line`'daki tek bir değişiklik mutantın çağrısını düzeltiyor mu.
        Çalıştırılamazsa (zaman aşımı) `None`: o satır çeldirici olmaz."""
        for m2, satir in self.line_of.items():
            if satir != line:
                continue
            agac = it.mutate_many(self.source, [mutant, m2])
            if agac is None:
                continue
            sonuc = _run(self.folder, ast.unparse(agac), [case])
            if sonuc is None:
                return None
            if sonuc[0] == expected:
                return True
        return False


def _uses_random(tree: ast.Module) -> bool:
    for d in ast.walk(tree):
        if isinstance(d, ast.Import) and any(a.name.split(".")[0] == "random" for a in d.names):
            return True
        if isinstance(d, ast.ImportFrom) and (d.module or "").split(".")[0] == "random":
            return True
    return False


def exercise_items(job: tuple[str, str, str]) -> list[dict]:
    ex = _Exercise(*job)
    # Kartta kodun altında gözlenen hata da var: izlemedeki 20 satır sınırı
    # 1280×800'de 2 px taşıyordu (pagerank-full, uzun beklenen/gelen değer).
    if not it.algorithmic(ex.source) or len(ex.lines) > MAX_CODE_LINES - 1:
        return []
    # Rastgelelik kullanan çözümde (quick-sort'un rastgele pivotu) gözlenen hata
    # iki denemede aynı çıkıp üçüncüde değişebiliyor (--dogrula yakaladı).
    if _uses_random(ex.tree):
        return []
    if max(map(len, ex.lines)) > MAX_CODE_WIDTH:
        return []
    base = _run(ex.folder, ex.source, ex.cases)
    if base is None:
        return []
    izleme_mutant, izleme_cagri = _traced(*job)
    adaylar = [m for m in ex.line_of if m not in izleme_mutant][:MAX_MUTANTS]
    rng = random.Random("|".join(job))
    rng.shuffle(adaylar)
    # Türler sırayla (her türün ilki, sonra ikincisi): sayı mutantı çok olduğu
    # için karışık sıra maddelerin çoğunu "bir fazla / bir eksik" yapıyordu.
    adaylar = _round_robin(adaylar)
    olasi = ex.plausible_lines()
    items, kullanilan_satir = [], set()
    for mutant in adaylar:
        if len(items) >= CANDIDATES:
            break
        satir = ex.line_of[mutant]
        if satir in kullanilan_satir or satir not in olasi:
            continue
        agac = it.mutate(ex.source, *mutant)
        yeni = ib.display_code(agac).splitlines()[satir - 1]
        # Bozuk satır kodun başka bir satırının aynısıysa ("if kind == 2:" iki
        # kez) göze batıyor ve cevabı veriyor.
        baska = {s.strip() for i, s in enumerate(ex.lines, 1) if i != satir}
        if ((NEGATIVE_ZERO.search(yeni) and not NEGATIVE_ZERO.search(ex.lines[satir - 1]))
                or ib.odd(yeni, ex.lines[satir - 1]) or yeni.strip() in baska):
            continue
        sonuc = _run(ex.folder, ast.unparse(agac), ex.cases)
        if sonuc is None:
            continue
        secim = _pick_case(ex.cases, base, sonuc, izleme_cagri, yeni)
        if secim is None:
            continue
        i, cagri = secim
        # Rastgelelik kullanan çözümde (quick-sort'un rastgele pivotu) bozuk kodun
        # çıktısı çalıştırmadan çalıştırmaya değişiyor; gözlenen hata tekrarlanmalı.
        if (_run(ex.folder, ast.unparse(agac), [ex.cases[i]]) != [sonuc[i]]
                or _run(ex.folder, ex.source, [ex.cases[i]]) != [base[i]]):
            continue
        temiz =[n for n in olasi if n != satir
                 and ex.defensible(mutant, n, ex.cases[i], base[i]) is False]
        if len(temiz) < DECOYS:
            continue
        celdirici = _balanced(satir, temiz, ex.lines, rng)
        items.append({"chapter": job[0], "section": job[1], "exercise": job[2],
                      "solution_sha": it.solution_sha(ex.source), "index": mutant[0],
                      "kind": mutant[1], "param": mutant[2], "call": cagri,
                      "expected": base[i], "actual": sonuc[i], "line": satir,
                      "decoys": celdirici, "_rank": _ranks(satir, celdirici, ex.lines)})
        kullanilan_satir.add(satir)
    return items


def _ranks(bug: int, decoys: list[int], lines: list[str]) -> tuple[int, int]:
    """Hatalı satırın şıklar arasında kaçıncı (yukarıdan) ve kaçıncı kısa olduğu."""
    uzunluk = len(lines[bug - 1].strip())
    return (sum(n < bug for n in decoys),
            sum(len(lines[n - 1].strip()) < uzunluk for n in decoys))


def _balance_set(items: list[dict]) -> list[dict]:
    """Adaylardan dengeli set: hatalı satırın sırası ve uzunluk sırası dört
    konumda yaklaşık eşit, alıştırma başına en çok `PER_EXERCISE`.

    Hata satırları çoğunlukla gövdenin altında: madde içinde dengelemek
    yetmedi (sıra dağılımı 26/36/54/59, birleşik kural %37,7).
    """
    rng = random.Random(0)
    sira = items[:]
    rng.shuffle(sira)
    secilen, konum, uzunluk = [], [0] * 4, [0] * 4
    alistirma: dict[tuple, int] = {}
    degisti = True
    while degisti:
        degisti = False
        for e in sira:
            if e in secilen:
                continue
            k, u = e["_rank"]
            ad = (e["chapter"], e["section"], e["exercise"])
            if (alistirma.get(ad, 0) < PER_EXERCISE and konum[k] <= min(konum) + BALANCE_SLACK
                    and uzunluk[u] <= min(uzunluk) + BALANCE_SLACK):
                secilen.append(e)
                konum[k] += 1
                uzunluk[u] += 1
                alistirma[ad] = alistirma.get(ad, 0) + 1
                degisti = True
    return [{k: v for k, v in e.items() if k != "_rank"} for e in secilen]


def _balanced(bug: int, candidates: list[int], lines: list[str], rng: random.Random) -> list[int]:
    """Üç çeldirici: hatalı satırın şıklar arasındaki **satır sırası** ve
    **uzunluk sırası** rastgele bir hedefe en yakın olacak üçlü.

    Rastgele seçimde hata çoğu zaman en alttaki ve en uzun satırdaydı
    (çeldiriciler baştaki kısa `count = 0` satırları); birleşik yüzey kuralı
    %36,7 tutuyordu (D1 eşiği %33, `Plan/araclar/mulakat_bul_olcum.py`).
    """
    hedef_sira, hedef_uzunluk = rng.randrange(4), rng.randrange(4)
    uzunluk = {n: len(lines[n - 1].strip()) for n in [bug, *candidates]}
    en_iyi, en_iyi_puan = None, None
    for uclu in combinations(candidates, DECOYS):
        sira = sum(n < bug for n in uclu)
        uzun = sum(uzunluk[n] < uzunluk[bug] for n in uclu)
        puan = (abs(sira - hedef_sira) + abs(uzun - hedef_uzunluk), rng.random())
        if en_iyi_puan is None or puan < en_iyi_puan:
            en_iyi, en_iyi_puan = list(uclu), puan
    rng.shuffle(en_iyi)
    return en_iyi


def _round_robin(mutants: list[tuple]) -> list[tuple]:
    """Mutantları türlerine göre sırayla dizer; tür içindeki sıra korunur."""
    sira: dict[str, int] = {}
    anahtar = []
    for m in mutants:
        sira[m[1]] = sira.get(m[1], -1) + 1
        anahtar.append(sira[m[1]])
    return [m for _, m in sorted(zip(anahtar, mutants), key=lambda x: x[0])]


def _pick_case(cases, base, result, avoid_calls, buggy_line: str) -> tuple[int, str] | None:
    """Gözlenen hata için durum: farklı, hata değil, kısa; izleme çağrısı değilse önce.

    Gelen değer hatalı satırda olduğu gibi yazıyorsa (`return -2` → `-2`) satır
    kodu okumadan bulunur; o durum kullanılmıyor.
    """
    uygun = []
    for i, (name, args) in enumerate(cases):
        cevap, beklenen = result[i], base[i]
        if cevap == beklenen or cevap.startswith("HATA:") or beklenen.startswith("HATA:"):
            continue
        if re.search(rf"(?<![\w.]){re.escape(cevap)}(?![\w.])", buggy_line):
            continue
        cagri = _call(name, args)
        if len(cagri) > MAX_CALL or max(len(cevap), len(beklenen)) > MAX_OPTION:
            continue
        uygun.append((cagri in avoid_calls, i, cagri))
    if not uygun:
        return None
    _, i, cagri = min(uygun)
    return i, cagri


def verify(entry: dict) -> list[str]:
    """Dosyadaki bir maddeyi yeniden çalıştırıp denetler; sorunların listesi."""
    job = (entry["chapter"], entry["section"], entry["exercise"])
    ex = _Exercise(*job)
    ad = ib.concept_key(entry)
    if it.solution_sha(ex.source) != entry["solution_sha"]:
        return [f"{ad}: bayat (çözüm değişmiş)"]
    mutant = (entry["index"], entry["kind"], entry["param"])
    if ex.line_of.get(mutant) != entry["line"]:
        return [f"{ad}: hatalı satır tutmuyor"]
    durum = next((c for c in ex.cases if _call(*c) == entry["call"]), None)
    if durum is None:
        return [f"{ad}: çağrı alıştırmada yok"]
    beklenen = _run(ex.folder, ex.source, [durum])
    gelen = _run(ex.folder, ast.unparse(it.mutate(ex.source, *mutant)), [durum])
    sorunlar = []
    # Gösterilen kod kendi başına okunabilmeli: kullandığı her ad orada kurulu.
    tanimsiz = ib._free_names(ast.parse("\n".join(ex.lines))) - set(dir(builtins))
    if tanimsiz:
        sorunlar.append(f"{ad}: gösterilen kodda tanımsız ad {sorted(tanimsiz)}")
    if beklenen != [entry["expected"]] or gelen != [entry["actual"]]:
        sorunlar.append(f"{ad}: gözlenen hata tutmuyor ({beklenen}, {gelen})")
    for n in entry["decoys"]:
        if ex.defensible(mutant, n, durum, entry["expected"]) is not False:
            sorunlar.append(f"{ad}: {n}. satır savunulabilir")
    return sorunlar


def main() -> int:
    argv = sys.argv[1:]
    isci = 6
    if "--isci" in argv:
        i = argv.index("--isci")
        isci = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    yol = KOK / "content" / ib.BUGS_FILE
    if "--dogrula" in argv:
        argv.remove("--dogrula")
        maddeler = [e for e in json.loads(yol.read_text(encoding="utf-8"))["items"]
                    if not argv or e["chapter"] in argv]
        with ProcessPoolExecutor(isci) as havuz:
            sorunlar = [s for liste in havuz.map(verify, maddeler, chunksize=4) for s in liste]
        for s in sorunlar:
            print(s)
        print(f"{len(maddeler)} madde denetlendi, {len(sorunlar)} sorun")
        return 1 if sorunlar else 0
    is_listesi = jobs(argv)
    print(f"{len(is_listesi)} alıştırma, {isci} işçi", flush=True)
    eski = []
    if argv and yol.exists():  # yalnızca verilen modüller yenileniyor
        eski = [e for e in json.loads(yol.read_text(encoding="utf-8"))["items"] if e["chapter"] not in argv]
    items = []
    with ProcessPoolExecutor(isci) as havuz:
        for n, sonuc in enumerate(havuz.map(exercise_items, is_listesi, chunksize=2), start=1):
            items += sonuc
            if n % 50 == 0:
                print(f"  {n}/{len(is_listesi)}: {len(items)} aday", flush=True)
    items = _balance_set(items)
    items = sorted(eski + items, key=lambda e: (e["chapter"], e["section"], e["exercise"], e["line"]))
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(items)} madde → {yol.relative_to(KOK)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
