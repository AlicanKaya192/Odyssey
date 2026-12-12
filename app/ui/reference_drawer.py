"""Kopya kâğıdım: kişinin kendi başvuru kartı, her ekrandan.

Bölüm şeridindeki "Kopya kâğıdım", sadaktaki düğme ya da `Ctrl+R` ile sağdan
kayarak açılıyor; üst şeridin altında durur, onu örtmez. Kartta kişinin
dersten, ders notundan ya da alıştırma yönergesinden seçip sağ tıkla eklediği
parçalar duruyor (`DocumentView.card_requested`, kayıt `reference_cards`).
Üstte iki sekme: "Bu bölüm" (açık bölümün, bölüm dışındayken en son
açılanın parçaları) ve "Tümü"; yanlarında kaç parça olduğu. Arama seçili
sekmede. Her parçada bölümüne git, kopyala ve kaldır; altta parça sayısı ve
kartı Markdown ya da PDF olarak kaydetme.

Kart boşken çekmece kısa: üç adımlık ekleme kılavuzu ve bölümün başvuru
notuna bağlantı (12 Aralık, Alican: pencereler "daha işlevsel" olsun).

27 Ekim'e kadar çekmece bölümün ders notlarını ikinci kez gösteriyordu; kişi
onları kendi notu sanıp silmeye çalıştı (Alican). Şimdi kart boşken yalnızca
nasıl ekleneceği ve bölümün başvuru notuna bir bağlantı var; not, bölümün
Ders Notu sekmesinde açılıyor.

**Kip değil, dışarı tıklayınca kapanmıyor.** Asıl kullanımı alıştırma
yazarken karta bakmak: editöre tıklamak çekmeceyi kapatsaydı her bakışta
yeniden açmak gerekirdi. Kapatmak: çarpı, `Esc`, `Ctrl+R`, düğme.

**Pencerenin içinde bir katman** (kısayol paneli gibi), ayrı pencere değil.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import card_export, log
from ..core.catalog import Catalog
from ..core.language import LanguageManager
from ..core.progress import ProgressStore
from ..core.reference_notes import reference_note
from ..core.search import fold
from ..resources.icons import icon, pixmap
from ..resources.theme.tokens import PALETTES, SPACING
from ..widgets import motion, tips
from ..widgets.terminal_view import UnderlineTabs
from .header import HEADER_HEIGHT

# Genişlik: pencerenin en fazla bu oranı, en az / en çok bu kadar piksel.
WIDTH_SHARE = 0.42
MIN_WIDTH = 380
MAX_WIDTH = 480
# Pencere kenarlarıyla arası (bölümdeki not paneli gibi yüzen kart).
MARGIN = 12
# Üst şeridin altından başlıyor: şerit sabit, çekmece onu örtmüyor.
TOP = HEADER_HEIGHT + 14
# Kart boşken çekmecenin en az boyu.
EMPTY_MIN_HEIGHT = 260
# "Kopyalandı" işaretinin süresi (ms).
COPIED_MS = 1200

PAGE_LIST = 0
PAGE_EMPTY = 1

# Sekmeler.
TAB_HERE = "here"
TAB_ALL = "all"


class CardPiece(QFrame):
    """Karttaki tek parça: bölümün adı, metin ya da kod, kopyala ve kaldır."""

    removed = Signal(int)
    # Parçanın bölümüne git: (modül, bölüm).
    go_requested = Signal(str, str)

    def __init__(self, card: dict, where: str, language: LanguageManager, palette: dict,
                 show_go: bool = True) -> None:
        super().__init__()
        self.card = card
        self._language = language
        self._palette = palette
        self.setProperty("role", "ref-card")

        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(12, 8, 8, 12)
        duzen.setSpacing(6)

        ust = QHBoxLayout()
        ust.setSpacing(2)
        self.where = QLabel(where)
        self.where.setProperty("role", "drawer-sub")
        self.where.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        ust.addWidget(self.where, 1)
        self.go_button = self._small_button(
            lambda: self.go_requested.emit(self.card["chapter_id"], self.card["section_id"]))
        self.go_button.setVisible(show_go)
        self.copy_button = self._small_button(self._copy)
        self.remove_button = self._small_button(lambda: self.removed.emit(self.card["id"]))
        ust.addWidget(self.go_button)
        ust.addWidget(self.copy_button)
        ust.addWidget(self.remove_button)
        duzen.addLayout(ust)

        self.body = QLabel(card["body"])
        self.body.setProperty("role", "ref-code" if card["is_code"] else "ref-body")
        self.body.setTextFormat(Qt.TextFormat.PlainText)
        self.body.setWordWrap(True)
        self.body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        # Uzun kod satırı kartı genişletmesin; sığmayan kısım kırpılıyor.
        self.body.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        duzen.addWidget(self.body)

        self._copied = QTimer(self)
        self._copied.setSingleShot(True)
        self._copied.timeout.connect(self._paint_buttons)
        self._paint_buttons()

    def set_palette(self, palette: dict) -> None:
        self._palette = palette
        self._paint_buttons()

    def _small_button(self, slot) -> QPushButton:
        dugme = QPushButton()
        dugme.setProperty("variant", "round")
        dugme.setFixedSize(26, 26)
        dugme.setCursor(Qt.CursorShape.PointingHandCursor)
        dugme.clicked.connect(slot)
        return dugme

    def _copy(self) -> None:
        QApplication.clipboard().setText(self.card["body"])
        self._copied.start(COPIED_MS)
        self._paint_buttons()

    def _paint_buttons(self) -> None:
        p, t = self._palette, self._language.t
        kopyalandi = self._copied.isActive()
        self.copy_button.setIcon(icon("check" if kopyalandi else "clipboard",
                                      p["success"] if kopyalandi else p["text_muted"], 14))
        self.copy_button.setToolTip(t("reference.copied" if kopyalandi else "reference.copy"))
        self.remove_button.setIcon(icon("trash", p["text_muted"], 14))
        self.remove_button.setToolTip(t("reference.remove"))
        self.go_button.setIcon(icon("arrow-right", p["text_muted"], 14))
        self.go_button.setToolTip(t("reference.go"))


class ReferenceDrawer(QFrame):
    """Sağda yüzen başvuru kartı."""

    closed = Signal()
    # Boş karttaki bağlantı: (modül, bölüm, Ders Notu sekmesindeki sırası).
    note_requested = Signal(str, str, int)
    # Parçanın bölümüne git: (modül, bölüm).
    section_requested = Signal(str, str)

    def __init__(self, catalog: Catalog, store: ProgressStore, language: LanguageManager,
                 parent: QWidget) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._store = store
        self._language = language
        self._mode = "dark"
        self._key: tuple[str, str] | None = None
        self._cards: list[dict] = []
        self._pieces: list[CardPiece] = []
        self._tab = TAB_HERE
        self._bottom = 0
        self._slide = 1.0  # 0 = yerinde, 1 = pencerenin dışında
        self._closing = False

        self.setProperty("role", "note-panel")
        self.hide()

        dis = QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(0)

        ust = QFrame()
        ust.setProperty("role", "drawer-head")
        top = QHBoxLayout(ust)
        top.setContentsMargins(16, 12, 10, 12)
        top.setSpacing(8)
        self._head_icon = QLabel()
        self._head_icon.setFixedSize(18, 18)
        top.addWidget(self._head_icon)
        self._heading = QLabel()
        self._heading.setProperty("role", "drawer-title")
        top.addWidget(self._heading)
        self._where = QLabel()
        self._where.setProperty("role", "drawer-sub")
        self._where.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        top.addWidget(self._where, 1)
        self._close_button = QPushButton()
        self._close_button.setProperty("variant", "round")
        self._close_button.setFixedSize(28, 28)
        self._close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_button.clicked.connect(self.close_drawer)
        top.addWidget(self._close_button)
        dis.addWidget(ust)

        govde = QWidget()
        govde.setProperty("role", "bare")
        icerik = QVBoxLayout(govde)
        icerik.setContentsMargins(14, 12, 14, 10)
        icerik.setSpacing(SPACING["sm"])
        self._search = QLineEdit()
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(lambda _metin: self._fill_list())
        icerik.addWidget(self._search)
        self._tabs = UnderlineTabs(pad=0, gap=18)
        self._tabs.changed.connect(self._pick_tab)
        icerik.addWidget(self._tabs)

        self._pages = QStackedWidget()
        self._pages.setProperty("role", "bare")
        self._pages.addWidget(self._build_list_page())
        self._pages.addWidget(self._build_empty_page())
        icerik.addWidget(self._pages, 1)
        dis.addWidget(govde, 1)

        # Alt şerit: parça sayısı ve kartı kaydetme.
        self._foot = QFrame()
        self._foot.setProperty("role", "drawer-foot")
        alt = QHBoxLayout(self._foot)
        alt.setContentsMargins(16, 8, 10, 8)
        alt.setSpacing(6)
        self._count = QLabel()
        self._count.setProperty("role", "drawer-sub")
        alt.addWidget(self._count, 1)
        self._export_button = QPushButton()
        self._export_button.setProperty("variant", "ghost")
        self._export_button.setProperty("size", "sm")
        self._export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._export_button.clicked.connect(self._show_export_menu)
        alt.addWidget(self._export_button)
        dis.addWidget(self._foot)

        self.set_mode(self._mode)
        self.retranslate()

    def _build_list_page(self) -> QWidget:
        self._list_body = QWidget()
        self._list_body.setProperty("role", "bare")
        self._list_layout = QVBoxLayout(self._list_body)
        self._list_layout.setContentsMargins(0, 0, 4, 0)
        self._list_layout.setSpacing(SPACING["sm"])
        self._list_layout.addStretch(1)
        alan = QScrollArea()
        alan.setProperty("role", "bare")
        alan.setWidgetResizable(True)
        alan.setFrameShape(QFrame.Shape.NoFrame)
        alan.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        alan.setWidget(self._list_body)
        alan.viewport().setProperty("role", "bare")
        self._scroll = alan
        return alan

    def _build_empty_page(self) -> QWidget:
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        duzen = QVBoxLayout(sayfa)
        duzen.setContentsMargins(4, 4, 4, 4)
        duzen.setSpacing(SPACING["md"])
        self._empty = QLabel()
        self._empty.setProperty("role", "drawer-sub")
        self._empty.setWordWrap(True)
        duzen.addWidget(self._empty)
        # Üç adım: numara altın, metin sola dayalı.
        self._steps: list[tuple[QLabel, QLabel]] = []
        for _ in range(3):
            satir = QHBoxLayout()
            satir.setSpacing(10)
            numara = QLabel()
            numara.setFixedSize(22, 22)
            numara.setAlignment(Qt.AlignmentFlag.AlignCenter)
            metin = QLabel()
            metin.setProperty("role", "ref-body")
            metin.setWordWrap(True)
            satir.addWidget(numara, 0, Qt.AlignmentFlag.AlignTop)
            satir.addWidget(metin, 1)
            duzen.addLayout(satir)
            self._steps.append((numara, metin))
        self._note_link = QPushButton()
        self._note_link.setProperty("variant", "small")
        self._note_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self._note_link.clicked.connect(self._open_note)
        duzen.addSpacing(4)
        duzen.addWidget(self._note_link, 0, Qt.AlignmentFlag.AlignLeft)
        duzen.addStretch(1)
        return sayfa

    # --- açma / kapama -------------------------------------------------------

    @property
    def is_open(self) -> bool:
        """Açık ya da açılıyor (kapanırken değil)."""
        return self.isVisible() and not self._closing

    def open_for(self, key: tuple[str, str] | None) -> None:
        """Çekmeceyi açar; `key` (modül, bölüm) parçaları üste alınan bölüm."""
        self._key = key
        self._tab = TAB_HERE
        self._search.blockSignals(True)
        self._search.clear()
        self._search.blockSignals(False)
        self.refresh()
        self._closing = False
        if not self.isVisible():
            self._slide = 1.0
            self._place()
            self.show()
        self.raise_()
        if self._slide > 0:
            motion.animate(self, "slide", self._slide, 0.0, self._set_slide, "base", "out")

    def close_drawer(self) -> None:
        if not self.is_open:
            return
        self._closing = True
        # Animasyonlar kapalıysa `on_done` hemen çağrılıyor.
        motion.animate(self, "slide", self._slide, 1.0, self._set_slide, "short", "out",
                       on_done=self._finish_close)

    def _finish_close(self) -> None:
        self.hide()
        self.closed.emit()

    def _set_slide(self, value: float) -> None:
        self._slide = value
        self._place()

    def reposition(self, bottom: int | None = None) -> None:
        """Pencere boyu değişince yer; `bottom` alttaki şeridin yüksekliği."""
        if bottom is not None:
            self._bottom = bottom
        if self.isVisible():
            self._place()

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        genislik = max(MIN_WIDTH, min(MAX_WIDTH, round(parent.width() * WIDTH_SHARE)))
        boy = parent.height() - self._bottom - TOP - MARGIN
        if self._pages.currentIndex() == PAGE_EMPTY:
            # Boş kart kısa: içeriği kadar.
            duzen = self.layout()
            ihtiyac = duzen.heightForWidth(genislik) if duzen.hasHeightForWidth() else self.sizeHint().height()
            boy = min(boy, max(EMPTY_MIN_HEIGHT, ihtiyac))
        x = parent.width() - genislik - MARGIN + round(self._slide * (genislik + 2 * MARGIN))
        self.setGeometry(x, TOP, genislik, max(200, boy))

    # --- içerik --------------------------------------------------------------

    def refresh(self) -> None:
        """Parçaları veritabanından yeniden okur (eklenince, kaldırılınca)."""
        self._cards = self._store.cards()
        self._update_where()
        self._search.setVisible(bool(self._cards))
        self._foot.setVisible(bool(self._cards))
        if not self._cards:
            self._tabs.hide()
            self._show_empty()
            return
        self._pages.setCurrentIndex(PAGE_LIST)
        self._fill_list()
        self._place()

    def _section_name(self, chapter_id: str, section_id: str) -> str:
        bolum = self._catalog.section(chapter_id, section_id)
        return self._language.pick(bolum.title) if bolum is not None else section_id

    def _update_where(self) -> None:
        if self._key is None or self._catalog.section(*self._key) is None:
            self._where.setText("")
            return
        modul = self._catalog.chapter(self._key[0])
        self._where.setText(f"{self._language.pick(modul.title) if modul else ''} · "
                            f"{self._section_name(*self._key)}")

    def _show_empty(self) -> None:
        t = self._language.t
        p = PALETTES.get(self._mode, PALETTES["dark"])
        self._empty.setText(t("reference.empty"))
        for sira, (numara, metin) in enumerate(self._steps, 1):
            numara.setText(str(sira))
            numara.setStyleSheet(f"background-color: {p['accent_soft']}; color: {p['accent_text']};"
                                 " border-radius: 11px; font-weight: 700; font-size: 12px;")
            metin.setText(t(f"reference.step{sira}"))
        bolum = self._catalog.section(*self._key) if self._key is not None else None
        not_ = reference_note(bolum) if bolum is not None else None
        if not_ is not None:
            self._note_link.setText(t("reference.open_note", title=self._language.pick(not_[1].get("title"))))
        self._note_link.setVisible(not_ is not None)
        self._pages.setCurrentIndex(PAGE_EMPTY)
        self._place()

    def _open_note(self) -> None:
        bolum = self._catalog.section(*self._key) if self._key is not None else None
        not_ = reference_note(bolum) if bolum is not None else None
        if not_ is not None:
            self.note_requested.emit(self._key[0], self._key[1], not_[0])

    def _matches(self, card: dict, words: list[str]) -> bool:
        modul = self._catalog.chapter(card["chapter_id"])
        metin = fold(" ".join((card["body"], self._section_name(card["chapter_id"], card["section_id"]),
                               self._language.pick(modul.title) if modul else "")))
        return all(kelime in metin for kelime in words)

    def _here(self, card: dict) -> bool:
        return self._key is not None and (card["chapter_id"], card["section_id"]) == self._key

    def _shown_tabs(self) -> list[str]:
        """Bu bölümün parçası yoksa ya da bölüm bilinmiyorsa yalnız "Tümü"."""
        return [TAB_HERE, TAB_ALL] if any(self._here(k) for k in self._cards) else [TAB_ALL]

    def _pick_tab(self, index: int) -> None:
        sekmeler = self._shown_tabs()
        if 0 <= index < len(sekmeler):
            self._tab = sekmeler[index]
            self._fill_list()

    def _fill_list(self) -> None:
        if not self._cards:
            return
        t = self._language.t
        kelimeler = fold(self._search.text()).split()
        secilen = [kart for kart in self._cards if not kelimeler or self._matches(kart, kelimeler)]
        sekmeler = self._shown_tabs()
        if self._tab not in sekmeler:
            self._tab = sekmeler[0]
        sayilar = {TAB_HERE: sum(1 for k in secilen if self._here(k)), TAB_ALL: len(secilen)}
        self._tabs.set_items([(t(f"reference.tab_{ad}"), str(sayilar[ad])) for ad in sekmeler])
        self._tabs.set_current(sekmeler.index(self._tab), notify=False)
        self._tabs.setVisible(len(sekmeler) > 1)
        self._count.setText(t("reference.count", n=len(self._cards)))
        # "Tümü"nde önce bu bölümünkiler.
        burada = [k for k in secilen if self._here(k)]
        oteki = [] if self._tab == TAB_HERE else [k for k in secilen if not self._here(k)]
        secilen = burada + oteki

        while self._list_layout.count() > 1:  # sondaki esneme kalıyor
            oge = self._list_layout.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
        self._pieces = []

        p = PALETTES.get(self._mode, PALETTES["dark"])
        for kart in secilen:
            burada_mi = self._here(kart)
            parca = CardPiece(kart, self._piece_where(kart), self._language, p, show_go=not burada_mi)
            parca.removed.connect(self._remove)
            parca.go_requested.connect(self.section_requested)
            self._pieces.append(parca)
            self._add_row(parca)
        if not secilen:
            bos = QLabel(t("reference.no_match"))
            bos.setProperty("role", "drawer-sub")
            bos.setAlignment(Qt.AlignmentFlag.AlignCenter)
            bos.setWordWrap(True)
            self._add_row(bos)

    def _piece_where(self, card: dict) -> str:
        """Parçanın yeri: bölümün adı; "Tümü"nde başka bölümse modülüyle."""
        bolum = self._section_name(card["chapter_id"], card["section_id"])
        if self._tab == TAB_HERE or self._here(card):
            return bolum
        modul = self._catalog.chapter(card["chapter_id"])
        return f"{self._language.pick(modul.title)} · {bolum}" if modul else bolum

    def _add_row(self, widget: QWidget) -> None:
        self._list_layout.insertWidget(self._list_layout.count() - 1, widget)

    def _remove(self, card_id: int) -> None:
        self._store.remove_card(card_id)
        kaydirma = self._scroll.verticalScrollBar().value()
        self._cards = [kart for kart in self._cards if kart["id"] != card_id]
        self._search.setVisible(bool(self._cards))
        self._foot.setVisible(bool(self._cards))
        if not self._cards:
            self._search.clear()
            self._tabs.hide()
            self._show_empty()
            return
        self._fill_list()
        QTimer.singleShot(0, lambda: self._scroll.verticalScrollBar().setValue(kaydirma))

    # --- dışa aktarma ----------------------------------------------------------

    def _show_export_menu(self) -> None:
        t = self._language.t
        menu = QMenu(self)
        menu.addAction(t("reference.export_md")).triggered.connect(lambda: self.export_markdown())
        menu.addAction(t("reference.export_pdf")).triggered.connect(lambda: self.export_pdf())
        menu.exec(self._export_button.mapToGlobal(QPoint(0, self._export_button.height() + 4)))

    def _export_groups(self) -> list:
        return card_export.grouped(self._store.cards(), self._catalog, self._language.language)

    def _ask_path(self, suffix: str, file_filter: str) -> Path | None:
        klasor = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
        oneri = str(Path(klasor) / f"{self._language.t('reference.export_file')}.{suffix}")
        yol, _ = QFileDialog.getSaveFileName(self, self._language.t("reference.export"), oneri, file_filter)
        if not yol:
            return None
        return Path(yol if yol.lower().endswith(f".{suffix}") else f"{yol}.{suffix}")

    def export_markdown(self, path: Path | None = None) -> bool:
        """Bütün kartı `.md` olarak kaydeder; `path` verilmezse sorar."""
        path = path or self._ask_path("md", "Markdown (*.md)")
        if path is None:
            return False
        metin = card_export.to_markdown(self._export_groups(), self._language.t("reference.title"))
        try:
            path.write_text(metin, encoding="utf-8")
        except OSError:
            log.get(__name__).exception("Hızlı başvuru kaydedilemedi")
            return self._exported(path, False)
        return self._exported(path, True)

    def export_pdf(self, path: Path | None = None) -> bool:
        """Bütün kartı yazdırılabilir A4 PDF olarak kaydeder."""
        path = path or self._ask_path("pdf", "PDF (*.pdf)")
        if path is None:
            return False
        try:
            card_export.write_pdf(self._export_groups(), self._language.t("reference.title"), path)
        except OSError:
            log.get(__name__).exception("Hızlı başvuru PDF olarak kaydedilemedi")
            return self._exported(path, False)
        return self._exported(path, True)

    def _exported(self, path: Path, ok: bool) -> bool:
        t = self._language.t
        metin = t("reference.exported", name=path.name) if ok else t("reference.export_failed")
        dugme = self._export_button
        tips.show_text(dugme.mapToGlobal(QPoint(0, dugme.height() + 6)), metin, dugme)
        QTimer.singleShot(COPIED_MS * 2, tips.hide_text)
        return ok

    # --- tema ve dil -----------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        p = PALETTES.get(mode, PALETTES["dark"])
        self._head_icon.setPixmap(pixmap("ui-card", p["accent_mark"], 18))
        self._close_button.setIcon(icon("x", p["text_muted"], 15))
        self._export_button.setIcon(icon("download", p["text_muted"], 14))
        self._tabs.set_colors(p["text"], p["text_muted"], p["text_subtle"])
        for parca in self._pieces:
            parca.set_palette(p)
        if self.isVisible() and self._pages.currentIndex() == PAGE_EMPTY:
            self._show_empty()

    def retranslate(self) -> None:
        t = self._language.t
        self._heading.setText(t("reference.title"))
        self._close_button.setToolTip(t("common.close") + "  (Esc)")
        self._export_button.setText(" " + t("reference.export"))
        self._search.setPlaceholderText(t("reference.search"))
        # Parçaların metni kişinin seçtiği dilde kalıyor; bölüm adları ve
        # öteki yazılar yeni dilde yeniden kuruluyor.
        if self.isVisible():
            self.refresh()
