"""Mülakat provasında tavsiye (plan §6).

Alican'ın şartı: kişi cevaplarına göre tavsiye alsın. Tavsiye tek provadan
değil **birikmiş kanıttan** veriliyor: bölümün bütün prova maddeleri ve
(isteğe bağlı, düşük ağırlıkla) sınavdaki ilk denemesi.

**Hesap.** Kişinin bir bölümü "bilme" oranı `p`. Şansla doğru cevap
olasılığı ÇS'de şık sayısına, D/Y'de yarıya bağlı:
`P(doğru) = p + (1 - p) × şans`. `p` için düz önsel, ızgara üzerinde sonsal
(Beta'ya benziyor ama şans payı yüzünden eşlenik değil). **Zayıf:**
`P(p < %60) > WEAK_PROB` ve en az `MIN_ITEMS` prova maddesi. Bölümde madde
yetmezse modüle çıkılıyor; o da yetmezse hüküm yok ("veri az").

Kurallar tablo güdümlü (`RULES`): kimlik, öncelik, metin anahtarı. Ekranda
en çok 3 tavsiye, bölüm başına biri. Kod maddelerinin kuralları (R4–R6) kod provasıyla gelir.
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from dataclasses import dataclass, field

WEAK_BELOW = 0.6
# A2-2 simülasyonuyla seçildi (bölümlerin yarısını %30, yarısını %90 bilen
# 1 000 kişi). Planın 0,8 / 5 eşiği 5 provada yalnızca %45'ini yakalıyordu;
# bu eşiklerle 8 provada %72,8 yakalama, %4,6 yanlış alarm. 5 provada hiçbir
# eşik %70'e ulaşmıyor (bilgi yetmiyor); o yüzden hüküm kanıt yetince
# veriliyor, öncesinde tavsiye "şu konuya bak" (`LOOK`).
WEAK_PROB = 0.6
MIN_ITEMS = 4
# Sınavın ilk denemesinin ağırlığı. Kişi bölümü bitirirken sınavı geçmişti;
# bugünkü bilgisini prova daha iyi gösteriyor (A2-2 simülasyonuyla seçildi).
QUIZ_WEIGHT = 0.0
MC_CHANCE = 0.25
TF_CHANCE = 0.5
# R7: İngilizce provalarda doğruluk Türkçe geçmişten bu kadar puan düşükse.
LANGUAGE_GAP = 20
LANGUAGE_MIN = 10
# R9: son provalar bu kadar ve üstüyse kapsamı genişlet.
BROADEN_SCORE = 85
BROADEN_SESSIONS = 3
MAX_SHOWN = 3

_GRID = [(i + 0.5) / 200 for i in range(200)]


@dataclass(frozen=True)
class Rule:
    id: str
    priority: int   # küçük olan önce
    text: str       # çeviri anahtarı


RULES = {
    "R2": Rule("R2", 1, "interview.advice_r2"),
    "R1": Rule("R1", 2, "interview.advice_r1"),
    # Bölümde kanıt yetmiyor, modülün bütünü zayıf: yanlış yapılan bölümden başla.
    "R1M": Rule("R1M", 3, "interview.advice_r1m"),
    "R7": Rule("R7", 5, "interview.advice_r7"),
    "R3": Rule("R3", 6, "interview.advice_r3"),
    "R8": Rule("R8", 7, "interview.advice_r8"),
    # Hüküm için kanıt yetmeden: bu provada yanlış yapılan sorunun ders yeri.
    "LOOK": Rule("LOOK", 8, "interview.advice_look"),
    "R9": Rule("R9", 9, "interview.advice_r9"),
}


@dataclass
class Evidence:
    chapter: str
    section: str
    correct: bool
    chance: float
    weight: float = 1.0
    source: str = "interview"
    language: str = ""
    sure: bool | None = None     # açıkça "Eminim" (True), "Tahmin" (False), seçilmedi (None)
    session: int = 0
    index: int = -1          # sorunun dosyadaki sırası (ders yeri için)


@dataclass
class Advice:
    rule: str
    params: dict = field(default_factory=dict)
    action: dict = field(default_factory=dict)

    @property
    def priority(self) -> int:
        return RULES[self.rule].priority

    @property
    def text_key(self) -> str:
        return RULES[self.rule].text


def weak_probability(evidence: list[Evidence]) -> float:
    """`P(p < WEAK_BELOW)`: kanıtla kişinin bilme oranının düşük olma olasılığı."""
    log = [0.0] * len(_GRID)
    for e in evidence:
        for i, p in enumerate(_GRID):
            dogru = p + (1 - p) * e.chance
            log[i] += e.weight * math.log(dogru if e.correct else 1 - dogru)
    tepe = max(log)
    agirlik = [math.exp(x - tepe) for x in log]
    toplam = sum(agirlik)
    return sum(a for a, p in zip(agirlik, _GRID) if p < WEAK_BELOW) / toplam


# Kanıt sayılan kavramlar: bir ders bölümüne bağlı olanlar.
EVIDENCE_PREFIXES = ("q:", "bank:", "mut:", "bug:", "case:")


def from_items(rows: list[dict]) -> list[Evidence]:
    """`store.interview_items()` satırlarından kanıt (sınav, banka, kod izleme,
    "hatalı satırı bul" ve vaka soruları; terim, davranışsal ve İngilizce yok)."""
    kanit = []
    for row in rows:
        if not row["concept_key"].startswith(EVIDENCE_PREFIXES):
            continue
        try:
            sonuc = json.loads(row.get("result") or "{}")
            yer = json.loads(row.get("place") or "{}")
        except ValueError:
            continue
        if sonuc.get("correct") is None or not yer.get("chapter"):
            continue
        kanit.append(Evidence(
            yer["chapter"], yer["section"], bool(sonuc["correct"]),
            MC_CHANCE if row["item_type"] == "mc" else TF_CHANCE,
            language=row.get("language", ""), sure=({"sure": True, "guess": False}.get(sonuc.get("confidence"))
                  if sonuc.get("chosen") is not None else None),
            session=row["session_id"], index=yer.get("index", -1)))
    return kanit


def from_quizzes(first_answers: list[tuple[str, str, str]]) -> list[Evidence]:
    """Sınavın ilk denemeleri (`store.first_quiz_answers()`)."""
    if not QUIZ_WEIGHT:
        return []
    kanit = []
    for chapter, section, answers in first_answers:
        try:
            cevaplar = json.loads(answers)
        except (TypeError, ValueError):
            continue
        for c in cevaplar if isinstance(cevaplar, list) else []:
            if isinstance(c, dict) and c.get("chosen") is not None:
                kanit.append(Evidence(chapter, section, bool(c.get("ok")), MC_CHANCE,
                                      QUIZ_WEIGHT, "quiz", index=c.get("q", -1)))
    return kanit


def verdicts(evidence: list[Evidence]) -> dict[tuple[str, str], tuple[str, float]]:
    """Bölüm → ("weak" | "weak_module" | "ok" | "few", olasılık).

    Bölümde `MIN_ITEMS` prova maddesi yoksa modülün maddelerine bakılıyor;
    modül zayıfsa yalnızca **kendi yanlışı olan** bölüm "weak" sayılıyor.
    Modülün hükmünü bütün bölümlerine yaymak karışık modülde iyi bilinen
    bölümü de zayıf gösteriyordu (A2-2 simülasyonunda yanlış alarm %36).
    """
    bolum: dict[tuple[str, str], list[Evidence]] = defaultdict(list)
    modul: dict[str, list[Evidence]] = defaultdict(list)
    for e in evidence:
        bolum[(e.chapter, e.section)].append(e)
        modul[e.chapter].append(e)
    sonuc = {}
    modul_hukmu: dict[str, tuple[str, float]] = {}
    for anahtar, kanit in bolum.items():
        prova = sum(1 for e in kanit if e.source == "interview")
        if prova >= MIN_ITEMS:
            olasilik = weak_probability(kanit)
            sonuc[anahtar] = ("weak" if olasilik > WEAK_PROB else "ok", olasilik)
            continue
        ch = anahtar[0]
        if ch not in modul_hukmu:
            kanit_m = modul[ch]
            if sum(1 for e in kanit_m if e.source == "interview") >= MIN_ITEMS:
                o = weak_probability(kanit_m)
                modul_hukmu[ch] = ("weak" if o > WEAK_PROB else "ok", o)
            else:
                modul_hukmu[ch] = ("few", 0.0)
        hukum, olasilik = modul_hukmu[ch]
        if hukum == "weak":
            # Modül düzeyinde: tavsiye metni "bu modülde" diyor (R1M).
            hukum = ("few" if all(e.correct for e in kanit if e.source == "interview")
                     else "weak_module")
        elif hukum == "ok":
            hukum = "few"  # modül iyi diye bölüm hakkında "iyi" denmiyor
        sonuc[anahtar] = (hukum, olasilik)
    return sonuc


def advise(session_rows: list[dict], all_rows: list[dict], sessions: list[dict],
           first_quizzes: list[tuple[str, str, str]] = (),
           unfinished: set[tuple[str, str]] = frozenset()) -> list[Advice]:
    """Bu provanın tavsiyeleri, öncelik sırasıyla (en çok `MAX_SHOWN`).

    `session_rows` bu provanın satırları, `all_rows` bütün provalarınki (bu
    prova dahil), `sessions` oturumlar (en yenisi başta), `unfinished`
    bitirilmemiş bölümler (anahtar açıkken prova onlardan da soruyor).
    """
    bu = from_items(session_rows)
    hepsi = from_items(all_rows)
    oneriler: list[Advice] = []

    # R2: "Eminim" deyip yanlış, aynı bölümde birikimli en az 2.
    emin_yanlis: dict[tuple[str, str], list[Evidence]] = defaultdict(list)
    for e in hepsi:
        if e.sure and not e.correct:
            emin_yanlis[(e.chapter, e.section)].append(e)
    for anahtar in dict.fromkeys((e.chapter, e.section) for e in bu if e.sure and not e.correct):
        if len(emin_yanlis[anahtar]) >= 2:
            son = emin_yanlis[anahtar][-1]
            oneriler.append(Advice("R2", {"count": len(emin_yanlis[anahtar])},
                                   _spot(anahtar, son.index)))

    # R1: zayıf bölüm (ya da modül). Bu provada sorulan bölümler önce.
    hukum = verdicts(hepsi + from_quizzes(first_quizzes))
    bu_bolumler = list(dict.fromkeys((e.chapter, e.section) for e in bu))
    zayif = [(a, h) for a, h in hukum.items() if h[0] in ("weak", "weak_module")]
    zayif.sort(key=lambda x: (x[0] not in bu_bolumler, x[1][0] != "weak", -x[1][1]))
    moduller = set()
    for anahtar, h in zayif:
        yanlislar = [e for e in hepsi if (e.chapter, e.section) == anahtar and not e.correct]
        index = yanlislar[-1].index if yanlislar else -1
        # Bitmemiş bölüme "Dersine dön" ya da "bu modülden başla" denmez; orayı R8 söylüyor.
        if anahtar in unfinished:
            continue
        if h[0] == "weak":
            oneriler.append(Advice("R1", {}, _spot(anahtar, index)))
        elif anahtar[0] not in moduller:  # modül başına bir tavsiye
            moduller.add(anahtar[0])
            oneriler.append(Advice("R1M", {}, _spot(anahtar, index) | {"module": anahtar[0]}))

    # R7: İngilizce provalarda modülde belirgin düşüş.
    dil: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for e in hepsi:
        dil[e.chapter][e.language].append(e.correct)
    for ch, d in dil.items():
        tr, en = d.get("tr", []), d.get("en", [])
        if len(tr) >= LANGUAGE_MIN and len(en) >= LANGUAGE_MIN:
            fark = 100 * (sum(tr) / len(tr) - sum(en) / len(en))
            if fark >= LANGUAGE_GAP and any(e.chapter == ch for e in bu):
                oneriler.append(Advice("R7", {"gap": round(fark)}, {"type": "terms", "chapter": ch}))

    # R3: doğru ama "tahmin".
    tahmin = [e for e in bu if e.correct and e.sure is False]
    if tahmin:
        oneriler.append(Advice("R3", {"count": len(tahmin)},
                               {"type": "review", "items": [(e.chapter, e.section, e.index)
                                                            for e in tahmin]}))

    # R8: yanlışın geldiği bölüm henüz bitmemiş.
    for anahtar in dict.fromkeys((e.chapter, e.section) for e in bu if not e.correct):
        if anahtar in unfinished:
            oneriler.append(Advice("R8", {}, {"type": "section", "chapter": anahtar[0],
                                              "section": anahtar[1]}))

    # Şu konuya bak: bu provanın yanlışları (hüküm yoksa tek tavsiye bu olabilir).
    for e in bu:
        if not e.correct:
            oneriler.append(Advice("LOOK", {}, _spot((e.chapter, e.section), e.index)))

    # R9: son provalar çok iyi; kapsamı genişlet.
    bitmis = [s for s in sessions if not s.get("abandoned") and s.get("score") is not None]
    if (len(bitmis) >= BROADEN_SESSIONS
            and all(s["score"] >= BROADEN_SCORE for s in bitmis[:BROADEN_SESSIONS])):
        oneriler.append(Advice("R9"))

    # Aynı bölüme tek tavsiye (en öncelikli olan), en çok `MAX_SHOWN`.
    oneriler.sort(key=lambda a: a.priority)
    secilen, bolumler = [], set()
    for a in oneriler:
        b = (a.action.get("chapter"), a.action.get("section"))
        if b[1] and b in bolumler:
            continue
        bolumler.add(b)
        secilen.append(a)
    return secilen[:MAX_SHOWN]


def _spot(anahtar: tuple[str, str], index: int) -> dict:
    return {"type": "lesson", "chapter": anahtar[0], "section": anahtar[1], "index": index}
