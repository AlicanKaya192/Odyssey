"""İnce ilerleme çubuğu (yeni tasarım prototipi `.cubuk`).

Düz dolgu, gradyan ve parlama yok (taslak §1 #1, §2.2): iz yüzeyin üçüncü
basamağında, dolu kısım verilen renkte. Kalınlığı kullanan yer veriyor
(`setFixedHeight`; Öğrenme Yolu satırlarında 3, patika sütununda 4 px).

Ekran açılınca çubuk **son görülen değerden** yeni değere doluyor (ilk
görüşte 0'dan). Son görülen değer `key` ile oturum boyunca bellekte
tutuluyor, veritabanına yazılmıyor; aynı ekrana dönünce değer değişmediyse
hareket yok.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..resources.theme.tokens import PALETTES
from . import motion

# Oturum boyunca son gösterilen değerler (anahtar → yüzde).
_SHOWN: dict[str, float] = {}

# Varsayılan kalınlık (güncelleme penceresi); Öğrenme Yolu kendi kalınlığını veriyor.
HEIGHT = 7


class ProgressBar(QWidget):
    def __init__(self, key: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._key = key
        self._value = 0.0
        self._color = QColor(PALETTES["dark"]["accent"])
        self._track = QColor(PALETTES["dark"]["surface_3"])
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(HEIGHT)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(120, self.height())

    # --- canlandırılan özellik
    def _get_value(self) -> float:
        return self._value

    def _set_value(self, v: float) -> None:
        self._value = max(0.0, v)
        self.update()

    fill = Property(float, _get_value, _set_value)

    @property
    def percent(self) -> float:
        return self._value

    # --- dışarıdan
    def set_key(self, key: str) -> None:
        self._key = key

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def set_mode(self, mode: str) -> None:
        self._track = QColor(PALETTES.get(mode, PALETTES["dark"])["surface_3"])
        self.update()

    def set_percent(self, percent: float, animate: bool = True) -> None:
        """Yüzdeyi verir; `key` varsa son görülen değerden doldurur."""
        percent = max(0.0, min(100.0, float(percent)))
        onceki = _SHOWN.get(self._key, 0.0) if self._key else self._value
        if self._key:
            _SHOWN[self._key] = percent
        if not animate or not self.isVisible() and not self._key:
            motion.stop(self, "prop:fill")
            self._set_value(percent)
            return
        motion.animate_property(self, "fill", percent, "count", "soft_out", start=onceki)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        # Prototip: köşe 2 px (4 px'lik çubukta da).
        yaricap = min(2.0, r.height() / 2)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(self._track)
        p.drawRoundedRect(r, yaricap, yaricap)
        genislik = r.width() * self._value / 100.0
        if genislik <= 0.5:
            return
        p.setBrush(self._color)
        p.drawRoundedRect(QRectF(r.left(), r.top(), genislik, r.height()), yaricap, yaricap)
