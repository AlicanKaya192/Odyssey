"""Mülakat provasında vaka soruları (1.10.0).

Vaka, ML ve veri sistemlerinde karar: bir senaryo (dolandırıcılık modeli,
talep tahmini, öneri sistemi...) ve ardından 3–4 karar adımı (metrik seçimi,
veri bölme, sızıntı, ölçek ve işletme). Her adım dört şıklı; her şıkkın
neden doğru ya da yanlış olduğu (`notes`) açıklamanın altına yazılıyor.

Vaka bütün olarak seçiliyor ve adımları sırayla geliyor (`interview_select`);
kavram anahtarı adım başına `case:<id>#<adım>`, `group` vakanın kimliği.
Yer adımın `ref` bölümü: tavsiye "şuraya dön" derken oraya gönderiyor.
Bir vaka, seçilen patikalardan birinde `needs` bölümü bitmişse (ya da
bitmemiş bölümler açıksa) gelir; mülakat bankasıyla aynı kural.

Dosyalar `content/interview/cases-*.json`, denetim
`tools/check_interview_cases.py`.
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .interview_pool import Concept

PREFIX = "case"
STEP_LABEL = {"tr": "Adım {n} / {total}", "en": "Step {n} of {total}"}
CASE_LABEL = {"tr": "Vaka {n} / {total}", "en": "Case {n} of {total}"}
# Adım etiketinin başı ("**Adım 2 / 4."); vaka sırası onun önüne yazılıyor.
STEP_MARK = re.compile(r"\*\*(?=(?:Adım|Step) \d)")
NOTES_TITLE = {"tr": "Şıklar:", "en": "The options:"}
# Şıkkın açıklamada anılan başı (kelime sınırında).
HEAD_CHARS = 48


@lru_cache(maxsize=4)
def _load(content_dir: str) -> tuple[dict, ...]:
    vakalar = []
    for dosya in sorted((Path(content_dir) / "interview").glob("cases-*.json")):
        try:
            veri = json.loads(dosya.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        vakalar += [v for v in veri if isinstance(v, dict) and v.get("id") and v.get("steps")]
    return tuple(vakalar)


def concept_key(case_id: str, step: int) -> str:
    return f"{PREFIX}:{case_id}#{step}"


def _head(text: str) -> str:
    if len(text) <= HEAD_CHARS:
        return text
    return text[:HEAD_CHARS].rsplit(" ", 1)[0].rstrip(",.;:") + "…"


def question(case: dict, step: int) -> dict:
    """Vakanın bir adımı, sınav sorusu biçiminde (iki dilde).

    Metin senaryo + adım sorusu; `split` kartı iki sütun çiziyor: senaryo ve
    soru solda, şıklar sağda (senaryo her adımda görünür kalıyor).
    """
    adim = case["steps"][step]
    toplam = len(case["steps"])
    metin, aciklama = {}, {}
    for dil in ("tr", "en"):
        etiket = STEP_LABEL[dil].format(n=step + 1, total=toplam)
        metin[dil] = (f"{case['scenario'][dil]}\n\n**{etiket}.** {adim['text'][dil]}")
        govde = adim["explanation"][dil]
        notlar = (adim.get("notes") or {}).get(dil) or []
        secenekler = adim["options"][dil]
        if len(notlar) == len(secenekler):
            satirlar = [f"- *{_head(s)}* {n}" for s, n in zip(secenekler, notlar)]
            govde += f"\n\n**{NOTES_TITLE[dil]}**\n\n" + "\n".join(satirlar)
        aciklama[dil] = govde
    return {"id": f"{case['id']}#{step + 1}", "text": metin, "options": adim["options"],
            "answer": adim["answer"], "explanation": aciklama, "split": True}


def numbered(question: dict, n: int, total: int) -> dict:
    """Sorunun kopyası, adım etiketinin önünde provadaki vaka sırası
    ("Vaka 2 / 3 · Adım 1 / 4.").

    Sıra provaya göre değiştiği için seçimde ekleniyor, kavramın sorusuna
    yazılmıyor.
    """
    kopya = dict(question)
    kopya["text"] = {dil: STEP_MARK.sub(lambda m: f"{m[0]}{CASE_LABEL[dil].format(n=n, total=total)} · ",
                                        metin, count=1)
                     for dil, metin in question["text"].items()}
    return kopya


def concepts_for(content_dir: Path, track_ids: set[str], done: set[str],
                 include_unfinished: bool, language: str) -> list[Concept]:
    """Seçilen patikalara düşen vakaların adımları, sırayla.

    `done`: bitirilmiş bölümler, `modül/bölüm`.
    """
    kavramlar = []
    for case in _load(str(content_dir)):
        uygun = [t for t in case.get("tracks", ()) if t in track_ids]
        if not uygun:
            continue
        if not include_unfinished and not any(case["needs"].get(t) in done for t in uygun):
            continue
        for i, adim in enumerate(case["steps"]):
            chapter, section = adim["ref"].split("/", 1)
            # Yer sırası -1: tavsiye ve tekrar kutusu `index`'i bölüm sınavındaki
            # soru sırası sayıyor; adımın sırası ilgisiz bir soruyu gösterirdi.
            kavramlar.append(Concept(concept_key(case["id"], i + 1), chapter, section, -1,
                                     question(case, i), language, mc_ok=True, bank=True,
                                     soft=PREFIX, group=case["id"]))
    return kavramlar
