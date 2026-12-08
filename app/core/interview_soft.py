"""Davranışsal ve İngilizce ifade provalarının soruları (1.9.0).

İkisi de patikaya bağlı değil: herkese aynı banka. Davranışsal soruda
mülakatçının sorusu ve dört cevap var; en güçlü cevap durumu, görevi, senin
eylemini ve sonucu birlikte veren (STAR). Her şıkkın neyinin eksik olduğu
(`missing`) açıklamanın altına yazılıyor; şıklar karıştırıldığı için harfle
değil cevabın başıyla anılıyor. İngilizce ifade sorusunda bir durum ve dört
İngilizce cümle var; en uygun olanı seçiliyor.

Kavram anahtarları `beh:<id>` ve `eng:<id>`; yerleri boş (ders bölümü yok,
tavsiye ve tekrar kutusu bunlara bakmıyor). Dosyalar
`content/interview/behavioral.json` ve `english.json`.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .interview_pool import Concept, obvious_long

FILES = {"behavioral": "behavioral.json", "english": "english.json"}
PREFIX = {"behavioral": "beh", "english": "eng"}
# Şıkkın açıklamada anılan başı (kelime sınırında).
HEAD_CHARS = 48
MISSING_TITLE = {"tr": "Şıklarda ne eksik:", "en": "What each answer lacks:"}


@lru_cache(maxsize=4)
def _load(path: str) -> tuple[dict, ...]:
    try:
        veri = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    maddeler = veri.get("items", []) if isinstance(veri, dict) else veri
    return tuple(m for m in maddeler if isinstance(m, dict) and m.get("id"))


def _head(text: str) -> str:
    if len(text) <= HEAD_CHARS:
        return text
    kesim = text[:HEAD_CHARS].rsplit(" ", 1)[0]
    return kesim.rstrip(",.;:") + "…"


def _options(item: dict, language: str) -> list[str]:
    secenekler = item.get("options")
    if isinstance(secenekler, dict):
        return list(secenekler.get(language) or secenekler.get("en") or [])
    return list(secenekler or [])


def question(item: dict, kind: str) -> dict:
    """Maddeyi sınav sorusu biçimine çeviriyor (iki dilde)."""
    metin, secenek, aciklama = {}, {}, {}
    for dil in ("tr", "en"):
        if kind == "behavioral":
            metin[dil] = item["prompt"][dil]
        else:
            metin[dil] = item["situation"][dil]
        secenek[dil] = _options(item, dil)
        govde = item["explanation"][dil]
        eksik = (item.get("missing") or {}).get(dil)
        if eksik and len(eksik) == len(secenek[dil]):
            satirlar = [f"- *{_head(s)}* {m}" for s, m in zip(secenek[dil], eksik)]
            govde += f"\n\n**{MISSING_TITLE[dil]}**\n\n" + "\n".join(satirlar)
        aciklama[dil] = govde
    return {"id": item["id"], "text": metin, "options": secenek, "answer": item["answer"],
            "explanation": aciklama}


def concepts_for(content_dir: Path, kind: str, language: str) -> list[Concept]:
    kavramlar = []
    for item in _load(str(Path(content_dir) / "interview" / FILES[kind])):
        secenekler = _options(item, language)
        cevap = item.get("answer")
        if not isinstance(cevap, int) or not 0 <= cevap < len(secenekler):
            continue
        kavramlar.append(Concept(f"{PREFIX[kind]}:{item['id']}", "", "", -1, question(item, kind),
                                 language, mc_ok=not obvious_long(secenekler, cevap), bank=True,
                                 soft=kind))
    return kavramlar
