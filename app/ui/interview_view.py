"""Mülakat Provası ekranı (1.9.0; plan `Plan/mulakat-plan.md`).

Alican 19 Kasım'da istedi, 8 Aralık'ta iki şart koydu: kişi her seferinde
**farklı sorularla** karşılaşsın ve **cevaplarına göre tavsiye** alsın.
Gerçek bir mülakatçı yok; değerlendirme kural ve kontrolle (yapay zekâ
yok). Bu yüzden adı "Prova" (karar K1).

Dört sayfa:

1. **Ana ekran:** tür (aşama 2–3 türleri soluk "yakında", K9), patikalar
   (bitirilmiş bölümü olanlar), "bitirmediğim bölümleri de kat" anahtarı
   (varsayılan kapalı, K4), prova dili, havuz göstergesi, son provalar.
   Havuz 10 provaya yetmiyorsa başlat düğmesi kapalı ve nedeni yazılı.
2. **Oturum** (`interview_session.SessionPage`).
3. **Sonuç:** puan, türe göre kırılım, güven tablosu, en çok 3 tavsiye.
   Yanlışlar tekrar kutusuna kendiliğinden giriyor (K6). XP ve rozet yok,
   çalışma günü sayılıyor (K7).
4. **Cevaplarım:** soru soru döküm (belge görünümü, kayabilir).

Seçimler ayarlarda: `interview_tracks`, `interview_unfinished`,
`interview_language`. Ekranın bütün yazıları prova dilinde
(`interview_language`), uygulamanın dilinden bağımsız.
"""

from __future__ import annotations

import html
import json
import random
from datetime import date, datetime, timedelta

from PySide6.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import (glossary, interview_advice, interview_bank, interview_bugs, interview_cases,
                    interview_grade, interview_pool, interview_soft, interview_trace, quiz_spots,
                    review_box)
from ..core import interview_select as select
from ..core.completion import is_completed
from ..core.language import LanguageManager
from ..core.placement import sections_for
from ..paths import content_dir
from ..resources.icons import icon
from ..resources.theme.tokens import PAGE, PALETTES, SPACING
from ..widgets.common import Card
from ..widgets.flow_layout import FlowLayout
from ..widgets.toggle_switch import ToggleSwitch
from .interview_session import MATCH_LETTERS, PinnedLanguage, SessionPage, VoiceCard, centered_row
from .quiz_view import StatTile

# Sonuç sayfasının genişliği.
PAGE_WIDTH = 860
# Ana ekranın alt boşluğu (prototipte 88 px; ekran kaydırmasız sığsın diye az).
HOME_BOTTOM = 24
# Türlerin sırası (prototip): teknikten davranışa, sonda dil.
KIND_ORDER = ("technical", "code", "mixed", "case", "behavioral", "voice", "english")
# "Bu prova" paneli (prototip `.ozet-panel`: 360 px, 20 px iç boşluk).
RUN_PANEL_WIDTH = 360
RUN_PANEL_PADDING = 20
# Patikalar satırının sağındaki yazıya ayrılan genişlik; sığmazsa sayı yazılıyor.
TRACKS_VALUE_WIDTH = 190
TRACK_POPUP_WIDTH = 320
START_ICON = 16
# Son provalar tablosunun sütun payları (prototipteki tablo: tarih, tür, dil, sonuç).
HISTORY_COLUMNS = (27, 16, 8, 49)
# Son provalar listesinde en çok bu kadar satır (ana ekran kaymasın).
HISTORY_ROWS = 5
SOFT_KINDS = ("behavioral", "english", "voice")
LANGUAGES = ("tr", "en")
SPOT_LINK = "interview-spot/"


class InterviewView(QWidget):
    """Mülakat Provası: ana ekran, oturum, sonuç, cevaplarım."""

    # Arama sonucu biçiminde hedef (`MainWindow._on_search`): ders başlığı.
    spot_requested = Signal(dict)
    # Tekrar kutusu değişti (karşılama kartındaki sayı).
    review_changed = Signal()
    # Oturum başladı / bitti (çıkış onayı, Esc).
    running_changed = Signal(bool)

    def __init__(self, catalog, language: LanguageManager, store,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        self._catalog = catalog
        self._store = store
        # Ekranın tamamı (kurulum, prova, sonuç) prova dilinde: İngilizce prova
        # seçen kişi İngilizce bir mülakat ortamı görsün. Uygulamanın dili
        # değişmiyor; ekran kendi dil nesnesini tutuyor.
        kayitli = store.setting("interview_language", "") or language.language
        self._language = LanguageManager(kayitli if kayitli in LANGUAGES else language.language)
        self._mode = "light"
        self._session_kind = "technical"
        self._concept_cache: dict[tuple[str, str, str], list] = {}
        self._track_buttons: dict[str, QPushButton] = {}
        self._advice: list = []
        self._result_summary: dict = {}
        self._answers_view = None
        self._today = None  # testler için
        # Havuz ilk `refresh`'te hesaplanıyor (yüzlerce sınav dosyası okunuyor).
        self._loaded = False
        self._completion_seen: dict | None = None

        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        self._stack.setProperty("role", "bare")
        kok.addWidget(self._stack)
        self._home = self._build_home()
        self._session = SessionPage(self._language, store)
        self._session.finished.connect(self._on_finished)
        self._result = self._build_result()
        self._answers = self._build_answers()
        for sayfa in (self._home, self._session, self._result, self._answers):
            self._stack.addWidget(sayfa)
        self.retranslate()

    # --- yardımcılar -----------------------------------------------------------

    def _centered(self, inner: QWidget, width: int = PAGE_WIDTH) -> QWidget:
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        dis = QHBoxLayout(sayfa)
        dis.setContentsMargins(SPACING["xl"], SPACING["lg"], SPACING["xl"], SPACING["lg"])
        dis.addStretch(1)
        inner.setMaximumWidth(width)
        dis.addWidget(inner, 100)
        dis.addStretch(1)
        return self._scrolling(sayfa)

    @staticmethod
    def _wide(inner: QWidget) -> QWidget:
        """Geniş sayfa düzeni (`tokens.PAGE`, prototip `.icerik`): sol kenar sadak
        düğmesini aşıyor, kap en çok 1600 px ve ondan geniş pencerede ortada."""
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        dis = QVBoxLayout(sayfa)
        dis.setContentsMargins(PAGE["left"], PAGE["top"], PAGE["right"], HOME_BOTTOM)
        dis.addLayout(centered_row(inner))
        dis.addStretch(1)
        return InterviewView._scrolling(sayfa)

    @staticmethod
    def _scrolling(sayfa: QWidget) -> QScrollArea:
        # Kaydırma alanı yalnızca güvence: içerik sığmazsa sıkışıp üst üste
        # binmesin (çok patika bitirilince düğmeler böyle biniyordu).
        alan = QScrollArea()
        alan.setWidgetResizable(True)
        alan.setFrameShape(QScrollArea.Shape.NoFrame)
        alan.setProperty("role", "bare")
        alan.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        alan.setWidget(sayfa)
        return alan

    @staticmethod
    def _button(variant: str, slot) -> QPushButton:
        d = QPushButton()
        d.setProperty("variant", variant)
        d.setCursor(Qt.CursorShape.PointingHandCursor)
        d.clicked.connect(slot)
        return d

    @staticmethod
    def _label(role: str, wrap: bool = False) -> QLabel:
        e = QLabel()
        e.setProperty("role", role)
        e.setWordWrap(wrap)
        return e

    # --- ana ekran -------------------------------------------------------------

    def _build_home(self) -> QWidget:
        """Ana ekran (prototip `#s-mulakat`): solda açıklamalı tür listesi,
        sağda aynı boyda "Bu prova" paneli, altta tam genişlik son provalar."""
        ic = QWidget()
        ic.setProperty("role", "bare")
        d = QVBoxLayout(ic)
        d.setContentsMargins(0, 0, 0, 0)
        d.setSpacing(0)
        self._intro = self._label("page-lead", wrap=True)
        d.addWidget(self._intro)
        d.addSpacing(SPACING["md"])

        kayitli_tur = self._store.setting("interview_kind", "")
        self._kind = kayitli_tur if kayitli_tur in select.KINDS else "technical"
        iki = QHBoxLayout()
        iki.setSpacing(SPACING["lg"])
        iki.addWidget(self._build_kind_list(), 1)
        iki.addWidget(self._build_run_panel(), 0)
        d.addLayout(iki)

        # Son provalar (prototip `.son-provalar`): kartsız, tam genişlik tablo.
        self._history_card = QWidget()
        self._history_card.setProperty("role", "bare")
        gecmis = QVBoxLayout(self._history_card)
        gecmis.setContentsMargins(0, SPACING["lg"], 0, 0)
        gecmis.setSpacing(SPACING["sm"])
        self._history_title = self._label("run-heading")
        gecmis.addWidget(self._history_title)
        self._history_rows = QVBoxLayout()
        self._history_rows.setSpacing(0)
        gecmis.addLayout(self._history_rows)
        d.addWidget(self._history_card)
        return self._wide(ic)

    def _build_kind_list(self) -> QWidget:
        """Yedi prova türü, açıklamalı radyo satırları (prototip `.tur-liste`)."""
        liste = QFrame()
        liste.setProperty("role", "run-panel")
        duzen = QVBoxLayout(liste)
        duzen.setContentsMargins(1, 1, 1, 1)
        duzen.setSpacing(0)
        self._kind_buttons: dict[str, KindRow] = {}
        turler = [k for k in KIND_ORDER if k in select.KINDS] + [k for k in select.KINDS if k not in KIND_ORDER]
        for tur in turler + list(select.SOON):
            satir = KindRow()
            satir.setChecked(tur == self._kind)
            # Aşama 2–3 türleri soluk, tıklanmaz (K9).
            satir.setEnabled(tur in select.KINDS)
            satir.clicked.connect(lambda _c=False, k=tur: self._pick_kind(k))
            self._kind_buttons[tur] = satir
            duzen.addWidget(satir)
        satir.set_last(True)
        duzen.addStretch(1)
        return liste

    def _build_run_panel(self) -> QWidget:
        """"Bu prova" paneli (prototip `.ozet-panel`): seçilen türün özeti,
        patikalar, prova dili, bitmemiş bölümler; en altta havuz ve başlat."""
        panel = QFrame()
        panel.setProperty("role", "run-panel")
        panel.setFixedWidth(RUN_PANEL_WIDTH)
        self._setup_card = panel
        b = QVBoxLayout(panel)
        b.setContentsMargins(*(4 * [RUN_PANEL_PADDING]))
        b.setSpacing(0)
        self._run_title = self._label("run-heading")
        b.addWidget(self._run_title)
        b.addSpacing(28)
        ozet = QFrame()
        ozet.setProperty("role", "run-summary")
        oz = QVBoxLayout(ozet)
        oz.setContentsMargins(14, 14, 14, 14)
        oz.setSpacing(6)
        self._kind_name = self._label("run-summary-name")
        oz.addWidget(self._kind_name)
        self._kind_desc = self._label("run-summary-text", wrap=True)
        oz.addWidget(self._kind_desc)
        b.addWidget(ozet)
        b.addSpacing(8)

        self._tracks_title = self._label("run-field")
        self._tracks_value = QPushButton()
        self._tracks_value.setProperty("variant", "run-value")
        self._tracks_value.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tracks_value.clicked.connect(self._open_tracks)
        self._tracks_popup = TrackPopup(self)
        self._tracks_grid = self._tracks_popup.grid
        self._no_tracks = self._tracks_popup.empty
        b.addWidget(self._field(self._tracks_title, self._tracks_value))

        self._lang_title = self._label("run-field")
        self._lang_segments = LanguageSwitch(["Türkçe", "English"])
        self._lang_segments.set_current(LANGUAGES.index(self._language.language), notify=False)
        self._lang_segments.changed.connect(self._on_language_pick)
        b.addWidget(self._field(self._lang_title, self._lang_segments))

        self._unfinished_label = self._label("run-field")
        self._unfinished = ToggleSwitch()
        self._unfinished.set_checked(self._store.setting("interview_unfinished", "") == "1", animate=False)
        self._unfinished.toggled.connect(self._on_unfinished)
        b.addWidget(self._field(self._unfinished_label, self._unfinished))

        # Havuz ve başlat en altta: listenin son satırıyla aynı hizada.
        b.addStretch(1)
        b.addSpacing(18)
        self._pool_label = self._label("run-pool", wrap=True)
        b.addWidget(self._pool_label)
        b.addSpacing(2)
        self._pool_note = self._label("run-pool-note", wrap=True)
        b.addWidget(self._pool_note)
        b.addSpacing(SPACING["md"])
        self._start_button = self._button("primary", self.start)
        self._start_button.setProperty("size", "run")
        b.addWidget(self._start_button)
        return panel

    @staticmethod
    def _field(title: QLabel, control: QWidget) -> QFrame:
        """Panelin ayar satırı (prototip `.alan`): solda ad, sağda denetim."""
        satir = QFrame()
        satir.setProperty("role", "run-field-row")
        yatay = QHBoxLayout(satir)
        yatay.setContentsMargins(0, 10, 0, 10)
        yatay.setSpacing(SPACING["sm"])
        yatay.addWidget(title, 1)
        yatay.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        return satir

    def _open_tracks(self) -> None:
        """Patika seçimi açılır panelde: panelin dar satırına onlarca patika sığmıyor."""
        self._tracks_popup.open_below(self._tracks_value)

    def _render_tracks_value(self) -> None:
        """Patikalar satırının sağı: seçili patikaların adları (sığmazsa sayısı)."""
        t = self._language.t
        if self._kind in SOFT_KINDS:
            metin = t("interview.tracks_all")
        elif not self._track_buttons:
            metin = t("interview.tracks_none_done")
        else:
            secili = [d.text() for d in self._track_buttons.values() if d.isChecked()]
            metin = ", ".join(secili) if secili else t("interview.tracks_none")
            olcu = self._tracks_value.fontMetrics()
            if olcu.horizontalAdvance(metin) > TRACKS_VALUE_WIDTH:
                metin = t("interview.tracks_count", count=len(secili))
        self._tracks_value.setText(metin)
        self._tracks_value.setEnabled(self._kind not in SOFT_KINDS)

    def _offered_tracks(self) -> list:
        """Patika seçicide görünenler: bitirilmiş bölümü olanlar (anahtar açıksa
        içeriği olan bütün patikalar)."""
        active = self._store.active_sections()
        hepsi = self._unfinished.is_checked()
        sonuc = []
        for track in self._catalog.tracks:
            if track.locked or not track.chapters:
                continue
            bolumler = [s for ch in track.chapters for s in sections_for(ch, "tr")]
            biten = sum(1 for s in bolumler if is_completed(self._store, s, active))
            if biten or (hepsi and bolumler):
                sonuc.append((track, biten))
        return sonuc

    def _selected_tracks(self) -> list[str]:
        return [tid for tid, d in self._track_buttons.items() if d.isChecked()]

    def _render_tracks(self) -> None:
        while self._tracks_grid.count():
            oge = self._tracks_grid.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
        self._track_buttons = {}
        teklif = self._offered_tracks()
        try:
            kayitli = json.loads(self._store.setting("interview_tracks", "") or "null")
        except ValueError:
            kayitli = None
        for track, _biten in teklif:
            dugme = QPushButton(self._language.pick(track.title))
            dugme.setProperty("variant", "toggle-chip")
            dugme.setCheckable(True)
            dugme.setCursor(Qt.CursorShape.PointingHandCursor)
            dugme.setChecked(kayitli is None or track.id in kayitli)
            dugme.toggled.connect(self._on_tracks_changed)
            self._track_buttons[track.id] = dugme
            self._tracks_grid.addWidget(dugme)
        self._no_tracks.setVisible(not teklif)
        self._render_tracks_value()

    def _prova_language(self) -> str:
        return LANGUAGES[self._lang_segments.current]

    def _sections(self) -> list:
        return interview_pool.chosen_sections(self._catalog, self._store, set(self._selected_tracks()),
                                              self._unfinished.is_checked(), self._prova_language())

    def _concepts(self, sections) -> list:
        """Seçimin bütün kavramları: mülakat bankası, sınav soruları, kod
        izleme ve "hatalı satırı bul"; türe göre ayıklamayı seçici yapıyor
        (`select.usable`)."""
        dil = self._prova_language()
        secilen = set(self._selected_tracks())
        bitmis = interview_pool.done_paths(self._catalog, self._store, secilen)
        acik = self._unfinished.is_checked()
        sonuc = interview_bank.concepts_for(content_dir(), secilen, bitmis, acik, dil)
        for s in sections:
            anahtar = (s.chapter_id, s.id, dil)
            if anahtar not in self._concept_cache:
                self._concept_cache[anahtar] = (interview_pool.concepts_for([s], dil)
                                                + interview_trace.concepts_for(content_dir(), [s], dil)
                                                + interview_bugs.concepts_for(content_dir(), [s], dil))
            sonuc += self._concept_cache[anahtar]
        for tur in ("behavioral", "english"):
            sonuc += interview_soft.concepts_for(content_dir(), tur, dil)
        sonuc += interview_cases.concepts_for(content_dir(), secilen, bitmis, acik, dil)
        return sonuc

    def _pick_kind(self, kind: str) -> None:
        self._kind = kind
        self._store.set_setting("interview_kind", kind)
        for tur, d in self._kind_buttons.items():
            d.setChecked(tur == kind)
        self._render_kind()
        self._render_pool()

    def _render_kind(self) -> None:
        t = self._language.t
        dakika = select.KINDS[self._kind]["minutes"]
        self._kind_name.setText(t(f"interview.kind_{self._kind}"))
        self._kind_desc.setText(t(f"interview.kind_{self._kind}_short", minutes=dakika))
        self._kind_desc.setToolTip(t(f"interview.kind_{self._kind}_desc", minutes=dakika))
        self._start_button.setText(t("interview.start", minutes=dakika))
        # Davranışsal ve İngilizce ifade patikaya bağlı değil: seçim soluk.
        teknik = self._kind not in SOFT_KINDS
        for d in self._track_buttons.values():
            d.setEnabled(teknik)
        self._unfinished.setEnabled(teknik)
        self._unfinished_label.setEnabled(teknik)
        self._tracks_title.setText(t("interview.tracks_title"))
        self._render_tracks_value()

    def _render_kind_rows(self) -> None:
        """Tür satırlarının yazıları: ad, kısa açıklama, süre; uzun açıklama ipucunda."""
        t = self._language.t
        for tur, satir in self._kind_buttons.items():
            if tur not in select.KINDS:
                satir.set_texts(t(f"interview.kind_{tur}"), t("interview.soon"), "", "")
                continue
            dakika = select.KINDS[tur]["minutes"]
            satir.set_texts(t(f"interview.kind_{tur}"), t(f"interview.kind_{tur}_short", minutes=dakika),
                            t("interview.minutes", minutes=dakika),
                            t(f"interview.kind_{tur}_desc", minutes=dakika))

    def _history(self) -> select.History:
        return select.History.from_rows(self._store.interview_items(),
                                        [s["id"] for s in self._store.interview_sessions()])

    def _render_pool(self) -> None:
        QTimer.singleShot(0, self._fit_home)  # açıklama ve havuz satırının boyu değişiyor
        t = self._language.t
        kavramlar = self._concepts(self._sections())
        istatistik = select.pool_stats(kavramlar, self._history(), self._kind)
        self._pool_stats = istatistik
        buyuk, not_metni = self._pool_texts(istatistik)
        # Büyük satır yalnızca sayı varken; nedeni anlatan uzun cümle alttaki
        # küçük satırda (prototip `.buyuk-say` ve altındaki not).
        self._pool_label.setText(buyuk)
        self._pool_label.setVisible(bool(buyuk))
        self._pool_note.setText(not_metni)
        self._start_button.setEnabled(bool(istatistik.total) and istatistik.can_start)

    def _pool_texts(self, istatistik) -> tuple[str, str]:
        """Havuz göstergesi: (büyük sayı satırı, altındaki not)."""
        t = self._language.t
        vaka = self._kind == "case"
        if self._kind not in SOFT_KINDS and not self._track_buttons:
            return "", t("interview.no_tracks")
        if self._kind not in SOFT_KINDS and not self._selected_tracks():
            return "", t("interview.pool_empty")
        if not istatistik.total:
            return "", t(f"interview.pool_empty_{self._kind}", section=self._case_target())
        if not istatistik.can_start:
            anahtar = "interview.pool_small_case" if vaka else "interview.pool_small"
            return "", t(anahtar, sessions=istatistik.capacity, need=istatistik.need,
                         section=self._case_target())
        if istatistik.sessions_left == 0:
            return "", t("interview.pool_spent_case" if vaka else "interview.pool_spent")
        buyuk = t("interview.pool_case" if vaka else "interview.pool", unseen=istatistik.unseen)
        if istatistik.sessions_left >= select.SIMULATE_UNDER:
            # Bölmeyle tahmin iyimser (ilk tekrar beklenenden önce gelebiliyor);
            # sayı yalnızca seçici çalıştırılarak ölçülünce yazılıyor.
            return buyuk, t("interview.pool_many", sessions=select.SIMULATE_UNDER)
        return buyuk, t("interview.pool_runs", sessions=istatistik.sessions_left)

    def _render_history(self) -> None:
        t = self._language.t
        while self._history_rows.count():
            oge = self._history_rows.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
        oturumlar = self._store.interview_sessions(HISTORY_ROWS)
        self._history_card.setVisible(bool(oturumlar))
        for s in oturumlar:
            tur = t(f"interview.kind_{s['kind']}")
            if s["abandoned"] or s["score"] is None:
                durum = t("interview.history_abandoned")
            else:
                durum = f"%{int(s['score'])}" if self._language.language == "tr" else f"{int(s['score'])}%"
                if s["kind"] == "voice":
                    durum = t("interview.history_self", score=durum)
            hucreler = (self._short_when(s["started_at"]), tur, s["language"].upper(), durum)
            self._history_rows.addWidget(_history_row(hucreler))
        QTimer.singleShot(0, self._fit_home)

    def _short_when(self, stamp: str) -> str:
        """"8 Ara 23:54" (prototip): tabloda kısa ay adı."""
        try:
            an = datetime.fromisoformat(stamp)
        except ValueError:
            return stamp
        return f"{an.day} {self._language.t(f'month.{an.month}')} {an:%H:%M}"

    def _fit_home(self) -> None:
        """Son provalar sığdığı kadar satır: çok patika bitmişse ana ekran
        1280×800'de taşıyor, kaydırma çubuğu çıkıyordu. Liste ikincil bilgi;
        önce onun satırları, gerekirse kartın kendisi gizleniyor."""
        sayfa = self._home.widget()
        satirlar = [self._history_rows.itemAt(i).widget() for i in range(self._history_rows.count())]
        satirlar = [w for w in satirlar if w is not None]
        if not satirlar:
            return
        genislik = self._home.viewport().width()
        yukseklik = self._home.viewport().height()

        def gereken() -> int:
            # Gizlenen satır kartın düzenine ancak bekleyen düzen isteği
            # işlenince yansıyor; yoksa ölçüm eski boyu veriyor (ölçüldü).
            QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
            return sayfa.layout().totalHeightForWidth(genislik)

        for w in satirlar:
            w.setVisible(True)
        self._history_card.setVisible(True)
        for w in reversed(satirlar):
            if gereken() <= yukseklik:
                return
            w.setVisible(False)
        self._history_card.setVisible(gereken() <= yukseklik)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._loaded and self._stack.currentWidget() is self._home:
            self._fit_home()

    def refresh(self) -> None:
        """Ekrana her gelişte: patikalar, havuz ve geçmiş yeniden."""
        if self._session.running:
            return
        # Sınav dosyaları yalnızca bitirilen bölümler değişince yeniden okunuyor
        # (bütün içerik açıkken okuma ~1,2 sn sürüyor, ölçüldü).
        durum = self._store.active_sections()
        if durum != self._completion_seen:
            self._completion_seen = durum
            self._concept_cache.clear()
        self._loaded = True
        self._render_tracks()
        self._render_kind()
        self._render_pool()
        self._render_history()

    def _on_tracks_changed(self) -> None:
        self._store.set_setting("interview_tracks", json.dumps(self._selected_tracks()))
        self._render_tracks_value()
        self._render_pool()

    def _on_unfinished(self, value: bool) -> None:
        self._store.set_setting("interview_unfinished", "1" if value else "")
        self._render_tracks()
        self._render_kind()
        self._render_pool()

    def _on_language_pick(self, index: int) -> None:
        self._store.set_setting("interview_language", LANGUAGES[index])
        self._language.set_language(LANGUAGES[index])
        self.retranslate()

    # --- oturum ----------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._session.running

    def start(self) -> None:
        bolumler = self._sections()
        kavramlar = self._concepts(bolumler)
        if not kavramlar:
            return
        dil = self._prova_language()
        terimler = interview_pool.terms_for(bolumler, dil)
        # Geçmiş yeni oturumdan önce okunuyor: boş oturum "son 5 prova"ya girmesin.
        gecmis = self._history()
        tur = self._kind
        kimlik = self._store.start_interview(
            tur, dil, json.dumps({"tracks": self._selected_tracks(),
                                          "unfinished": self._unfinished.is_checked()}))
        maddeler = select.build(kavramlar, terimler, gecmis, tur,
                                random.Random(f"interview-{kimlik}"),
                                self._store.last_quiz_times())
        if not any(m.type != "match" for m in maddeler):
            self._store.finish_interview(kimlik, None, "{}", abandoned=True)
            self.refresh()
            return
        self._unfinished_sections = self._unfinished_places(maddeler)
        self._session.set_mode(self._mode)
        self._session_kind = tur
        self._session.start(kimlik, maddeler, tur, dil, select.KINDS[tur]["minutes"])
        self._stack.setCurrentWidget(self._session)
        self.running_changed.emit(True)

    def _unfinished_places(self, items: list) -> set[tuple[str, str]]:
        """Provada sorulan maddelerin bitmemiş bölümleri.

        Anahtar kapalıyken de: vaka adımı ve banka sorusu başka bir patikanın
        bölümüne bağlanabiliyor; tavsiye orayı "Dersine dön" diye göstermesin.
        """
        etkin = self._store.active_sections()
        sonuc = set()
        for yer in {(p["chapter"], p["section"]) for m in items for p in m.places if p}:
            bolum = self._catalog.section(*yer)
            if bolum is not None and not is_completed(self._store, bolum, etkin):
                sonuc.add(yer)
        return sonuc

    def abandon(self) -> None:
        """Ekrandan çıkılıyor (çıkış onaylandı)."""
        self._session.abandon()

    def _on_finished(self, abandoned: bool) -> None:
        self.running_changed.emit(False)
        oturum = self._session.session_id
        maddeler = self._session.shown_items
        sonuclar = self._session.results(not abandoned)
        ozet = interview_grade.summarize(maddeler, sonuclar)
        ozet["seconds"] = self._session.elapsed
        ozet["minutes"] = select.KINDS[self._session_kind]["minutes"]
        bugun = self._today or date.today()
        # Yanlışlar tekrar kutusuna (K6): soru kavramları ve sözlük terimleri.
        eklenen = 0
        for item, sonuc in zip(maddeler, sonuclar):
            for kavram, yer, s in zip(item.concepts, item.places, sonuc):
                if s.get("correct") is not False:
                    continue
                if kavram.startswith("term:"):
                    review_box.add_term(self._store, kavram[5:], bugun)
                elif not kavram.startswith("q:"):
                    # Banka, kod izleme, davranışsal ve İngilizce sorular bir
                    # bölüm sınavında değil; tekrar kutusu sınav sorusunu
                    # yerinden okuyor.
                    continue
                else:
                    self._store.add_review_items(yer["chapter"], yer["section"],
                                                 [(yer["index"], kavram.rsplit("/", 1)[1])],
                                                 bugun + timedelta(days=1))
                eklenen += 1
        ozet["review_added"] = eklenen
        if any(s.get("correct") is not None for sonuc in sonuclar for s in sonuc):
            self._store.mark_study_day()
            self._store.record_activity("interview", ref_id=str(oturum))
        if abandoned:
            self._store.finish_interview(oturum, None, json.dumps(ozet), abandoned=True)
            self._stack.setCurrentWidget(self._home)
            self.refresh()
            self.review_changed.emit()
            return
        if self._session_kind == "voice" and ozet["self"][1]:
            # Sesli provanın "puanı" öz değerlendirme (geçmişte öyle yazılıyor).
            ozet["score"] = round(100 * ozet["self"][0] / ozet["self"][1])
        # Puan önce yazılıyor: R9 ("son üç prova") bu provayı da görsün.
        self._store.finish_interview(oturum, ozet["score"], json.dumps(ozet))
        satirlar = self._store.interview_items()
        # Tavsiye teknik provaların kanıtından; davranışsal ve İngilizce
        # provada bölüm yok (cevaplarda her şıkkın eksiği yazıyor).
        teknik = [s for s in self._store.interview_sessions() if s["kind"] not in SOFT_KINDS]
        self._advice = [] if self._session_kind in SOFT_KINDS else interview_advice.advise(
            [r for r in satirlar if r["session_id"] == oturum], satirlar,
            teknik, self._store.first_quiz_answers(),
            getattr(self, "_unfinished_sections", set()))
        ozet["advice"] = [a.rule for a in self._advice]
        self._store.finish_interview(oturum, ozet["score"], json.dumps(ozet))
        self._result_summary = ozet
        self._render_result()
        self._stack.setCurrentWidget(self._result)
        self.review_changed.emit()

    # --- sonuç -----------------------------------------------------------------

    def _build_result(self) -> QWidget:
        ic = QWidget()
        ic.setProperty("role", "bare")
        d = QVBoxLayout(ic)
        d.setContentsMargins(0, 0, 0, 0)
        d.setSpacing(SPACING["md"])
        kart = Card(padding=SPACING["lg"])
        self._result_card = kart
        b = kart.body
        b.setSpacing(SPACING["sm"])
        self._result_title = self._label("modal-title", wrap=True)
        b.addWidget(self._result_title)
        self._result_line = self._label("muted", wrap=True)
        b.addWidget(self._result_line)
        tiles = QHBoxLayout()
        tiles.setSpacing(SPACING["sm"])
        self._tiles = {k: StatTile() for k in ("score", "mc", "tf", "match")}
        for tile in self._tiles.values():
            tiles.addWidget(tile)
        b.addLayout(tiles)
        self._confidence = self._label("muted", wrap=True)
        self._confidence.setTextFormat(Qt.TextFormat.RichText)
        b.addWidget(self._confidence)
        d.addWidget(kart)

        tavsiye = Card(padding=SPACING["lg"])
        self._advice_card = tavsiye
        self._advice_title = self._label("eyebrow")
        tavsiye.body.addWidget(self._advice_title)
        self._advice_rows = QVBoxLayout()
        self._advice_rows.setSpacing(SPACING["sm"])
        tavsiye.body.addLayout(self._advice_rows)
        self._review_note = self._label("muted", wrap=True)
        tavsiye.body.addWidget(self._review_note)
        d.addWidget(tavsiye)

        alt = QHBoxLayout()
        alt.setSpacing(SPACING["sm"])
        self._answers_button = self._button("ghost", self._open_answers)
        alt.addWidget(self._answers_button)
        alt.addStretch(1)
        self._home_button = self._button("ghost", self._go_home)
        alt.addWidget(self._home_button)
        self._again_button = self._button("primary", self._again)
        alt.addWidget(self._again_button)
        d.addLayout(alt)
        d.addStretch(1)
        return self._centered(ic)

    def _render_result(self) -> None:
        t = self._language.t
        ozet = self._result_summary
        if not ozet:
            return
        dogru, toplam = ozet["points"], ozet["total"]
        self._result_title.setText(t("interview.result_title"))
        dk, sn = divmod(int(ozet.get("seconds", 0)), 60)
        satir = t("interview.result_line", correct=dogru, total=toplam, minutes=dk, seconds=sn)
        asim = int(ozet.get("seconds", 0)) - 60 * int(ozet.get("minutes", 0))
        if asim > 0:
            satir += " " + t("interview.result_over", minutes=max(1, round(asim / 60)))
        self._result_line.setText(satir)
        puan = ozet.get("score")
        self._tiles["score"].setVisible(True)
        self._tiles["score"].set_values(
            (f"%{puan}" if self._language.language == "tr" else f"{puan}%") if puan is not None else "–",
            t("interview.tile_score"), "accent")
        for tur in ("mc", "tf", "match"):
            d, n = ozet["by_type"].get(tur, [0, 0])
            self._tiles[tur].set_values(f"{d}/{n}" if n else "–", t(f"interview.tile_{tur}"))
            self._tiles[tur].setVisible(bool(n))
        g = ozet["confidence"]
        self._confidence.setText(t("interview.confidence_line", sr=g["sure_right"], sw=g["sure_wrong"],
                                   gr=g["guess_right"], gw=g["guess_wrong"]))
        # Davranışsal, İngilizce ve sesli provada bölüm yok: tavsiye kartı yok.
        self._advice_card.setVisible(self._session_kind not in SOFT_KINDS)
        if self._session_kind == "voice":
            self._render_voice_result(ozet, dk, sn)
            return
        self._render_advice()
        eklenen = ozet.get("review_added", 0)
        if eklenen:
            not_metni = t("interview.review_added", count=eklenen)
        elif ozet.get("points", 0) < ozet.get("total", 0):
            # Yanlış var ama hiçbiri ders sınavından değil (banka, kod, vaka):
            # tekrar kutusu yalnızca sınav sorusunu yerinden okuyabiliyor.
            not_metni = t("interview.review_not_quiz")
        else:
            not_metni = t("interview.review_none")
        self._review_note.setText(not_metni)

    def _render_voice_result(self, ozet: dict, dk: int, sn: int) -> None:
        """Sesli prova: puan yok; işaretlenenler ve en az işaretlenen madde."""
        t = self._language.t
        isaretli, toplam = ozet.get("self") or (0, 0)
        sorular = sum(1 for m in self._session.shown_items if m.type == "voice")
        self._result_line.setText(t("interview.voice_result_line", count=sorular, minutes=dk,
                                    seconds=sn, checked=isaretli, total=toplam))
        # Puan kutusu yok: tek bir "%17" tam genişlik kutuda anlamsız büyük
        # duruyordu. Yerine her maddenin kaç cevapta işaretlendiği.
        for tile in self._tiles.values():
            tile.setVisible(False)
        sayac = [0] * VoiceCard.CHECKS
        for sonuc in self._session.results(True):
            for s in sonuc:
                for i, isaret in enumerate(s.get("checks") or []):
                    sayac[i] += bool(isaret)
        en_az = min(range(len(sayac)), key=lambda i: sayac[i])
        renk = PALETTES.get(self._mode, PALETTES["light"])
        satirlar = "".join(
            f"<tr><td style='padding:2px 12px 2px 0; color:{renk['accent']}; font-weight:700;'>"
            f"{n}/{sorular}</td><td style='padding:2px 0;'>"
            f"{html.escape(t(f'interview.voice_check_{i + 1}'))}</td></tr>"
            for i, n in enumerate(sayac))
        self._confidence.setText(
            f"<table cellspacing='0'>{satirlar}</table><p style='margin-top:8px;'>"
            + html.escape(t("interview.voice_advice", check=t(f"interview.voice_check_{en_az + 1}")))
            + "</p>")

    def _case_target(self) -> str:
        """Vaka türünün açılması için Makine Öğrenmesi'nde bitirilecek bölümün adı."""
        if self._kind != "case":
            return ""
        patika = next((tr for tr in self._catalog.tracks if tr.id == "machine-learning"), None)
        if patika is None:
            return ""
        sira = [f"{ch.id}/{s.id}" for ch in patika.chapters for s in ch.sections]
        gerek = select.KINDS["case"]["case"] * select.KINDS["case"]["min_sessions"]
        hedef = interview_cases.opening_section(content_dir(), sira, gerek)
        return self._section_title(*hedef.split("/", 1)) if hedef else ""

    def _section_title(self, chapter: str, section: str) -> str:
        s = self._catalog.section(chapter, section)
        return self._language.pick(s.title) if s is not None else section

    def _render_advice(self) -> None:
        t = self._language.t
        while self._advice_rows.count():
            oge = self._advice_rows.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
            elif oge.layout() is not None:
                _clear_layout(oge.layout())
        self._advice_title.setText(t("interview.advice_title"))
        if not self._advice:
            self._advice_rows.addWidget(self._label("muted"))
            self._advice_rows.itemAt(0).widget().setText(t("interview.advice_none"))
            return
        for sira, oneri in enumerate(self._advice):
            satir = QFrame()
            satir.setProperty("role", "option-row")
            yatay = QHBoxLayout(satir)
            yatay.setContentsMargins(SPACING["md"], 10, SPACING["md"], 10)
            yatay.setSpacing(SPACING["sm"])
            eylem = oneri.action
            parametre = dict(oneri.params)
            if eylem.get("section"):
                parametre["section"] = self._section_title(eylem["chapter"], eylem["section"])
            if eylem.get("type") == "terms" or eylem.get("module"):
                ch = self._catalog.chapter(eylem.get("module") or eylem["chapter"])
                parametre["module"] = self._language.pick(ch.title) if ch else eylem["chapter"]
            metin = QLabel(t(oneri.text_key, **parametre))
            metin.setWordWrap(True)
            yatay.addWidget(metin, 1)
            dugme_metni = {"lesson": "interview.go_lesson", "section": "interview.go_section",
                           "review": "interview.add_review", "terms": "interview.add_terms"}
            if eylem.get("type") in dugme_metni:
                d = self._button("primary" if sira == 0 else "ghost",
                                 lambda _c=False, a=oneri: self._run_advice(a))
                d.setText(t(dugme_metni[eylem["type"]]))
                yatay.addWidget(d, 0, Qt.AlignmentFlag.AlignVCenter)
                oneri.button = d
            self._advice_rows.addWidget(satir)

    def _spot_target(self, chapter: str, section_id: str, index: int) -> dict:
        """Sorunun ders (ya da not) başlığı; bulunamazsa bölümün başı."""
        hedef = {"type": "lesson", "chapter": chapter, "section": section_id, "anchor": ""}
        section = self._catalog.section(chapter, section_id)
        if section is None or index < 0:
            return hedef
        dil = self._language.language
        sorular = review_box.load_questions(section, dil)
        if not 0 <= index < len(sorular):
            return hedef
        yer = quiz_spots.for_section(section, dil).spot(index, sorular[index])
        if yer is None:
            return hedef
        if yer.in_notes:
            return {"type": "course_note", "chapter": chapter, "section": section_id,
                    "document": yer.note, "anchor": yer.anchor}
        hedef["anchor"] = yer.anchor
        return hedef

    def _run_advice(self, oneri) -> None:
        eylem = oneri.action
        tur = eylem.get("type")
        if tur == "lesson":
            self.spot_requested.emit(self._spot_target(eylem["chapter"], eylem["section"],
                                                       eylem.get("index", -1)))
        elif tur == "section":
            self.spot_requested.emit({"type": "lesson", "chapter": eylem["chapter"],
                                      "section": eylem["section"], "anchor": ""})
        elif tur == "review":
            yarin = (self._today or date.today()) + timedelta(days=1)
            for chapter, section_id, index in eylem["items"]:
                section = self._catalog.section(chapter, section_id)
                sorular = review_box.load_questions(section, "tr") if section else []
                if 0 <= index < len(sorular):
                    self._store.add_review_items(chapter, section_id,
                                                 [(index, review_box.question_key(sorular[index]))], yarin)
            self._mark_done(oneri)
        elif tur == "terms":
            mevcut = review_box.term_ids(self._store)
            for term in glossary.load():
                if eylem["chapter"] in glossary.chapters_of(term) and term["id"] not in mevcut:
                    review_box.add_term(self._store, term["id"], self._today)
            self._mark_done(oneri)

    def _mark_done(self, oneri) -> None:
        d = getattr(oneri, "button", None)
        if d is not None:
            d.setText(self._language.t("interview.added"))
            d.setEnabled(False)
        self.review_changed.emit()

    def _go_home(self) -> None:
        self._stack.setCurrentWidget(self._home)
        self.refresh()

    def _again(self) -> None:
        self._go_home()
        if self._start_button.isEnabled():
            self.start()

    # --- cevaplarım --------------------------------------------------------------

    def _build_answers(self) -> QWidget:
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        d = QVBoxLayout(sayfa)
        d.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], 0)
        d.setSpacing(SPACING["sm"])
        ust = QHBoxLayout()
        self._answers_back = self._button("ghost", lambda: self._stack.setCurrentWidget(self._result))
        ust.addWidget(self._answers_back)
        self._answers_title = self._label("qcard-title")
        ust.addWidget(self._answers_title)
        ust.addStretch(1)
        d.addLayout(ust)
        self._answers_holder = QVBoxLayout()
        d.addLayout(self._answers_holder, 1)
        return sayfa

    def _open_answers(self) -> None:
        if self._answers_view is None:
            from .lesson_view import LessonView

            self._answers_view = LessonView(self._language, compact=False)
            self._answers_view.action.connect(self._on_answers_action)
            self._answers_view.set_mode(self._mode)
            self._answers_holder.addWidget(self._answers_view)
        self._answers_view.show_text(self.answers_markdown())
        self._stack.setCurrentWidget(self._answers)

    def answers_markdown(self) -> str:
        """Son provanın soru soru dökümü (madde metni prova dilinde)."""
        t = self._language.t
        maddeler = self._session.shown_items
        sonuclar = self._session.results(True)
        dil = PinnedLanguage(self._language, self._session._code)  # noqa: SLF001
        parcalar = []
        for n, (item, sonuc) in enumerate(zip(maddeler, sonuclar), start=1):
            if item.type == "voice":
                parcalar.append(self._voice_markdown(n, item, sonuc[0], dil))
                continue
            if item.type == "match":
                isaret = f"{sum(1 for s in sonuc if s['correct'])}/{len(sonuc)}"
            else:
                isaret = "✓" if sonuc[0]["correct"] else "✕"
            parcalar.append(f"### {n}. {t(f'interview.type_{item.type}')} {isaret}")
            if item.type == "match":
                tanimlar = item.payload["definitions"]
                satirlar = []
                for term, s in zip(item.payload["terms"], sonuc):
                    dogru = next(i for i, d in enumerate(tanimlar) if d["term"] == term["id"])
                    secilen = s.get("chosen")
                    yazi = MATCH_LETTERS[secilen] if secilen is not None else "–"
                    satirlar.append(f"- {'✓' if s['correct'] else '✕'} **{term['title']}**: "
                                    f"{t('interview.answer_yours')} {yazi} · {t('interview.answer_right')} "
                                    f"{MATCH_LETTERS[dogru]}. {tanimlar[dogru]['text']}")
                parcalar.append("\n".join(satirlar))
                continue
            soru = item.payload["question"]
            parcalar.append(dil.pick(soru.get("text"), ""))
            secilen = sonuc[0].get("chosen")
            if item.type == "mc":
                secenekler = dil.pick(soru.get("options"), []) or []
                dogru = int(soru.get("answer", -1))
                satirlar = []
                if secilen is None:
                    satirlar.append(f"- {t('interview.answer_blank')}")
                elif not sonuc[0]["correct"] and 0 <= secilen < len(secenekler):
                    satirlar.append(f"- ✕ **{t('interview.answer_yours')}** {secenekler[secilen]}")
                if 0 <= dogru < len(secenekler):
                    satirlar.append(f"- ✓ **{t('interview.answer_right')}** {secenekler[dogru]}")
            else:
                karar = {True: t("interview.true"), False: t("interview.false")}
                satirlar = [f"- **{t('interview.proposed')}** {item.payload['statement']}",
                            f"- **{t('interview.answer_yours')}** "
                            + (karar[bool(secilen)] if secilen is not None else t("interview.answer_blank")),
                            f"- **{t('interview.answer_right')}** {karar[bool(item.payload['true'])]}"]
                if not item.payload["true"]:
                    secenekler = dil.pick(soru.get("options"), []) or []
                    dogru = int(soru.get("answer", -1))
                    if 0 <= dogru < len(secenekler):
                        satirlar.append(f"- ✓ **{t('interview.answer_correct_option')}** {secenekler[dogru]}")
            if sonuc[0].get("confidence") == interview_grade.GUESS:
                satirlar.append(f"- *{t('interview.answer_guess')}*")
            parcalar.append("\n".join(satirlar))
            aciklama = dil.pick(soru.get("explanation"), "")
            if aciklama:
                parcalar.append("\n".join(f"> {s}" for s in aciklama.splitlines()))
            if not sonuc[0]["correct"] and item.places[0].get("chapter"):
                yer = item.places[0]
                baslik = html.escape(self._section_title(yer["chapter"], yer["section"]))
                parcalar.append(f'<a class="spot" href="app:{SPOT_LINK}{n - 1}">'
                                f'{t("interview.answer_go", title=baslik)}</a>')
        return "\n\n".join(parcalar)

    def _voice_markdown(self, n: int, item, sonuc: dict, dil) -> str:
        """Sesli prova maddesi: soru, işaretlenenler, örnek güçlü cevap."""
        t = self._language.t
        soru = item.payload["question"]
        isaretler = sonuc.get("checks") or []
        satirlar = [f"### {n}. {t('interview.type_voice')} {sum(map(bool, isaretler))}/{len(isaretler)}",
                    dil.pick(soru.get("text"), ""), ""]
        for i, isaret in enumerate(isaretler):
            satirlar.append(f"- {'✓' if isaret else '○'} {t(f'interview.voice_check_{i + 1}')}")
        secenekler = dil.pick(soru.get("options"), []) or []
        dogru = int(soru.get("answer", -1))
        if 0 <= dogru < len(secenekler):
            satirlar += ["", f"**{t('interview.voice_model_title').capitalize()}**", "",
                         f"> {secenekler[dogru]}"]
        return "\n".join(satirlar)

    def _on_answers_action(self, action: str) -> None:
        if not action.startswith(SPOT_LINK):
            return
        try:
            item = self._session.items[int(action[len(SPOT_LINK):])]
        except (ValueError, IndexError):
            return
        yer = item.places[0]
        self.spot_requested.emit(self._spot_target(yer["chapter"], yer["section"], yer["index"]))

    # --- tema ve dil ----------------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for kart in (self._result_card, self._advice_card):
            kart.set_mode(mode)
        for satir in self._kind_buttons.values():
            satir.set_mode(mode)
        self._unfinished.set_mode(mode)
        renk = PALETTES.get(mode, PALETTES["light"])
        self._start_button.setIcon(icon("ui-play", renk["on_accent"], START_ICON, stroke=1.75))
        self._start_button.setIconSize(QSize(START_ICON, START_ICON))
        for tile in self._tiles.values():
            tile.apply_palette()
        self._session.set_mode(mode)
        if self._answers_view is not None:
            self._answers_view.set_mode(mode)

    def retranslate(self) -> None:
        t = self._language.t
        self._intro.setText(t("interview.intro"))
        self._run_title.setText(t("interview.this_run"))
        self._render_kind_rows()
        self._no_tracks.setText(t("interview.no_tracks"))
        self._tracks_value.setToolTip(t("interview.tracks_pick"))
        self._unfinished_label.setText(t("interview.unfinished"))
        self._lang_title.setText(t("interview.prova_language"))
        self._render_kind()
        self._history_title.setText(t("interview.history_title"))
        self._answers_button.setText(t("interview.answers"))
        self._home_button.setText(t("interview.home"))
        self._again_button.setText(t("interview.again"))
        self._answers_back.setText("←  " + t("interview.back_result"))
        self._answers_title.setText(t("interview.answers"))
        self._session.retranslate()
        for tid, d in self._track_buttons.items():
            track = next((tr for tr in self._catalog.tracks if tr.id == tid), None)
            if track is not None:
                d.setText(self._language.pick(track.title))
        if not self._session.running and self._loaded:
            if self._stack.currentWidget() is self._home:
                self._render_pool()
                self._render_history()
            elif self._stack.currentWidget() is self._result:
                self._render_result()
            elif self._stack.currentWidget() is self._answers and self._answers_view is not None:
                self._answers_view.show_text(self.answers_markdown())


def _history_row(cells: tuple[str, ...]) -> QFrame:
    """Son provalar tablosunun satırı (prototip `.son-provalar td`): ilk hücre
    metin renginde, ötekiler ikincil; altta ince çizgi."""
    satir = QFrame()
    satir.setProperty("role", "run-history-row")
    yatay = QHBoxLayout(satir)
    yatay.setContentsMargins(4, 9, 4, 9)
    yatay.setSpacing(8)
    for i, (metin, pay) in enumerate(zip(cells, HISTORY_COLUMNS)):
        hucre = QLabel(metin)
        hucre.setProperty("role", "run-history-first" if i == 0 else "run-history-cell")
        # Sütunlar esneme payıyla: genişlik içerikten değil tablodan gelsin.
        hucre.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        yatay.addWidget(hucre, pay)
    return satir


class KindRow(QPushButton):
    """Prova türü satırı (prototip `.tur-liste button`): radyo, ad ve kısa
    açıklama, sağda süre. Satırın tamamı tıklanıyor; yazılar fareyi geçiriyor."""

    def __init__(self) -> None:
        super().__init__()
        self.setCheckable(True)
        self.setProperty("variant", "kind-row")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        yatay = QHBoxLayout(self)
        yatay.setContentsMargins(14, 13, 14, 13)
        yatay.setSpacing(12)
        self._mark = RadioMark(self)
        yatay.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignTop)
        yazi = QVBoxLayout()
        yazi.setSpacing(3)
        self._name = QLabel()
        self._name.setProperty("role", "kind-name")
        self._desc = QLabel()
        self._desc.setProperty("role", "kind-desc")
        self._desc.setWordWrap(False)
        yazi.addWidget(self._name)
        yazi.addWidget(self._desc)
        yatay.addLayout(yazi, 1)
        self._minutes = QLabel()
        self._minutes.setProperty("role", "kind-minutes")
        yatay.addWidget(self._minutes, 0, Qt.AlignmentFlag.AlignTop)
        for etiket in (self._name, self._desc, self._minutes):
            etiket.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.toggled.connect(lambda _on: self._mark.update())

    def set_texts(self, name: str, desc: str, minutes: str, tooltip: str) -> None:
        self._name.setText(name)
        self._desc.setText(desc)
        self._minutes.setText(minutes)
        self.setToolTip(tooltip)

    def set_mode(self, mode: str) -> None:
        self._mark.set_mode(mode)

    def set_last(self, last: bool) -> None:
        """Son satırın alt çizgisi yok: panelin kenarı orada."""
        self.setProperty("last", last)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.layout().sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.layout().minimumSize()


class RadioMark(QWidget):
    """Radyo işareti (prototip `.radyo`): boşken 1,5 px çizgi, seçiliyken
    5 px altın halka."""

    SIZE = 16

    def __init__(self, row: KindRow) -> None:
        super().__init__(row)
        self._row = row
        self.setFixedSize(self.SIZE, self.SIZE + 2)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._mode = "dark"

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        renk = PALETTES.get(self._mode, PALETTES["light"])
        boya = QPainter(self)
        boya.setRenderHint(QPainter.RenderHint.Antialiasing)
        boya.setBrush(Qt.BrushStyle.NoBrush)
        # Üstten 2 px: başlık satırıyla aynı hizada (prototip `margin-top: 2px`).
        if self._row.isChecked():
            boya.setPen(QPen(QColor(renk["accent_mark"]), 5))
            # Kalem çizginin ortasından çiziyor: 11 px çember + 5 px = 16 px dış, 6 px iç.
            boya.drawEllipse(QRectF(2.5, 4.5, 11, 11))
        else:
            boya.setPen(QPen(QColor(renk["border_strong"]), 1.5))
            boya.drawEllipse(QRectF(0.75, 2.75, self.SIZE - 1.5, self.SIZE - 1.5))


class LanguageSwitch(QFrame):
    """Prova dili seçici (prototip `.segment`): yüzey basamağında iki düğme,
    seçili olan bir basamak açık zeminde. `SegmentedControl` ile aynı arayüz
    (`current`, `set_current`, `changed`)."""

    changed = Signal(int)

    def __init__(self, items: list[str]) -> None:
        super().__init__()
        self.setProperty("role", "run-segment")
        yatay = QHBoxLayout(self)
        yatay.setContentsMargins(2, 2, 2, 2)
        yatay.setSpacing(0)
        self._buttons: list[QPushButton] = []
        for i, metin in enumerate(items):
            dugme = QPushButton(metin)
            dugme.setProperty("variant", "run-segment")
            dugme.setCheckable(True)
            dugme.setCursor(Qt.CursorShape.PointingHandCursor)
            dugme.clicked.connect(lambda _c=False, n=i: self.set_current(n))
            self._buttons.append(dugme)
            yatay.addWidget(dugme)
        self._current = 0
        self._buttons[0].setChecked(True)

    @property
    def current(self) -> int:
        return self._current

    def set_current(self, index: int, notify: bool = True) -> None:
        for i, dugme in enumerate(self._buttons):
            dugme.setChecked(i == index)
        if index == self._current:
            return
        self._current = index
        if notify:
            self.changed.emit(index)


class TrackPopup(QFrame):
    """Patika seçimi: "Patikalar" satırına basınca açılan küçük panel; bitmiş
    bölümü olan patikalar açılıp kapanan düğmeler (önceki ekrandaki gibi)."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setProperty("role", "run-popup")
        self.setFixedWidth(TRACK_POPUP_WIDTH)
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(12, 12, 12, 12)
        duzen.setSpacing(SPACING["sm"])
        # Düğmeler doğal genişlikte, sığmayan alt satıra.
        self.grid = FlowLayout(spacing=SPACING["xs"])
        duzen.addLayout(self.grid)
        self.empty = QLabel()
        self.empty.setProperty("role", "muted")
        self.empty.setWordWrap(True)
        duzen.addWidget(self.empty)

    def open_below(self, anchor: QWidget) -> None:
        """Bağlı düğmenin altında, sağ kenarı düğmeyle hizalı açılır."""
        self.adjustSize()
        sag_alt = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height() + 6))
        self.move(sag_alt.x() - self.width(), sag_alt.y())
        self.show()


def _clear_layout(layout) -> None:
    while layout.count():
        oge = layout.takeAt(0)
        if oge.widget() is not None:
            oge.widget().deleteLater()
