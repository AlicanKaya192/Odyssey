"""Süreyi gösteren halka.

İki yerde kullanılıyor: sınav başlamadan önce "bu sınav ne kadar sürecek"
bilgisini veren büyük hâli ve sınav sürerken köşede duran küçük hâli.

Küçük hâli bilinçli olarak sade: sayacın dikkat dağıtmaması gerekiyor.
Süre azalırken renk değişiyor — sona yaklaşınca fark edilsin diye — ama
yanıp sönmüyor, büyümüyor.
"""

from __future__ import annotations

from PySide6.QtCore import Property, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ..resources.theme.tokens import PALETTES
from . import motion

# Kalan sürenin hangi oranından sonra renk değişeceği.
WARN_RATIO = 0.25
DANGER_RATIO = 0.10


def format_clock(seconds: int) -> str:
    """Saniyeyi `dd:ss` biçimine çevirir."""
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


class TimerRing(QWidget):
    """Kalan süreyi halka ve rakamla gösterir."""

    def __init__(self, size: int = 96, thickness: int = 5, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._total = 0
        self._left = 0
        self._untimed = False
        self._thickness = thickness
        # Görünürken halka boştan doluyor (ui-taslak C7); 1 = tam çizim.
        self._reveal = 1.0

        acik = PALETTES["light"]
        self._track = QColor(acik["surface_alt"])
        self._normal = QColor(acik["accent"])
        self._warn = QColor(acik["warning"])
        self._danger = QColor(acik["danger"])
        self._text = QColor(acik["text"])
        self._second: QColor | None = None
        self._caption = ""
        self._caption_color = QColor(acik["text_muted"])

        self.setFixedSize(size, size)

    def _get_reveal(self) -> float:
        return self._reveal

    def _set_reveal(self, v: float) -> None:
        self._reveal = v
        self.update()

    reveal = Property(float, _get_reveal, _set_reveal)

    def play_fill(self) -> None:
        """Halka boştan dolarak belirir (başlangıç kartı açılınca)."""
        motion.animate_property(self, "reveal", 1.0, 1100, "out", start=0.0)

    # --- veri -------------------------------------------------------------

    def set_total(self, seconds: int) -> None:
        """Toplam süreyi verir ve halkayı dolu gösterir."""
        self._total = max(0, int(seconds))
        self._left = self._total
        self.update()

    def set_left(self, seconds: int) -> None:
        self._left = max(0, min(self._total, int(seconds)))
        self.update()

    def set_untimed(self, value: bool) -> None:
        """Süresiz kip: halka tam dolu, ortasında sonsuz işareti.

        Ayarlardan süre kaldırıldığında sayaç hiç çalışmıyor. Halkayı boş
        ya da `00:00` göstermek "süre bitti" gibi okunuyordu; sonsuz
        işareti durumu tek bakışta anlatıyor.
        """
        value = bool(value)
        if value == self._untimed:
            return
        self._untimed = value
        self.update()

    def set_caption(self, text: str) -> None:
        """Rakamın altındaki küçük yazı ("süre")."""
        self._caption = text
        self.update()

    def set_caption_color(self, color: str) -> None:
        self._caption_color = QColor(color)
        self.update()

    def set_colors(self, track: str, normal: str, warn: str, danger: str, text: str,
                   second: str | None = None) -> None:
        """`second` verilirse normal kipte yay iki renk arasında geçişli çiziliyor."""
        self._second = QColor(second) if second else None
        self._track = QColor(track)
        self._normal = QColor(normal)
        self._warn = QColor(warn)
        self._danger = QColor(danger)
        self._text = QColor(text)
        self.update()

    # --- çizim ------------------------------------------------------------

    def _ring_color(self) -> QColor:
        if not self._total:
            return self._normal
        oran = self._left / self._total
        if oran <= DANGER_RATIO:
            return self._danger
        if oran <= WARN_RATIO:
            return self._warn
        return self._normal

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        yari = self._thickness / 2
        kutu = QRectF(
            yari, yari,
            self.width() - self._thickness,
            self.height() - self._thickness,
        )

        kalem = QPen(self._track, self._thickness)
        kalem.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(kalem)
        painter.drawEllipse(kutu)

        def boya(renk: QColor) -> None:
            if self._second is not None and renk == self._normal:
                gecis = QLinearGradient(0, 0, self.width(), 0)
                gecis.setColorAt(0, self._normal)
                gecis.setColorAt(1, self._second)
                kalem.setBrush(QBrush(gecis))
            else:
                kalem.setColor(renk)
            painter.setPen(kalem)

        if self._untimed:
            boya(self._normal)
            painter.drawArc(kutu, 90 * 16, -int(360 * 16 * self._reveal))
        elif self._total and self._left:
            boya(self._ring_color())
            # Saat on ikiden başlayıp saat yönünde eksiliyor; Qt açıları
            # on altıda bir derece cinsinden istiyor.
            painter.drawArc(kutu, 90 * 16, -int(360 * 16 * self._left / self._total * self._reveal))

        font = QFont(self.font())
        # Sonsuz işareti rakamlardan daha ince duruyor; biraz büyütülmeden
        # halkanın ortasında kayıp gibi görünüyordu.
        font.setPixelSize(max(11, int(self.height() * (0.40 if self._untimed else 0.215))))
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.setPen(self._text)
        metin = "∞" if self._untimed else format_clock(self._left)
        if not self._caption:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, metin)
            painter.end()
            return
        # Rakam ve altındaki "süre" birlikte ortalanıyor (prototip `.tring .lbl`).
        ust = QFontMetrics(font).height()
        kucuk = QFont(self.font())
        kucuk.setPixelSize(12)
        kucuk.setWeight(QFont.Weight.DemiBold)
        alt = QFontMetrics(kucuk).height()
        y = (self.height() - ust - alt) / 2
        painter.drawText(QRectF(0, y, self.width(), ust), Qt.AlignmentFlag.AlignCenter, metin)
        painter.setFont(kucuk)
        painter.setPen(self._caption_color)
        painter.drawText(QRectF(0, y + ust - 2, self.width(), alt), Qt.AlignmentFlag.AlignCenter, self._caption)
        painter.end()
