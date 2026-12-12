"""Açılış animasyonu: dörtnala gelen takımyıldız (3,0 sn).

**Ayrı bir süreçte oynuyor.** Ana pencere kurulurken arayüz iş parçacığı
saniyelerce kilitli kalıyor (ölçüldü, sıcak açılışta: modüller 0,3 sn,
pencere 1,3 sn, tarayıcı bileşeni 1,1 sn; soğuk açılışta her biri 15 sn'yi
geçti). Aynı süreçte oynayan bir animasyon tam o anlarda donardı — eski
açılış ekranının çubuğu bu yüzden aşamalarla ilerliyordu. Program kendini
`--intro` ile bir kez daha başlatıyor; bu süreç yalnızca çiziyor, ana süreç
de bu sırada pencereyi kuruyor (`app/core/intro_link.py`).

Haberleşme standart giriş/çıkıştan, satır satır:
  ana → intro:  `ready`   pencere hazır
  intro → ana:  `shown`   animasyon ekranda (gelmezse ana süreç beklemez)
                `reveal`  çıkış başladı: pencereyi göster
Ana süreç kapanırsa giriş kapanıyor (okuma boş dönüyor) ve animasyon da
kapanıyor; ekranda sahipsiz bir pencere kalmıyor.

Sahne prototipin penceresi kadar (1280 × 800) sanal bir alanda çiziliyor,
pencere boyuna ölçekleniyor. Her kare zamanın saf bir fonksiyonu
(`IntroScene.paint(t)`): kare atlansa da akış bozulmuyor, bir anı tek başına
çizip denetlemek mümkün. Süreler, gecikmeler ve eğriler yeni tasarım
prototipinin `acilis()` fonksiyonundan birebir (`Plan/tasarim/yeni-tasarim`,
taslak §5).

Akış (saniye):
  0,00–0,60  gök kıpırdar: toz yıldızlar farklı hızda belirip söner, toz
             katmanı bütün sahne boyunca yavaşça sola kayar.
  0,10–0,90  sentor gölge hâlinde soldan dörtnala gelir, yavaşlayıp durur;
             arkasında toynak hizasında altın yıldız tozu bırakır.
  0,90–1,40  yayını gerer (7 px geri), gölge koyulaşır; yıldızlar yay
             elinden dışa doğru yanar (gecikme mesafeyle), her biri bir halka
             saçar; bir çizgi iki ucu yandıktan sonra çizilir.
  1,50       ok bırakılır: geri tepme, ışık oku sağa uçar, yıldızlar dalga
             hâlinde bir kez parlar, toz katmanı sarsılır.
  1,64–2,52  "Odyssey" harfleri dağınık, eğik, bulanık hâlden ortadan dışa
             toplanır; alt yazı belirir.
  2,62       pencere hazırsa kamera takımyıldızın içine dalar (0,38 sn),
             program arkadan belirir. Hazır değilse son karede bekler.
Esc ya da tıklama her an geçer. "Animasyonları azalt" açıkken son kare
1,4 sn durur, sonra program açılır.
"""

from __future__ import annotations

import json
import math
import os
import random
import sys
import threading
import time
from dataclasses import dataclass, replace
from functools import lru_cache

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QApplication, QWidget

from ..core import sound_player
from ..resources.theme.motion import cubic_bezier
from ..resources.theme.tokens import FONTS, INTRO, PALETTES
from ..widgets import centaur as C

# --- eski açılışın renkleri --------------------------------------------------------------
# Bu açılış artık bunları kullanmıyor; çıkış ve güncelleme sahneleri, tur ve
# uygulama simgesi mor zemin ve siyah figürü buradan alıyor.
GROUND_IN = QColor(INTRO["ground_in"])
GROUND_MID = QColor(INTRO["ground_mid"])
GROUND_OUT = QColor(INTRO["ground_out"])
INK = QColor(INTRO["ink"])
INK_FAR = QColor(INTRO["ink_far"])
INCISE = QColor(INTRO["incise"])
RING_LIGHT = QColor(INTRO["ring_light"])
HILL = QColor(INTRO["hill"])
PROP = QColor(INTRO["prop"])
SPARK = QColor(INTRO["spark"])
STYLE = C.Style(fig=INK, far=INK_FAR, incise=INCISE, string=INK, arrow=INK, tip=INK)

# --- zaman çizelgesi (saniye; prototipteki milisaniyelerin aynısı) -------------------------
# Alican: çift tıklamadan program tam görünene kadar en fazla 3,5 sn. Sahne
# 2,62'de biter, çıkış 0,38 sürer; açılış penceresi ~0,5 sn'de ekranda.
FIG_ENTER_AT, FIG_ENTER = 0.10, 0.80   # sentorun soldan gelişi
FIG_FADE = 0.24                        # gölgenin belirmesi
GALLOP_FRAME = 0.074                   # dörtnalın sekiz karesinden biri
GALLOP_FRAMES = 8
T_AIM = 0.90                           # durur, yayı gerer
AIM_DARKEN, AIM_PULL = 0.52, 0.56
STAR_SPREAD_MS = 420                   # en uzak yıldızın yanma gecikmesi
STAR_IN = 0.44
HALO_AFTER, HALO = 0.06, 0.64
LINE_AFTER, LINE = 0.07, 0.30
T_RELEASE = 1.50                       # ok bırakılır
RECOIL, ARROW, PULSE, DUST_SHAKE = 0.42, 0.44, 0.38, 0.52
PULSE_LAG = 0.45                       # parıltı dalgası yanma gecikmesinin bu kadarıyla yayılıyor
T_TITLE = 1.64                         # harfler toplanmaya başlar
LETTER = 0.56
LETTER_ORDER = (3, 2, 4, 1, 5, 0, 6)   # ortadan dışa
LETTER_DELAYS = (0.0, 0.055, 0.095, 0.16, 0.205, 0.28, 0.32)
SUBTITLE_AT, SUBTITLE = 0.48, 0.42     # harflerin başlangıcına göre
DUST_DRIFT = 3.0
TRAIL_EVERY = 0.034
T_MIN_END = 2.62                       # hazır olsa bile çıkış bundan önce başlamıyor
TRANSITION = 0.38                      # içeri dalış
REVEAL_AFTER = 0.12                    # program çıkışın bu kadar içinde belirmeye başlıyor
SKIP_FADE = 0.24                       # Esc ya da tıklamayla çıkış
REDUCED_HOLD = 1.4                     # "Animasyonları azalt": son kare bu kadar durur
PREPARING_AFTER = 0.4                  # hazır değilse bekleme yazısı bu kadar sonra
WINDOW_FADE_IN = 0.25

# --- düzen (sanal birim = prototipin pikseli) ---------------------------------------------
VIEW_W, VIEW_H = 1280.0, 800.0
FIG_BOX_W, FIG_BOX_H = 620.0, 470.0    # sentor çiziminin kutusu (figür birimi)
FIG_W = 520.0
FIG_SCALE = FIG_W / FIG_BOX_W
FIG_H = FIG_BOX_H * FIG_SCALE
FIG_LEFT = VIEW_W / 2 - 0.55 * FIG_W
FIG_TOP = 0.44 * VIEW_H - FIG_H / 2
FIG_ENTER_FROM = -(FIG_LEFT + FIG_W)   # ekranın tam dışından
FIG_SHADOW, FIG_SOLID = 0.42, 0.92
PULL, RECOIL_PEAK = -7.0, -15.0
EXIT_ZOOM = 1.14
EXIT_ORIGIN = (FIG_LEFT + FIG_W * 0.62, FIG_TOP + FIG_H * 0.4)
ARROW_START = (FIG_LEFT + FIG_W * 0.94, FIG_TOP + FIG_H * 0.345)
ARROW_END_X = VIEW_W + 40
ARROW_TRAIL = 220.0
DUST_COUNT, DUST_SEED, DUST_DRIFT_PX, DUST_SHAKE_PX = 110, 11, -26.0, -8.0
TITLE_TOP, TITLE_PX, TITLE_SPACING = FIG_TOP + FIG_H / 2 + 190, 34, 0.04
SUBTITLE_TOP, SUBTITLE_PX, SUBTITLE_RISE = FIG_TOP + FIG_H / 2 + 236, 14, 6.0
# Prototipte ipucu 12,5 px; Qt piksel boyunu tam sayı alıyor.
HINT_BOTTOM, HINT_PX, VERSION_RIGHT = 22.0, 13, 24.0
BODY_LINE_HEIGHT = 1.45
LETTER_PAD = 12.0                      # bulanıklık ve dönüş için harf resminin payı

# Yıldız seçimi: figürün en büyük 14 yolu, her birinde altı nokta; birbirine
# 52 px'ten yakın olanlar atlanıyor, en çok 18 yıldız.
STAR_PATHS, STAR_MAX, STAR_GAP, STAR_MIN_AREA = 14, 18, 52.0, 120.0
STAR_SAMPLES = (0.0, 0.18, 0.37, 0.55, 0.74, 0.9)
STAR_R, HALO_R, HALO_GROWTH = 3.6, 4.0, 4.2
LINE_WIDTH, HALO_WIDTH, ARROW_WIDTH = 1.6, 1.0, 2.4

# Windows pencere stili (winuser.h): görev çubuğundan küçültmeyi açmak için.
GWL_STYLE = -16
WS_MINIMIZEBOX = 0x00020000
WS_SYSMENU = 0x00080000


# --- eğriler -----------------------------------------------------------------------------

def _curve(x1: float, y1: float, x2: float, y2: float, samples: int = 256):
    """CSS `cubic-bezier()`; her karede yüzlerce kez çağrıldığı için tablodan okunuyor."""
    exact = cubic_bezier(x1, y1, x2, y2)
    table = [exact(i / samples) for i in range(samples + 1)]

    def curve(t: float) -> float:
        if t <= 0.0:
            return 0.0
        if t >= 1.0:
            return 1.0
        k = t * samples
        i = int(k)
        return table[i] + (table[i + 1] - table[i]) * (k - i)

    return curve


SOFT = _curve(0.22, 0.8, 0.3, 1.0)        # prototipte `kolay`
SPRING = _curve(0.2, 1.35, 0.4, 1.0)      # prototipte `yay`
ENTER = _curve(0.15, 0.55, 0.3, 1.0)
ARROW_EASE = _curve(0.3, 0.0, 0.6, 1.0)
EXIT_EASE = _curve(0.5, 0.0, 0.75, 0.0)
EASE_OUT = _curve(0.0, 0.0, 0.58, 1.0)    # CSS `ease-out`
EASE_IN_OUT = _curve(0.42, 0.0, 0.58, 1.0)


def _progress(t: float, start: float, duration: float) -> float:
    return C.clamp01((t - start) / duration)


def _keyframes(p: float, frames: tuple) -> float:
    """(konum, değer) çiftleri arasında doğrusal; `p` eğriden geçmiş ilerleme."""
    if p <= frames[0][0]:
        return frames[0][1]
    for (o0, v0), (o1, v1) in zip(frames, frames[1:]):
        if p <= o1:
            return v0 + (v1 - v0) * (p - o0) / (o1 - o0)
    return frames[-1][1]


def _alpha(color: QColor, a: float) -> QColor:
    c = QColor(color)
    c.setAlphaF(max(0.0, min(1.0, c.alphaF() * a)))
    return c


# --- takımyıldız -------------------------------------------------------------------------

@dataclass(frozen=True)
class Star:
    x: float
    y: float
    delay: float  # nişan alındıktan kaç saniye sonra yanıyor


@dataclass(frozen=True)
class Line:
    a: int
    b: int        # çizgi `a`dan `b`ye doğru çiziliyor
    delay: float


def _area(path: QPainterPath) -> float:
    box = path.boundingRect()
    return box.width() * box.height()


def _point_at(path: QPainterPath, fraction: float) -> tuple[float, float]:
    """Yolun boyunun `fraction` kadarındaki nokta (alt yollar arası atlama sayılmıyor)."""
    segments = []
    for polygon in path.toSubpathPolygons():
        for i in range(polygon.size() - 1):
            a, b = polygon.at(i), polygon.at(i + 1)
            segments.append((a, b, math.hypot(b.x() - a.x(), b.y() - a.y())))
    remaining = fraction * sum(length for _a, _b, length in segments)
    for a, b, length in segments:
        if length > 0 and remaining <= length:
            u = remaining / length
            return a.x() + (b.x() - a.x()) * u, a.y() + (b.y() - a.y()) * u
        remaining -= length
    end = segments[-1][1]
    return end.x(), end.y()


def _spanning_tree(points: list) -> list[tuple[int, int]]:
    """En kısa bağlantılar (Prim): ilk yıldızdan başlayıp en yakın yenisini ekler."""
    joined, pairs = [0], []
    while len(joined) < len(points):
        best = None
        for i in joined:
            for j in range(len(points)):
                if j in joined:
                    continue
                d = math.dist(points[i], points[j])
                if best is None or d < best[2]:
                    best = (i, j, d)
        pairs.append(best[:2])
        joined.append(best[1])
    return pairs


@lru_cache(maxsize=1)
def constellation() -> tuple[tuple[Star, ...], tuple[Line, ...]]:
    """Nişan duruşundaki sentorun yollarına oturan yıldızlar ve aralarındaki çizgiler.

    Bir kez hesaplanıyor. Dalganın kaynağı yay eli (en sağdaki yıldız);
    gecikme eşit aralıklı değil, uzaklıktan geliyor.
    """
    to_view = QTransform(FIG_SCALE, 0, 0, FIG_SCALE, FIG_LEFT, FIG_TOP)
    shapes = [to_view.map(path) for path in C.outline_paths(C.aim_pose())]
    shapes = sorted((s for s in shapes if _area(s) > STAR_MIN_AREA), key=_area, reverse=True)
    points: list[tuple[float, float]] = []
    for shape in shapes[:STAR_PATHS]:
        for fraction in STAR_SAMPLES:
            p = _point_at(shape, fraction)
            if len(points) < STAR_MAX and all(math.dist(p, q) > STAR_GAP for q in points):
                points.append(p)
    source = max(points, key=lambda p: p[0])
    farthest = max(math.dist(p, source) for p in points) or 1.0
    delays = [round((math.dist(p, source) / farthest) ** 0.8 * STAR_SPREAD_MS) / 1000 for p in points]
    stars = tuple(Star(x, y, d) for (x, y), d in zip(points, delays))
    lines = tuple(Line(i, j, max(delays[i], delays[j])) for i, j in _spanning_tree(points))
    return stars, lines


# --- sahnenin rastgele ama sabit parçaları ----------------------------------------------

@dataclass(frozen=True)
class _Dust:
    x: float
    y: float
    r: float
    delay: float
    duration: float
    levels: tuple  # opaklık anahtar kareleri


@dataclass(frozen=True)
class _Spark:
    """Dörtnalın arkasında kalan bir altın toz tanesi."""
    born: float
    x: float
    y: float
    r: float
    dx: float
    dy: float
    life: float


@dataclass(frozen=True)
class _Scatter:
    """Bir harfin toplanmadan önceki dağınık hâli."""
    dx: float
    dy: float
    angle: float


def _dust() -> list[_Dust]:
    # Prototipin tohumlu üreteci (Park–Miller) aynen: toz her açılışta aynı yerde.
    seed = DUST_SEED

    def rnd() -> float:
        nonlocal seed
        seed = seed * 16807 % 2147483647
        return seed / 2147483647

    dust = []
    for _ in range(DUST_COUNT):
        b = rnd()
        x, y = round(rnd() * VIEW_W), round(rnd() * VIEW_H)
        delay = round(rnd() * 650) / 1000
        b2 = round(b, 2)
        dust.append(_Dust(x, y, round(b * 1.3 + 0.35, 2), delay, (1600 + b2 * 900) / 1000,
                          ((0, 0.0), (1 / 3, 0.25 + b2 * 0.5), (2 / 3, 0.15 + b2 * 0.35), (1, 0.3 + b2 * 0.45))))
    return dust


def _figure_shift(t: float) -> float:
    """Sentorun yerinden yatay kayması: soldan geliş, gerilme, geri tepme."""
    shift = FIG_ENTER_FROM * (1 - ENTER(_progress(t, FIG_ENTER_AT, FIG_ENTER)))
    if t >= T_RELEASE:
        p = SOFT(_progress(t, T_RELEASE, RECOIL))
        return shift + _keyframes(p, ((0, PULL), (0.3, RECOIL_PEAK), (1, 0.0)))
    if t >= T_AIM:
        return shift + PULL * SOFT(_progress(t, T_AIM, AIM_PULL))
    return shift


def _sparks(rnd: random.Random) -> list[_Spark]:
    sparks = []
    born = 0.0
    while born < T_AIM:
        left = FIG_LEFT + _figure_shift(born)
        for _ in range(2):
            x = left + FIG_W * (0.08 + rnd.random() * 0.2)
            y = FIG_TOP + FIG_H * (0.35 + rnd.random() * 0.5)
            r = rnd.random() * 1.4 + 0.6
            sparks.append(_Spark(born, x, y, r, -30 - rnd.random() * 40, (rnd.random() - 0.5) * 14,
                                 0.52 + rnd.random() * 0.3))
        born += TRAIL_EVERY
    return sparks


def _scatter(rnd: random.Random) -> dict[int, _Scatter]:
    out = {}
    for h in LETTER_ORDER:
        dx = (h - 3) * 22 + (rnd.random() - 0.5) * 60
        dy = (rnd.random() - 0.3) * 46
        out[h] = _Scatter(dx, dy, round((rnd.random() - 0.5) * 28))
    return out


# --- sahne -------------------------------------------------------------------------------

@dataclass(frozen=True)
class IntroTexts:
    title: str
    subtitle: str
    skip_hint: str
    version: str
    preparing: str


@dataclass(frozen=True)
class _Exit:
    duration: float
    ease: object
    zoom: bool
    reveal_after: float


NATURAL_EXIT = _Exit(TRANSITION, EXIT_EASE, True, REVEAL_AFTER)   # kamera içeri dalar
QUICK_EXIT = _Exit(SKIP_FADE, EASE_OUT, False, 0.0)               # geçildi ya da hareket azaltıldı


@dataclass(frozen=True)
class _Letter:
    alpha: float
    dx: float
    dy: float
    angle: float
    scale: float
    blur: float  # 0 net, 1 en bulanık (4 px)


_SETTLED = _Letter(1.0, 0.0, 0.0, 0.0, 1.0, 0.0)


def _font(family_key: str, pixels: int, weight: int | None = None) -> QFont:
    font = QFont(FONTS[family_key].split(",")[0].strip().strip('"'))
    font.setPixelSize(pixels)
    if weight is not None:
        font.setWeight(QFont.Weight(weight))
    return font


class IntroScene:
    """Bütün sahne; `paint` verilen anı çiziyor."""

    def __init__(self, palette: dict, texts: IntroTexts, reduced: bool = False) -> None:
        self.texts = texts
        self.reduced = reduced
        self.transition_start: float | None = None
        self.exit = NATURAL_EXIT
        self.earliest_exit = REDUCED_HOLD if reduced else T_MIN_END

        self._bg = QColor(palette["bg"])
        self._gold = QColor(palette["accent"])
        self._dust_color = QColor(palette["text_subtle"])
        self._title_color = QColor(palette["text"])
        self._subtitle_color = QColor(palette["text_muted"])
        fig = QColor(palette["centaur"])
        self._style = C.Style(fig=fig, far=QColor(palette["centaur_far"]), incise=QColor(palette["centaur_line"]),
                              string=fig, arrow=fig, tip=fig)

        self._stars, self._lines = constellation()
        self._dust = _dust()
        rnd = random.Random(DUST_SEED)
        self._sparks = _sparks(rnd)
        self._scatter = _scatter(rnd)
        self._gallop = [C.gallop_pose(i / GALLOP_FRAMES) for i in range(GALLOP_FRAMES)]
        self._aim = C.aim_pose()
        self._released = replace(self._aim, released=True, follow=1.0)

        self._title_font = _font("display", TITLE_PX, 650)
        self._subtitle_font = _font("ui", SUBTITLE_PX)
        self._hint_font = _font("ui", HINT_PX)
        self._letters_layout()
        # Harf resimleri ve figür katmanı ölçeğe göre bir kez kuruluyor; her
        # karede baştan çizmek kareyi yavaşlatıyordu.
        self._cache: dict = {}

    # --- düzen ---------------------------------------------------------------------------

    def _letters_layout(self) -> None:
        fm = QFontMetricsF(self._title_font)
        spacing = TITLE_SPACING * TITLE_PX
        # `font` kısaltması satır yüksekliğini "normal"e çekiyor: yazı tipinin kendi aralığı.
        self._title_h = fm.lineSpacing()
        self._title_base = fm.leading() / 2 + fm.ascent()
        widths = [fm.horizontalAdvance(ch) + spacing for ch in self.texts.title]
        x = VIEW_W / 2 - sum(widths) / 2
        self._letter_boxes = []
        for w in widths:
            self._letter_boxes.append((x, w))
            x += w

    @staticmethod
    def _line_baseline(font: QFont, top: float) -> float:
        """CSS satır kutusunda (satır yüksekliği 1,45) yazının taban çizgisi."""
        fm = QFontMetricsF(font)
        box = font.pixelSize() * BODY_LINE_HEIGHT
        return top + (box - fm.ascent() - fm.descent()) / 2 + fm.ascent()

    # --- çıkış ---------------------------------------------------------------------------

    def begin_exit(self, t: float, kind: _Exit = NATURAL_EXIT) -> None:
        self.transition_start = t
        self.exit = kind

    def _exit_progress(self, t: float) -> float:
        if self.transition_start is None:
            return 0.0
        return self.exit.ease(_progress(t, self.transition_start, self.exit.duration))

    def exit_opacity(self, t: float) -> float:
        """Pencerenin opaklığı: çıkışta sahne söner, arkadaki program görünür."""
        return 1.0 - self._exit_progress(t)

    def reveal_due(self, t: float) -> bool:
        return self.transition_start is not None and t - self.transition_start >= self.exit.reveal_after

    def exit_done(self, t: float) -> bool:
        return self.transition_start is not None and t - self.transition_start >= self.exit.duration

    # --- çizim ---------------------------------------------------------------------------

    def paint(self, p: QPainter, t: float, width: float, height: float, ready: bool) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.fillRect(QRectF(0, 0, width, height), self._bg)
        s = min(width / VIEW_W, height / VIEW_H)
        dpr = p.device().devicePixelRatioF() if p.device() else 1.0
        p.save()
        p.translate((width - VIEW_W * s) / 2, (height - VIEW_H * s) / 2)
        p.scale(s, s)
        if self.exit.zoom and self.transition_start is not None:
            zoom = 1 + (EXIT_ZOOM - 1) * self._exit_progress(t)
            p.translate(*EXIT_ORIGIN)
            p.scale(zoom, zoom)
            p.translate(-EXIT_ORIGIN[0], -EXIT_ORIGIN[1])
        if self.reduced:
            self._paint_still(p, s * dpr)
        else:
            self._paint_moving(p, t, s * dpr)
        self._paint_footer(p, t, ready)
        p.restore()

    def _paint_still(self, p: QPainter, density: float) -> None:
        """Hareket azaltılmış: son kare, tek seferde."""
        self._paint_figure(p, self._aim, 0.0, FIG_SOLID, density)
        self._paint_dust(p, lambda _d: 0.5, 0.0)
        self._paint_lines(p, lambda _line: 1.0)
        for star in self._stars:
            self._paint_star(p, star, 1.0, 1.0)
        self._paint_title(p, lambda _i: _SETTLED, density)
        self._paint_subtitle(p, 1.0, 0.0)

    def _paint_moving(self, p: QPainter, t: float, density: float) -> None:
        self._paint_figure(p, self._pose(t), _figure_shift(t), self._figure_opacity(t), density)
        self._paint_dust(p, lambda d: self._dust_alpha(d, t), self._dust_shift(t))
        self._paint_sparks(p, t)
        self._paint_lines(p, lambda line: SOFT(_progress(t, T_AIM + line.delay + LINE_AFTER, LINE)))
        for star in self._stars:
            self._paint_halo(p, star, t)
            self._paint_star(p, star, *self._star_state(star, t))
        self._paint_arrow(p, t)
        self._paint_title(p, lambda i: self._letter(i, t), density)
        k = SOFT(_progress(t, T_TITLE + SUBTITLE_AT, SUBTITLE))
        self._paint_subtitle(p, k, SUBTITLE_RISE * (1 - k))

    # figür

    def _pose(self, t: float) -> C.Pose:
        if t >= T_RELEASE:
            return self._released
        if t >= T_AIM:
            return self._aim
        return self._gallop[int(t / GALLOP_FRAME) % GALLOP_FRAMES]

    @staticmethod
    def _figure_opacity(t: float) -> float:
        if t >= T_AIM:
            return FIG_SHADOW + (FIG_SOLID - FIG_SHADOW) * SOFT(_progress(t, T_AIM, AIM_DARKEN))
        return FIG_SHADOW * _progress(t, FIG_ENTER_AT, FIG_FADE)

    def _paint_figure(self, p: QPainter, pose: C.Pose, shift: float, opacity: float, density: float) -> None:
        # Figür bir katmanda çizilip saydamlaştırılıyor: parçalar tek tek
        # saydam çizilince üst üste binen yerler koyu görünüyordu.
        if opacity <= 0 or FIG_LEFT + shift + FIG_W < 0:
            return
        layer = self._figure_layer(density)
        layer.fill(Qt.GlobalColor.transparent)
        painter = QPainter(layer)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(FIG_SCALE, FIG_SCALE)
        C.draw_centaur(painter, pose, self._style)
        painter.end()
        p.save()
        p.setOpacity(p.opacity() * opacity)
        p.drawImage(QPointF(FIG_LEFT + shift, FIG_TOP), layer)
        p.restore()

    def _figure_layer(self, density: float) -> QImage:
        key = ("figure", round(density, 3))
        layer = self._cache.get(key)
        if layer is None:
            layer = QImage(math.ceil(FIG_W * density), math.ceil(FIG_H * density),
                           QImage.Format.Format_ARGB32_Premultiplied)
            layer.setDevicePixelRatio(density)
            self._cache[key] = layer
        return layer

    # gök

    @staticmethod
    def _dust_alpha(dust: _Dust, t: float) -> float:
        return _keyframes(EASE_IN_OUT(_progress(t, dust.delay, dust.duration)), dust.levels)

    @staticmethod
    def _dust_shift(t: float) -> float:
        shift = DUST_DRIFT_PX * _progress(t, 0.0, DUST_DRIFT)
        if t >= T_RELEASE:
            shift += _keyframes(SOFT(_progress(t, T_RELEASE, DUST_SHAKE)), ((0, 0.0), (0.3, DUST_SHAKE_PX), (1, 0.0)))
        return shift

    def _paint_dust(self, p: QPainter, alpha_of, shift: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        for dust in self._dust:
            a = alpha_of(dust)
            if a > 0:
                p.setBrush(_alpha(self._dust_color, a))
                p.drawEllipse(QPointF(dust.x + shift, dust.y), dust.r, dust.r)

    def _paint_sparks(self, p: QPainter, t: float) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        for spark in self._sparks:
            if not spark.born <= t <= spark.born + spark.life:
                continue
            k = EASE_OUT(_progress(t, spark.born, spark.life))
            p.setBrush(_alpha(self._gold, 0.9 * (1 - k)))
            p.drawEllipse(QPointF(spark.x + spark.dx * k, spark.y + spark.dy * k), spark.r, spark.r)

    # takımyıldız

    def _star_state(self, star: Star, t: float) -> tuple[float, float]:
        """(opaklık, ölçek)"""
        k = SOFT(_progress(t, T_AIM + star.delay, STAR_IN))
        alpha = _keyframes(k, ((0, 0.0), (0.55, 1.0), (1, 1.0)))
        scale = _keyframes(k, ((0, 0.2), (0.55, 1.7), (1, 1.0)))
        pulse_at = T_RELEASE + star.delay * PULSE_LAG
        if pulse_at <= t <= pulse_at + PULSE:
            scale = _keyframes(SOFT(_progress(t, pulse_at, PULSE)), ((0, 1.0), (0.35, 1.9), (1, 1.0)))
        return alpha, scale

    def _paint_star(self, p: QPainter, star: Star, alpha: float, scale: float) -> None:
        if alpha <= 0:
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(_alpha(self._gold, alpha))
        p.drawEllipse(QPointF(star.x, star.y), STAR_R * scale, STAR_R * scale)

    def _paint_halo(self, p: QPainter, star: Star, t: float) -> None:
        start = T_AIM + star.delay + HALO_AFTER
        if not start <= t <= start + HALO:
            return
        k = EASE_OUT(_progress(t, start, HALO))
        scale = 1 + (HALO_GROWTH - 1) * k
        p.setPen(QPen(_alpha(self._gold, 0.85 * (1 - k)), HALO_WIDTH * scale))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(star.x, star.y), HALO_R * scale, HALO_R * scale)

    def _paint_lines(self, p: QPainter, drawn_of) -> None:
        p.setPen(QPen(self._gold, LINE_WIDTH))
        for line in self._lines:
            k = drawn_of(line)
            if k <= 0:
                continue
            a, b = self._stars[line.a], self._stars[line.b]
            p.drawLine(QPointF(a.x, a.y), QPointF(a.x + (b.x - a.x) * k, a.y + (b.y - a.y) * k))

    def _paint_arrow(self, p: QPainter, t: float) -> None:
        """Işık oku: 220 px'lik parlak bir iz yaydan ekranın sağına kayıyor."""
        if not T_RELEASE <= t <= T_RELEASE + ARROW:
            return
        k = ARROW_EASE(_progress(t, T_RELEASE, ARROW))
        x0, y0 = ARROW_START
        length = ARROW_END_X - x0
        offset = _keyframes(k, ((0, ARROW_TRAIL), (0.85, -length), (1, -length)))
        alpha = _keyframes(k, ((0, 1.0), (0.85, 1.0), (1, 0.0)))
        head, tail = max(0.0, -offset), min(length, -offset + ARROW_TRAIL)
        if tail <= head or alpha <= 0:
            return
        pen = QPen(_alpha(self._gold, alpha), ARROW_WIDTH)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawLine(QPointF(x0 + head, y0), QPointF(x0 + tail, y0))

    # yazılar

    def _letter(self, index: int, t: float) -> _Letter:
        order = LETTER_ORDER.index(index)
        k = SPRING(_progress(t, T_TITLE + LETTER_DELAYS[order], LETTER))
        if k <= 0:
            return _Letter(0.0, 0.0, 0.0, 0.0, 1.0, 1.0)
        start = self._scatter[index]
        return _Letter(min(1.0, k), start.dx * (1 - k), start.dy * (1 - k), start.angle * (1 - k),
                       0.55 + 0.45 * k, max(0.0, 1 - k))

    def _paint_title(self, p: QPainter, state_of, density: float) -> None:
        sharp, blurred = self._letter_images(density)
        for i, (x, w) in enumerate(self._letter_boxes):
            state = state_of(i)
            if state.alpha <= 0:
                continue
            p.save()
            p.translate(x + w / 2 + state.dx, TITLE_TOP + self._title_h / 2 + state.dy)
            p.rotate(state.angle)
            p.scale(state.scale, state.scale)
            corner = QPointF(-w / 2 - LETTER_PAD, -self._title_h / 2 - LETTER_PAD)
            if state.blur < 1:
                p.setOpacity(state.alpha * (1 - state.blur))
                p.drawImage(corner, sharp[i])
            if state.blur > 0:
                p.setOpacity(state.alpha * state.blur)
                p.drawImage(corner, blurred[i])
            p.restore()

    def _letter_images(self, density: float) -> tuple[list[QImage], list[QImage]]:
        """Her harfin net ve bulanık resmi (CSS `blur(4px)` yerine küçültüp büyütme)."""
        key = ("letters", round(density, 3))
        cached = self._cache.get(key)
        if cached is not None:
            return cached
        sharp, blurred = [], []
        for ch, (_x, w) in zip(self.texts.title, self._letter_boxes):
            image = QImage(math.ceil((w + 2 * LETTER_PAD) * density), math.ceil((self._title_h + 2 * LETTER_PAD) * density),
                           QImage.Format.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(density)
            image.fill(Qt.GlobalColor.transparent)
            painter = QPainter(image)
            painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            painter.setFont(self._title_font)
            painter.setPen(self._title_color)
            painter.drawText(QPointF(LETTER_PAD, LETTER_PAD + self._title_base), ch)
            painter.end()
            sharp.append(image)
            small = image.scaled(max(1, image.width() // 6), max(1, image.height() // 6),
                                 Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            soft = small.scaled(image.width(), image.height(),
                                Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            soft.setDevicePixelRatio(density)
            blurred.append(soft)
        self._cache[key] = (sharp, blurred)
        return sharp, blurred

    def _paint_subtitle(self, p: QPainter, alpha: float, dy: float) -> None:
        if alpha <= 0:
            return
        p.setFont(self._subtitle_font)
        p.setPen(_alpha(self._subtitle_color, alpha))
        self._draw_centered(p, self.texts.subtitle, self._line_baseline(self._subtitle_font, SUBTITLE_TOP) + dy)

    def _paint_footer(self, p: QPainter, t: float, ready: bool) -> None:
        """Alt ortada "Esc ile geç", sağ altta sürüm; hazır değilse bekleme yazısı."""
        p.setFont(self._hint_font)
        p.setPen(self._dust_color)
        base = self._line_baseline(self._hint_font, VIEW_H - HINT_BOTTOM - HINT_PX * BODY_LINE_HEIGHT)
        self._draw_centered(p, self.texts.skip_hint, base)
        fm = QFontMetricsF(self._hint_font)
        p.drawText(QPointF(VIEW_W - VERSION_RIGHT - fm.horizontalAdvance(self.texts.version), base), self.texts.version)
        if ready or t < self.earliest_exit:
            return
        k = _progress(t, self.earliest_exit + PREPARING_AFTER, 0.4)
        if k > 0:
            dots = "." * (1 + int((t * 2.5) % 3))
            p.setPen(_alpha(self._dust_color, k))
            self._draw_centered(p, self.texts.preparing.rstrip(".…") + dots,
                                self._line_baseline(self._hint_font, SUBTITLE_TOP + 2 * SUBTITLE_PX * BODY_LINE_HEIGHT))

    @staticmethod
    def _draw_centered(p: QPainter, text: str, baseline: float) -> None:
        width = QFontMetricsF(p.font()).horizontalAdvance(text)
        p.drawText(QPointF(VIEW_W / 2 - width / 2, baseline), text)


class _StdinReader(QObject):
    """Ana süreçten gelen satırları arayüz iş parçacığına taşır."""

    line = Signal(str)
    closed = Signal()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        buffer = b""
        while True:
            try:
                chunk = os.read(0, 256)
            except OSError:
                chunk = b""
            if not chunk:
                self.closed.emit()
                return
            buffer += chunk
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                self.line.emit(raw.decode("utf-8", "replace").strip())


def _send(message: str) -> None:
    try:
        os.write(1, (message + "\n").encode())
    except OSError:
        pass


class IntroWindow(QWidget):
    """Animasyonun oynadığı çerçevesiz pencere."""

    def __init__(self, scene: IntroScene, parent_pid: int, sound: bool = False) -> None:
        super().__init__(None)
        self._scene = scene
        self._parent_pid = parent_pid
        self._sound = sound and not scene.reduced
        self._player = sound_player.SoundPlayer()
        self._ready = False
        self._skipped = False
        self._offset = 0.0
        self._revealed = False
        self._began = time.monotonic()

        # Sıradan bir pencere: görev çubuğunda düğmesi var, küçültülebiliyor ve
        # başka uygulamaya geçince arkada kalıyor. Önce "her zaman üstte"
        # açılış ekranıydı; küçültülemiyordu ve öbür pencerelerin önünde
        # kalıyordu (Alican, 13 Ekim).
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setWindowTitle("Odyssey")
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        screen = QApplication.primaryScreen()
        area = screen.availableGeometry() if screen else None
        width = 1100
        if area is not None:
            width = int(max(860, min(1180, area.width() * .66)))
        self.setFixedSize(width, int(width * VIEW_H / VIEW_W))
        if area is not None:
            self.move(area.center().x() - self.width() // 2, area.center().y() - self.height() // 2)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(15)
        self._timer.timeout.connect(self._tick)

        self._reader = _StdinReader()
        self._reader.line.connect(self._on_line)
        self._reader.closed.connect(self._on_parent_gone)

    def start(self) -> None:
        self._warm_up()
        self.setWindowOpacity(1.0 if self._scene.reduced else 0.0)
        self.show()
        self._round_corners()
        self._allow_minimize()
        self._allow_parent_foreground()
        self._began = time.monotonic()
        self._play("intro")
        self._timer.start()
        self._reader.start()
        _send("shown")

    def _warm_up(self) -> None:
        """İlk ve son kareyi pencere görünmeden ve saat başlamadan bir kez çizer.

        Sahnenin önbellekleri (figür katmanı, harf resimleri, yazı tipleri)
        ilk çizimde kuruluyor; saat çalışırken kurulunca animasyon o kadar
        sıçrıyordu.
        """
        dpr = self.devicePixelRatioF()
        pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
        pix.setDevicePixelRatio(dpr)
        painter = QPainter(pix)
        for t in (0.0, T_MIN_END):
            self._scene.paint(painter, t, self.width(), self.height(), True)
        painter.end()

    def now(self) -> float:
        return time.monotonic() - self._began + self._offset

    def _tick(self) -> None:
        t = self.now()
        scene = self._scene
        if scene.transition_start is None:
            if not scene.reduced:
                self.setWindowOpacity(1 - (1 - C.clamp01(t / WINDOW_FADE_IN)) ** 3)
            if self._ready and t >= scene.earliest_exit:
                quick = self._skipped or scene.reduced
                scene.begin_exit(t, QUICK_EXIT if quick else NATURAL_EXIT)
        if scene.transition_start is not None:
            self.setWindowOpacity(scene.exit_opacity(t))
            if scene.reveal_due(t) and not self._revealed:
                self._revealed = True
                _send("reveal")
            if scene.exit_done(t):
                self._timer.stop()
                QApplication.quit()
                return
        # Ana süreç 2 dakikada hazır olmadıysa takılmış demektir; beklemeyi bırak.
        if t > 120 and not self._ready:
            QApplication.quit()
        self.update()

    def _on_line(self, line: str) -> None:
        if line == "ready":
            self._ready = True

    def _on_parent_gone(self) -> None:
        # Ana süreç kapandı ya da çöktü: animasyonun ekranda kalmasının anlamı yok.
        QApplication.quit()

    def _skip(self) -> None:
        """Esc ya da tıklama: son kareye atlar; pencere hazırsa hemen söner."""
        if self._skipped or self._scene.transition_start is not None:
            return
        self._skipped = True
        self._play(None)
        t = self.now()
        if t < self._scene.earliest_exit:
            self._offset += self._scene.earliest_exit - t

    def _play(self, name: str | None) -> None:
        """Sahnenin sesi (`tools/make_intro_sounds.py`); `None` susturur.

        Tek kayıt: nallar, yıldızların çınlaması ve okun rüzgârı; aynı anda
        tek ses çalıyor (`sound_player`). Ayar kutlama sesiyle ortak (Ayarlar
        › Bildirimler › Sesler).
        """
        if not self._sound or not sound_player.supported():
            return
        try:
            if name is None:
                self._player.stop()
                return
            from ..paths import install_root

            path = install_root() / "app" / "resources" / "sounds" / f"{name}.wav"
            if path.exists():
                self._player.play(path)
        except (RuntimeError, OSError):
            pass

    def mousePressEvent(self, event) -> None:  # noqa: N802 (Qt adlandırması)
        if event.button() == Qt.MouseButton.LeftButton:
            self._skip()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Escape, Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._skip()

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        self._scene.paint(painter, self.now(), self.width(), self.height(), self._ready)
        painter.end()

    def _round_corners(self) -> None:
        """Windows 11'de köşeleri yuvarlatır (DWM); eski sürümde köşe düz kalır."""
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            dwm = ctypes.windll.dwmapi
            dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
            dwm.DwmSetWindowAttribute.restype = ctypes.c_long
            preference = ctypes.c_int(2)  # DWMWCP_ROUND
            dwm.DwmSetWindowAttribute(wintypes.HWND(int(self.winId())), 33,
                                      ctypes.byref(preference), ctypes.sizeof(preference))
        except (OSError, AttributeError):
            pass

    def _allow_minimize(self) -> None:
        """Görev çubuğu düğmesine tıklayınca pencere küçülsün.

        Çerçevesiz Qt penceresinde Windows'un küçültme stili yok; o olmadan
        görev çubuğu tıklaması pencereyi indirmiyor.
        """
        if sys.platform != "win32":
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
            user32.GetWindowLongW.restype = wintypes.LONG
            user32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.LONG]
            user32.SetWindowLongW.restype = wintypes.LONG
            hwnd = wintypes.HWND(int(self.winId()))
            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            user32.SetWindowLongW(hwnd, GWL_STYLE, style | WS_MINIMIZEBOX | WS_SYSMENU)
        except (OSError, AttributeError):
            pass

    def _allow_parent_foreground(self) -> None:
        """Ana sürecin, animasyon bitince kendi penceresini öne alabilmesi için.

        Kullanıcı animasyona tıklarsa ön plan bu sürece geçiyor; Windows başka
        bir sürecin pencereyi öne almasını ancak izinle kabul ediyor.
        """
        if sys.platform != "win32" or not self._parent_pid:
            return
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            user32.AllowSetForegroundWindow.argtypes = [wintypes.DWORD]
            user32.AllowSetForegroundWindow.restype = wintypes.BOOL
            user32.AllowSetForegroundWindow(self._parent_pid)
        except (OSError, AttributeError):
            pass


def build_scene(settings: dict) -> IntroScene:
    """Ayarlardan sahneyi kurar (dil, tema, sürüm, hareket)."""
    from ..core.language import LanguageManager, system_language
    from ..core.theme import resolve_mode
    from ..version import APP_VERSION

    language = LanguageManager(settings.get("lang") or system_language())
    mode = resolve_mode(settings.get("theme") or "dark")
    texts = IntroTexts(
        title="Odyssey",
        subtitle=language.t("intro.subtitle"),
        skip_hint=language.t("intro.skip_hint"),
        version=f"v{APP_VERSION}",
        preparing=language.t("intro.preparing"),
    )
    return IntroScene(PALETTES.get(mode, PALETTES["dark"]), texts, reduced=bool(settings.get("reduced")))


def run(payload: str, icon_path=None) -> int:
    """`--intro` ile başlatılan sürecin girişi; `icon_path` görev çubuğu simgesi."""
    try:
        settings = json.loads(payload)
    except ValueError:
        settings = {}
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Odyssey")
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))
    window = IntroWindow(build_scene(settings), int(settings.get("pid") or 0), bool(settings.get("sound")))
    window.start()
    return app.exec()
