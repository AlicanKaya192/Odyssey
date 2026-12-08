"""Mülakat soru bankasını denetler (`content/interview/bank-*.json`).

Banka, teknik provanın çoktan seçmeli sorularıdır: ders sınavlarının
tanım sorularından farklı olarak algoritma, kod okuma, karmaşıklık ve hesap
soruları. Her madde şu kurallardan geçmeli:

- Alanlar ve kimlik: `id` ASCII, eşsiz, dosyanın önekiyle başlıyor.
  `tracks`, `needs` ve `ref` var olan patika ve bölümleri gösteriyor.
- Kod ASCII; satırı en çok `MAX_WIDTH` karakter, en çok `MAX_LINES` satır
  (prova kartı dar).
- Dört şık, iki dilde. Doğru şık belirgin biçimde en uzun değil
  (`interview_pool.obvious_long`).
- **Çalıştırılarak doğrulanıyor:** `kind: output` maddede kodun çıktısı,
  `run` alanı olan maddede o kodun çıktısı doğru şıkla birebir aynı ve öteki
  şıkların hiçbiriyle aynı değil. Python iki farklı `PYTHONHASHSEED` ile
  çalıştırılıyor (küme sırasına bağlı çıktı yakalanır). SQL bellek içi
  SQLite'ta; satırlar ` | `, sütunlar `, ` ile yazılıyor.

Kullanım: `python tools/check_interview_bank.py [dosya ...]`
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.interview_pool import obvious_long  # noqa: E402

CONTENT = ROOT / "content"
BANK_DIR = CONTENT / "interview"
KINDS = {"output", "complexity", "bug", "choice"}
LANGS = {"python", "sql"}
MAX_WIDTH = 60
MAX_LINES = 22
MIN_EXPLANATION = 120
ID = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
# Dosya adı → kimlik öneki.
PREFIX = {"bank-python-1.json": "py-", "bank-python-2.json": "alg-",
          "bank-sql.json": "sql-", "bank-data.json": ("ds-", "ml-", "st-")}
BRANDS = re.compile(r"\b(claude|anthropic|openai|chatgpt|gpt|gemini|copilot|google|meta|"
                    r"facebook|amazon|netflix|uber|microsoft)\b", re.IGNORECASE)


def _tracks() -> set[str]:
    veri = json.loads((CONTENT / "tracks.json").read_text(encoding="utf-8"))
    return {t["id"] for t in veri["tracks"]}


def _section_exists(path: str) -> bool:
    parts = path.split("/")
    return len(parts) == 2 and (CONTENT / parts[0] / parts[1] / "section.json").is_file()


def run_python(code: str, seed: str) -> tuple[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env["PYTHONHASHSEED"] = seed
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        sonuc = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True,
                               text=True, encoding="utf-8", timeout=20, env=env, cwd=str(BANK_DIR))
    except subprocess.TimeoutExpired:
        return "", "zaman aşımı"
    return sonuc.stdout.replace("\r\n", "\n").strip(), sonuc.stderr.strip()


def run_sql(setup: str, query: str) -> tuple[str, str]:
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(setup or "")
        satirlar = con.execute(query).fetchall()
    except sqlite3.Error as hata:
        return "", str(hata)
    finally:
        con.close()
    return " | ".join(", ".join("NULL" if v is None else str(v) for v in s) for s in satirlar), ""


def check_item(item: dict, prefix, tracks: set[str], execute: bool = True) -> list[str]:
    sorunlar = []
    kimlik = item.get("id", "")
    if not ID.match(kimlik) or not kimlik.startswith(prefix):
        sorunlar.append(f"kimlik geçersiz ya da önek yanlış ({prefix})")
    for alan in ("topic", "tracks", "needs", "ref", "kind", "lang", "text", "options",
                 "answer", "explanation"):
        if alan not in item:
            sorunlar.append(f"alan yok: {alan}")
    if sorunlar:
        return sorunlar
    if item["kind"] not in KINDS:
        sorunlar.append(f"kind: {item['kind']}")
    if item["lang"] not in LANGS:
        sorunlar.append(f"lang: {item['lang']}")
    if not item["tracks"] or not set(item["tracks"]) <= tracks:
        sorunlar.append(f"tracks: {item['tracks']}")
    if set(item["needs"]) != set(item["tracks"]):
        sorunlar.append("needs anahtarları tracks ile aynı olmalı")
    for yol in list(item["needs"].values()) + [item["ref"]]:
        if not _section_exists(yol):
            sorunlar.append(f"bölüm yok: {yol}")
    kod = item.get("code", "")
    if item["kind"] in ("output", "bug") and not kod:
        sorunlar.append("kod yok")
    for metin, ad in ((kod, "code"), (item.get("setup", ""), "setup")):
        if not metin:
            continue
        if not metin.isascii():
            sorunlar.append(f"{ad} ASCII değil")
        satirlar = metin.split("\n")
        if ad == "code" and len(satirlar) > MAX_LINES:
            sorunlar.append(f"kod {len(satirlar)} satır (en çok {MAX_LINES})")
        for satir in satirlar:
            if ad == "code" and len(satir) > MAX_WIDTH:
                sorunlar.append(f"uzun satır ({len(satir)}): {satir[:40]}")
    cevap = item["answer"]
    for dil in ("tr", "en"):
        secenekler = item["options"].get(dil) or []
        if len(secenekler) != 4 or len(set(secenekler)) != 4:
            sorunlar.append(f"{dil}: dört farklı şık olmalı")
            continue
        if not isinstance(cevap, int) or not 0 <= cevap < 4:
            sorunlar.append("answer 0-3 olmalı")
            continue
        if obvious_long(secenekler, cevap):
            sorunlar.append(f"{dil}: doğru şık belirgin biçimde en uzun")
        if not (item["text"].get(dil) or "").strip():
            sorunlar.append(f"{dil}: soru metni yok")
        if len(item["explanation"].get(dil) or "") < MIN_EXPLANATION:
            sorunlar.append(f"{dil}: açıklama kısa")
        if "```" in item["text"].get(dil, ""):
            sorunlar.append(f"{dil}: kod soru metnine yazılmaz, `code` alanına")
        for metin in [item["text"].get(dil, ""), item["explanation"].get(dil, "")] + secenekler:
            if BRANDS.search(metin):
                sorunlar.append(f"{dil}: marka adı: {BRANDS.search(metin).group(0)}")
    if item["kind"] == "output" and item["options"].get("tr") != item["options"].get("en"):
        sorunlar.append("output: şıklar iki dilde aynı olmalı")
    calisan = item.get("run") or (kod if item["kind"] == "output" else "")
    if calisan and execute and not sorunlar:
        if item["lang"] == "sql":
            cikti, hata = run_sql(item.get("setup", ""), calisan)
            ikinci = cikti
        else:
            cikti, hata = run_python(calisan, "1")
            ikinci, _ = run_python(calisan, "2") if not hata else (cikti, "")
        if hata:
            sorunlar.append(f"çalışmadı: {hata.splitlines()[-1] if hata else ''}")
        elif cikti != ikinci:
            sorunlar.append("çıktı çalıştırmadan çalıştırmaya değişiyor (küme sırası?)")
        else:
            # İngilizce şıklar çıktıyla birebir; Türkçede ondalık virgül
            # olabileceği için yalnızca `output` maddesinde (şıklar aynı).
            secenekler = item["options"]["en"]
            if cikti != secenekler[cevap]:
                sorunlar.append(f"çıktı doğru şıkla aynı değil: {cikti!r} ≠ {secenekler[cevap]!r}")
            elif sum(1 for s in secenekler if s == cikti) != 1:
                sorunlar.append("çıktı birden fazla şıkla aynı")
    return sorunlar


def check_file(path: Path, tracks: set[str], seen: set[str],
               execute: bool = True) -> tuple[int, int, list[str]]:
    try:
        veri = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as hata:
        return 0, 0, [f"{path.name}: JSON okunamadı: {hata}"]
    prefix = PREFIX.get(path.name, "")
    onekler = prefix if isinstance(prefix, tuple) else (prefix,)
    raporlar = []
    calisan = 0
    for item in veri:
        kimlik = item.get("id", "?")
        if kimlik in seen:
            raporlar.append(f"{path.name}:{kimlik}: kimlik tekrar ediyor")
        seen.add(kimlik)
        onek = next((o for o in onekler if kimlik.startswith(o)), onekler[0])
        for sorun in check_item(item, onek, tracks, execute):
            raporlar.append(f"{path.name}:{kimlik}: {sorun}")
        if item.get("run") or item.get("kind") == "output":
            calisan += 1
    return len(veri), calisan, raporlar


def main(argv: list[str]) -> int:
    dosyalar = [Path(a) for a in argv] or sorted(BANK_DIR.glob("bank-*.json"))
    tracks = _tracks()
    seen: set[str] = set()
    toplam = calisan = 0
    hepsi = []
    for dosya in dosyalar:
        n, c, raporlar = check_file(dosya, tracks, seen)
        toplam += n
        calisan += c
        hepsi += raporlar
        print(f"{dosya.name}: {n} madde, {c} çalıştırılarak doğrulandı, {len(raporlar)} sorun")
    for satir in hepsi:
        print("  " + satir)
    print(f"Toplam {toplam} madde, {calisan} çalıştırılarak doğrulandı, {len(hepsi)} sorun")
    return 1 if hepsi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
