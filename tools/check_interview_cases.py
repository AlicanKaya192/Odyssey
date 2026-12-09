"""Mülakat provasının vakalarını denetler (`content/interview/cases-*.json`).

Vaka bir senaryo ve 3–4 karar adımı (`app/core/interview_cases.py`). Her
vaka şu kurallardan geçmeli:

- Kimlik ASCII ve eşsiz; `tracks` var olan patikalar ve Makine Öğrenmesi
  içinde (vakanın ana kitlesi, D5); `needs` anahtarları `tracks` ile aynı,
  bölümler var.
- Senaryo iki dilde, en çok `MAX_SCENARIO` karakter (1280×800'de soru ve
  dört şıkla birlikte sığsın).
- Adım: `topic` (`metric`, `split`, `leak`, `scale`), `ref` vakanın
  patikalarından birinin bölümü; metin en çok `MAX_STEP`, dört farklı şık
  (her biri en çok `MAX_OPTION`), doğru şık belirgin biçimde en uzun değil,
  açıklama en az `MIN_EXPLANATION`, her şık için bir not (`notes`).
- Bir adımın metni önceki adımların doğru şıkkını içermiyor (prova yalnızca
  ileri gidiyor ama sonraki adım cevabı söylememeli).
- **Sayılar çalıştırılarak:** cevap bir sayıysa (doğru şık kısa ve rakamlı,
  `CALC_MAX`) `run` zorunlu; çıktısı
  İngilizce doğru şıkla birebir, Türkçe doğru şık aynı (ondalık virgülle de
  olur), başka şıkla aynı değil.
- Marka ve şirket adı yok.

Kullanım: `python tools/check_interview_cases.py [dosya ...]`
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from app.core.interview_pool import obvious_long  # noqa: E402
from check_interview_bank import BRANDS, ID, MIN_EXPLANATION, _section_exists, run_python  # noqa: E402

CONTENT = ROOT / "content"
CASE_DIR = CONTENT / "interview"
TOPICS = {"metric", "split", "leak", "scale"}
REQUIRED_TRACK = "machine-learning"
MIN_STEPS, MAX_STEPS = 3, 4
MAX_SCENARIO = 700
MAX_STEP = 300
MAX_OPTION = 110
DIGIT = re.compile(r"\d")
# Cevabın kendisi bir sayıysa (hesap adımı) kısa ve rakamlı bir şıktır:
# `0.73`, `1,250 users`. Senaryodan gelen sayıyı anan uzun şık hesap değil.
CALC_MAX = 24


def _track_chapters() -> dict[str, list[str]]:
    veri = json.loads((CONTENT / "tracks.json").read_text(encoding="utf-8"))
    return {t["id"]: t.get("chapters", []) for t in veri["tracks"]}


def _same_number(en: str, tr: str) -> bool:
    return tr == en or tr == en.replace(".", ",")


def check_step(step: dict, index: int, case: dict, chapters: set[str], execute: bool) -> list[str]:
    ad = f"adım {index + 1}"
    for alan in ("topic", "ref", "text", "options", "answer", "explanation", "notes"):
        if alan not in step:
            return [f"{ad}: alan yok: {alan}"]
    sorunlar = []
    if step["topic"] not in TOPICS:
        sorunlar.append(f"{ad}: topic: {step['topic']}")
    if not _section_exists(step["ref"]):
        sorunlar.append(f"{ad}: bölüm yok: {step['ref']}")
    elif step["ref"].split("/")[0] not in chapters:
        sorunlar.append(f"{ad}: ref vakanın patikalarında değil: {step['ref']}")
    cevap = step["answer"]
    if not isinstance(cevap, int) or not 0 <= cevap < 4:
        return sorunlar + [f"{ad}: answer 0-3 olmalı"]
    for dil in ("tr", "en"):
        secenekler = step["options"].get(dil) or []
        notlar = step["notes"].get(dil) or []
        metin = step["text"].get(dil) or ""
        if len(secenekler) != 4 or len(set(secenekler)) != 4:
            sorunlar.append(f"{ad} {dil}: dört farklı şık olmalı")
            continue
        if len(notlar) != 4 or not all(n.strip() for n in notlar):
            sorunlar.append(f"{ad} {dil}: her şıkka bir not")
        if not metin.strip() or len(metin) > MAX_STEP:
            sorunlar.append(f"{ad} {dil}: adım metni boş ya da uzun ({len(metin)})")
        uzun = [s for s in secenekler if len(s) > MAX_OPTION]
        if uzun:
            sorunlar.append(f"{ad} {dil}: uzun şık ({len(uzun[0])}): {uzun[0][:40]}")
        if obvious_long(secenekler, cevap):
            sorunlar.append(f"{ad} {dil}: doğru şık belirgin biçimde en uzun")
        if len(step["explanation"].get(dil) or "") < MIN_EXPLANATION:
            sorunlar.append(f"{ad} {dil}: açıklama kısa")
        for onceki in case["steps"][:index]:
            dogru = onceki["options"][dil][onceki["answer"]]
            if dogru.lower() in metin.lower():
                sorunlar.append(f"{ad} {dil}: metin önceki adımın cevabını içeriyor")
        for parca in [metin, step["explanation"].get(dil, "")] + secenekler + notlar:
            if BRANDS.search(parca):
                sorunlar.append(f"{ad} {dil}: marka adı: {BRANDS.search(parca).group(0)}")
    if sorunlar:
        return sorunlar
    en, tr = step["options"]["en"], step["options"]["tr"]
    if DIGIT.search(en[cevap]) and len(en[cevap]) <= CALC_MAX and not step.get("run"):
        sorunlar.append(f"{ad}: cevap bir sayı, `run` gerekli")
    if step.get("run") and execute:
        cikti, hata = run_python(step["run"], "1")
        if hata:
            sorunlar.append(f"{ad}: çalışmadı: {hata.splitlines()[-1]}")
        elif cikti != en[cevap] or not _same_number(en[cevap], tr[cevap]):
            sorunlar.append(f"{ad}: çıktı doğru şıkla aynı değil: {cikti!r} ≠ {en[cevap]!r}")
        elif sum(1 for s in en if s == cikti) != 1:
            sorunlar.append(f"{ad}: çıktı birden fazla şıkla aynı")
    return sorunlar


def check_case(case: dict, tracks: dict[str, list[str]], execute: bool = True) -> list[str]:
    for alan in ("id", "tracks", "needs", "scenario", "steps"):
        if alan not in case:
            return [f"alan yok: {alan}"]
    sorunlar = []
    if not ID.match(case["id"]):
        sorunlar.append("kimlik geçersiz")
    if not case["tracks"] or not set(case["tracks"]) <= set(tracks):
        sorunlar.append(f"tracks: {case['tracks']}")
    if REQUIRED_TRACK not in case["tracks"]:
        sorunlar.append(f"tracks {REQUIRED_TRACK} içermeli")
    if set(case["needs"]) != set(case["tracks"]):
        sorunlar.append("needs anahtarları tracks ile aynı olmalı")
    for yol in case["needs"].values():
        if not _section_exists(yol):
            sorunlar.append(f"bölüm yok: {yol}")
    for dil in ("tr", "en"):
        senaryo = case["scenario"].get(dil) or ""
        if not senaryo.strip() or len(senaryo) > MAX_SCENARIO:
            sorunlar.append(f"{dil}: senaryo boş ya da uzun ({len(senaryo)})")
        if BRANDS.search(senaryo):
            sorunlar.append(f"{dil}: marka adı: {BRANDS.search(senaryo).group(0)}")
    if not MIN_STEPS <= len(case["steps"]) <= MAX_STEPS:
        sorunlar.append(f"{len(case['steps'])} adım ({MIN_STEPS}–{MAX_STEPS} olmalı)")
    bolumler = {c for t in case["tracks"] for c in tracks.get(t, [])}
    for i, adim in enumerate(case["steps"]):
        sorunlar += check_step(adim, i, case, bolumler, execute)
    return sorunlar


def check_file(path: Path, tracks: dict[str, list[str]], seen: set[str],
               execute: bool = True) -> tuple[int, int, list[str]]:
    try:
        veri = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as hata:
        return 0, 0, [f"{path.name}: JSON okunamadı: {hata}"]
    raporlar = []
    adim = 0
    for case in veri:
        kimlik = case.get("id", "?")
        if kimlik in seen:
            raporlar.append(f"{path.name}:{kimlik}: kimlik tekrar ediyor")
        seen.add(kimlik)
        adim += len(case.get("steps", []))
        raporlar += [f"{path.name}:{kimlik}: {s}" for s in check_case(case, tracks, execute)]
    return len(veri), adim, raporlar


def main(argv: list[str]) -> int:
    dosyalar = [Path(a) for a in argv] or sorted(CASE_DIR.glob("cases-*.json"))
    tracks = _track_chapters()
    seen: set[str] = set()
    toplam = adimlar = 0
    hepsi = []
    for dosya in dosyalar:
        n, a, raporlar = check_file(dosya, tracks, seen)
        toplam += n
        adimlar += a
        hepsi += raporlar
        print(f"{dosya.name}: {n} vaka, {a} adım, {len(raporlar)} sorun")
    for satir in hepsi:
        print("  " + satir)
    print(f"Toplam {toplam} vaka, {adimlar} adım, {len(hepsi)} sorun")
    return 1 if hepsi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
