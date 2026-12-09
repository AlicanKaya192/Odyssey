"""Mülakat provasında kod izleme maddeleri (plan §4, §9).

"Bu kod `f(...)` için ne döndürür?" Kod, alıştırmanın `solution.py`'sine
sözdizimi ağacıyla (AST) eklenmiş **tek bir hata** (mutant): `<` ↔ `<=`,
sayı ±1, `and` ↔ `or`, `+` ↔ `-`. Doğru cevap mutantın gerçek çıktısı;
yanlış şıklar doğru çözümün çıktısı (kodu dikkatle okumayan onu seçer) ve
başka mutantların aynı girdideki çıktıları.

Maddeler `tools/build_interview_traces.py` ile önceden **çalıştırılarak**
üretilip `content/interview/traces.json`'a yazılıyor: dosyada yalnızca
hatanın yeri (`index`, `op`), girdi ve şıklar var, kod çalışma anında
burada yeniden kuruluyor (araç da aynı işlevleri kullanıyor, ikisi
ayrışamaz). Her madde çözümün özetini (`solution_sha`) taşıyor; çözüm
değişince madde bayatlıyor ve `validate_content` hata veriyor.

Aynı mutantlardan 1.10.0'da "Hatalı satırı bul" maddeleri de üretiliyor
(`interview_bugs`); iki dosya aynı mutantı kullanmıyor (`validate_content`).
"""

from __future__ import annotations

import ast
import hashlib
import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
        ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
KINDS = ("compare", "boundary", "logic", "sign")
TRACES_FILE = Path("interview") / "traces.json"
PROMPT = {
    "tr": "Aşağıdaki kod `{call}` çağrısı için ne döndürür?",
    "en": "What does the code below return for `{call}`?",
}
# Açıklama: kodun alıştırmanın çözümünden farkı ve iki sonuç.
EXPLAIN = {
    "tr": ("Kodu satır satır izlemek gerekiyor; ilk bakışta doğru çözüm gibi duruyor ama "
           "bir satırı farklı: alıştırmanın çözümündeki `{old}` burada `{new}`. Bu yüzden "
           "`{call}` çağrısı `{answer}` döndürüyor. Doğru çözüm `{expected}` döndürürdü; o şıkkı "
           "seçtiysen kodu okumadan tanıdık bir algoritma varsaydın."),
    "en": ("You have to trace the code line by line; at first glance it looks like the correct "
           "solution, but one line differs: the exercise's `{old}` is `{new}` here. So `{call}` "
           "returns `{answer}`. The correct solution would return `{expected}`; if you picked that, "
           "you assumed a familiar algorithm instead of reading the code."),
}


def solution_sha(source: str) -> str:
    return hashlib.sha1(source.replace("\r\n", "\n").encode("utf-8")).hexdigest()[:12]


def mutations(tree: ast.AST) -> list[tuple[int, str, int]]:
    """Ağaçtaki olası tek değişiklikler: (düğüm sırası, tür, parametre)."""
    sonuc = []
    for i, d in enumerate(ast.walk(tree)):
        if isinstance(d, ast.Compare) and len(d.ops) == 1 and type(d.ops[0]) in SWAP:
            sonuc.append((i, "compare", 0))
        elif isinstance(d, ast.Constant) and type(d.value) is int:
            sonuc += [(i, "boundary", 1), (i, "boundary", -1)]
        elif isinstance(d, ast.BoolOp):
            sonuc.append((i, "logic", 0))
        elif isinstance(d, ast.BinOp) and isinstance(d.op, (ast.Add, ast.Sub)):
            sonuc.append((i, "sign", 0))
    return sonuc


def mutate(source: str, index: int, kind: str, param: int) -> ast.Module | None:
    """Kaynağa tek değişikliği uygular; düğüm tutmuyorsa `None`."""
    return mutate_many(source, [(index, kind, param)])


def mutate_many(source: str, changes: list[tuple[int, str, int]]) -> ast.Module | None:
    """Kaynağa birden çok değişikliği aynı ağaçta uygular (düğüm sırası
    özgün ağaçtan; "Hatalı satırı bul" üreticisi iki değişikliği deniyor)."""
    tree = ast.parse(source)
    dugumler = list(ast.walk(tree))
    for index, kind, param in changes:
        if not 0 <= index < len(dugumler) or not _apply(dugumler[index], kind, param):
            return None
    return tree


def _apply(d: ast.AST, kind: str, param: int) -> bool:
    if kind == "compare" and isinstance(d, ast.Compare) and type(d.ops[0]) in SWAP:
        d.ops = [SWAP[type(d.ops[0])]()]
    elif kind == "boundary" and isinstance(d, ast.Constant) and type(d.value) is int:
        d.value = d.value + param
    elif kind == "logic" and isinstance(d, ast.BoolOp):
        d.op = ast.Or() if isinstance(d.op, ast.And) else ast.And()
    elif kind == "sign" and isinstance(d, ast.BinOp) and isinstance(d.op, (ast.Add, ast.Sub)):
        d.op = ast.Sub() if isinstance(d.op, ast.Add) else ast.Add()
    else:
        return False
    return True


def kept(statement: ast.stmt) -> bool:
    """Gösterilen kodda kalan üst düzey satır: içe aktarma, tanım, atama.
    Gösterim için yazılmış `print` satırları ve `if __name__` bloğu atılıyor."""
    if isinstance(statement, ast.If):
        test = ast.unparse(statement.test)
        return "__name__" not in test
    return not isinstance(statement, ast.Expr)


def display_code(tree: ast.Module) -> str:
    """Gösterilecek kod (yorumlar `ast.unparse` ile düşüyor: iki dilde aynı)."""
    govde = [s for s in tree.body if kept(s)]
    return ast.unparse(ast.Module(body=govde, type_ignores=[]))


def node_in_kept(tree: ast.Module, index: int) -> bool:
    """Değişen düğüm gösterilen bir satırda mı."""
    hedef = list(ast.walk(tree))[index]
    for s in tree.body:
        if kept(s) and any(n is hedef for n in ast.walk(s)):
            return True
    return False


# Mülakatta "bu kod ne döndürür" sorusu algoritma için sorulur (Alican, 8
# Aralık): döngüsü ya da özyinelemesi olmayan, birkaç satırlık çözüm
# (`return a + b`, tek bir pandas çağrısı) kod izleme sorusu olmuyor.
MIN_ALGO_LINES = 6


def algorithmic(source: str) -> bool:
    """Çözüm algoritmik mi: gösterilen kodda döngü ya da özyineleme var ve
    en az `MIN_ALGO_LINES` satır."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    govde = [s for s in tree.body if kept(s)]
    if len(display_code(tree).splitlines()) < MIN_ALGO_LINES:
        return False
    for s in govde:
        for n in ast.walk(s):
            if isinstance(n, (ast.For, ast.While, ast.AsyncFor)):
                return True
        if isinstance(s, ast.FunctionDef) and any(
                isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == s.name
                for n in ast.walk(s)):
            return True
    return False


@dataclass(frozen=True)
class Trace:
    """Bir kod izleme maddesi (dosyadaki kayıt)."""

    key: str            # mut:<modül>/<bölüm>/<alıştırma>/<mutant>
    chapter: str
    section: str
    exercise: str
    raw: dict


def concept_key(entry: dict) -> str:
    return (f"mut:{entry['chapter']}/{entry['section']}/{entry['exercise']}/"
            f"{entry['index']}{entry['kind'][0]}{entry['param']:+d}")


@lru_cache(maxsize=1)
def _load(path: str) -> tuple[dict, ...]:
    yol = Path(path)
    if not yol.exists():
        return ()
    with yol.open(encoding="utf-8") as f:
        return tuple(json.load(f).get("items", []))


def traces_for(content_dir: Path, sections) -> list[Trace]:
    """Seçilen bölümlerin kod izleme maddeleri (dosyada olanlar)."""
    secili = {(s.chapter_id, s.id) for s in sections}
    return [Trace(concept_key(e), e["chapter"], e["section"], e["exercise"], e)
            for e in _load(str(content_dir / TRACES_FILE))
            if (e["chapter"], e["section"]) in secili]


def question(content_dir: Path, trace: Trace) -> dict | None:
    """`QuestionCard` biçiminde soru (iki dilde aynı kod ve şıklar).

    Çözüm dosyası yoksa ya da değiştiyse (bayat madde) `None`.
    """
    e = trace.raw
    yol = content_dir / e["chapter"] / e["section"] / "exercises" / e["exercise"] / "solution.py"
    try:
        kaynak = yol.read_text(encoding="utf-8")
    except OSError:
        return None
    if solution_sha(kaynak) != e["solution_sha"]:
        return None
    agac = mutate(kaynak, e["index"], e["kind"], e["param"])
    if agac is None:
        return None
    kod = display_code(agac)
    secenekler = [f"`{x}`" for x in (e["answer"], e["expected"], *e["others"])]
    metin = {dil: f"{PROMPT[dil].format(call=e['call'])}\n\n```python\n{kod}\n```" for dil in PROMPT}
    eski, yeni = _changed_line(display_code(ast.parse(kaynak)), kod)
    aciklama = {dil: EXPLAIN[dil].format(call=e["call"], answer=e["answer"], expected=e["expected"],
                                         old=eski, new=yeni) for dil in EXPLAIN}
    return {"text": metin, "options": {dil: list(secenekler) for dil in PROMPT}, "answer": 0,
            "explanation": aciklama}


def _changed_line(original: str, changed: str) -> tuple[str, str]:
    """Alıştırmanın çözümü ile gösterilen kodun farklı satırı."""
    for a, b in zip(original.splitlines(), changed.splitlines()):
        if a != b:
            return a.strip(), b.strip()
    return "", ""


def concepts_for(content_dir: Path, sections, language: str) -> list:
    """Seçilen bölümlerin kod izleme soruları, prova kavramı olarak (bayatlar atlanıyor)."""
    from .interview_pool import Concept

    kavramlar = []
    for trace in traces_for(content_dir, sections):
        soru = question(content_dir, trace)
        if soru is not None:
            kavramlar.append(Concept(trace.key, trace.chapter, trace.section, -1, soru, language,
                                     mc_ok=True, bank=True, code=True, trace=True))
    return kavramlar
