"""Genel arama kutusu (`Ctrl+K`): ekranın üst ortasında yüzen kutu.

macOS'teki Spotlight gibi: arka plan kararıyor, kutu ortada; yazdıkça
altında öneriler çıkıyor. Ok tuşlarıyla seçilip Enter'la ya da tıklanarak
gidiliyor; Esc ya da kutunun dışına tıklamak kapatıyor. Boşken ekranlar ve
"Kaldığın yerden devam et" öneriliyor.

Arama bu kutunun işi değil (`app/core/search.py`); kutu dizini ana
pencereden alıyor (`set_provider`) ve yalnızca gösteriyor. Kilitli bir
bölüme götüren sonuç soluk ve "Kilitli" diye çiziliyor, basılınca bir
şey olmuyor: açılmayan bir yere göndermek kafa karıştırıyordu.

Satırlar bir çizim yardımcısıyla (`_ResultDelegate`) çiziliyor: simge, ad,
altında yer ya da metnin eşleşen parçası, sağda türü. Adın aranan kısmı
altın ve kalın.

Alanın altında tür çipleri (Tümü, Bölüm, Alıştırma, Terim, Not, Ekran) ve
yanlarında kaç sonuç olduğu; sonucu olmayan çip gizli. Tab ve Shift+Tab
çipler arasında dolaşıyor. "Tümü" en iyi 8 sonucu, bir tür ise o türün
50 sonucuna kadarını kaydırılabilir listede gösteriyor.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Property, QElapsedTimer, QEvent, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QVBoxLayout,
    QWidget,
)

from ..core.language import LanguageManager
from ..core.search import SearchItem, SearchResult, fold, search
from ..resources.icons import icon
from ..resources.theme.tokens import PALETTES, SPACING
from ..widgets.effects import apply_shadow, refresh_shadow
from ..widgets import motion
from ..widgets.empty_state import EmptyState
from ..widgets.pop_effect import pop_in, pop_out
from ..widgets.terminal_view import UnderlineTabs
from ..resources.logos import logo_key, logo_pixmap
from ..resources.theme.motion import out_cubic, spring

# Sonuçların sırayla gelişi: iki satır arası (ms) ve bir satırın süresi.
ROW_STAGGER = 20
ROW_ENTER = 420

CARD_WIDTH = 620
ROW_HEIGHT = 48
MAX_ROWS = 8
# Kutunun tepesi pencere yüksekliğinin bu oranında.
TOP_RATIO = 0.14
DIM_ALPHA = 110

KIND_ICONS = {
    "section": "book",
    "lesson": "file-text",
    "course_note": "clipboard",
    "exercise": "code",
    "note": "notebook",
    "screen": "chevron-right",
    "command": "zap",
    "term": "book-open",
}

# Tür çipleri: anahtar ve kapsadığı sonuç türleri (`None`: hepsi).
FILTERS: tuple[tuple[str, frozenset[str] | None], ...] = (
    ("all", None),
    ("section", frozenset({"section", "lesson", "course_note", "track"})),
    ("exercise", frozenset({"exercise"})),
    ("term", frozenset({"term"})),
    ("note", frozenset({"note"})),
    ("screen", frozenset({"screen", "command"})),
)
# "Tümü" dışındaki bir türde gösterilen en çok sonuç.
FILTER_LIMIT = 50
ALL_LIMIT = 8

ROLE_RESULT = Qt.ItemDataRole.UserRole


def match_spans(title: str, query: str) -> list[tuple[int, int]]:
    """Adda aranan kelimelerin geçtiği yerler (başlangıç, bitiş), birleşik.

    Katlama harf başına olduğu için katlanmış adın yerleri asıl adda da
    geçerli; uzunluk değişmişse (beklenmez) vurgu yapılmıyor.
    """
    katli = fold(title)
    if len(katli) != len(title):
        return []
    yerler: list[tuple[int, int]] = []
    for kelime in fold(query).split():
        bas = katli.find(kelime)
        while bas >= 0:
            yerler.append((bas, bas + len(kelime)))
            bas = katli.find(kelime, bas + len(kelime))
    birlesik: list[tuple[int, int]] = []
    for bas, son in sorted(yerler):
        if birlesik and bas <= birlesik[-1][1]:
            birlesik[-1] = (birlesik[-1][0], max(birlesik[-1][1], son))
        else:
            birlesik.append((bas, son))
    return birlesik


class _ResultDelegate(QStyledItemDelegate):
    """Bir sonuç satırı: simge, ad, ikinci satır, sağda tür."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.palette = PALETTES["light"]
        self.kind_labels: dict[str, str] = {}
        self.locked_text = ""
        self.query = ""
        self.catalog = None
        # Sıralı giriş saati (ms); `None` ise satırlar yerinde.
        self.enter_clock: QElapsedTimer | None = None

    def sizeHint(self, option, index) -> QSize:  # noqa: N802
        return QSize(option.rect.width(), ROW_HEIGHT)

    def paint(self, painter: QPainter, option, index) -> None:
        sonuc, kilitli = index.data(ROLE_RESULT)
        p = self.palette
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = option.rect.adjusted(8, 0, -8, 0)
        secili = bool(option.state & QStyle.StateFlag.State_Selected)
        # Sıralı giriş: satır 8 px aşağıdan ve saydamdan gelir (ui-taslak C13).
        if self.enter_clock is not None:
            gecen = self.enter_clock.elapsed() - min(index.row(), 7) * ROW_STAGGER
            k = max(0.0, min(1.0, gecen / ROW_ENTER))
            painter.setOpacity(out_cubic(k))
            painter.translate(0, 8 * (1 - spring(k)))
        # Seçili satırın zemini listede kayan katmanda çiziliyor (_ResultList).

        item: SearchItem = sonuc.item
        chapter = self.catalog.chapter(item.target.get("chapter", "")) if self.catalog and "chapter" in item.target else None
        if "logo" in item.target:
            painter.drawPixmap(rect.left() + 12, rect.center().y() - 15,
                               logo_pixmap(item.target["logo"], item.target["color"], 30))
        elif chapter is not None and not kilitli:
            # Bölüm sonucunda patikanın logosu (E2).
            painter.drawPixmap(rect.left() + 12, rect.center().y() - 15,
                               logo_pixmap(logo_key(chapter.icon, chapter.id), chapter.color, 30))
        else:
            simge = "lock" if kilitli else item.target.get("icon") or KIND_ICONS.get(item.kind, "search")
            renk = p["accent"] if secili and not kilitli else p["text_muted"]
            painter.drawPixmap(
                rect.left() + 17, rect.center().y() - 10, icon(simge, renk, 20).pixmap(20, 20)
            )

        tur = self.kind_labels.get(item.kind, "")
        kucuk = QFont(option.font)
        kucuk.setPixelSize(12)
        hap_font = QFont(option.font)
        hap_font.setPixelSize(11)
        hap_font.setWeight(QFont.Weight.Bold)
        painter.setFont(hap_font)
        hap_genislik = painter.fontMetrics().horizontalAdvance(tur) + 20 if tur else 0
        tur_genislik = hap_genislik + 12 if tur else 0

        x = rect.left() + 54
        genislik = rect.right() - x - tur_genislik - SPACING["sm"]

        baslik_font = QFont(option.font)
        baslik_font.setPixelSize(14)
        baslik_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(baslik_font)
        ust = QRect(x, rect.center().y() - 18, genislik, 19)
        baslik = painter.fontMetrics().elidedText(item.title, Qt.TextElideMode.ElideRight, genislik)
        yerler = [] if kilitli else match_spans(item.title, self.query)
        self._draw_title(painter, ust, baslik, yerler, QColor(p["text_muted"] if kilitli else p["text"]),
                         QColor(p["accent_text"]))

        ikinci = self.locked_text if kilitli else (sonuc.snippet or item.subtitle)
        painter.setFont(kucuk)
        painter.setPen(QColor(p["text_muted"]))
        alt = QRect(x, rect.center().y() + 1, genislik, 17)
        painter.drawText(
            alt,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            painter.fontMetrics().elidedText(ikinci, Qt.TextElideMode.ElideRight, genislik),
        )

        if tur:
            # Tür hapı (prototip `.chip`): ikincil zemin, soluk kalın yazı.
            hap = QRectF(rect.right() - 12 - hap_genislik, rect.center().y() - 11, hap_genislik, 22)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(p["surface_alt"]))
            painter.drawRoundedRect(hap, 11, 11)
            painter.setFont(hap_font)
            painter.setPen(QColor(p["text_muted"]))
            painter.drawText(hap, int(Qt.AlignmentFlag.AlignCenter), tur)
        painter.restore()

    @staticmethod
    def _draw_title(painter: QPainter, rect: QRect, text: str, spans: list[tuple[int, int]],
                    color: QColor, mark: QColor) -> None:
        """Adı parça parça çizer: aranan kısımlar altın ve kalın."""
        hiza = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        if not spans:
            painter.setPen(color)
            painter.drawText(rect, hiza, text)
            return
        duz = QFont(painter.font())
        kalin = QFont(duz)
        kalin.setWeight(QFont.Weight.Bold)
        parcalar: list[tuple[str, bool]] = []
        konum = 0
        for bas, son in spans:
            bas, son = min(bas, len(text)), min(son, len(text))
            if bas > konum:
                parcalar.append((text[konum:bas], False))
            if son > bas:
                parcalar.append((text[bas:son], True))
            konum = max(konum, son)
        if konum < len(text):
            parcalar.append((text[konum:], False))
        x = rect.left()
        for parca, vurgulu in parcalar:
            painter.setFont(kalin if vurgulu else duz)
            painter.setPen(mark if vurgulu else color)
            genislik = painter.fontMetrics().horizontalAdvance(parca)
            painter.drawText(QRect(x, rect.top(), max(0, rect.right() - x + 1), rect.height()), hiza, parca)
            x += genislik
        painter.setFont(duz)


class _ResultList(QListWidget):
    """Sonuç listesi: seçili satırın zemini satırlar arasında yayla kayar."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._sel = QRectF()
        self.palette_colors = PALETTES["light"]
        self.currentRowChanged.connect(self._follow)

    def _set_sel(self, r: QRectF) -> None:
        self._sel = r
        self.viewport().update()

    def _follow(self, row: int) -> None:
        item = self.item(row)
        if item is None:
            return
        hedef = self._row_rect(item)
        if self._sel.isEmpty():
            self._set_sel(hedef)
            return
        motion.animate(self, "sel", QRectF(self._sel), hedef, self._set_sel, "spring", "spring")

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # Vurgu liste son genişliğine gelmeden hesaplanınca satırın yarısında
        # kalıyordu; boyut değişince yerine oturuyor (kaymadan).
        item = self.currentItem()
        if item is not None:
            motion.stop(self, "sel")
            self._set_sel(self._row_rect(item))

    def _row_rect(self, item: QListWidgetItem) -> QRectF:
        # Genişlik listenin görünen alanından: liste ilk açılışta satırları
        # yeniden yerleştirmeden önce eski (geniş) satır genişliğini veriyordu
        # ve zemin kutunun sağından taşıyordu.
        satir = self.visualItemRect(item)
        return QRectF(8, satir.top(), self.viewport().width() - 16, satir.height())

    def reset_selection(self) -> None:
        motion.stop(self, "sel")
        self._sel = QRectF()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._sel.isEmpty():
            g = QPainter(self.viewport())
            g.setRenderHint(QPainter.RenderHint.Antialiasing)
            p = self.palette_colors
            g.setPen(QColor(p["accent"]).lighter(100))
            renk = QColor(p["accent"])
            renk.setAlphaF(0.30)
            g.setPen(renk)
            g.setBrush(QColor(p["accent_soft"]))
            g.drawRoundedRect(self._sel, 12, 12)
            g.end()
        super().paintEvent(event)


class SearchPalette(QWidget):
    """Pencerenin üstüne açılan arama katmanı."""

    # Seçilen sonucun `target` sözlüğü.
    activated = Signal(dict)

    def __init__(self, language: LanguageManager, parent: QWidget) -> None:
        super().__init__(parent)
        self._language = language
        self._mode = "light"
        self._provider: Callable[[], list[SearchItem]] | None = None
        self._is_locked: Callable[[dict], bool] = lambda _target: False
        self._items: list[SearchItem] = []
        # Seçili tür çipi ve şu an görünen çiplerin anahtarları.
        self._filter = "all"
        self._shown_filters: list[str] = ["all"]
        self.hide()

        self._card = QFrame(self)
        self._card.setProperty("role", "search-card")
        apply_shadow(self._card, self._mode, strong=True)

        column = QVBoxLayout(self._card)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)

        top = QWidget()
        top.setProperty("role", "bare")
        row = QHBoxLayout(top)
        row.setContentsMargins(18, 12, 16, 12)
        row.setSpacing(12)
        self._glass = QLabel()
        row.addWidget(self._glass)
        self._field = QLineEdit()
        self._field.setProperty("role", "search-field")
        self._field.textChanged.connect(self._update)
        self._field.installEventFilter(self)
        row.addWidget(self._field, 1)
        esc = QLabel("Esc")
        esc.setProperty("role", "kbd")
        row.addWidget(esc, 0, Qt.AlignmentFlag.AlignVCenter)
        column.addWidget(top)

        # Tür çipleri: alanın hizasında, altında ince çizgiyle.
        cipler = QWidget()
        cipler.setProperty("role", "bare")
        cip_satiri = QHBoxLayout(cipler)
        cip_satiri.setContentsMargins(52, 0, 16, 0)
        cip_satiri.setSpacing(0)
        self._tabs = UnderlineTabs(pad=0, gap=18)
        self._tabs.changed.connect(self._pick_filter)
        cip_satiri.addWidget(self._tabs)
        cip_satiri.addStretch(1)
        column.addWidget(cipler)

        self._rule = QFrame()
        self._rule.setProperty("role", "divider")
        self._rule.setFixedHeight(1)
        column.addWidget(self._rule)

        self._list = _ResultList()
        self._list.setProperty("role", "search-results")
        self._delegate = _ResultDelegate(self._list)
        self._list.setItemDelegate(self._delegate)
        self._list.setUniformItemSizes(True)
        self._list.setMouseTracking(True)
        self._list.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.itemClicked.connect(self._activate_item)
        # Fare hangi satırdaysa seçim oraya kayar (prototip `onmouseenter`).
        self._list.entered.connect(lambda index: self._list.setCurrentRow(index.row()))
        column.addWidget(self._list)

        # Sonuç yoksa boş durum kartı (B10).
        self._empty = EmptyState()
        self._empty.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], SPACING["md"])
        column.addWidget(self._empty)
        self._dim = 0.0
        self._rise = 0.0
        self._closing = False
        self._enter_timer = QTimer(self)
        self._enter_timer.setInterval(16)
        self._enter_timer.timeout.connect(self._tick_enter)

        # Alt şerit (prototip `.foot`): tuş kutucukları ve ne yaptıkları.
        self._hint = QFrame()
        self._hint.setProperty("role", "search-hint")
        alt = QHBoxLayout(self._hint)
        alt.setContentsMargins(16, 9, 16, 9)
        alt.setSpacing(4)
        self._hint_labels: list[QLabel] = []
        for tuslar in (("↑", "↓"), ("Enter",), ("Tab",), ("Esc",)):
            for tus in tuslar:
                k = QLabel(tus)
                k.setProperty("role", "kbd")
                alt.addWidget(k)
            yazi = QLabel()
            yazi.setProperty("role", "search-hint-text")
            alt.addWidget(yazi)
            alt.addSpacing(12)
            self._hint_labels.append(yazi)
        alt.addStretch(1)
        column.addWidget(self._hint)

        self.retranslate()
        self.set_mode(self._mode)

    # --- dışarıdan --------------------------------------------------------

    def set_provider(
        self, provider: Callable[[], list[SearchItem]], is_locked: Callable[[dict], bool]
    ) -> None:
        """Dizini veren fonksiyon ve bir sonucun kilitli olup olmadığını söyleyen."""
        self._provider = provider
        self._is_locked = is_locked

    def open(self) -> None:
        """Kutuyu açar; dizin her açılışta tazeleniyor (notlar değişmiş olabilir)."""
        self._items = self._provider() if self._provider else []
        parent = self.parentWidget()
        if parent is not None:
            self.setGeometry(parent.rect())
        self._field.blockSignals(True)
        self._field.clear()
        self._field.blockSignals(False)
        self._closing = False
        self._filter = "all"
        self._update()
        self.show()
        self.raise_()
        self._field.setFocus()
        # Arka plan kararır; kutu saydamlıktan belirir, %96'dan büyür ve
        # 10 px aşağıdan yayla yerine oturur (prototip `.palette.on`).
        self._rise = 0.0
        self._place()
        motion.animate_property(self, "dim", 1.0, "short", "out", start=0.0)
        pop_in(self._card)

    def close_palette(self) -> None:
        if not self.isVisible() or self._closing:
            return
        self._closing = True
        pop_out(self._card)
        motion.animate_property(self, "dim", 0.0, "short", "in", on_done=self._finish_close)

    def _finish_close(self) -> None:
        self._closing = False
        self._enter_timer.stop()
        self.hide()

    def _get_dim(self) -> float:
        return self._dim

    def _set_dim(self, v: float) -> None:
        self._dim = v
        self.update()

    dim = Property(float, _get_dim, _set_dim)

    def _get_rise(self) -> float:
        return self._rise

    def _set_rise(self, v: float) -> None:
        self._rise = v
        self._place()

    rise = Property(float, _get_rise, _set_rise)

    def _tick_enter(self) -> None:
        self._list.viewport().update()
        clock = self._delegate.enter_clock
        if clock is None or clock.elapsed() > ROW_ENTER + 8 * ROW_STAGGER:
            self._delegate.enter_clock = None
            self._enter_timer.stop()
            self._list.viewport().update()

    def toggle(self) -> None:
        if self.isVisible():
            self.close_palette()
        else:
            self.open()

    # --- iç işler ---------------------------------------------------------

    def _update(self) -> None:
        sorgu = self._field.text()
        if sorgu.strip():
            hepsi = search(sorgu, self._items, limit=len(self._items))
        else:
            hepsi = [SearchResult(item, 0) for item in self._items]
        self._delegate.query = sorgu if sorgu.strip() else ""

        sayilar = {
            anahtar: len(hepsi) if turler is None else sum(1 for s in hepsi if s.item.kind in turler)
            for anahtar, turler in FILTERS
        }
        self._shown_filters = [anahtar for anahtar, _ in FILTERS if anahtar == "all" or sayilar[anahtar]]
        if self._filter not in self._shown_filters:
            self._filter = "all"
        self._show_tabs(sayilar)

        turler = dict(FILTERS)[self._filter]
        if turler is not None:
            sonuclar = [s for s in hepsi if s.item.kind in turler][:FILTER_LIMIT]
        elif sorgu.strip():
            sonuclar = hepsi[:ALL_LIMIT]
        else:
            # Boşken prototipteki gibi: patikalar, ekranlar, en fazla 8 satır.
            sonuclar = [s for s in hepsi if s.item.kind in ("track", "screen")][:ALL_LIMIT]

        self._list.clear()
        self._list.reset_selection()
        if motion.enabled():
            saat = QElapsedTimer()
            saat.start()
            self._delegate.enter_clock = saat
            self._enter_timer.start()
        for sonuc in sonuclar:
            satir = QListWidgetItem()
            satir.setData(ROLE_RESULT, (sonuc, self._is_locked(sonuc.item.target)))
            self._list.addItem(satir)

        bos = not sonuclar
        self._list.setVisible(not bos)
        self._rule.setVisible(True)
        self._empty.setVisible(bos)
        if bos:
            renk = PALETTES.get(self._mode, PALETTES["light"])["accent"]
            self._empty.set_content("search", renk, self._language.t("search.empty_title"),
                                    self._language.t("search.empty", query=sorgu.strip()))
        else:
            self._list.setCurrentRow(0)
            self._list.setFixedHeight(min(len(sonuclar), MAX_ROWS) * ROW_HEIGHT + SPACING["sm"])
        self._place()

    def _show_tabs(self, counts: dict[str, int]) -> None:
        t = self._language.t
        # Sayılar yalnızca bir şey aranınca: boşken dizinin büyüklüğü bir şey söylemiyor.
        sayili = bool(self._field.text().strip())

        def ek(anahtar: str) -> str:
            if not sayili:
                return ""
            return f"{FILTER_LIMIT}+" if counts[anahtar] > FILTER_LIMIT else str(counts[anahtar])

        self._tabs.set_items([(t(f"search.filter.{anahtar}"), ek(anahtar)) for anahtar in self._shown_filters])
        self._tabs.set_current(self._shown_filters.index(self._filter), notify=False)

    def _pick_filter(self, index: int) -> None:
        if 0 <= index < len(self._shown_filters):
            self._filter = self._shown_filters[index]
            self._update()
            self._field.setFocus()

    def _cycle_filter(self, step: int) -> None:
        sira = (self._shown_filters.index(self._filter) + step) % len(self._shown_filters)
        self._pick_filter(sira)

    def _place(self) -> None:
        genislik = min(CARD_WIDTH, self.width() - SPACING["xxl"] * 2)
        self._card.setFixedWidth(max(genislik, 320))
        self._card.adjustSize()
        x = (self.width() - self._card.width()) // 2
        y = int(self.height() * TOP_RATIO + getattr(self, "_rise", 0.0))
        self._card.move(x, y)

    def _move(self, delta: int) -> None:
        if not self._list.isVisible() or self._list.count() == 0:
            return
        row = (self._list.currentRow() + delta) % self._list.count()
        self._list.setCurrentRow(row)

    def _activate_item(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        sonuc, kilitli = item.data(ROLE_RESULT)
        if kilitli:
            return
        self.close_palette()
        self.activated.emit(sonuc.item.target)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._field and event.type() == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Down:
                self._move(1)
                return True
            if key == Qt.Key.Key_Up:
                self._move(-1)
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self._activate_item(self._list.currentItem())
                return True
            if key == Qt.Key.Key_Escape:
                self.close_palette()
                return True
            if key == Qt.Key.Key_Tab:
                self._cycle_filter(1)
                return True
            if key == Qt.Key.Key_Backtab:
                self._cycle_filter(-1)
                return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        # Kutunun dışına tıklamak kapatıyor.
        if not self._card.geometry().contains(event.position().toPoint()):
            self.close_palette()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, int(DIM_ALPHA * self._dim)))
        painter.end()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    # --- tema ve dil ------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        palette = PALETTES.get(mode, PALETTES["light"])
        self._delegate.palette = palette
        self._list.palette_colors = palette
        renk = palette["accent_mark"]
        self._glass.setPixmap(icon("search", renk, 22).pixmap(22, 22))
        self._tabs.set_colors(palette["text"], palette["text_muted"], palette["text_subtle"])
        refresh_shadow(self._card, mode, strong=True)
        self._list.viewport().update()

    def retranslate(self) -> None:
        t = self._language.t
        self._field.setPlaceholderText(t("search.placeholder"))
        for yazi, anahtar in zip(self._hint_labels, ("search.hint_select", "search.hint_open", "search.hint_filter",
                                                       "search.hint_close")):
            yazi.setText(t(anahtar))
        self._delegate.kind_labels = {
            kind: t(f"search.kind.{kind}")
            for kind in ("section", "lesson", "course_note", "exercise", "note", "screen", "track", "command", "term")
        }
        self._delegate.locked_text = t("search.locked")
        if self.isVisible():
            self._update()
