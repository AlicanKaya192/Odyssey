"""Patika yolundaki düğümün işareti (yeni tasarım taslağı §7).

- **bitti**: 60 px altın daire, kalın tik; zeminle arasında 5 px boşluk
  bırakan 1,5 px altın halka (açık temada daireye koyu altın kenar);
- **şu an**: 72 px yüzey dairesi, mavi oynat işareti ve çevresinde bölümün
  adımlarının ne kadarının bittiğini gösteren mavi halka;
- **yarım kaldı**: 2 px mavi halka, mavi sıra numarası (durum belirteci
  `current`);
- **sıradaki / kilitli / yakında**: kesik çizgili daire, ortada soluk sıra
  numarası.

Renkler `tokens.STATUS` ve seçili temanın paletinden, çizim anında okunuyor:
tema değişince yeniden çizmek yetiyor. Her dairenin çevresi zemin rengiyle
5 px boyanıyor; yolun çizgisi dairenin altından geçerken kenarına değmiyor
(prototip `box-shadow: 0 0 0 5px var(--zemin)`).

Hareket: üzerine gelince %6 büyür (prototipin yayı, 180 ms); yeni biten
bölümün tiki esneyerek belirir (`play_pop`).
"""

from __future__ import annotations

from PySide6.QtCore import Property, QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from ..resources.theme.motion import bounce
from ..resources.theme.tokens import FONTS, STATUS, status_colors
from . import motion
from .effects import theme_mode, theme_palette

# Bileşenin kenarı: en büyük çizim (şu an dairesi 72 + 2 × 5 px zemin payı)
# üzerine gelince %6 büyüyor; kırpılmasın diye pay.
SIZE = 90
HALF = SIZE / 2
DIAMETER = 60
DIAMETER_CURRENT = 72
# Daire ile zemin arasındaki boşluk ve bitti halkasının kalınlığı.
GAP = 5
DONE_RING = 1.5
# Şu an dairesindeki ilerleme halkası (prototip: r 33, çizgi 4, 72'lik kutuda).
PROGRESS_RADIUS = 33
PROGRESS_WIDTH = 4
HOVER_GROWTH = 0.06
NUMBER_PX = 17

PLAY = (QPointF(7, 5), QPointF(7, 19), QPointF(19, 12))
TICK = (QPointF(5, 12.5), QPointF(9.5, 17), QPointF(19, 7.5))


class NodeMark(QWidget):
    """Yol düğümünün dairesi; tıklamayı taşıyan düğüm (`PathNode`) yakalıyor."""

    def __init__(self, state: str, number: int, fraction: float = 0.0,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = state
        self._number = number
        self._fraction = max(0.0, min(1.0, fraction))
        self._hover = 0.0
        self._pop = 1.0
        self.setFixedSize(SIZE, SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(SIZE, SIZE)

    @property
    def state(self) -> str:
        return self._state

    @property
    def fraction(self) -> float:
        return self._fraction

    def _get_hover(self) -> float:
        return self._hover

    def _set_hover(self, value: float) -> None:
        self._hover = value
        self.update()

    hover = Property(float, _get_hover, _set_hover)

    def _get_pop(self) -> float:
        return self._pop

    def _set_pop(self, value: float) -> None:
        self._pop = value
        self.update()

    pop = Property(float, _get_pop, _set_pop)

    def set_hovered(self, on: bool) -> None:
        motion.animate_property(self, "hover", 1.0 if on else 0.0, "short", "settle")

    def play_pop(self, delay: int = 0) -> None:
        """Yeni biten bölüm: tik küçükten esneyerek belirir."""
        motion.animate_property(self, "pop", 1.0, "bounce", "linear", start=0.0, delay=delay)

    # --- çizim ---------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        palette = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.translate(HALF, HALF)
        olcek = 1.0 + HOVER_GROWTH * self._hover
        g.scale(olcek, olcek)
        if self._state == "completed":
            self._paint_done(g, palette)
        elif self._state == "current":
            self._paint_current(g, palette)
        elif self._state == "in_progress":
            self._paint_in_progress(g, palette)
        else:
            self._paint_waiting(g, palette)

    @staticmethod
    def _ground(g: QPainter, palette: dict, radius: float) -> None:
        """Dairenin çevresindeki zemin payı: yol çizgisini örter."""
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(palette["bg"]))
        g.drawEllipse(QPointF(0, 0), radius, radius)

    def _paint_done(self, g: QPainter, palette: dict) -> None:
        renk = status_colors("done", theme_mode())
        r = DIAMETER / 2
        self._ground(g, palette, r + GAP + DONE_RING)
        g.setBrush(Qt.BrushStyle.NoBrush)
        g.setPen(QPen(QColor(renk["mark"]), DONE_RING))
        g.drawEllipse(QPointF(0, 0), r + GAP + DONE_RING / 2, r + GAP + DONE_RING / 2)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(renk["fill"]))
        g.drawEllipse(QPointF(0, 0), r, r)
        if renk["mark"] != renk["fill"]:
            # Açık temada altın dolgu yüzeyden ancak 1,8:1 ayrılıyor (taslak §2.2).
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(QPen(QColor(renk["mark"]), 1))
            g.drawEllipse(QPointF(0, 0), r - 0.5, r - 0.5)
        # Tik: prototipte 24'lük tuvalde 22 px, çizgi 2,6.
        s = 22 / 24 * bounce(self._pop)
        if s <= 0.01:
            return
        g.save()
        g.scale(s, s)
        g.translate(-12, -12)
        g.setPen(QPen(QColor(renk["on"]), 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        g.setBrush(Qt.BrushStyle.NoBrush)
        g.drawPolyline(QPolygonF(TICK))
        g.restore()

    def _paint_current(self, g: QPainter, palette: dict) -> None:
        r = DIAMETER_CURRENT / 2
        self._ground(g, palette, r + GAP)
        g.setBrush(QColor(palette["surface"]))
        g.drawEllipse(QPointF(0, 0), r, r)
        g.setBrush(Qt.BrushStyle.NoBrush)
        g.setPen(QPen(QColor(palette["surface_3"]), PROGRESS_WIDTH))
        g.drawEllipse(QPointF(0, 0), PROGRESS_RADIUS, PROGRESS_RADIUS)
        mavi = QColor(status_colors("current", theme_mode())["ring"])
        if self._fraction > 0:
            yay = QPainterPath()
            kutu = QRectF(-PROGRESS_RADIUS, -PROGRESS_RADIUS, 2 * PROGRESS_RADIUS, 2 * PROGRESS_RADIUS)
            yay.arcMoveTo(kutu, 90)
            yay.arcTo(kutu, 90, -360 * self._fraction)
            g.setPen(QPen(mavi, PROGRESS_WIDTH, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            g.drawPath(yay)
        # Oynat: prototipte 24'lük tuvalde 24 px, dolu.
        g.save()
        g.translate(-12, -12)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(mavi)
        g.drawPolygon(QPolygonF(PLAY))
        g.restore()

    def _paint_in_progress(self, g: QPainter, palette: dict) -> None:
        r = DIAMETER / 2
        self._ground(g, palette, r + GAP)
        renk = status_colors("current", theme_mode())
        kalinlik = STATUS["current"]["ring_width"]
        g.setBrush(QColor(palette["now_soft"]))
        g.setPen(QPen(QColor(renk["ring"]), kalinlik))
        g.drawEllipse(QPointF(0, 0), r - kalinlik / 2, r - kalinlik / 2)
        self._paint_number(g, renk["ring"])

    def _paint_waiting(self, g: QPainter, palette: dict) -> None:
        r = DIAMETER / 2
        self._ground(g, palette, r + GAP)
        renk = status_colors("locked", theme_mode())
        kalem = QPen(QColor(renk["line"]), 1.5)
        kalem.setDashPattern([3, 3])
        g.setPen(kalem)
        g.setBrush(QColor(palette["bg"]))
        g.drawEllipse(QPointF(0, 0), r - 0.75, r - 0.75)
        self._paint_number(g, renk["text"])

    def _paint_number(self, g: QPainter, color: str) -> None:
        f = QFont(self.font())
        # Başlık kesimi (prototip `.no`: Segoe UI Variable Display, 650).
        f.setFamily(FONTS["display"].split(",")[0].strip().strip('"'))
        f.setPixelSize(NUMBER_PX)
        f.setWeight(QFont.Weight.DemiBold)
        g.setFont(f)
        g.setPen(QColor(color))
        r = DIAMETER / 2
        g.drawText(QRectF(-r, -r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, str(self._number))
