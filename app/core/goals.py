"""Alıştırmanın denetimlerinden "Hedefler" listesi (taslak §10).

Alıştırma açılınca denetimler çalıştırılmadan önce de birer hedef olarak
görünüyor ("Çıktı beklenenle aynı", "for döngüsü kullanılıyor", "max() yok");
çalıştırınca her biri tutuyor ya da tutmuyor, tutmayanın yanında kısa bir
neden yazıyor. Neye bakıldığını önceden bilmek "ne isteniyor" belirsizliğini
kaldırıyor.

Ad denetimin türünden ve alanlarından kuruluyor; içerikte `label` varsa o.
Tanınmayan tür "N. denetim" olarak kalıyor, listeden düşmüyor.
"""

from __future__ import annotations

from .grader import describe_check
from .language import LanguageManager
from .runner import CheckResult

# Python sözdizimi düğümlerinin okunur adları (`ast_require` / `ast_forbid`).
NODE_KEYS = {
    "For": "for", "While": "while", "If": "if", "Try": "try", "With": "with",
    "Import": "import", "ImportFrom": "import", "FunctionDef": "def", "ClassDef": "class",
    "ListComp": "listcomp", "DictComp": "dictcomp", "SetComp": "setcomp",
    "GeneratorExp": "genexp", "Raise": "raise", "Yield": "yield", "Await": "await",
    "Assert": "assert", "JoinedStr": "fstring", "BinOp": "binop", "BoolOp": "boolop",
    "Subscript": "subscript", "Slice": "slice", "Mod": "mod", "FloorDiv": "floordiv", "Pow": "pow",
}

# Ad kalıbı doğrudan türe bağlı olanlar.
PLAIN_TYPES = {
    "stdout", "stdio", "rows", "columns", "affected_rows", "rust_test", "rust_tests",
    "pytest", "http", "requests", "container", "workflow", "compose", "compose_up",
}


def _code(text: str) -> str:
    """Kod parçası; liste düz yazı olarak çiziliyor, ters tırnak yok."""
    return text


def _subject(check: dict, language: LanguageManager) -> str:
    """Var olması ya da olmaması istenen şey: düğüm, çağrı ya da kalıp."""
    node = str(check.get("node") or "")
    if node:
        key = NODE_KEYS.get(node)
        return language.t(f"goals.node.{key}") if key else _code(node)
    call = str(check.get("call") or "")
    if call:
        return _code(f"{call}()")
    shown = str(check.get("show") or check.get("pattern") or "")
    return _code(shown) if shown else ""


def goal_label(check: dict, number: int, language: LanguageManager) -> str:
    """Denetimin hedef olarak adı (çalıştırmadan önce)."""
    label = check.get("label")
    if isinstance(label, dict):
        label = language.pick(label)
    if isinstance(label, str) and label.strip():
        return label.strip()

    t = language.t
    kind = str(check.get("type", ""))
    if kind in PLAIN_TYPES:
        return t(f"goals.{kind}")
    if kind == "ast_require" and check.get("recursive"):
        return t("goals.recursive")
    if kind in ("ast_require", "sql_require", "rust_require"):
        subject = _subject(check, language)
        if subject:
            return t("goals.require", what=subject)
    if kind in ("ast_forbid", "sql_forbid", "rust_forbid"):
        subject = _subject(check, language)
        if subject:
            return t("goals.forbid", what=subject)
    if kind == "function" and check.get("name"):
        return t("goals.function", name=_code(f"{check['name']}()"))
    if kind == "variable" and check.get("name"):
        return t("goals.variable", name=_code(str(check["name"])))
    if kind == "method" and check.get("class"):
        return t("goals.method", name=_code(str(check["class"])))
    if kind == "annotation" and check.get("variable"):
        return t("goals.annotation", name=_code(str(check["variable"])))
    if kind == "artifact" and check.get("name"):
        return t("goals.artifact", name=_code(str(check["name"])))
    if kind == "dockerfile" and check.get("show"):
        return t("goals.require", what=_code(str(check["show"])))
    return t("goals.other", n=number)


def _stdout_reason(expected: str, actual: str, language: LanguageManager) -> str:
    """İlk tutmayan satır: "2. satır eksik: Largest: 8" gibi."""
    beklenen = expected.rstrip("\n").splitlines()
    gelen = actual.rstrip("\n").splitlines()
    for i, satir in enumerate(beklenen, start=1):
        if i > len(gelen):
            return language.t("goals.reason.missing", n=i, line=satir)
        if gelen[i - 1].rstrip() != satir.rstrip():
            return language.t("goals.reason.differs", n=i, line=satir)
    if len(gelen) > len(beklenen):
        return language.t("goals.reason.extra", n=len(beklenen) + 1, line=gelen[len(beklenen)])
    return ""


def goal_reason(result: CheckResult, language: LanguageManager) -> str:
    """Tutmayan hedefin kısa nedeni; tutan hedefte boş."""
    if result.passed:
        return ""
    feedback = describe_check(result, language)
    if result.type == "stdout" and isinstance(feedback.expected, str) and isinstance(feedback.actual, str):
        neden = _stdout_reason(feedback.expected, feedback.actual, language)
        if neden:
            return neden
    hint = result.hint
    if isinstance(hint, dict) and hint:
        return language.pick(hint).replace("`", "")
    return feedback.message.replace("`", "")


def goals_for(checks: list[dict], results: list[CheckResult] | None,
              language: LanguageManager) -> list[tuple[str, str, str]]:
    """(ad, durum, neden) listesi; durum "pending", "done" ya da "fail".

    Sonuç yoksa (henüz çalıştırılmadı ya da kod denetime varmadan düştü)
    hepsi bekliyor.
    """
    hedefler = []
    for i, check in enumerate(checks):
        ad = goal_label(check, i + 1, language)
        sonuc = results[i] if results is not None and i < len(results) else None
        if sonuc is None:
            hedefler.append((ad, "pending", ""))
        else:
            hedefler.append((ad, "done" if sonuc.passed else "fail", goal_reason(sonuc, language)))
    return hedefler
