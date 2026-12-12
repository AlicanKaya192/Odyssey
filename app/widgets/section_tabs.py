"""Bölüm çubuğu: başlık şeridinin altında, bölümün sekmeleri ortada.

Yeni tasarım prototipi (`stil.css` `.bolum-cubuk`, `.sekme`): 48 px şerit,
her sekmenin yanında o adımın durumu (bitti işareti, "0/2", "100", "3/7") ve
altında ne kadarının bittiğini gösteren ince çizgi. Bir bakışta "bu bölümde
ne kaldı" görülüyor; bu bilgi önce ders sayfasının sağındaki ilerleme
kartındaydı (aynı sayı iki yerde gösterilmiyor). Seçili sekmenin zemini
prototipin yayıyla (`EASING["settle"]`) yeni sekmeye kayar.

Sekmenin `text()` değeri yalnız adıdır; işaret, durum ve çizgi
`paintEvent`'te çiziliyor.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QPushButton, QSizePolicy, QWidget

from ..resources.theme.tokens import STATUS
from . import motion
from .common import paint_hairline
from .effects import theme_mode, theme_palette

# Ölçüler prototipten (`.bolum-cubuk`, `.sekme`, `.sekme-gosterge`).
BAR_HEIGHT = 48
TAB_PADDING = 12        # sekmenin iki yanı; çizgi de bu kadar içeriden başlar
TAB_GAP = 8             # işaret, ad ve durum arası
TAB_SPACING = 2         # sekmeler arası
MARK_SIZE = 15          # bitti işaretinin çapı
TRACK_HEIGHT = 2
TRACK_BOTTOM = 4        # çizginin şeridin altından uzaklığı
INDICATOR_INSET = 2     # seçili zeminin sekme kenarından içeride kalışı
INDICATOR_MARGIN = 8    # seçili zeminin üstten ve alttan boşluğu
INDICATOR_RADIUS = 6
LABEL_PX = 14
# Prototip 550; Qt Segoe UI Variable'ı 550'de normal kalınlıkta çiziyor,
# Chromium'daki görünüşü 600 veriyor (yan yana karşılaştırıldı).
LABEL_WEIGHT = 600
STATUS_PX = 12
STATUS_WEIGHT = 500


@dataclass(frozen=True)
class TabStatus:
    """Bir sekmenin durumu: bitti mi, yanındaki yazı, çizginin doluluğu (0–1).

    `progress` `None` ise çizgi çizilmez (videonun ilerlemesi tutulmuyor).
    """

    done: bool = False
    text: str = ""
    progress: float | None = None


def _font(pixels: int, weight: int) -> QFont:
    font = QFont(QApplication.font())
    font.setPixelSize(pixels)
    font.setWeight(QFont.Weight(weight))
    return font


def _paint_done_mark(painter: QPainter, center: QPointF, palette: dict) -> None:
    """Durum belirteci `done`: altın dolu daire + koyu tik (`tokens.STATUS`)."""
    renkler = STATUS["done"]
    yaricap = MARK_SIZE / 2
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(palette[renkler["fill"]]))
    painter.drawEllipse(center, yaricap, yaricap)
    # Açık temada altın dolgu yüzeyden az ayrılıyor; kenar koyu altınla
    # (prototip: `inset 0 0 0 1px var(--vurgu-isaret)`, WCAG 1.4.11).
    if theme_mode() == "light":
        painter.setPen(QPen(QColor(palette[renkler["mark"]]), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(center, yaricap - 0.5, yaricap - 0.5)
    kalem = QPen(QColor(palette[renkler["on"]]), 1.8, Qt.PenStyle.SolidLine,
                 Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(kalem)
    painter.drawPolyline([center + QPointF(-3.2, 0.1), center + QPointF(-1.0, 2.2),
                          center + QPointF(3.3, -2.0)])


class _Tab(QPushButton):
    """Tek sekme: [işaret] ad [durum], altında ilerleme çizgisi."""

    def __init__(self, label: str, parent: QWidget | None = None) -> None:
        super().__init__(label, parent)
        self.status = TabStatus()
        self.selected = False
        self._keyboard_focus = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)

    def sizeHint(self) -> QSize:  # noqa: N802
        genislik = QFontMetricsF(_font(LABEL_PX, LABEL_WEIGHT)).horizontalAdvance(self.text())
        if self.status.done:
            genislik += MARK_SIZE + TAB_GAP
        if self.status.text:
            genislik += TAB_GAP + QFontMetricsF(_font(STATUS_PX, STATUS_WEIGHT)).horizontalAdvance(self.status.text)
        return QSize(round(genislik + 2 * TAB_PADDING + 0.5), BAR_HEIGHT)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()

    def focusInEvent(self, event) -> None:  # noqa: N802
        # Odak halkası yalnız klavyeyle gelince (prototip `:focus-visible`).
        self._keyboard_focus = event.reason() in (Qt.FocusReason.TabFocusReason,
                                                  Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(event)

    def paintEvent(self, _event) -> None:  # noqa: N802
        renk = theme_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        orta = self.height() / 2
        x = float(TAB_PADDING)

        if self.status.done:
            _paint_done_mark(p, QPointF(x + MARK_SIZE / 2, orta), renk)
            x += MARK_SIZE + TAB_GAP

        etiket = _font(LABEL_PX, LABEL_WEIGHT)
        p.setFont(etiket)
        p.setPen(QColor(renk["text"] if self.selected or self.underMouse() else renk["text_muted"]))
        olcu = QFontMetricsF(etiket)
        genislik = olcu.horizontalAdvance(self.text())
        p.drawText(QRectF(x, 0, genislik + 1, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        x += genislik

        if self.status.text:
            durum = _font(STATUS_PX, STATUS_WEIGHT)
            p.setFont(durum)
            p.setPen(QColor(renk["text_subtle"]))
            x += TAB_GAP
            p.drawText(QRectF(x, 0, self.width() - x, self.height()), Qt.AlignmentFlag.AlignVCenter,
                       self.status.text)

        if self.status.progress is not None:
            iz = QRectF(TAB_PADDING, self.height() - TRACK_BOTTOM - TRACK_HEIGHT,
                        self.width() - 2 * TAB_PADDING, TRACK_HEIGHT)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(renk["surface_3"]))
            p.drawRoundedRect(iz, 1, 1)
            dolu = max(0.0, min(1.0, self.status.progress))
            if dolu > 0:
                p.setBrush(QColor(renk["accent"]))
                p.drawRoundedRect(QRectF(iz.left(), iz.top(), iz.width() * dolu, TRACK_HEIGHT), 1, 1)

        if self.hasFocus() and self._keyboard_focus:
            p.setPen(QPen(QColor(renk["now"]), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(INDICATOR_INSET, INDICATOR_MARGIN,
                                                           -INDICATOR_INSET, -INDICATOR_MARGIN),
                              INDICATOR_RADIUS, INDICATOR_RADIUS)
        p.end()


class _TabRow(QWidget):
    """Sekmelerin sırası; seçili sekmenin kayan zemini sekmelerin arkasında."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.indicator = QRectF()
        self.layout_ = QHBoxLayout(self)
        self.layout_.setContentsMargins(0, 0, 0, 0)
        self.layout_.setSpacing(TAB_SPACING)

    def paintEvent(self, _event) -> None:  # noqa: N802
        if self.indicator.isEmpty():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme_palette()["surface_alt"]))
        p.drawRoundedRect(self.indicator, INDICATOR_RADIUS, INDICATOR_RADIUS)
        p.end()


class SectionTabs(QFrame):
    """Bölüm çubuğu: ortada sekmeler, altında tek piksellik çizgi."""

    changed = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "section-bar")
        self.setFixedHeight(BAR_HEIGHT)
        self._row = _TabRow()
        satir = QHBoxLayout(self)
        satir.setContentsMargins(0, 0, 0, 0)
        satir.setSpacing(0)
        satir.addStretch(1)
        satir.addWidget(self._row)
        satir.addStretch(1)
        self._buttons: list[_Tab] = []
        self._current = 0
        # İlk yerleşim (gösterilince, boyut değişince) kaymadan; seçim değişimi yayla.
        self._placed = False

    # --- içerik -----------------------------------------------------------

    def set_items(self, labels: list[str]) -> None:
        """Sekmeleri yeniden kurar; durumlar sıfırlanır."""
        for button in self._buttons:
            # Silinmesi olay döngüsüne kalıyor; o zamana kadar çizilmesin.
            button.hide()
            button.deleteLater()
        self._buttons = []
        for index, label in enumerate(labels):
            button = _Tab(label)
            button.clicked.connect(lambda _=False, i=index: self.set_current(i))
            self._row.layout_.addWidget(button)
            self._buttons.append(button)
        self._current = min(self._current, max(0, len(labels) - 1))
        self._placed = False
        self._refresh()

    def set_labels(self, labels: list[str]) -> None:
        """Adları değiştirir (dil değişimi); seçim ve durumlar kalır."""
        if len(labels) != len(self._buttons):
            self.set_items(labels)
            return
        for button, label in zip(self._buttons, labels):
            button.setText(label)
            button.updateGeometry()
        self._placed = False
        self._refresh()

    def set_status(self, statuses: list[TabStatus]) -> None:
        """Sekmelerin durumları, sırayla; eksik kalanlar boş durum."""
        for index, button in enumerate(self._buttons):
            button.status = statuses[index] if index < len(statuses) else TabStatus()
            button.updateGeometry()
            button.update()
        self._row.layout_.activate()
        self._refresh()

    def status(self, index: int) -> TabStatus:
        return self._buttons[index].status

    @property
    def current(self) -> int:
        return self._current

    def set_current(self, index: int, notify: bool = True) -> None:
        if not self._buttons:
            return
        index = max(0, min(index, len(self._buttons) - 1))
        changed = index != self._current
        self._current = index
        self._refresh()
        if notify and changed:
            self.changed.emit(index)

    def indicator_rect(self) -> QRectF:
        """Seçili zeminin şu anki yeri (sekme sırasının koordinatlarında)."""
        return QRectF(self._row.indicator)

    # --- seçili zemin -----------------------------------------------------

    def _refresh(self) -> None:
        for index, button in enumerate(self._buttons):
            button.selected = index == self._current
            button.update()
        QTimer.singleShot(0, self, self._place_indicator)

    def _target(self) -> QRectF:
        if not self._buttons:
            return QRectF()
        g = QRectF(self._buttons[self._current].geometry())
        return g.adjusted(INDICATOR_INSET, INDICATOR_MARGIN, -INDICATOR_INSET, -INDICATOR_MARGIN)

    def _set_indicator(self, rect: QRectF) -> None:
        self._row.indicator = rect
        self._row.update()

    def _place_indicator(self) -> None:
        hedef = self._target()
        if hedef.isEmpty():
            return
        if not self._placed or self._row.indicator.isEmpty() or not self.isVisible():
            self._placed = self.isVisible()
            motion.stop(self, "indicator")
            self._set_indicator(hedef)
            return
        if hedef == self._row.indicator:
            return
        motion.animate(self, "indicator", QRectF(self._row.indicator), hedef, self._set_indicator,
                       "base", "settle")

    # --- olaylar ----------------------------------------------------------

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._placed = False
        QTimer.singleShot(0, self, self._place_indicator)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._placed = False
        QTimer.singleShot(0, self, self._place_indicator)

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        paint_hairline(self, "bottom")
