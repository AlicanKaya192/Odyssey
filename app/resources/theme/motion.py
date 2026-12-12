"""Hareket belirteçleri: süreler, eğriler, mesafeler.

Arayüzdeki hiçbir animasyon süresini ya da eğrisini kendisi seçmez; hepsi
buradan gelir. Değerler `Plan/tasarim/ui-taslak.md` §2 ile birebir aynı ve
prototip (`Plan/tasarim/prototip.html`) de aynı değerleri kullanıyor.

İki yay eğrisi var. Qt'nin hazır eğrileri (`OutBack` gibi) hedefi aşıp bir
kez geri dönüyor; yay ise yumuşakça salınıp oturuyor ve bu, "esnek" hissini
veren şey. Eğri sönümlü salınımın kapalı çözümü:

    x(t) = 1 − e^(−ζωt) · (cos ω_d t + (ζω / ω_d) · sin ω_d t)

`ω = ln(500) / ζ` seçildiği için süre bitince hedefin %0,2 içinde oluyor;
son karede 1'e sabitleniyor.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable

# --- Süreler (ms) ----------------------------------------------------------
DURATION = {
    "micro": 120,      # üzerine gelme rengi, basma geri bildirimi
    "short": 180,      # açılır panel, sekme içeriği, liste seçimi
    "base": 240,       # sayfa geçişi (eski sayfanın sönmesi), kart kalkması
    "long": 360,       # başlık çizgisi, yol çizgisinin dolması
    "count": 700,      # sayı sayma, ilerleme çubuğu dolması
    "celebrate": 900,  # halka dalgası, parıltı
    "spring": 420,     # yayla yerine oturan girişler
    "bounce": 560,     # esneyerek beliren "pop" anları
}

# Sıralı girişte iki öğe arası; en fazla `STAGGER_CAP` öğe gecikir.
STAGGER_MS = 40
STAGGER_CAP = 8

# --- Mesafeler (px) --------------------------------------------------------
DISTANCE = {
    "rise": 8,    # liste ve kart girişi
    "page": 16,   # sayfa geçişinde yeni sayfanın kayması
    "depth": 24,  # ileri / geri gezinmede yatay kayma
    "shake": 4,   # yanlış cevap sallanması
}

# Yeni tasarımın sayfa geçişleri (prototip `gir-solma`, `gir-ileri/geri`,
# `gir-sol/sag`, `.kap-dones`): eski sayfa hemen kalkıyor, yenisi prototipin
# çıkış eğrisiyle (`soft_out`) beliriyor.
TRANSITION = {
    "screen": (200, 6),     # ana ekranlar arası: 6 px aşağıdan
    "axis": (240, 28),      # yol → patika → bölüm: 28 px yandan
    "tab": (200, 10),       # bölüm sekmeleri: sekme yönünde 10 px
    "morph": (320, 0),      # kap dönüşümü: tıklanan kart sayfaya büyür
}
MORPH_SWITCH_MS = 300       # kap dönüşümünde sayfanın değiştiği an
MORPH_FADE_MS = 160         # sonra kabın sönmesi

# --- Yay eğrileri ----------------------------------------------------------
# ζ (sönüm): küçüldükçe daha çok salınır.
SPRING_DAMPING = 0.72   # en fazla %3,8 taşma: yumuşak iniş
BOUNCE_DAMPING = 0.50   # en fazla %16 taşma: esnek zıplama


def spring_curve(t: float, damping: float) -> float:
    """Sönümlü yay: 0 → 1, aradaki taşma `damping`'e bağlı."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    omega = math.log(500) / damping
    omega_d = omega * math.sqrt(1 - damping * damping)
    zarf = math.exp(-damping * omega * t)
    return 1 - zarf * (math.cos(omega_d * t) + damping * omega / omega_d * math.sin(omega_d * t))


def spring(t: float) -> float:
    return spring_curve(t, SPRING_DAMPING)


def bounce(t: float) -> float:
    return spring_curve(t, BOUNCE_DAMPING)


def out_cubic(t: float) -> float:
    return 1 - (1 - t) ** 3


def in_cubic(t: float) -> float:
    return t ** 3


def in_out_cubic(t: float) -> float:
    return 4 * t ** 3 if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


# --- Yeni tasarım prototipinin eğrileri -----------------------------------
# Sadak ve başlık şeridi prototiple birebir bu eğrilerle oynuyor (yeni
# tasarım `stil.css`: `--e-yay`, `--e-cikis`). Yay, prototipte CSS `linear()`
# noktalarıyla verilmiş: hızlı yükselip %4 taşıyor ve oturuyor.
SETTLE_POINTS = (
    (0.0, 0.0), (0.06, 0.25), (0.13, 0.58), (0.21, 0.84), (0.30, 1.01),
    (0.37, 1.04), (0.46, 1.02), (0.60, 1.0), (1.0, 1.0),
)


def settle(t: float) -> float:
    """Prototipin yayı (`--e-yay`): noktalar arası doğrusal."""
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    for (x0, y0), (x1, y1) in zip(SETTLE_POINTS, SETTLE_POINTS[1:]):
        if t <= x1:
            return y0 + (y1 - y0) * (t - x0) / (x1 - x0)
    return 1.0


def cubic_bezier(x1: float, y1: float, x2: float, y2: float) -> Callable[[float], float]:
    """CSS `cubic-bezier()` eğrisi: zamandan ilerlemeye."""
    def koordinat(s: float, a: float, b: float) -> float:
        return 3 * (1 - s) ** 2 * s * a + 3 * (1 - s) * s * s * b + s ** 3

    def egri(t: float) -> float:
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        alt, ust = 0.0, 1.0
        for _ in range(40):
            orta = (alt + ust) / 2
            if koordinat(orta, x1, x2) < t:
                alt = orta
            else:
                ust = orta
        return koordinat((alt + ust) / 2, y1, y2)

    return egri


# Prototipin çıkış eğrisi (`--e-cikis`) ve CSS'in varsayılan `ease`'i.
soft_out = cubic_bezier(0.22, 0.8, 0.3, 1.0)
css_ease = cubic_bezier(0.25, 0.1, 0.25, 1.0)


EASING = {
    "settle": settle,
    "soft_out": soft_out,
    "ease": css_ease,
    "out": out_cubic,
    "in": in_cubic,
    "inout": in_out_cubic,
    "spring": spring,
    "bounce": bounce,
    "linear": lambda t: t,
}


# --- Ders sayfası (QtWebEngine) için ---------------------------------------
# Belge sayfalarındaki CSS geçişleri ve Web Animations çağrıları aynı süre ve
# eğrileri buradan alıyor; iki dünyanın hareketi ayrışmasın diye elle
# kopyalanmıyor.

# `out_cubic`in CSS karşılığı.
OUT_CSS = "cubic-bezier(.33,1,.68,1)"

# CSS `linear()` eğrisinde örnek sayısı: 40 aralık, yayın salınımı seçiliyor.
CSS_SAMPLES = 40


def _css_number(value: float) -> str:
    metin = f"{value:.3f}".rstrip("0").rstrip(".")
    return "0" if metin == "-0" else metin


def css_linear(curve: Callable[[float], float], samples: int = CSS_SAMPLES) -> str:
    """Eğriyi CSS `linear()` fonksiyonuna çevirir."""
    return "linear(" + ", ".join(_css_number(curve(i / samples)) for i in range(samples + 1)) + ")"


def css_easings() -> dict[str, str]:
    return {"out": OUT_CSS, "spring": css_linear(spring), "bounce": css_linear(bounce)}


def css_variables() -> str:
    """`:root` içine yazılacak değişkenler: `--out`, `--spring`, `--bounce`, `--t-<ad>`."""
    satirlar = [f"--{ad}: {deger};" for ad, deger in css_easings().items()]
    satirlar += [f"--t-{ad}: {ms}ms;" for ad, ms in DURATION.items()]
    satirlar.append(f"--stagger: {STAGGER_MS}ms;")
    return "\n    ".join(satirlar)


def page_script(reduced: bool) -> str:
    """Sayfaya gömülen yardımcı: `OdysseyMotion.animate(öğe, kareler, seçenek)`.

    Seçeneklerde süre ve eğri ad olarak verilir (`"base"`, `"spring"`).
    Animasyonlar kapalıysa öğe beklemeden son karesine geçer.
    """
    ayar = {
        "duration": DURATION,
        "easing": css_easings(),
        "stagger": STAGGER_MS,
        "staggerCap": STAGGER_CAP,
        "reduced": reduced,
    }
    return (
        "<script>(()=>{const M=" + json.dumps(ayar, separators=(",", ":")) + ";"
        "M.animate=(el,kf,o={})=>{const d=M.duration[o.duration]??o.duration??M.duration.base;"
        "const e=M.easing[o.easing]??o.easing??M.easing.out;"
        "return el.animate(kf,{...o,duration:M.reduced?0:d,delay:M.reduced?0:(o.delay||0),"
        "easing:e,fill:o.fill||'both'});};"
        "window.OdysseyMotion=Object.freeze(M);})();</script>"
    )
