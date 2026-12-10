"""Mülakat provasında "Hatalı satırı bul" maddeleri (1.10.0).

Kod, alıştırmanın `solution.py`'sine eklenmiş **tek bir hata** (kod izlemeyle
aynı mutantlar, `interview_trace`); yanında gözlenen hata: "`f(x)` `6`
döndürmeli, bu kod `5` döndürüyor". Kişi dört satırdan hatalı olanı seçiyor.

1.9.0'da bu tür "düzelt" olarak ertelenmişti: kodu düzenleyip çalıştırınca
mutantların %90'ı ilk çalıştırmada kendini ele veriyordu. Burada çalıştırma
yok; çalıştırmanın vereceği bilgiyi (gözlenen hata) biz veriyoruz, kalan iş
kodu okuyarak akıl yürütmek.

Maddeler `tools/build_interview_bugs.py` ile **çalıştırılarak** üretiliyor:
gözlenen hata gerçek; çeldirici satırlardan hiçbirinde tek bir değişiklik
gösterilen çağrıyı düzeltmiyor (yoksa o şık da savunulabilir olurdu).
Dosyada yalnızca hatanın yeri ve satır numaraları var, kod çalışma anında
kuruluyor; çözüm değişince madde bayatlıyor (`solution_sha`).
"""

from __future__ import annotations

import ast
import json
import re
from functools import lru_cache
from pathlib import Path

from . import interview_trace as trace

BUGS_FILE = Path("interview") / "bugs.json"
# Şıktaki kod satırı bundan uzunsa kısaltılıyor: şık sütunu 340 piksel, satırın
# tamamı soldaki kodda zaten görünüyor.
MAX_OPTION_CHARS = 34
LINE_WORD = {"tr": "Satır", "en": "Line"}
PROMPT = {
    "tr": "`{call}` çağrısı `{expected}` döndürmeli, ama aşağıdaki kod `{actual}` döndürüyor. "
          "Hata hangi satırda?",
    "en": "`{call}` should return `{expected}`, but the code below returns `{actual}`. "
          "Which line has the bug?",
}
KIND_NAME = {
    "tr": {"compare": "karşılaştırma işareti", "boundary": "bir fazla / bir eksik sayı",
           "logic": "`and` / `or` karışması", "sign": "toplama / çıkarma işareti"},
    "en": {"compare": "comparison operator", "boundary": "off-by-one number",
           "logic": "`and` / `or` mix-up", "sign": "plus / minus sign"},
}
EXPLAIN = {
    "tr": ("Hata {line}. satırda: `{buggy}` yazıyor, `{fixed}` olmalı ({kind}). Düzeltilince "
           "`{call}` `{expected}` döndürür. Böyle bir hatayı bulmak için gözlenen sonuçtan geriye "
           "gidilir: hangi satır değişirse sonuç tam bu kadar kayar?"),
    "en": ("The bug is on line {line}: it says `{buggy}`, it should be `{fixed}` ({kind}). "
           "Fixed, `{call}` returns `{expected}`. To find such a bug, work back from the observed "
           "result: which line would shift the result by exactly this much?"),
}


# Gösterilen kod yalnızca tanımlar: gösterim için yazılmış üst düzey döngü ve
# `print` satırları çağrılan fonksiyonun sonucunu etkileyemez; çeldirici
# olsalar bir bakışta elenirlerdi.
DEFINITIONS = (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef)
ASSIGNMENTS = (ast.Assign, ast.AnnAssign)
# Kendini ele veren mutant: `i + 0`, `x * 1` gibi kimsenin yazmayacağı ifade.
ODD = re.compile(r"(?<![\w.])([+-] 0|[*/%] 1|// 1)(?![\w.])")
# `mid + 1` → `mid + 2`: kanonik kodda nadir; 169 maddenin 28'inde ±2 yalnızca
# doğru şıktaydı ve tek başına %37 tutuyordu (kapanış kurulu, ölçüldü).
PLUS_TWO = re.compile(r"[+-]=? ?2(?![\w.])")


def display_code(tree: ast.Module) -> str:
    """Gösterilen kod: içe aktarmalar, tanımlar ve tanımların dışarıdan aldığı
    adları kuran üst düzey atamalar (`LIMIT = 10`), zincirleme (`alphas`
    `betas`'tan kuruluyorsa ikisi de). Gösterim verisi (`big = [...]`) ve
    parametreyle aynı adı taşıyan veri (`cases = [...]`) çıkıyor."""
    tanimlar = [s for s in tree.body if isinstance(s, DEFINITIONS)]
    istenen = set().union(*(_free_names(s) for s in tanimlar)) if tanimlar else set()
    atamalar = [s for s in tree.body if isinstance(s, ASSIGNMENTS)]
    secilen: set[int] = set()
    degisti = True
    while degisti:
        degisti = False
        for s in atamalar:
            if id(s) not in secilen and _assigned(s) & istenen:
                secilen.add(id(s))
                istenen |= _free_names(s)
                degisti = True
    govde = [s for s in tree.body if isinstance(s, DEFINITIONS) or id(s) in secilen]
    return ast.unparse(ast.Module(body=govde, type_ignores=[]))


def _assigned(stmt: ast.stmt) -> set[str]:
    hedefler = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
    return {n.id for h in hedefler for n in ast.walk(h) if isinstance(n, ast.Name)}


def _free_names(node: ast.AST) -> set[str]:
    """Düğümde okunan ama içinde kurulmayan adlar (parametre, yerel değişken,
    iç tanım ve içe aktarma kurulmuş sayılıyor). Kapsamları ayırmayan
    yaklaşık hesap: gösterilecek atamayı seçmek için yeter."""
    okunan, kurulan = set(), set()
    for d in ast.walk(node):
        if isinstance(d, ast.Name):
            (okunan if isinstance(d.ctx, ast.Load) else kurulan).add(d.id)
        elif isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            a = d.args
            kurulan |= {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}
            kurulan |= {x.arg for x in (a.vararg, a.kwarg) if x}
            if not isinstance(d, ast.Lambda) and d is not node:
                kurulan.add(d.name)
        elif isinstance(d, ast.ClassDef) and d is not node:
            kurulan.add(d.name)
        elif isinstance(d, ast.alias):
            kurulan.add((d.asname or d.name).split(".")[0])
        elif isinstance(d, ast.ExceptHandler) and d.name:
            kurulan.add(d.name)
    return okunan - kurulan


def body_lines(code: str) -> set[int]:
    """Fonksiyon gövdelerindeki satırlar (`def` satırı hariç): hatanın ve
    çeldiricilerin olabileceği yer."""
    satirlar = set()
    for d in ast.walk(ast.parse(code)):
        if isinstance(d, ast.FunctionDef):
            satirlar.update(range(d.body[0].lineno, d.end_lineno + 1))
    return satirlar


def odd(line: str, original: str = "") -> bool:
    """Kendini ele veren mutant satırı: kimsenin yazmayacağı ifade ya da
    özgün satırda olmayan bir ±2 adımı."""
    return bool(ODD.search(line)) or (bool(PLUS_TWO.search(line)) and not PLUS_TWO.search(original))


def concept_key(entry: dict) -> str:
    return (f"bug:{entry['chapter']}/{entry['section']}/{entry['exercise']}/"
            f"{entry['index']}{entry['kind'][0]}{entry['param']:+d}")


@lru_cache(maxsize=1)
def _load(path: str) -> tuple[dict, ...]:
    yol = Path(path)
    if not yol.exists():
        return ()
    with yol.open(encoding="utf-8") as f:
        return tuple(json.load(f).get("items", []))


def numbered(code: str) -> str:
    satirlar = code.splitlines()
    genislik = len(str(len(satirlar)))
    return "\n".join(f"{n:>{genislik}}  {s}" for n, s in enumerate(satirlar, start=1))


def option(language: str, number: int, line: str) -> str:
    metin = line.strip()
    if len(metin) > MAX_OPTION_CHARS:
        metin = metin[:MAX_OPTION_CHARS - 1].rstrip() + "…"
    return f"{LINE_WORD[language]} {number}: `{metin}`"


def question(content_dir: Path, entry: dict) -> dict | None:
    """`QuestionCard` biçiminde soru; çözüm yoksa ya da değiştiyse `None`."""
    yol = (content_dir / entry["chapter"] / entry["section"] / "exercises" / entry["exercise"]
           / "solution.py")
    try:
        kaynak = yol.read_text(encoding="utf-8")
    except OSError:
        return None
    if trace.solution_sha(kaynak) != entry["solution_sha"]:
        return None
    agac = trace.mutate(kaynak, entry["index"], entry["kind"], entry["param"])
    if agac is None:
        return None
    kod = display_code(agac)
    satirlar = kod.splitlines()
    asil = display_code(ast.parse(kaynak)).splitlines()
    numaralar = [entry["line"], *entry["decoys"]]
    if max(numaralar) > len(satirlar):
        return None
    fence = "`" * 3
    metin, secenek, aciklama = {}, {}, {}
    for dil in PROMPT:
        metin[dil] = (PROMPT[dil].format(call=entry["call"], expected=entry["expected"],
                                         actual=entry["actual"])
                      + f"\n\n{fence}python\n{numbered(kod)}\n{fence}")
        secenek[dil] = [option(dil, n, satirlar[n - 1]) for n in numaralar]
        aciklama[dil] = EXPLAIN[dil].format(
            line=entry["line"], buggy=satirlar[entry["line"] - 1].strip(),
            fixed=asil[entry["line"] - 1].strip(), kind=KIND_NAME[dil][entry["kind"]],
            call=entry["call"], expected=entry["expected"])
    return {"text": metin, "options": secenek, "answer": 0, "explanation": aciklama}


def concepts_for(content_dir: Path, sections, language: str) -> list:
    """Seçilen bölümlerin "bul" soruları, prova kavramı olarak (bayatlar atlanıyor)."""
    from .interview_pool import Concept

    secili = {(s.chapter_id, s.id) for s in sections}
    kavramlar = []
    for e in _load(str(content_dir / BUGS_FILE)):
        if (e["chapter"], e["section"]) not in secili:
            continue
        soru = question(content_dir, e)
        if soru is not None:
            kavramlar.append(Concept(concept_key(e), e["chapter"], e["section"], -1, soru, language,
                                     mc_ok=True, bank=True, code=True, bug=True))
    return kavramlar
