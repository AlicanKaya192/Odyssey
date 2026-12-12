"""Yol ekranındaki takımyıldız dizisi: her biten bölüm bir yıldız.

Dizi Yay'la başlıyor, burç kuşağı boyunca doğuya ilerliyor (Oğlak, Kova,
Balık…), sonra öteki takımyıldızlar parlaklık sırasıyla geliyor. Dizideki
yıldızların toplamı **tam bölüm sayısı kadar**: sıra bozulmadan, kalana
sığan takımyıldızlar seçiliyor. İçerik büyüyüp bütün gökyüzü yetmezse dizi
baştan bir tur daha dönüyor.

Bir takımyıldızın bütün yıldızları yanınca panelde sıradaki geliyor.

Veri `resources/constellations.json`: d3-celestial'ın çizgi ve ad dosyalarından
(BSD-3-Clause, (c) 2015 Olaf Frohn) üretildi; yıldızlar düzleme izdüşürülüp
[0, 1] kutuya yerleştirildi, sıra yanma sırası.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "resources" / "constellations.json"


@dataclass(frozen=True)
class Constellation:
    id: str
    names: dict[str, str]
    # Şeklin [0, 1] kutudaki eni ve boyu (şekil kutuda ortalı).
    size: tuple[float, float]
    stars: tuple[tuple[float, float], ...]
    links: tuple[tuple[int, int], ...]

    @property
    def count(self) -> int:
        return len(self.stars)

    def name(self, language: str) -> str:
        return self.names.get(language) or self.names["en"]


@lru_cache(maxsize=1)
def load() -> tuple[Constellation, ...]:
    veri = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    return tuple(
        Constellation(
            id=k["id"],
            names={"tr": k["tr"], "en": k["en"]},
            size=(k["size"][0], k["size"][1]),
            stars=tuple((x, y) for x, y in k["stars"]),
            links=tuple((a, b) for a, b in k["links"]),
        )
        for k in veri["constellations"]
    )


def _trimmed(item: Constellation, count: int) -> Constellation:
    """İlk `count` yıldızı ve aralarındaki çizgiler (en küçük takımyıldızdan az kalırsa)."""
    return Constellation(item.id, item.names, item.size, item.stars[:count],
                         tuple((a, b) for a, b in item.links if a < count and b < count))


def _swap(chosen: list[Constellation], pool: tuple[Constellation, ...], used: set[int], rest: int) -> bool:
    """Kalan `rest` yıldızı bütün takımyıldızla kapatır: sondan başlayarak seçilen
    birini, ondan tam `rest` fazla yıldızı olan kullanılmamış biriyle değiştirir."""
    sira_of = {id(item): sira for sira, item in enumerate(pool)}
    for yer in range(len(chosen) - 1, -1, -1):
        eski = chosen[yer]
        for sira, aday in enumerate(pool):
            if sira not in used and aday.count == eski.count + rest:
                chosen[yer] = aday
                used.discard(sira_of.get(id(eski), -1))
                used.add(sira)
                return True
    return False


def sequence(total: int, items: tuple[Constellation, ...] | None = None) -> list[Constellation]:
    """Yıldızları toplamı tam `total` olan takımyıldız dizisi."""
    havuz = items if items is not None else load()
    secilen: list[Constellation] = []
    kalan = total
    while kalan > 0 and havuz:
        kullanilan: set[int] = set()
        # Bir tur: sırayla, kalana sığan her takımyıldız; sığan kalmayınca biter.
        degisti = True
        while degisti and kalan > 0:
            degisti = False
            for sira, item in enumerate(havuz):
                if sira not in kullanilan and item.count <= kalan:
                    secilen.append(item)
                    kullanilan.add(sira)
                    kalan -= item.count
                    degisti = True
        if kalan > 0 and _swap(secilen, havuz, kullanilan, kalan):
            kalan = 0
        if kalan > 0 and len(kullanilan) < len(havuz):
            # Takas da olmadı: sıradakinin ilk yıldızları.
            sonraki = next(item for sira, item in enumerate(havuz) if sira not in kullanilan)
            secilen.append(_trimmed(sonraki, kalan))
            kalan = 0
    return secilen


def locate(done: int, items: list[Constellation]) -> tuple[int, int]:
    """(takımyıldızın sırası, yanan yıldız sayısı) `done` bölüm bitmişken.

    Hepsi bittiyse son takımyıldız tam yanık.
    """
    if not items:
        return 0, 0
    once = 0
    for sira, item in enumerate(items):
        if done < once + item.count:
            return sira, max(0, done - once)
        once += item.count
    return len(items) - 1, items[-1].count
