"""Alıştırma noktaları (taslak §10, prototip `.noktalar`).

Bölüm çubuğunun altındaki şeridin sağında her alıştırma için numaralı bir
nokta: biten altın dolu, şu anki 2 px mavi halka, kalanlar ince çizgili ve
soluk numaralı. Renkler durum belirtecinden (`tokens.STATUS`); patika rengi
yalnız logoda kaldığı için noktalara karışmıyor.

Bir alıştırma yeni çözüldüğünde noktası esneyerek (`bounce`) doluyor; hangisinin
yeni olduğu bir önceki çizimle karşılaştırılarak bulunuyor.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..resources.theme.motion import bounce
from ..resources.theme.tokens import STATUS, status_colors
from . import motion, tips
from .effects import theme_mode, theme_palette

DOT = 22
GAP = 6
# Açık temada altın dolgu yüzeyden az ayrılıyor; kenarına koyu altın çizgi.
LIGHT_EDGE = 1.0


class Stepper(QWidget):
    clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._done: list[bool] = []
        self._current = 0
        self._tips: list[str] = []
        self._fresh = -1
        self._pop = 1.0
        self._hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def _get_pop(self) -> float:
        return self._pop

    def _set_pop(self, v: float) -> None:
        self._pop = v
        self.update()

    pop = Property(float, _get_pop, _set_pop)

    def set_color(self, color: str) -> None:
        """Eski arayüz: noktalar artık patika rengini kullanmıyor (durum belirteci)."""

    def reset(self) -> None:
        """Başka bir bölüme geçilince: önceki durum karşılaştırılmasın."""
        self._done = []
        self._fresh = -1

    def set_steps(self, done: list[bool], current: int, tips: list[str] | None = None) -> None:
        onceki = self._done
        yeni = -1
        if len(onceki) == len(done):
            for i, (a, b) in enumerate(zip(onceki, done)):
                if b and not a:
                    yeni = i
        self._done = list(done)
        self._current = current
        self._tips = tips or []
        self.setFixedSize(self.sizeHint())
        if yeni >= 0:
            self._fresh = yeni
            motion.animate_property(self, "pop", 1.0, "bounce", "linear", start=0.0,
                                    on_done=lambda: setattr(self, "_fresh", -1))
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        n = max(1, len(self._done))
        return QSize(n * DOT + (n - 1) * GAP + 2, DOT + 2)

    def _center(self, i: int) -> QPointF:
        return QPointF(1 + DOT / 2 + i * (DOT + GAP), 1 + DOT / 2)

    def _index_at(self, pos) -> int:
        for i in range(len(self._done)):
            if (QPointF(pos) - self._center(i)).manhattanLength() < DOT * 0.75:
                return i
        return -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        i = self._index_at(event.position())
        if i != self._hover:
            self._hover = i
            self.update()
            if 0 <= i < len(self._tips):
                tips.show_text(event.globalPosition().toPoint(), self._tips[i], self)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        i = self._index_at(event.position())
        if i >= 0 and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(i)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        mod = theme_mode()
        renk = theme_palette()
        bitti = status_colors("done", mod)
        simdi = status_colors("current", mod)
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight(650))
        p.setFont(f)
        for i in range(len(self._done)):
            c = self._center(i)
            r = DOT / 2
            olcek = bounce(self._pop) if i == self._fresh else 1.0
            daire = QRectF(c.x() - r * olcek, c.y() - r * olcek, 2 * r * olcek, 2 * r * olcek)
            if self._done[i]:
                p.setPen(QPen(QColor(bitti["mark"]), LIGHT_EDGE) if mod == "light" else Qt.PenStyle.NoPen)
                p.setBrush(QColor(bitti["fill"]))
                p.drawEllipse(daire.adjusted(0.5, 0.5, -0.5, -0.5))
                yazi = bitti["on"]
            elif i == self._current:
                genislik = STATUS["current"]["ring_width"]
                p.setPen(QPen(QColor(simdi["ring"]), genislik))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(daire.adjusted(genislik / 2, genislik / 2, -genislik / 2, -genislik / 2))
                yazi = simdi["ring"]
            else:
                kenar = renk["text"] if self._hover == i else renk["border_strong"]
                p.setPen(QPen(QColor(kenar), 1.5))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(daire.adjusted(0.75, 0.75, -0.75, -0.75))
                yazi = renk["text_subtle"]
            p.setPen(QColor(yazi))
            p.drawText(daire, Qt.AlignmentFlag.AlignCenter, str(i + 1))
