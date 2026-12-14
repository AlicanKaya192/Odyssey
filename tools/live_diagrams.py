"""Derslerdeki canlı şemaların adımlarını üretir ve denetler.

Canlı şema, ders metninde kodu satır satır oynatan kutudur
(`app/core/live_diagram.py` çizer). Her şema bölümün klasöründe
`canli/<ad>.json` dosyasıdır. Yazar dosyaya kodu (`code`) ve her adımın
açıklamasını (`notes`) yazar; adımların kendisini (`steps`: hangi satır,
değişkenler, çıktı) bu araç kodu **gerçekten çalıştırarak** çıkarır. Değerler
elle yazılmadığı için yanlış olamaz ve her seferinde aynı çıkar.

    python tools/live_diagrams.py              # adımları yeniden yaz
    python tools/live_diagrams.py --check      # yalnızca denetle (değiştirmez)
    python tools/live_diagrams.py --show <yol> # adımları listele (not yazarken)
    python tools/live_diagrams.py --only content/06-zaman-serileri   # yalnız bir klasör

Kod yazarın kendi örneğidir, içerik deposundan gelir; dışarıdan kod
çalıştırılmaz.
"""

from __future__ import annotations

import contextlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SOURCE_NAME = "<canli>"
LANGUAGES = ("tr", "en")
# Uzun bir şema okuyanı yorar; bu sınırı aşan örnek kısaltılmalı.
MAX_STEPS = 40
REPR_CHARS = 60


def _value(value, refs: dict[int, int]) -> dict:
    """Bir değerin şemada gösterilecek hâli: metin, tür, elemanlar, kimlik."""
    if callable(value) and hasattr(value, "__name__"):
        return {"r": value.__name__, "t": "function"}
    metin = repr(value)
    if len(metin) > REPR_CHARS:
        metin = metin[: REPR_CHARS - 1] + "…"
    sonuc = {"r": metin, "t": type(value).__name__}
    if isinstance(value, (list, tuple)):
        sonuc["items"] = [repr(item) for item in value]
    elif isinstance(value, dict):
        sonuc["items"] = [f"{key!r}: {item!r}" for key, item in value.items()]
    # Değişebilir kaplar kimlik alır: iki ad aynı listeyi gösteriyorsa
    # şema bunu aynı numarayla belli eder.
    if isinstance(value, (list, dict, set)):
        sonuc["ref"] = refs.setdefault(id(value), len(refs) + 1)
    return sonuc


def _frame_vars(names: dict, refs: dict[int, int]) -> dict:
    return {
        ad: _value(deger, refs)
        for ad, deger in names.items()
        if not ad.startswith("__") and type(deger).__name__ != "module"
    }


def trace(code: str) -> list[dict]:
    """Kodu çalıştırıp adımları döndürür.

    Python bir satırı çalıştırmadan **önce** haber veriyor. Şemada ise bir
    adım "bu satır çalıştı, sonuç bu" demeli. Bu yüzden her olayın durumu bir
    sonraki olaydan (son adımda programın bitişinden) alınıyor.
    """
    derlenmis = compile(code, SOURCE_NAME, "exec")
    namespace: dict = {"__name__": "__main__"}
    out = io.StringIO()
    refs: dict[int, int] = {}
    olaylar: list[dict] = []
    durumlar: list[dict] = []

    def anlik(frame) -> dict:
        cerceveler = []
        while frame is not None:
            if frame.f_code.co_filename == SOURCE_NAME:
                ad = frame.f_code.co_name
                cerceveler.append({
                    "func": "" if ad == "<module>" else ad,
                    "vars": _frame_vars(frame.f_locals, refs),
                })
            frame = frame.f_back
        cerceveler.reverse()
        return {"stack": cerceveler, "out": out.getvalue()}

    def yerel(frame, olay, arg):
        if olay == "line" and frame.f_lineno >= 1:
            durumlar.append(anlik(frame))
            olaylar.append({"line": frame.f_lineno})
        elif olay == "return" and frame.f_code.co_name != "<module>":
            durumlar.append(anlik(frame))
            olaylar.append({"line": frame.f_lineno, "kind": "return",
                            "value": _value(arg, refs)["r"]})
        return yerel

    def genel(frame, olay, arg):
        return yerel if frame.f_code.co_filename == SOURCE_NAME else None

    with contextlib.redirect_stdout(out):
        sys.settrace(genel)
        try:
            exec(derlenmis, namespace)
        finally:
            sys.settrace(None)

    bitis = {"stack": [{"func": "", "vars": _frame_vars(namespace, refs)}],
             "out": out.getvalue()}
    sonraki = durumlar[1:] + [bitis]
    return [{**olay, **durum} for olay, durum in zip(olaylar, sonraki)]


def _localized(value) -> set[str]:
    if not isinstance(value, dict):
        return set()
    return {lang for lang in LANGUAGES if str(value.get(lang, "")).strip()}


def _vars_after(step: dict) -> dict:
    """Adımdan sonra görünen değişkenler: en içteki çerçeve önce."""
    gorunen: dict = {}
    for cerceve in step["stack"]:
        gorunen.update(cerceve["vars"])
    return gorunen


def answer(ask: dict, step: dict):
    """Tahmin sorusunun doğru cevabı.

    `value`: adımdan sonra değişkenin değeri (`repr` metni).
    `line`: bu adımda çalışan satırın numarası ("şimdi hangi satır?").
    `out`: bu adımda ekrana yazılan son satır ("ekrana ne yazar?").
    """
    if ask.get("type") == "line":
        return step["line"]
    if ask.get("type") == "out":
        satirlar = step["out"].rstrip("\n").split("\n")
        return satirlar[-1] if step["out"] else None
    deger = _vars_after(step).get(ask.get("var", ""))
    return None if deger is None else deger["r"]


def code_for(data: dict, language: str) -> list[str]:
    """Şemanın kodu: tek liste ya da dile göre (yorumları dile göre değişen kod)."""
    kod = data["code"]
    return (kod.get(language) or kod["tr"]) if isinstance(kod, dict) else kod


def lesson_problems(path: Path, data: dict) -> list[str]:
    """Şemanın kodu dersin kendi kod bloklarından biri mi (iki dilde de).

    Okuyan az önce okuduğu kodu oynatabilmeli; ders değişip şema eski
    kalırsa bu denetim yakalıyor.
    """
    sorunlar = []
    for lang in LANGUAGES:
        blok = "```python\n" + "\n".join(code_for(data, lang)) + "\n```"
        ders = path.parent.parent / f"lesson.{lang}.md"
        if not ders.exists() or blok not in ders.read_text(encoding="utf-8"):
            sorunlar.append(f"kod lesson.{lang}.md içindeki bir kod bloğuyla aynı değil")
        elif f"<!-- canli: {path.stem} -->" not in ders.read_text(encoding="utf-8"):
            sorunlar.append(f"lesson.{lang}.md içinde `<!-- canli: {path.stem} -->` işareti yok")
    return sorunlar


def problems(data: dict, steps: list[dict]) -> list[str]:
    """Notların adımlarla tuttuğunu denetler; sorun listesi."""
    sorunlar = []
    notes = data.get("notes", [])
    if len(steps) > MAX_STEPS:
        sorunlar.append(f"{len(steps)} adım; en çok {MAX_STEPS} olmalı, örneği kısalt")
    if len(notes) != len(steps):
        sorunlar.append(f"{len(notes)} not var, {len(steps)} adım var; her adıma bir not")
    for index, (note, step) in enumerate(zip(notes, steps), start=1):
        yer = f"{index}. adım"
        if note.get("line") != step["line"]:
            sorunlar.append(f"{yer}: not {note.get('line')}. satır diyor, kod {step['line']}. satırda")
        if note.get("kind", "line") != step.get("kind", "line"):
            sorunlar.append(f"{yer}: not '{note.get('kind', 'line')}', adım '{step.get('kind', 'line')}'")
        for alan in ("what", "why"):
            eksik = set(LANGUAGES) - _localized(note.get(alan))
            if alan == "what" and eksik:
                sorunlar.append(f"{yer}: '{alan}' {', '.join(sorted(eksik))} dilinde yok")
            elif alan == "why" and note.get(alan) is not None and eksik:
                sorunlar.append(f"{yer}: '{alan}' {', '.join(sorted(eksik))} dilinde yok")
        soru = note.get("ask")
        if soru is not None:
            eksik = set(LANGUAGES) - _localized(soru.get("q"))
            if eksik:
                sorunlar.append(f"{yer}: sorunun metni {', '.join(sorted(eksik))} dilinde yok")
            if set(LANGUAGES) - _localized(soru.get("explain")):
                sorunlar.append(f"{yer}: sorunun açıklaması iki dilde olmalı")
            secenekler = soru.get("choices", [])
            dogru = answer(soru, step)
            if dogru is None:
                sorunlar.append(f"{yer}: soru '{soru.get('var')}' değişkenini soruyor, adımdan sonra yok")
            elif dogru not in secenekler:
                sorunlar.append(f"{yer}: doğru cevap {dogru} seçeneklerde yok")
            if len(set(secenekler)) != len(secenekler) or not 2 <= len(secenekler) <= 4:
                sorunlar.append(f"{yer}: 2-4 farklı seçenek olmalı")
        odak = note.get("focus")
        if odak is not None:
            liste = _vars_after(step).get(odak.get("var", ""))
            if liste is None or "items" not in liste:
                sorunlar.append(f"{yer}: odak '{odak.get('var')}' bir liste değil")
            elif "index" in odak and not 0 <= odak["index"] < len(liste["items"]):
                sorunlar.append(f"{yer}: odak sırası {odak.get('index')} listenin dışında")
            elif "index" not in odak and not 0 <= odak.get("from", -1) < odak.get("to", -1) <= len(liste["items"]):
                sorunlar.append(f"{yer}: odak aralığı listenin dışında")
    return sorunlar


def diagram_files(only: Path | None = None) -> list[Path]:
    kok = (ROOT / only).resolve() if only is not None else CONTENT
    return sorted(kok.glob("**/canli/*.json"))


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_all(only: Path | None = None) -> list[str]:
    """Bütün şemalar: kayıtlı adımlar yeniden üretilenle aynı mı, notlar tutuyor mu.

    Örneğin kütüphanesi bu ortamda kurulu değilse (`ModuleNotFoundError`)
    kod yeniden çalıştırılamaz; o zaman kayıtlı adımlarla notlar denetlenir.
    """
    sorunlar = []
    for path in diagram_files(only):
        yer = path.relative_to(CONTENT).as_posix()
        try:
            data = _load(path)
            steps = trace("\n".join(code_for(data, "tr")))
            diger = trace("\n".join(code_for(data, "en")))
        except ModuleNotFoundError:
            data = _load(path)
            steps = diger = data.get("steps", [])
        except Exception as exc:  # noqa: BLE001 - yazarın örneği her türlü bozulabilir
            sorunlar.append(f"{yer}: çalıştırılamadı ({type(exc).__name__}: {exc})")
            continue
        if diger != steps:
            sorunlar.append(f"{yer}: İngilizce kod başka adımlar üretiyor; iki dilde yalnızca yorumlar farklı olmalı")
        if data.get("steps") != steps:
            sorunlar.append(f"{yer}: kayıtlı adımlar eski; `python tools/live_diagrams.py` çalıştır")
        sorunlar.extend(f"{yer}: {sorun}" for sorun in problems(data, steps))
        sorunlar.extend(f"{yer}: {sorun}" for sorun in lesson_problems(path, data))
    return sorunlar


def _write(path: Path) -> None:
    data = _load(path)
    data["steps"] = trace("\n".join(code_for(data, "tr")))
    metin = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    path.write_bytes(metin.encode("utf-8"))


def _show(path: Path) -> None:
    data = _load(path)
    kod = code_for(data, "tr")
    for index, step in enumerate(trace("\n".join(kod)), start=1):
        tur = " (return " + step["value"] + ")" if step.get("kind") == "return" else ""
        degiskenler = ", ".join(f"{ad}={deger['r']}" for ad, deger in _vars_after(step).items())
        print(f"{index:>2}. satır {step['line']}: {kod[step['line'] - 1].strip()}{tur}")
        print(f"      sonra: {degiskenler}")
        if step["out"]:
            print(f"      çıktı: {step['out']!r}")


def main() -> int:
    if "--show" in sys.argv:
        _show(Path(sys.argv[sys.argv.index("--show") + 1]))
        return 0
    only = Path(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else None
    if "--check" not in sys.argv:
        for path in diagram_files(only):
            _write(path)
    sorunlar = check_all(only)
    for sorun in sorunlar:
        print(f"  - {sorun}")
    print(f"{len(diagram_files(only))} canlı şema, {len(sorunlar)} sorun")
    return 1 if sorunlar else 0


if __name__ == "__main__":
    raise SystemExit(main())
