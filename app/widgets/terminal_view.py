"""Alıştırmanın çıktı paneli: Çıktı · Hedefler · (Adım adım) sekmeleri.

Önce kod çalıştırılınca editörün altında bir sonuç paneli açılıyordu:
özet satırı, kontrol satırları, grafik ve ayrı bir çıktı kutusu. Beklenen ile
gelen çıktı `repr` ile tek satıra sıkıştırıldığı için çok satırlı tablolar
okunmuyordu (`'   a  b\\n0  1  2\\n…'`). Alican yerine her zaman duran bir
terminal istedi; yeni tasarımda (taslak §10) o terminal panelin "Çıktı"
sekmesi.

Çıktı sekmesi: açılışta `Odyssey v… · Python` karşılaması, her çalıştırmada
`❯ python cozum.py`, programın çıktısı (hatalar kırmızı) ve altında sonuç.
Yazı eş aralıklı ve satırlar kaydırılmıyor; tablolar hizalı kalıyor, uzunsa
yatay kayıyor.

Hedefler sekmesi (yeni): alıştırmanın denetimleri çalıştırmadan önce ○
listesi, çalıştırınca ✓ ya da ✕; ✕'nin yanında neden. Git ve Komut Satırı
terminalindeki hedef listesi de aynı bileşeni kullanıyor (`GoalsList`).

Panel iki temada da koyu (prototip `.cikis`): renkler koyu paletin
rollerinden. Sahte pencere ışıkları kalktı (taslak §1 iz 8).
"""

from __future__ import annotations

import html

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import text_scale
from ..resources.theme.tokens import FONTS, PALETTES, TERMINAL, mix


def _panel_colors() -> dict[str, str]:
    """Panelin renkleri: koyu paletten, temadan bağımsız.

    Prototip `.cikis` koyu zeminin yüzeyini zemine yarı yarıya yaklaştırıyor
    (#161615) ve çizgiyi bir basamak koyulaştırıyor; burada aynı oranlar
    koyu paletin kendi rollerinden üretiliyor.
    """
    d = PALETTES["dark"]
    return {
        "bg": mix(d["bg"], d["surface"], 0.5),
        "border": mix(d["border"], d["bg"], 0.3),
        "text": d["text"],
        "title": d["text_muted"],
        "dim": d["text_subtle"],
        "prompt": d["accent_text"],
        "accent": d["accent_text"],
        # Geçti / geçmedi: yeşil ve kırmızı (altın ve mercan sonucu okutmuyordu).
        "ok": TERMINAL["ok"],
        "on_ok": d["on_accent"],
        "fail": TERMINAL["fail"],
        "on_fail": d["text"],
        "warn": d["accent_text"],
        "cyan": d["now"],
        "bold": d["text"],
        "ring": d["border_strong"],
        "hover": d["surface_alt"],
        "goals_bg": d["surface"],
        "selection": d["surface_3"],
        "input_selection": d["surface_alt"],
        "button_border": d["border_strong"],
        "button_hover": d["surface_alt"],
    }


COLORS = _panel_colors()

# Yazı boyu ayarı "normal"ken terminal metni (px); ayar bununla çarpılıyor.
BASE_TEXT_PX = 13

# Bir çalıştırmanın çıktısı en fazla bu kadar satır gösteriliyor; kalanı
# "… n satır daha" diye özetleniyor. Terminal sonsuz uzamasın.
MAX_OUTPUT_LINES = 400

# Sekme çubuğu (prototip `.cikis-cubuk`, `.alt-sekme`).
TAB_HEIGHT = 40
TAB_FONT_PX = 14
TAB_WEIGHT = 550

# Hedef işareti (prototip `.hedef .isaret`).
MARK = 16
# Hedef listesi içeriği kadar uzar; daha fazlası kendi içinde kayar.
GOALS_MAX_HEIGHT = 220


def _esc(text: str) -> str:
    return html.escape(text, quote=False)


def line(text: str, color: str = "text", bold: bool = False, indent: int = 0) -> str:
    """Tek bir terminal satırı (HTML)."""
    agirlik = "font-weight:700;" if bold else ""
    bosluk = "&nbsp;" * indent
    return (
        f'<div style="color:{COLORS[color]};{agirlik}white-space:pre;">'
        f"{bosluk}{_esc(text) if text else '&nbsp;'}</div>"
    )


def block(text: str, color: str = "text", indent: int = 0) -> str:
    """Çok satırlı metin; satır satır, hizası korunarak."""
    satirlar = text.splitlines() or [""]
    fazla = len(satirlar) - MAX_OUTPUT_LINES
    if fazla > 0:
        satirlar = satirlar[:MAX_OUTPUT_LINES]
    parcalar = [line(s, color, indent=indent) for s in satirlar]
    if fazla > 0:
        parcalar.append(line(f"… +{fazla}", "dim", indent=indent))
    return "".join(parcalar)


# --- alt çizgili sekmeler ----------------------------------------------------


class UnderlineTabs(QWidget):
    """Alt çizgili sekme şeridi (prototip `.alt-sekme`, `.cikis-cubuk .s`).

    Seçili sekmenin yazısı metin renginde ve altında 2 px çizgi; ötekiler
    ikincil renkte. Her sekmenin yanında soluk bir ek olabilir ("2/3").
    Kendisi çiziyor: aynı şerit hem sayfa zemininde (yönerge) hem her zaman
    koyu çıktı panelinde duruyor, renkleri dışarıdan veriliyor.
    """

    changed = Signal(int)

    def __init__(self, pad: int = 0, gap: int = 18, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items: list[tuple[str, str]] = []
        self._rects: list[QRectF] = []
        self._current = 0
        self._hover = -1
        self._pad = pad
        self._gap = gap
        self._colors = {"text": COLORS["text"], "muted": COLORS["title"], "subtle": COLORS["dim"]}
        font = QFont(self.font())
        font.setFamily(FONTS["ui"].split(",")[0].strip().strip('"'))
        font.setPixelSize(TAB_FONT_PX)
        font.setWeight(QFont.Weight(TAB_WEIGHT))
        self.setFont(font)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(TAB_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def set_colors(self, text: str, muted: str, subtle: str) -> None:
        self._colors = {"text": text, "muted": muted, "subtle": subtle}
        self.update()

    def set_items(self, items: list[tuple[str, str]]) -> None:
        """Sekmeler: (ad, soluk ek)."""
        self._items = list(items)
        self._current = min(self._current, max(0, len(self._items) - 1))
        self._layout()

    @property
    def current(self) -> int:
        return self._current

    def set_current(self, index: int, notify: bool = True) -> None:
        if not 0 <= index < len(self._items):
            return
        degisti = index != self._current
        self._current = index
        self.update()
        if degisti and notify:
            self.changed.emit(index)

    def _parts_width(self, label: str, suffix: str) -> int:
        olcu = QFontMetrics(self.font())
        genislik = olcu.horizontalAdvance(label)
        if suffix:
            genislik += 4 + olcu.horizontalAdvance(suffix)
        return genislik

    def _layout(self) -> None:
        self._rects = []
        x = 0.0
        for label, suffix in self._items:
            genislik = self._parts_width(label, suffix) + 2 * self._pad
            self._rects.append(QRectF(x, 0, genislik, TAB_HEIGHT))
            x += genislik + self._gap
        self.setFixedWidth(max(0, int(x - self._gap)) if self._items else 0)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.width(), TAB_HEIGHT)

    def _index_at(self, pos) -> int:
        for index, rect in enumerate(self._rects):
            if rect.contains(pos):
                return index
        return -1

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        index = self._index_at(event.position())
        if index != self._hover:
            self._hover = index
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position())
            if index >= 0:
                self.set_current(index)

    def paintEvent(self, event) -> None:  # noqa: N802
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.setFont(self.font())
        olcu = QFontMetrics(self.font())
        for index, ((label, suffix), rect) in enumerate(zip(self._items, self._rects)):
            secili = index == self._current
            renk = self._colors["text"] if secili or index == self._hover else self._colors["muted"]
            x = rect.left() + self._pad
            g.setPen(QColor(renk))
            g.drawText(QRectF(x, 0, rect.width(), TAB_HEIGHT),
                       Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label)
            if suffix:
                x += olcu.horizontalAdvance(label) + 4
                g.setPen(QColor(self._colors["subtle"]))
                g.drawText(QRectF(x, 0, rect.width(), TAB_HEIGHT),
                           Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, suffix)
            if secili:
                g.setPen(Qt.PenStyle.NoPen)
                g.setBrush(QColor(self._colors["text"]))
                g.drawRect(QRectF(rect.left() + self._pad, TAB_HEIGHT - 2, rect.width() - 2 * self._pad, 2))
        g.end()


# --- hedefler ----------------------------------------------------------------


class GoalMark(QWidget):
    """Hedefin durum işareti: tuttu (altın dolu + tik), tutmadı (kırmızı + ✕),
    bekliyor (ince halka). Durum belirteciyle aynı biçim dili (taslak §2.4)."""

    def __init__(self, state: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._state = state
        self.setFixedSize(MARK, MARK)

    def paintEvent(self, event) -> None:  # noqa: N802
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        daire = QRectF(0.75, 0.75, MARK - 1.5, MARK - 1.5)
        if self._state == "pending":
            g.setPen(QPen(QColor(COLORS["ring"]), 1.5))
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.drawEllipse(daire)
            return
        dolu = self._state == "done"
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(COLORS["ok" if dolu else "fail"]))
        g.drawEllipse(QRectF(0, 0, MARK, MARK))
        kalem = QPen(QColor(COLORS["on_ok" if dolu else "on_fail"]), 1.8,
                     Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        g.setPen(kalem)
        if dolu:
            g.drawPolyline([QPointF(4.6, 8.2), QPointF(7.0, 10.6), QPointF(11.6, 5.6)])
        else:
            g.drawLine(QPointF(5.5, 5.5), QPointF(10.5, 10.5))
            g.drawLine(QPointF(10.5, 5.5), QPointF(5.5, 10.5))


class _GoalRow(QWidget):
    clicked = Signal()

    def __init__(self, text: str, state: str, reason: str, px: int) -> None:
        super().__init__()
        self._clickable = state == "fail"
        satir = QHBoxLayout(self)
        satir.setContentsMargins(0, 6, 0, 6)
        satir.setSpacing(10)
        satir.addWidget(GoalMark(state), 0, Qt.AlignmentFlag.AlignTop)
        etiket = QLabel()
        etiket.setWordWrap(True)
        etiket.setTextFormat(Qt.TextFormat.RichText)
        etiket.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        renk = COLORS["fail"] if state == "fail" else COLORS["text"]
        metin = f"<span style='color:{renk};'>{_esc(text)}</span>"
        if reason:
            metin += f" <span style='color:{COLORS['dim']};'>— {_esc(reason)}</span>"
        etiket.setText(metin)
        etiket.setStyleSheet(f"background:transparent; font-size:{px}px;")
        satir.addWidget(etiket, 1)
        if self._clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._clickable and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()


class GoalsList(QScrollArea):
    """Özet satırı ve hedefler (prototip `.ozet-sat`, `.hedef`).

    `set_goals(özet, [(metin, durum, neden)])`; durum "done" / "fail" /
    "pending". Tutmayan hedefe tıklanınca `clicked(sıra)`.
    """

    clicked = Signal(int)

    def __init__(self, padding: tuple[int, int, int, int] = (16, 12, 16, 12),
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        icerik = QWidget()
        icerik.setObjectName("goals")
        icerik.setStyleSheet("QWidget#goals { background: transparent; }")
        self._layout = QVBoxLayout(icerik)
        self._layout.setContentsMargins(*padding)
        self._layout.setSpacing(0)
        self._summary = QLabel()
        self._summary.setWordWrap(True)
        self._layout.addWidget(self._summary)
        self._layout.addSpacing(6)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(0)
        self._layout.addLayout(self._rows)
        self._layout.addStretch(1)
        self.setWidget(icerik)
        self.viewport().setStyleSheet("background: transparent;")
        self._goals: list[tuple[str, str, str]] = []
        self._summary_text = ""
        self._px = 14
        text_scale.listen(self.apply_text_scale)

    def apply_text_scale(self, scale: float) -> None:
        self._px = round(14 * scale)
        self._summary.setStyleSheet(
            f"background:transparent; color:{COLORS['text']}; font-size:{self._px}px; font-weight:600;")
        if self._goals:
            self._rebuild()

    def sizeHint(self) -> QSize:  # noqa: N802
        # İçeriği kadar (Git terminalinde ekranın üstünde); çok hedefte kayar.
        yukseklik = min(self.widget().sizeHint().height(), GOALS_MAX_HEIGHT)
        return QSize(super().sizeHint().width(), yukseklik)

    def set_goals(self, summary: str, goals: list[tuple[str, str, str]]) -> None:
        self._summary_text = summary
        self._goals = list(goals)
        self._rebuild()

    def goals(self) -> list[tuple[str, str, str]]:
        return list(self._goals)

    def summary(self) -> str:
        return self._summary_text

    def _rebuild(self) -> None:
        self._summary.setText(self._summary_text)
        self._summary.setVisible(bool(self._summary_text))
        while self._rows.count():
            oge = self._rows.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
        for index, (text, state, reason) in enumerate(self._goals):
            satir = _GoalRow(text, state, reason, self._px)
            satir.clicked.connect(lambda i=index: self.clicked.emit(i))
            self._rows.addWidget(satir)
        self.updateGeometry()


# --- terminal ----------------------------------------------------------------


class TerminalView(QTextEdit):
    """Salt okunur terminal alanı (prototip `.cikis-ic`)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self._blocks: list[str] = []
        self._pending = ""
        self._command = ""
        self._welcome = ""
        self._text_px = BASE_TEXT_PX
        text_scale.listen(self.apply_text_scale)

    def apply_text_scale(self, scale: float) -> None:
        """Yazı boyu ayarı: terminalin metni."""
        self._text_px = round(BASE_TEXT_PX * scale)
        self.setStyleSheet(
            f"QTextEdit {{ background:transparent; color:{COLORS['text']}; border:none;"
            f" border-radius:0; padding:8px 12px; font-family:{FONTS['mono']};"
            f" font-size:{self._text_px}px; selection-background-color:{COLORS['selection']}; }}"
        )

    def text_pixel_size(self) -> int:
        return self._text_px

    def set_welcome(self, html_lines: str) -> None:
        """Temizlendiğinde gösterilen karşılama (sürüm, ne yapılacağı)."""
        self._welcome = html_lines
        if not self._blocks and not self._pending:
            self._render()

    def clear(self) -> None:  # noqa: D102 (QTextEdit.clear'ı geçersiz kılıyor)
        self._blocks = []
        self._pending = ""
        self._render()

    def begin(self, command_html: str, running_html: str) -> None:
        """Çalıştırma başladı: komut satırı ve geçici "çalışıyor…" satırı."""
        self._pending = command_html + running_html
        self._command = command_html
        self._render()

    def finish(self, body_html: str) -> None:
        """Çalıştırma bitti: geçici satır yerini sonuca bırakıyor."""
        self._blocks.append(self._command + body_html)
        self._pending = ""
        self._render()

    def plain_text(self) -> str:
        return self.toPlainText()

    def _render(self) -> None:
        parcalar = [self._welcome] + self._blocks + ([self._pending] if self._pending else [])
        ara = line("")
        self.setHtml(ara.join(p for p in parcalar if p))
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.horizontalScrollBar().setValue(0)


# --- panel -------------------------------------------------------------------


class OutputPanel(QFrame):
    """Sekmeli çıktı paneli (prototip `.cikis`).

    Sayfalar anahtarla: "output" (terminal), "goals" (hedefler) ve sonradan
    eklenen "trace" (adım adım). Sekme çubuğunun sağına eylemler eklenir
    (Çalıştır). "Temizle" yalnızca Çıktı sekmesinde.
    """

    page_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("outputPanel")
        self.setStyleSheet(
            f"QFrame#outputPanel {{ background:{COLORS['bg']}; border:none;"
            f" border-top:1px solid {COLORS['border']}; border-radius:0; }}"
        )
        self._labels: dict[str, str] = {}
        self._suffixes: dict[str, str] = {}
        self._keys: list[str] = []
        self._hidden: set[str] = set()
        self._pages: dict[str, QWidget] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("outputBar")
        bar.setFixedHeight(TAB_HEIGHT)
        bar.setStyleSheet(
            f"QFrame#outputBar {{ background:transparent; border:none;"
            f" border-bottom:1px solid {COLORS['border']}; border-radius:0; }}"
        )
        self._bar = QHBoxLayout(bar)
        self._bar.setContentsMargins(6, 0, 12, 0)
        self._bar.setSpacing(4)
        self.tabs = UnderlineTabs(pad=10, gap=4)
        self.tabs.changed.connect(self._on_tab)
        self._bar.addWidget(self.tabs, 0, Qt.AlignmentFlag.AlignBottom)
        self._bar.addStretch(1)
        self.clear_button = QPushButton()
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.setStyleSheet(
            f"QPushButton {{ background:transparent; color:{COLORS['title']}; border:none;"
            f" border-radius:6px; padding:4px 8px; font-size:12.5px; font-weight:550; min-height:0px; }}"
            f"QPushButton:hover {{ background:{COLORS['hover']}; color:{COLORS['text']}; }}"
        )
        self._bar.addWidget(self.clear_button)
        layout.addWidget(bar)

        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background: transparent;")
        layout.addWidget(self._stack, 1)

        self.terminal = TerminalView()
        self.clear_button.clicked.connect(self.terminal.clear)
        self.goals = GoalsList()
        self.add_page("output", self.terminal)
        self.add_page("goals", self.goals)

    def add_action(self, widget: QWidget) -> None:
        """Sekme çubuğunun en sağına bir eylem (Çalıştır)."""
        self._bar.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)

    def add_page(self, key: str, widget: QWidget, hidden: bool = False) -> None:
        self._pages[key] = widget
        self._keys.append(key)
        if hidden:
            self._hidden.add(key)
        self._stack.addWidget(widget)
        self._sync_tabs()

    def set_label(self, key: str, label: str, suffix: str = "") -> None:
        self._labels[key] = label
        self._suffixes[key] = suffix
        self._sync_tabs()

    def set_page_visible(self, key: str, visible: bool) -> None:
        if visible:
            self._hidden.discard(key)
        else:
            self._hidden.add(key)
            if self.current_page == key:
                self.show_page("output")
        self._sync_tabs()

    @property
    def current_page(self) -> str:
        widget = self._stack.currentWidget()
        return next((k for k, w in self._pages.items() if w is widget), "output")

    def show_page(self, key: str) -> None:
        if key not in self._pages or key in self._hidden:
            return
        onceki = self.current_page
        self._stack.setCurrentWidget(self._pages[key])
        self._sync_tabs()
        if key != onceki:
            self.page_changed.emit(key)

    def _visible_keys(self) -> list[str]:
        return [k for k in self._keys if k not in self._hidden]

    def _sync_tabs(self) -> None:
        anahtarlar = self._visible_keys()
        self.tabs.set_items([(self._labels.get(k, k), self._suffixes.get(k, "")) for k in anahtarlar])
        simdiki = self.current_page
        if simdiki in anahtarlar:
            self.tabs.set_current(anahtarlar.index(simdiki), notify=False)
        self.clear_button.setVisible(simdiki == "output")

    def _on_tab(self, index: int) -> None:
        anahtarlar = self._visible_keys()
        if 0 <= index < len(anahtarlar):
            self.show_page(anahtarlar[index])
