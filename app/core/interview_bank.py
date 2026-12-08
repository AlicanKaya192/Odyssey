"""Mülakat soru bankası: teknik provanın mülakat düzeyindeki soruları.

Alican (8 Aralık): mülakatta tanım sorusu sorulmaz, algoritma ve kod soruları
sorulur; "Python seçti diye ekrana yazdırma sorusu sormuşsun, mülakatta bu
çıkmaz". Ders sınavları öğretmek için yazıldı ve çoğu tanım sorusu; banka
yalnızca mülakat için yazılmış sorular: kodu zihinde çalıştırmak,
karmaşıklık, hatayı bulmak, yaklaşım seçmek, sonuç hesaplamak.

Dosyalar `content/interview/bank-*.json`, denetim
`tools/check_interview_bank.py` (çıktı ve hesap soruları çalıştırılarak).
Bir soru, seçilen patikalardan birinde `needs` bölümü bitmişse (ya da
bitmemiş bölümler açıksa) sorulur. Kavram anahtarı `bank:<id>`; yeri `ref`
bölümü (tavsiye "şuraya dön" derken oraya gönderiyor).
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .interview_pool import Concept, obvious_long

FENCE = "`" * 3


@lru_cache(maxsize=4)
def _load(content_dir: str) -> tuple[dict, ...]:
    maddeler = []
    for dosya in sorted((Path(content_dir) / "interview").glob("bank-*.json")):
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        maddeler += [m for m in veri if isinstance(m, dict) and m.get("id")]
    return tuple(maddeler)


def question(item: dict) -> dict:
    """Bankadaki madde, sınav sorusu biçiminde (kod metnin altında blok)."""
    metin = {}
    for dil in ("tr", "en"):
        govde = item["text"][dil]
        if item.get("code"):
            govde += f"\n\n{FENCE}{item.get('lang', 'python')}\n{item['code']}\n{FENCE}"
        metin[dil] = govde
    return {"id": item["id"], "text": metin, "options": item["options"],
            "answer": item["answer"], "explanation": item["explanation"]}


def concepts_for(content_dir: Path, track_ids: set[str], done: set[str],
                 include_unfinished: bool, language: str) -> list[Concept]:
    """Seçilen patikalara düşen banka soruları (yalnızca çoktan seçmeli).

    `done`: bitirilmiş bölümler, `modül/bölüm`.
    """
    kavramlar = []
    for item in _load(str(content_dir)):
        uygun = [t for t in item.get("tracks", ()) if t in track_ids]
        if not uygun:
            continue
        if not include_unfinished and not any(item["needs"].get(t) in done for t in uygun):
            continue
        secenekler = item["options"].get(language) or []
        if len(secenekler) < 2 or obvious_long(secenekler, item["answer"]):
            continue
        chapter, section = item["ref"].split("/", 1)
        kavramlar.append(Concept(f"bank:{item['id']}", chapter, section, -1, question(item),
                                 language, mc_ok=True, bank=True, code=bool(item.get("code"))))
    return kavramlar
