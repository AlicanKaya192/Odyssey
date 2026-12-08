"""Mülakat provasında madde puanlama (plan §4).

Her madde kesin değerlendiriliyor: ÇS'de seçilen şık, D/Y'de doğru/yanlış
kararı, eşleştirmede her terimin tanımı (kısmi puan). Sonuç kavram başına
bir sözlük; `interview_items.result`'a JSON olarak yazılıyor.

`correct` üç değerli: `True`, `False`, `None` (gösterildi ama cevaplanmadı).
Bitirilen provada cevaplanmayan yanlış sayılıyor (sınav gibi); yarıda
bırakılanda sayılmıyor.
"""

from __future__ import annotations

# Güven açık seçim: kişi "Eminim" ya da "Tahmin ediyorum" demediyse boş
# (`None`). Varsayılan "emin" olunca en öncelikli tavsiye (R2, "emin olduğun
# cevaplar yanlış") neredeyse her provada çıkıyordu (kapanış kurulu, ölçüldü).
SURE = "sure"
GUESS = "guess"


def grade(item, answer: dict | None, finished: bool = True) -> list[dict]:
    """Maddenin kavram başına sonuçları (`item.concepts` sırasıyla)."""
    answer = answer or {}
    guven = answer.get("confidence")
    sure = answer.get("ms")
    if item.type == "match":
        eslesme = answer.get("pairs") or {}
        tanimlar = item.payload["definitions"]
        sonuc = []
        for term in item.payload["terms"]:
            secilen = eslesme.get(term["id"])
            if secilen is None:
                dogru = False if finished else None
            else:
                dogru = 0 <= secilen < len(tanimlar) and tanimlar[secilen]["term"] == term["id"]
            sonuc.append({"correct": dogru, "chosen": secilen, "ms": sure})
        return sonuc
    if item.type == "voice":
        # Sesli prova puanlanmıyor: kişinin işaretledikleri saklanıyor.
        return [{"correct": None, "checks": list(answer.get("checks") or []),
                 "model_seen": bool(answer.get("model_seen")), "ms": sure}]
    secilen = answer.get("chosen")
    if secilen is None:
        dogru = False if finished else None
    elif item.type == "mc":
        dogru = secilen == int(item.payload["question"].get("answer", -1))
    else:  # tf
        dogru = bool(secilen) == bool(item.payload["true"])
    return [{"correct": dogru, "chosen": secilen, "confidence": guven, "ms": sure}]


def summarize(items, results: list[list[dict]]) -> dict:
    """Puan, türe göre kırılım ve güven tablosu."""
    tur: dict[str, list[int]] = {}
    guven = {"sure_right": 0, "sure_wrong": 0, "guess_right": 0, "guess_wrong": 0}
    puan = toplam = 0
    oz = [0, 0]  # sesli prova: işaretlenen / toplam (öz değerlendirme)
    for item, sonuclar in zip(items, results):
        if item.type == "voice":
            for s in sonuclar:
                oz[0] += sum(bool(x) for x in s.get("checks") or [])
                oz[1] += len(s.get("checks") or [])
            continue
        sayac = tur.setdefault(item.type, [0, 0])
        for s in sonuclar:
            if s.get("correct") is None:
                continue
            sayac[0] += int(s["correct"])
            sayac[1] += 1
            puan += int(s["correct"])
            toplam += 1
            if (item.type != "match" and s.get("chosen") is not None
                    and s.get("confidence") in (SURE, GUESS)):
                anahtar = s["confidence"] + ("_right" if s["correct"] else "_wrong")
                guven[anahtar] += 1
    return {"points": puan, "total": toplam, "by_type": tur, "confidence": guven,
            "score": round(100 * puan / toplam) if toplam else None, "self": oz}
