"""Mülakat provasının kod izleme maddelerini üretir (`app/core/interview_trace.py`).

Tek dosyalı, `function` kontrollü Python alıştırmalarının `solution.py`'sine
tek bir hata eklenir ve her mutant **çalıştırılır** (alt süreç, alıştırmanın
geçici kopyası, 10 sn sınırı). Madde olur:

- mutant en az bir `function` durumunda doğru çözümden farklı döndürüyor,
  bu dönüş hata değil (eşdeğer ve çöken mutant atılıyor);
- değişen satır gösterilen kodda (gösterim için yazılmış `print` değil);
- aynı girdide doğru çözümün çıktısı ve en az iki başka mutantın çıktısı
  var, dördü birbirinden farklı (dört şık);
- çağrı ve şıklar kısa (dar panelde okunur).

Alıştırma başına en çok `PER_EXERCISE` madde, farklı türlerden. Çıktı
`content/interview/traces.json`. Çözüm değişince madde bayatlar:
`python tools/build_interview_traces.py` yeniden çalıştırılır
(`validate_content` hatırlatır).

Kullanım: build_interview_traces.py [modül ...] [--isci N]
"""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(KOK))

from app.core import interview_trace as it  # noqa: E402

PER_EXERCISE = 4
MAX_CALL = 70
MAX_OPTION = 60
MAX_CODE_LINES = 20
# Prova kartı ~80 sütun gösteriyor; daha uzun satır yana kayıyordu.
MAX_CODE_WIDTH = 79
# `-1` → `-0` gibi anlamsız değişiklik (sınır mutantı sabitin işaretli hâlinde).
NEGATIVE_ZERO = re.compile(r"-0(?![.\d])")
MAX_MUTANTS = 40
TIMEOUT = 10

RUNNER = r'''
import contextlib, io, json, sys, runpy
sys.setrecursionlimit(3000)
kaynak, durumlar = sys.argv[1], json.loads(open(sys.argv[2], encoding="utf-8").read())
ns = {}
try:
    with contextlib.redirect_stdout(io.StringIO()):
        ns = runpy.run_path(kaynak, run_name="odyssey_trace")
except BaseException:
    ns = {}
sonuc = []
for ad, args in durumlar:
    f = ns.get(ad)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            r = f(*args)
        sonuc.append(repr(r))
    except BaseException as e:
        sonuc.append("HATA:" + type(e).__name__)
print(json.dumps(sonuc))
'''


def _run(folder: Path, source: str, cases: list) -> list[str] | None:
    with tempfile.TemporaryDirectory() as gecici:
        hedef = Path(gecici) / "is"
        shutil.copytree(folder, hedef, ignore=shutil.ignore_patterns(
            "starter*", "solution*", "*.md", "exercise.json", "__pycache__"))
        (hedef / "kod.py").write_text(source, encoding="utf-8")
        (hedef / "durumlar.json").write_text(json.dumps(cases), encoding="utf-8")
        (hedef / "calistir.py").write_text(RUNNER, encoding="utf-8")
        try:
            p = subprocess.run([sys.executable, "-I", "calistir.py", "kod.py", "durumlar.json"],
                               cwd=hedef, capture_output=True, text=True, timeout=TIMEOUT,
                               encoding="utf-8")
            return json.loads(p.stdout.strip().splitlines()[-1])
        except (subprocess.TimeoutExpired, IndexError, ValueError):
            return None


def _call(name: str, args: list) -> str:
    return f"{name}({', '.join(repr(a) for a in args)})"


def exercise_items(job: tuple[str, str, str]) -> list[dict]:
    chapter, section, exercise = job
    folder = KOK / "content" / chapter / section / "exercises" / exercise
    raw = json.loads((folder / "exercise.json").read_text(encoding="utf-8"))
    source = (folder / "solution.py").read_text(encoding="utf-8")
    if not it.algorithmic(source):
        return []
    cases = [(c["name"], case["args"]) for c in raw.get("checks", []) if c.get("type") == "function"
             for case in c.get("cases", []) if "args" in case]
    base = _run(folder, source, cases)
    if base is None:
        return []
    tree = ast.parse(source)
    adaylar = [m for m in it.mutations(tree) if it.node_in_kept(tree, m[0])][:MAX_MUTANTS]
    ciktilar: dict[tuple, list[str]] = {}
    zaman_asimi = 0
    for index, kind, param in adaylar:
        agac = it.mutate(source, index, kind, param)
        if agac is None:
            continue
        sonuc = _run(folder, ast.unparse(agac), cases)
        if sonuc is None:
            zaman_asimi += 1
            if zaman_asimi >= 3:
                break
            continue
        ciktilar[(index, kind, param)] = sonuc
    items, turler = [], set()
    # Önce farklı türler: her turda bir tür, sonra ikincisi.
    sirali = sorted(ciktilar, key=lambda m: (m[1] in turler, m[0]))
    for mutant in sirali:
        if len(items) >= PER_EXERCISE:
            break
        sonuc = ciktilar[mutant]
        for i, (name, args) in enumerate(cases):
            cevap, beklenen = sonuc[i], base[i]
            if cevap == beklenen or cevap.startswith("HATA:") or beklenen.startswith("HATA:"):
                continue
            digerleri = []
            for m2, s2 in ciktilar.items():
                o = s2[i]
                if m2 != mutant and not o.startswith("HATA:") and o not in (cevap, beklenen, *digerleri):
                    digerleri.append(o)
            if len(digerleri) < 2:
                continue
            cagri = _call(name, args)
            secenekler = [cevap, beklenen, *digerleri[:2]]
            agac = it.mutate(source, *mutant)
            kod = it.display_code(agac)
            eski, yeni = it._changed_line(it.display_code(tree), kod)
            if (len(cagri) > MAX_CALL or any(len(x) > MAX_OPTION for x in secenekler)
                    or len(kod.splitlines()) > MAX_CODE_LINES
                    or max(map(len, kod.splitlines())) > MAX_CODE_WIDTH
                    or (NEGATIVE_ZERO.search(yeni) and not NEGATIVE_ZERO.search(eski))):
                continue
            items.append({"chapter": chapter, "section": section, "exercise": exercise,
                          "solution_sha": it.solution_sha(source), "index": mutant[0],
                          "kind": mutant[1], "param": mutant[2], "call": cagri,
                          "answer": cevap, "expected": beklenen, "others": digerleri[:2]})
            turler.add(mutant[1])
            break
    return items


def jobs(modules: list[str]) -> list[tuple[str, str, str]]:
    sonuc = []
    for chapter_dir in sorted((KOK / "content").iterdir()):
        if not (chapter_dir / "chapter.json").exists() or (modules and chapter_dir.name not in modules):
            continue
        for ej in sorted(chapter_dir.glob("*/exercises/*/exercise.json")):
            section = ej.parent.parent.parent.name
            if "genel-tekrar" in section:
                continue
            raw = json.loads(ej.read_text(encoding="utf-8"))
            if (raw.get("files") or raw.get("kind") in ("problem", "terminal")
                    or raw.get("language", "python") != "python"
                    or not (ej.parent / "solution.py").exists()
                    or not any(c.get("type") == "function" for c in raw.get("checks", []))):
                continue
            sonuc.append((chapter_dir.name, section, ej.parent.name))
    return sonuc


def main() -> int:
    argv = sys.argv[1:]
    isci = 6
    if "--isci" in argv:
        i = argv.index("--isci")
        isci = int(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    is_listesi = jobs(argv)
    print(f"{len(is_listesi)} alıştırma, {isci} işçi", flush=True)
    yol = KOK / "content" / it.TRACES_FILE
    eski = []
    if argv and yol.exists():  # yalnızca verilen modüller yenileniyor
        eski = [e for e in json.loads(yol.read_text(encoding="utf-8"))["items"] if e["chapter"] not in argv]
    items = []
    with ProcessPoolExecutor(isci) as havuz:
        for n, sonuc in enumerate(havuz.map(exercise_items, is_listesi, chunksize=2), start=1):
            items += sonuc
            if n % 50 == 0:
                print(f"  {n}/{len(is_listesi)}: {len(items)} madde", flush=True)
    items = sorted(eski + items, key=lambda e: (e["chapter"], e["section"], e["exercise"], e["index"]))
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps({"version": 1, "items": items}, ensure_ascii=False, indent=1) + "\n")
    print(f"{len(items)} madde → {yol.relative_to(KOK)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
