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
from datetime import date, timedelta

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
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
from ..resources.theme.tokens import PALETTES, SPACING
from ..widgets.common import Card, SegmentedControl
from ..widgets.flow_layout import FlowLayout
from ..widgets.toggle_switch import ToggleSwitch
from .attempt_history import when
from .interview_session import MATCH_LETTERS, PinnedLanguage, SessionPage, VoiceCard
from .quiz_view import StatTile

PAGE_WIDTH = 860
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

    def _centered(self, inner: QWidget) -> QWidget:
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        dis = QHBoxLayout(sayfa)
        dis.setContentsMargins(SPACING["xl"], SPACING["lg"], SPACING["xl"], SPACING["lg"])
        dis.addStretch(1)
        inner.setMaximumWidth(PAGE_WIDTH)
        dis.addWidget(inner, 100)
        dis.addStretch(1)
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
        ic = QWidget()
        ic.setProperty("role", "bare")
        d = QVBoxLayout(ic)
        d.setContentsMargins(0, 0, 0, 0)
        d.setSpacing(SPACING["md"])
        self._intro = self._label("muted", wrap=True)
        d.addWidget(self._intro)

        kayitli_tur = self._store.setting("interview_kind", "")
        self._kind = kayitli_tur if kayitli_tur in select.KINDS else "technical"
        kart = Card(padding=SPACING["lg"])
        self._setup_card = kart
        b = kart.body
        b.setSpacing(SPACING["sm"])
        self._kind_title = self._label("eyebrow")
        b.addWidget(self._kind_title)
        turler = QHBoxLayout()
        turler.setSpacing(SPACING["sm"])
        self._kind_buttons: dict[str, QPushButton] = {}
        for tur in list(select.KINDS) + list(select.SOON):
            dugme = QPushButton()
            dugme.setProperty("variant", "timer-preset")
            dugme.setCheckable(True)
            dugme.setEnabled(tur in select.KINDS)
            if tur not in select.KINDS:  # aşama 2–3: soluk, tıklanmaz (K9)
                soluk = QGraphicsOpacityEffect(dugme)
                soluk.setOpacity(0.45)
                dugme.setGraphicsEffect(soluk)
            dugme.setChecked(tur == self._kind)
            dugme.setCursor(Qt.CursorShape.PointingHandCursor)
            dugme.clicked.connect(lambda _c=False, k=tur: self._pick_kind(k))
            self._kind_buttons[tur] = dugme
            turler.addWidget(dugme)
        self._soon_label = self._label("muted")
        self._soon_label.setVisible(bool(select.SOON))
        turler.addWidget(self._soon_label)
        turler.addStretch(1)
        b.addLayout(turler)
        self._kind_desc = self._label("muted", wrap=True)
        b.addWidget(self._kind_desc)

        b.addSpacing(SPACING["xs"])
        self._tracks_title = self._label("eyebrow")
        b.addWidget(self._tracks_title)
        # Düğmeler doğal genişlikte, sığmayan alt satıra.
        self._tracks_grid = FlowLayout(spacing=SPACING["xs"])
        b.addLayout(self._tracks_grid)
        self._no_tracks = self._label("muted", wrap=True)
        b.addWidget(self._no_tracks)

        satir = QHBoxLayout()
        satir.setSpacing(SPACING["sm"])
        self._unfinished = ToggleSwitch()
        self._unfinished.set_checked(self._store.setting("interview_unfinished", "") == "1", animate=False)
        self._unfinished.toggled.connect(self._on_unfinished)
        satir.addWidget(self._unfinished)
        self._unfinished_label = QLabel()
        satir.addWidget(self._unfinished_label)
        satir.addStretch(1)
        self._lang_title = self._label("muted")
        satir.addWidget(self._lang_title)
        self._lang_segments = SegmentedControl()
        self._lang_segments.set_items(["Türkçe", "English"])
        self._lang_segments.set_current(LANGUAGES.index(self._language.language), notify=False)
        self._lang_segments.changed.connect(self._on_language_pick)
        satir.addWidget(self._lang_segments)
        b.addLayout(satir)

        alt = QHBoxLayout()
        alt.setSpacing(SPACING["md"])
        self._pool_label = self._label("subtitle", wrap=True)
        alt.addWidget(self._pool_label, 1)
        self._start_button = self._button("primary", self.start)
        alt.addWidget(self._start_button, 0, Qt.AlignmentFlag.AlignVCenter)
        b.addLayout(alt)
        d.addWidget(kart)

        gecmis = Card(padding=SPACING["lg"])
        self._history_card = gecmis
        self._history_title = self._label("eyebrow")
        gecmis.body.addWidget(self._history_title)
        self._history_rows = QVBoxLayout()
        self._history_rows.setSpacing(4)
        gecmis.body.addLayout(self._history_rows)
        d.addWidget(gecmis)
        d.addStretch(1)
        return self._centered(ic)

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
        self._kind_desc.setText(t(f"interview.kind_{self._kind}_desc", minutes=dakika))
        self._start_button.setText(t("interview.start", minutes=dakika))
        # Davranışsal ve İngilizce ifade patikaya bağlı değil: seçim soluk.
        teknik = self._kind not in SOFT_KINDS
        for d in self._track_buttons.values():
            d.setEnabled(teknik)
        self._unfinished.setEnabled(teknik)
        self._unfinished_label.setEnabled(teknik)
        self._tracks_title.setText(self._language.t(
            "interview.tracks_title" if teknik else "interview.tracks_all"))

    def _history(self) -> select.History:
        return select.History.from_rows(self._store.interview_items(),
                                        [s["id"] for s in self._store.interview_sessions()])

    def _render_pool(self) -> None:
        QTimer.singleShot(0, self._fit_home)  # açıklama ve havuz satırının boyu değişiyor
        t = self._language.t
        kavramlar = self._concepts(self._sections())
        istatistik = select.pool_stats(kavramlar, self._history(), self._kind)
        self._pool_stats = istatistik
        if self._kind not in SOFT_KINDS and not self._selected_tracks():
            self._pool_label.setText(t("interview.pool_empty"))
        elif not istatistik.total:
            self._pool_label.setText(t(f"interview.pool_empty_{self._kind}",
                                       section=self._case_target()))
        elif not istatistik.can_start:
            anahtar = "interview.pool_small_case" if self._kind == "case" else "interview.pool_small"
            self._pool_label.setText(t(anahtar, sessions=istatistik.capacity, need=istatistik.need,
                                       section=self._case_target()))
        elif istatistik.sessions_left == 0:
            anahtar = "interview.pool_spent_case" if self._kind == "case" else "interview.pool_spent"
            self._pool_label.setText(t(anahtar))
        elif istatistik.sessions_left >= select.SIMULATE_UNDER:
            # Bölmeyle tahmin iyimser (ilk tekrar beklenenden önce gelebiliyor);
            # sayı yalnızca seçici çalıştırılarak ölçülünce yazılıyor.
            self._pool_label.setText(t("interview.pool_many", unseen=istatistik.unseen,
                                       sessions=select.SIMULATE_UNDER))
        else:
            anahtar = "interview.pool_case" if self._kind == "case" else "interview.pool"
            self._pool_label.setText(t(anahtar, unseen=istatistik.unseen,
                                       sessions=istatistik.sessions_left))
        self._start_button.setEnabled(bool(istatistik.total) and istatistik.can_start)

    def _render_history(self) -> None:
        t = self._language.t
        while self._history_rows.count():
            oge = self._history_rows.takeAt(0)
            if oge.widget() is not None:
                oge.widget().deleteLater()
        oturumlar = self._store.interview_sessions(HISTORY_ROWS)
        self._history_card.setVisible(bool(oturumlar))
        for s in oturumlar:
            zaman = when(self._language, s["started_at"])
            tur = t(f"interview.kind_{s['kind']}")
            if s["abandoned"] or s["score"] is None:
                durum = t("interview.history_abandoned")
            else:
                durum = f"%{int(s['score'])}" if self._language.language == "tr" else f"{int(s['score'])}%"
                if s["kind"] == "voice":
                    durum = t("interview.history_self", score=durum)
            satir = QLabel(f"{zaman}  ·  {tur}  ·  {s['language'].upper()}  ·  {durum}")
            satir.setProperty("role", "muted")
            self._history_rows.addWidget(satir)
        QTimer.singleShot(0, self._fit_home)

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
        for kart in (self._setup_card, self._history_card, self._result_card, self._advice_card):
            kart.set_mode(mode)
        renk = PALETTES.get(mode, PALETTES["light"])
        # Ayarlar penceresindeki anahtarlarla aynı renkler (`settings_dialog`).
        self._unfinished.set_colors(renk["border"], renk["accent"],
                                    renk["surface"] if mode == "dark" else "#FFFFFF",
                                    renk["border_strong"])
        for tile in self._tiles.values():
            tile.apply_palette()
        self._session.set_mode(mode)
        if self._answers_view is not None:
            self._answers_view.set_mode(mode)

    def retranslate(self) -> None:
        t = self._language.t
        self._intro.setText(t("interview.intro"))
        self._kind_title.setText(t("interview.kind_title"))
        for tur, d in self._kind_buttons.items():
            d.setText(t(f"interview.kind_{tur}"))
            d.setToolTip("" if tur in select.KINDS else t("interview.soon"))
        self._soon_label.setText("← " + t("interview.soon"))
        self._no_tracks.setText(t("interview.no_tracks"))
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


def _clear_layout(layout) -> None:
    while layout.count():
        oge = layout.takeAt(0)
        if oge.widget() is not None:
            oge.widget().deleteLater()
