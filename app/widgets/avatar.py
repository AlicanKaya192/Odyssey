"""Yuvarlak profil fotoğrafı düğmesi.

Fotoğraf varsa onu, yoksa adın baş harflerini gösteriyor. Ad da yoksa bir
artı işareti çıkıyor — tıklanabilir olduğunu belli etmek için.

Görünüm prototipin `.profil .kimlik .av` kuralı: altının yumuşak zemininde
altın yazıyla baş harfler, çevresinde 2 px altın çerçeve; gradyan ve halka
boşluğu yok. Renkler temadan (`set_mode`).

Kendi çizimini kendisi yapıyor: yuvarlak kırpma QSS ile yapılamıyor,
`border-radius` görsele değil yalnızca widget'ın zeminine uygulanıyor.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from ..resources.theme.tokens import PALETTES

# Çerçevenin kalınlığı (prototip `border: 2px solid var(--vurgu-isaret)`).
FRAME = 2
# Üzerine gelince çerçeve kalınlaşıyor: tıklanabilir olduğunu söylüyor.
HOVER_FRAME = 3
# Baş harflerin boyu dairenin çapına oranla (prototip 76 px dairede 28 px).
INITIALS_RATIO = 0.37


class AvatarView(QWidget):
    """Yuvarlak fotoğraf alanı. Tıklanınca `clicked` yayılıyor."""

    clicked = Signal()

    def __init__(self, size: int = 96, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self._initials = ""
        self._hover = False
        self._interactive = True
        self._fill = self._text = self._frame = QColor()
        self.set_mode("light")
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    # --- içerik -----------------------------------------------------------

    def set_photo(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap
        self.update()

    def set_initials(self, text: str) -> None:
        self._initials = text.strip()[:2].upper()
        self.update()

    def set_mode(self, mode: str) -> None:
        renk = PALETTES.get(mode, PALETTES["light"])
        self._fill = QColor(renk["accent_soft"])
        self._text = QColor(renk["accent_text"])
        self._frame = QColor(renk["accent_mark"])
        self.update()

    def set_interactive(self, value: bool) -> None:
        """Şeritteki küçük hâli tıklanınca profile gidiyor, fotoğraf seçmiyor."""
        self._interactive = value
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if value else Qt.CursorShape.ArrowCursor
        )

    # --- olaylar ----------------------------------------------------------

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(
            event.position().toPoint()
        ):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    # --- çizim ------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        alan = QRectF(self.rect())
        daire = QPainterPath()
        daire.addEllipse(alan)

        if self._pixmap is not None and not self._pixmap.isNull():
            painter.setClipPath(daire)
            # Görsel zaten kare kaydediliyor; yine de kısa kenara göre
            # ölçekleyip ortalıyoruz, dışarıdan gelen bir görsel kare
            # olmayabilir.
            olcekli = self._pixmap.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(
                int((self.width() - olcekli.width()) / 2),
                int((self.height() - olcekli.height()) / 2),
                olcekli,
            )
            painter.setClipping(False)
        else:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self._fill)
            painter.drawPath(daire)
            painter.setPen(self._text)
            font = QFont(self.font())
            font.setPixelSize(max(12, round(alan.height() * INITIALS_RATIO)))
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.drawText(alan, Qt.AlignmentFlag.AlignCenter, self._initials or "+")

        kalinlik = HOVER_FRAME if self._hover and self._interactive else FRAME
        painter.setPen(QPen(self._frame, kalinlik))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        yari = kalinlik / 2
        painter.drawEllipse(alan.adjusted(yari, yari, -yari, -yari))
        painter.end()
