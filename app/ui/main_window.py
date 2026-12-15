"""Ana pencere.

Yapı: solda dar ikon şeridi, sağında o an açık olan ekran. Ekranlar arasında
geçiş `QStackedWidget` ile yapılıyor.

Ekranlar:
  journey   — modül kartları ve öğrenme yolu
  topic     — bir bölümün içeriği
  roadmap   — hangi patikanın hangi sırayla çalışılacağı (Rotalar)
  notes     — kullanıcının kendi notları (Notlarım)
  profile   — kullanıcı bilgileri ve istatistikler
  releases  — sürüm notları
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from PySide6.QtCore import QEvent, QRect, QThread, Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core import animations, text_size
from ..core.catalog import Catalog
from ..widgets import motion, text_scale
from ..widgets.fade_stack import BACK, FORWARD, FadeStack, morph_into
from ..core.discord_presence import (
    BUTTON_LABEL,
    PROJECT_URL,
    RELEASES_URL,
    DiscordPresence,
)
from ..core.language import LanguageManager
from ..core.progress import ProgressStore
from ..core.unlock import is_unlocked
from ..core.theme import ThemeManager
from ..paths import content_dir, is_frozen, user_data_dir
from ..version import APP_VERSION, CONTENT_VERSION
from .header import ScreenHeader
from ..widgets.common import HairlineFrame, SegmentedControl
from .about_view import SECTIONS as ABOUT_SECTIONS, AboutView
from .exit_dialog import ExitDialog
from .modal import Backdrop
from . import titlebar
from ..resources.theme.tokens import CONFETTI
from .journey_view import JourneyView
from .notebook_view import NotebookView
from .search_palette import SearchPalette
from ..core.search import SearchItem, cached_index, content_signature, plain
from .profile_view import ProfileView
from .quiver import QuiverMenu
from .release_view import ReleaseView, latest_version as latest_release
from .roadmap_view import RoadmapView
from .settings_dialog import SettingsDialog
from .update_check import StarWorker, UpdateWorker
from .update_notice import UpdateNoticeDialog
from ..core import updates
from ..widgets.toast import ToastData, ToastManager
from ..widgets.confetti import Confetti
from ..resources.logos import logo_key
from ..resources.medals import TIER_ACCENTS, tier_of
from ..resources.theme.tokens import PALETTES, SPACING
from ..widgets.shortcut_panel import ShortcutPanel
from PySide6.QtWidgets import QApplication
from ..core import badges as badge_core
from ..core import levels as level_core
from ..core import github_stars
from ..core.celebration_sound import CelebrationSound
from ..core import study_timer as timer_core
from ..core import review_box, weekly_goal
from ..widgets.study_timer_ui import TimerChip, TimerPanel
from ..widgets.fade_stack import FORWARD as _FORWARD

if TYPE_CHECKING:
    # Bölüm ekranı tarayıcı bileşenini yüklüyor; ilk gerektiğinde içe aktarılıyor.
    from .topic_view import TopicView


class Screen(QWidget):
    """Başlık şeridi ve içerikten oluşan basit bir ekran kabı."""

    def __init__(self, header: ScreenHeader, body: QWidget, subbar: QWidget | None = None) -> None:
        super().__init__()
        self.header = header
        self.body = body

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(header)
        if subbar is not None:
            layout.addWidget(subbar)
        layout.addWidget(body, 1)


class _Slot(QWidget):
    """Ekranın gövdesi; içindeki görünüm ilk gerektiğinde konuyor."""

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "bare")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

    def fill(self, view: QWidget) -> None:
        self.layout().addWidget(view)


# Discord'da bölüm dışındaki ekranların alt satırı (üst satır ekranın adı,
# `nav.<anahtar>`). Rotalar'ın alt satırı seçili rotadan üretiliyor.
SCREEN_PRESENCE = {
    "roadmap": "presence.route",
    "interview": "presence.interview",
    "notes": "presence.notes",
    "profile": "presence.profile",
    "about": "presence.about",
    "releases": "presence.releases",
}


# Sadağın açık / kapalı durumu (yeniden açılışta aynı kalıyor).
QUIVER_KEY = "quiver_open"


def _subbar(control: QWidget) -> HairlineFrame:
    """Başlığın altındaki ortalanmış şerit; ekranın sekme seçicisi burada durur."""
    bar = HairlineFrame()
    bar.setProperty("role", "subbar")
    alt = QHBoxLayout(bar)
    alt.setContentsMargins(SPACING["lg"], SPACING["sm"] + 2, SPACING["lg"], SPACING["sm"] + 2)
    alt.addStretch(1)
    alt.addWidget(control)
    alt.addStretch(1)
    return bar


class MainWindow(QMainWindow):
    """Uygulamanın ana penceresi."""

    def __init__(
        self,
        language: LanguageManager,
        theme: ThemeManager,
        store: ProgressStore,
    ) -> None:
        # Soğuk açılışta (bilgisayar yeni açılmışken) bu kurucu 14,7 sn
        # sürüyor, sıcakta 1,5 sn (27 Ekim). Hangi adımın uzadığını görmek
        # için adım süreleri toplanıyor; `main.py` günlüğe yazıyor.
        self.build_steps: list[tuple[str, float]] = []
        self._step_started = time.monotonic()
        super().__init__()
        self._language = language
        self._theme = theme
        self._store = store
        self._store.mark_seen()
        self._build_step("qt_pencere")
        self._catalog = Catalog.load(content_dir())
        self._build_step("katalog")
        # Bitmiş bölüm bitmiş kalır: ekranlar kurulmadan önce işaretleniyor
        # (sonradan alıştırma eklenen bölümler; `core/completion.py`).
        from ..core import completion

        completion.stamp(self._catalog, self._store)
        # Tekrar kutusu açılmadan önceki sınavların yanlışları (bir kez).
        review_box.backfill(self._store)
        self._build_step("tamamlanma")
        # Animasyonlar ayarı ekranlar kurulmadan önce: ilk girişler de ona uyuyor.
        motion.set_enabled(animations.enabled(store))
        # Yazı boyu da ekranlar kurulmadan önce: belgeler ilk çizimde doğru boyda.
        text_scale.set_scale(text_size.scale(text_size.current(store)))

        # Discord'da "Odyssey kullanıyor" yazısı. Discord kapalıysa ya da
        # kurulu değilse hiçbir şey olmuyor; ayrı bir iş parçacığında
        # dönüyor ve arayüzü hiçbir koşulda bekletmiyor.
        self._presence = DiscordPresence(self._store)
        self._presence_where = ("", "")
        # Bölüm dışındayken hangi ekranda olunduğu (şeritteki anahtar).
        # Önce her ekran "Öğrenme yolunda" yazıyordu; Rotalar'da ya da
        # Notlarım'da olan kişi Discord'da görünmüyordu (Alican).
        self._presence_screen = "journey"

        self.resize(1400, 900)
        self.setMinimumSize(1080, 700)

        # Güncelleme için kapanırken çıkış onayı sorulmuyor (`close_for_update`).
        self._closing_for_update = False

        # Klavye kısayollarının listesi; alt şeritteki klavye düğmesi ve F1.
        self._shortcut_panel = ShortcutPanel(language, self)
        # Hızlı başvuru çekmecesi: ilk açılışta kuruluyor (Ctrl+R, alt şerit).
        self._reference = None

        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # İçerik tek sütun (yeni tasarım §3): sol şerit ve alt şerit kalktı;
        # bütün menü sol alttaki sadakta, sayfanın üstünde yüzüyor.
        self._central = central
        self._stack = FadeStack()
        root.addWidget(self._stack, 1)
        self._build_step("iskelet")

        self._build_screens()
        self._build_step("ekranlar")

        # Bölüm bitince ve rozet kazanılınca sağ altta beliren kartlar. Alt
        # şeridin hemen üstüne diziliyorlar. Pencere ilk kez görünene kadar
        # gelen kartlar bekletiliyor (`_flush_toasts`): açılışta pencere
        # görünmezken ısınma turu dönüyor, kart orada harcanırdı.
        self._toasts = ToastManager(central, self._toast_anchor, lambda: language.t("toast.close"))
        self._toasts.on_activated = self._on_toast
        self._toast_ready = False
        self._pending_toasts: list[ToastData] = []
        # Kartla birlikte kısa bir ses. Aynı anda gelen kartlar (bölüm ve
        # onunla kazanılan rozetler) tek ses çalıyor: türler bu olay turu
        # boyunca toplanıyor, bir sonrakinde çalınıyor (`_play_sound`).
        self._sound = CelebrationSound(store)
        self._sound_kinds: set[str] = set()
        # Açılıştaki biten bölümler; yalnızca bundan sonra bitenler kutlanıyor.
        self._done_sections = badge_core.completed_sections(self._catalog, self._store)
        self._build_step("biten_bolumler")

        # Sol alttaki GitHub yıldızı: önce son bilinen sayı, sonra arka planda
        # güncel olanı (`start_update_check` sırasında).
        self._star_worker: StarWorker | None = None
        self._star_checked_at = 0.0
        # Kapanış başladı: yıldız artık sorulmuyor (`closeEvent`).
        self._shutting_down = False
        self._star_timer = QTimer(self)
        self._star_timer.setInterval(github_stars.REFRESH_SEC * 1000)
        self._star_timer.timeout.connect(self._check_stars)

        # Genel arama kutusu: pencerenin üstünde, kapalı başlıyor. Katalogun
        # dizini dil başına bir kez kuruluyor (dosya okuma), notlar ve
        # ekranlar her açılışta tazeleniyor.
        self._search_index: tuple[str, list] = ("", [])
        self._index_thread: threading.Thread | None = None
        self._search = SearchPalette(language, self)
        self._search.set_provider(self._search_items, self._search_locked)
        # Bölüm sonuçlarında patika logosu için katalog.
        self._search._delegate.catalog = self._catalog  # noqa: SLF001
        self._search.activated.connect(self._on_search)
        # Her başlıktaki arama kutusu aynı aramayı açıyor (Ctrl+K).
        for header in (self._journey_header, self._profile_header, self._roadmap_header,
                       self._interview_header, self._notebook_header, self._about_header,
                       self._releases_header):
            header.search_clicked.connect(self._search.toggle)

        # Sadak: bütün menü sol altta, kişi kapatana kadar açık (durum saklanıyor).
        self._quiver = QuiverMenu(language, central)
        self._quiver.navigate.connect(self._navigate)
        self._quiver.tool.connect(self._on_quiver_tool)
        self._quiver.set_open(store.setting(QUIVER_KEY, "") == "1", animate=False)
        self._quiver.toggled.connect(
            lambda acik: self._store.set_setting(QUIVER_KEY, "1" if acik else "0"))

        self._install_shortcuts()

        # GitHub yıldızı Hakkında'da: önce son bilinen sayı, sonra güncel olanı.
        self._stars = github_stars.cached(self._store)

        # Çalışma zamanlayıcısı: çalışırken başlık şeridinde aramanın solunda
        # küçük sayaç (boşken yer kaplamıyor); sadakta da düğmesi var.
        self._timer = timer_core.StudyTimer(store, parent=self)
        self._timer_chip = TimerChip(self._timer, language, central)
        self._timer_chip.clicked.connect(self._toggle_timer)
        self._timer_chip.hide()
        self._timer.changed.connect(self._place_timer_chip)
        self._stack.currentChanged.connect(lambda _i: self._place_timer_chip())
        self._timer.phase_finished.connect(self._on_timer_phase)
        self._timer_panel = TimerPanel(self._timer, store, language, self)
        self._build_step("arama_zamanlayici")

        language.language_changed.connect(self._on_language_changed)
        theme.theme_changed.connect(self._on_theme_changed)

        # Temayı pencere kendisi uyguluyor; çağıranın hatırlamasına gerek yok.
        self._on_theme_changed(theme.effective_mode)
        self._build_step("tema")

        self._navigate("journey")
        self._build_step("ogrenme_yolu")
        self._refresh_release_dot()
        self._refresh_progress()
        self._build_step("ilerleme")
        self.retranslate()
        self._build_step("ceviri")

        # Güncelleme denetimi açılışta bir kez, arka planda. Pencere
        # kurulurken başlatılmıyor: ağ yavaşsa açılışı bekletmesin diye
        # `start_update_check` ilk kare çizildikten sonra çağrılıyor.
        self._update_worker: UpdateWorker | None = None
        self._update_startup = False
        # Bulunan son güncelleme; şeritteki duyuruya tıklanınca gereken
        # bilgi burada duruyor.
        self._update_info = None

        # Uygulama günlerce açık kalabiliyor; o oturumda da üç saatte bir
        # bakılıyor. Zamanlayıcı yalnızca denetimi tetikliyor, kararı yine
        # `updates.should_check` veriyor.
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(updates.CHECK_INTERVAL_SEC * 1000)
        self._update_timer.timeout.connect(self._periodic_update_check)

        # Discord'daki yazı **en sonda** başlatılıyor: metin önce
        # hazırlanıyor, sonra bağlantı kuruluyor. Ters sırada ilk çerçeve
        # boş gidiyor ve kullanıcı bir an "Odyssey" dışında bir şey
        # görmüyordu.
        self._set_presence_location()
        self._presence.start()
        self._build_step("son")

    def _build_step(self, name: str) -> None:
        """Kurucunun bir adımının süresini `build_steps`'e ekler."""
        now = time.monotonic()
        self.build_steps.append((name, now - self._step_started))
        self._step_started = now

    # --- ekranlar ---------------------------------------------------------

    def _build_screens(self) -> None:
        # Öğrenme yolu
        self._journey = JourneyView(self._catalog, self._language, self._store)
        self._journey.section_opened.connect(self._open_section)
        self._journey.review_requested.connect(self._open_review)
        self._journey.spot_requested.connect(self._on_search)
        # Dersteki terim kartında "+ Tekrar kutusu" (`LessonView`); kutu değişince
        # karşılama kartındaki "Tekrar et" sayısı tazeleniyor.
        review_box.connect_live(self._store, self._journey.refresh)
        # Seviye tespiti kilitleri değiştiriyor; patika kartları ve rotalar tazelensin.
        self._journey.path.placement_finished.connect(self._journey.tracks.refresh)
        self._journey.view_changed.connect(self._update_headers)
        self._journey_header = ScreenHeader(self._language)
        self._journey_header.back_clicked.connect(self._journey_back)
        # Öğrenme Yolu içinde ekran değişince başlığın yalnız yazısı değişiyor;
        # şerit yerinde duruyor (yeni prototip: `#ust` sabit).
        # Sekmeli patikanın modül seçicisi (MAT 1 / MAT 2); başka yerde gizli.
        # Bölüm sekmeleri gibi başlığın altında, ortalanmış şeritte (Alican:
        # sağ üstte durmasın).
        self._journey_tabs = SegmentedControl()
        self._journey_tabs.changed.connect(self._on_journey_tab)
        self._journey_subbar = _subbar(self._journey_tabs)
        self._journey_subbar.hide()
        self._journey_screen = Screen(self._journey_header, self._journey, self._journey_subbar)

        # Bölüm içeriği ilk gerektiğinde kuruluyor (`_topic`).
        self._topic_view: TopicView | None = None

        # Profil
        self._profile = ProfileView(self._catalog, self._language, self._store)
        self._profile.saved.connect(self._journey.refresh)
        self._profile.settings_requested.connect(self._open_settings)
        self._profile_header = ScreenHeader(self._language)
        self._profile_screen = Screen(self._profile_header, self._profile)

        # Rotalar: hangi patikanın hangi sırayla çalışılacağı. Rota
        # başlığın altındaki seçiciyle değişiyor, Hakkında'daki sekmeler gibi.
        # Seçiciler sağ üstteydi; Alican bölüm sekmeleri gibi başlığın
        # altında istedi (29 Eylül). Sağ üstte yalnızca bölümün "Not al"ı kaldı.
        #
        # Rotalar, Notlarım, Hakkında ve Sürüm Notları belge alanı (Chromium)
        # taşıyor ve açılışta görünmüyor. Gövdeleri boş bir yuva; görünüm ilk
        # gerektiğinde kuruluyor (`_view`). Açılışta kurulduklarında
        # bilgisayar yeni açılmışken ana pencere 15 sn'yi geçiyordu (15 Ekim,
        # günlük); pencere göründükten sonra `start_deferred_warm_up` kuruyor.
        self._views: dict[str, QWidget] = {}
        # Ekranın kurulduğu an (`time.monotonic`), açılış günlüğü için.
        self._built_at: dict[str, float] = {}
        self._engine_prefetch = None
        self._slots = {key: _Slot() for key in ("roadmap", "interview", "notes", "about", "releases")}
        self._roadmap_header = ScreenHeader(self._language)
        self._roadmap_segments = SegmentedControl()
        # Rota değişince Discord'daki "Rota: ..." satırı da.
        self._roadmap_segments.changed.connect(lambda _: self._refresh_presence())
        # Rotalar sayfanın solundaki listede (prototip `.yan-liste`); seçici
        # ekranda gösterilmiyor, seçili rotayı tutuyor (Discord satırı).
        self._roadmap_screen = Screen(self._roadmap_header, self._slots["roadmap"])

        # Mülakat Provası (1.9.0). Belge alanı yok; görünüm ilk girişte
        # kuruluyor (soru havuzu yüzlerce sınav dosyası okuyor).
        self._interview_header = ScreenHeader(self._language)
        self._interview_screen = Screen(self._interview_header, self._slots["interview"])

        # Notlarım
        self._notebook_header = ScreenHeader(self._language)
        self._notebook_screen = Screen(self._notebook_header, self._slots["notes"])

        # Hakkında: Bilgi, SSS, Bağlantılarım, Ekstra İçerikler ve Lisans
        # tek ekranda, başlıktaki sekmelerle.
        self._about_header = ScreenHeader(self._language)
        self._about_segments = SegmentedControl()
        # Bölümler sayfanın solundaki listede; başlık altında ikinci kez yok.
        self._about_screen = Screen(self._about_header, self._slots["about"])

        # Sürüm notları
        self._releases_header = ScreenHeader(self._language)
        self._releases_screen = Screen(self._releases_header, self._slots["releases"])

        for widget in (
            self._journey_screen,
            self._roadmap_screen,
            self._interview_screen,
            self._notebook_screen,
            self._profile_screen,
            self._about_screen,
            self._releases_screen,
        ):
            self._stack.addWidget(widget)

        # Menüden açılan ekranlarda sol üstte geri düğmesi: kullanıcı geldiği
        # ekrana dönmek için menüyü açmak zorunda kalmasın (Alican, 15 Aralık).
        # Her ekran nereden açıldığını hatırlıyor; geri ona dönüyor.
        self._screen_keys = (
            (self._journey_screen, "journey"),
            (self._roadmap_screen, "roadmap"),
            (self._interview_screen, "interview"),
            (self._notebook_screen, "notes"),
            (self._profile_screen, "profile"),
            (self._about_screen, "about"),
            (self._releases_screen, "releases"),
        )
        self._back_for: dict[str, str] = {}
        self._topic_presence: tuple[str, str] = ("", "")
        for key, header in self._menu_headers():
            header.back_clicked.connect(lambda key=key: self._screen_back(key))

    @property
    def _topic(self) -> TopicView:
        """Bölüm ekranı; ilk gerektiğinde kuruluyor.

        Açılışta görünmüyor ama kurulması ~0,55 sn sürüyordu (dört belge
        alanı); ana pencere bu yüzden açılış animasyonundan geç hazır
        oluyordu (14 Ekim, ölçüldü). Animasyon varken görünmez pencerede
        `warm_up_steps` kuruyor; yoksa ilk bölüm açılırken. Açılış yolundaki
        tema, dil ve ayar çağrıları ekran kurulmadıysa onu atlıyor
        (`_topic_view`), kurulunca o anki tema ve dille başlıyor.
        """
        if self._topic_view is None:
            self._topic_view = self._build_topic()
            self._built_at["topic"] = time.monotonic()
        return self._topic_view

    def _build_topic(self) -> TopicView:
        from .topic_view import TopicView

        topic = TopicView(self._catalog, self._language, self._store)
        topic.back_requested.connect(self._topic_back)
        topic.focus_mode_requested.connect(self.toggle_focus_mode)
        topic.progress_changed.connect(self._journey.refresh)
        topic.progress_changed.connect(self._refresh_progress)
        topic.open_notebook.connect(self._open_note)
        # İlk yazılı not bir rozet koşulu; ilerleme hesabı rozetleri de
        # kaydedip bildirime düşürüyor.
        topic.notes_changed.connect(self._refresh_progress)
        topic.card_added.connect(self._refresh_reference)
        mode = self._theme.effective_mode
        topic.set_mode(mode)
        topic.header.search_clicked.connect(self._search.toggle)
        topic.reference_requested.connect(self._toggle_reference)
        topic.retranslate()
        self._stack.insertWidget(1, topic)
        return topic

    @property
    def _interview(self):
        return self._view("interview")

    @property
    def _roadmap(self) -> RoadmapView:
        return self._view("roadmap")

    @property
    def _notebook(self) -> NotebookView:
        return self._view("notes")

    @property
    def _about(self) -> AboutView:
        return self._view("about")

    @property
    def _releases(self) -> ReleaseView:
        return self._view("releases")

    def _view(self, key: str):
        """Belge alanlı ekranın görünümü; ilk gerektiğinde kuruluyor.

        Açılış yolundaki tema, dil ve kapanış çağrıları kurulmamış
        görünümü atlıyor (`self._views`); kurulan, o anki tema ve dille
        başlıyor.
        """
        view = self._views.get(key)
        if view is None:
            builders = {
                "roadmap": self._build_roadmap,
                "interview": self._build_interview,
                "notes": self._build_notebook,
                "about": self._build_about,
                "releases": lambda: ReleaseView(self._language),
            }
            view = builders[key]()
            view.set_mode(self._theme.effective_mode)
            self._slots[key].fill(view)
            self._views[key] = view
            self._built_at[key] = time.monotonic()
            self._update_headers()
        return view

    def _build_roadmap(self) -> RoadmapView:
        roadmap = RoadmapView(self._catalog, self._language, self._store)
        roadmap.track_opened.connect(self._open_track)
        roadmap.section_opened.connect(self._open_section)
        self._roadmap_segments.set_items(roadmap.route_labels())
        self._roadmap_segments.set_current(roadmap.route_index, notify=False)
        self._roadmap_segments.changed.connect(roadmap.show_index)
        return roadmap

    def _build_interview(self):
        from .interview_view import InterviewView

        interview = InterviewView(self._catalog, self._language, self._store)
        interview.spot_requested.connect(self._on_search)
        interview.review_changed.connect(self._journey.refresh)
        return interview

    def _build_notebook(self) -> NotebookView:
        notebook = NotebookView(self._catalog, self._language, self._store)
        notebook.open_section.connect(self._open_section)
        notebook.changed.connect(self._refresh_progress)
        return notebook

    def _build_about(self) -> AboutView:
        about = AboutView(self._language, store=self._store, catalog=self._catalog)
        about.set_meta(self._about_meta())
        about.update_requested.connect(self._on_footer_update)
        about.review_changed.connect(self._journey.refresh)
        self._about_segments.changed.connect(about.show_index)
        about.section_changed.connect(lambda _: self._update_headers())
        return about

    def _about_meta(self) -> dict:
        """Hakkında'nın altındaki satır: sürüm, telif, GitHub yıldızı, güncelleme."""
        bilgi = getattr(self, "_update_info", None)
        return {"stars": getattr(self, "_stars", None),
                "update": bilgi.version if bilgi is not None else ""}

    def warm_up(self) -> None:
        """Bütün ekranları bir kez çizdirir.

        Belge alanları Chromium ile çiziliyor ve her biri **ilk kez
        gösterildiğinde** yüzeyi hazırlanana kadar siyah kalıyor. Ölçüldü:
        ana ekrandan Hakkında'ya geçişte 48 ms boyunca ekran tamamen
        siyahtı (ortalama parlaklık 0), sonra sayfa geliyordu.

        Sayfanın zemin rengini vermek çözmüyor; o siyahlık Chromium'un ilk
        karesinden **önceki** yüzeyin kendisi. Tek çare o ilk kareyi
        kullanıcı görmeden çizdirmek.

        Bu tur, pencere opaklığı sıfırken (yani görünmezken) çalışıyor;
        `app/main.py` içindeki açılış akışına bak.
        """
        from PySide6.QtWidgets import QApplication

        QApplication.processEvents()
        for _ in self.warm_up_steps():
            pass

    # Belge alanlı ekranlar, kurulma sırasıyla: en sık girilen bölüm ekranı önce.
    WEB_SCREENS = ("topic", "roadmap", "notes", "about", "releases")

    def warm_up_steps(self):
        """Görünen ekran dışındakileri birer adımda çizdirir (üreteç).

        Açılış animasyonu varken açık ekran çizilince `ready` gidiyor ve bu
        adımlar animasyonun son geçişi sırasında atılıyor (pencere hâlâ
        görünmez); hepsi önceden yapılınca ana pencere animasyondan ~0,3 sn
        geç hazır oluyordu (14 Ekim, ölçüldü). Yarıda bırakılırsa (`close`)
        açık ekran yerine konuyor.

        Belge alanlı ekranlar (bölüm, Rotalar, Notlarım, Hakkında, Sürüm
        Notları) Chromium'u yüklüyor; bilgisayar yeni açılmışken pencere
        onlar yüzünden 15 sn'yi geçiyordu (15 Ekim, günlük). Önce tarayıcı
        bileşeninin dosyaları arka planda okunuyor; okuma animasyon bitmeden
        biterse (dosyalar zaten bellekteyse) ekranlar burada, görünmez
        pencerede kurulup çiziliyor. Bitmezse pencere beklemiyor; kalanları
        pencere göründükten sonra `start_deferred_warm_up` kuruyor.
        """
        from PySide6.QtWidgets import QApplication

        self.start_engine_prefetch()
        onceki = self._stack.currentWidget()
        try:
            for index in range(self._stack.count()):
                if self._stack.widget(index) is onceki:
                    continue
                self._stack.setCurrentIndex(index)
                QApplication.processEvents()
                yield
            while not self._engine_prefetch.done:
                self._engine_prefetch.wait(0.01)
                yield
            for key in self.WEB_SCREENS:
                self._build_web(key)
                yield
                # Her belge alanı ilk gösterildiğinde yüzeyi oluşana kadar
                # siyah kalıyor; o ilk çizim kullanıcı görmeden yapılıyor.
                self._stack.setCurrentWidget(self._web_screen(key))
                if key == "topic":
                    self._topic_view.warm_up()
                elif key == "notes":
                    self._notebook.warm_up()
                else:
                    QApplication.processEvents()
                yield
        finally:
            if onceki is not None:
                self._stack.setCurrentWidget(onceki)
            QApplication.processEvents()

    def start_engine_prefetch(self) -> None:
        """Tarayıcı bileşeninin dosyalarını arka planda okumaya başlar.

        Kurulum dosyaları bellekte bulsun; okuma süresince arayüz donmuyor
        (`engine_prefetch`).
        """
        if self._engine_prefetch is None:
            from ..core import engine_prefetch

            self._engine_prefetch = engine_prefetch.Prefetch()

    def _build_web(self, key: str) -> QWidget:
        return self._topic if key == "topic" else self._view(key)

    def _web_screen(self, key: str) -> QWidget:
        screens = {
            "topic": self._topic_view,
            "roadmap": self._roadmap_screen,
            "notes": self._notebook_screen,
            "about": self._about_screen,
            "releases": self._releases_screen,
        }
        return screens[key]

    def start_deferred_warm_up(self, times=None) -> None:
        """Pencere göründükten sonra kurulmamış belge alanlı ekranları kurar.

        Dosyaların okunması bitince her olay turunda bir ekran. Kişi bu
        arada bir ekrana tıklarsa o ekran hemen kuruluyor (`_view`,
        `_topic`). `times` verilirse hepsi bitince süreler günlüğe yazılıyor.
        """
        self.start_engine_prefetch()
        pending = iter(self.WEB_SCREENS)

        def next_step() -> None:
            if self._shutting_down:
                return
            if not self._engine_prefetch.done:
                QTimer.singleShot(100, next_step)
                return
            for key in pending:
                if key not in self._built_at:
                    self._build_web(key)
                    QTimer.singleShot(0, next_step)
                    return
            if times is not None:
                self._log_warm_up(times)

        next_step()

    def _log_warm_up(self, times) -> None:
        from ..core import log

        if self._engine_prefetch.finished_at is not None:
            times.mark("on_okuma", self._engine_prefetch.finished_at)
        for key, at in self._built_at.items():
            times.mark(key, at)
        log.get("odyssey").info("Arka plan hazırlığı (sn, süreç başlangıcından): %s", times.summary())

    def start_update_check(self) -> None:
        """Açılışta yeni sürüm var mı diye bakar.

        **Her açılışta bir kez**, aradaki süreye bakmadan: programı açıp
        kapatan biri her seferinde güncel bilgiyi görüyor. Süre kuralı
        yalnızca açık kalan oturumun kendi kendine yaptığı denetim için.

        Ayar kapalıysa hiç iş parçacığı kurulmuyor: karar veritabanına
        bakıyor, veritabanına da yalnızca bu iş parçacığından dokunuluyor.
        """
        self._update_timer.start()
        self._run_update_check(startup=True)
        self._star_timer.start()
        self._check_stars()

    def _periodic_update_check(self) -> None:
        """Açık kalan oturumda üç saatte bir."""
        self._run_update_check(startup=False)

    def _run_update_check(self, startup: bool) -> None:
        if self._update_worker is not None and self._update_worker.isRunning():
            return
        if not updates.should_check(self._store, ignore_interval=startup):
            return
        self._update_startup = startup
        self._update_worker = UpdateWorker(parent=self)
        self._update_worker.finished_with.connect(self._on_update_checked)
        self._update_worker.start()

    def _on_update_checked(self, info) -> None:
        """Denetim bitti. Yalnızca **yeni sürüm varsa** bir şey görünüyor.

        Başarısız denetim sessiz: internetin olmaması bu uygulamada bir
        hata değil, olağan durum.
        """
        updates.record(self._store, info)
        if not info.has_update:
            return

        self._update_info = info
        if "about" in self._views:
            self._views["about"].set_meta(self._about_meta())

        # Duyuru penceresi sürüm başına bir kez ve yalnızca açılışta:
        # ders okurken ya da sınav çözerken önüne kutu çıkmıyor.
        if not self._update_startup:
            return
        if updates.already_notified(self._store, info.version):
            return
        updates.mark_notified(self._store, info.version)
        self._show_update_notice(info)

    def _on_footer_update(self) -> None:
        """Sürüm numarasının yanındaki duyuruya tıklandı (Hakkında, Ayarlar).

        Kutu **her zaman** açılıyor: "sürüm başına bir kez" kuralı yalnızca
        kendiliğinden çıkan duyuru için. Kullanıcı tıkladıysa görmek
        istiyordur.
        """
        if self._update_info is not None:
            self._show_update_notice(self._update_info)

    def _show_update_notice(self, info) -> None:
        from . import titlebar

        notice = UpdateNoticeDialog(self._language, info, self)
        titlebar.apply(notice, self._theme.effective_mode)
        notice.exec()

    def _refresh_progress(self) -> None:
        """İlerleme değişince yeni biten bölümleri ve rozetleri kutlar.

        Önce şeridin ortasındaki genel ilerleme halkasını da güncelliyordu;
        halka kalktı (aynı yüzde öğrenme yolu ekranında var). Sonra yeni
        rozetler alt şeritteki zile bildirim olarak düşüyordu; zil kalktı,
        şimdi sağ altta o an bir kart çıkıyor.
        """
        from ..core import completion

        completion.stamp(self._catalog, self._store)
        simdi = badge_core.completed_sections(self._catalog, self._store)
        yeni_bolumler = simdi - self._done_sections
        self._done_sections = simdi
        for chapter_id, section_id in sorted(yeni_bolumler):
            veri = self._section_toast(chapter_id, section_id)
            if veri is not None:
                self._toast(veri)

        yeniler = badge_core.award_new(
            self._catalog, self._store, content_dir() / "badges.json"
        )
        for tanim in yeniler:
            self._toast(self._badge_toast(tanim))

        # Seviye ve unvanlar rozetlerden sonra: XP kayıtlı rozetlerden toplanıyor.
        guncel = level_core.refresh(self._catalog, self._store, content_dir(), simdi)
        if guncel.leveled_up:
            self._toast(self._level_toast(guncel.state.level))
        for unvan in guncel.new_tags:
            self._toast(self._tag_toast(unvan))

        # Haftalık hedef bu hafta ilk kez tuttu: bir kez kart.
        hedef = weekly_goal.celebrate(self._store)
        if hedef is not None:
            self._toast(self._goal_toast(hedef))

        # Patikanın tamamı bitti (efsanevi rozet): bir kez konfeti (D2).
        if any(tier_of(t) == "legendary" for t in yeniler):
            self._confetti([t for t in yeniler if tier_of(t) == "legendary"][0])

    def _confetti(self, tanim: dict) -> None:
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        renkler = [p["accent"], p["accent_second"], *CONFETTI]
        track_id = {"python-complete": "python", "ml-complete": "machine-learning",
                    "sql-complete": "sql"}.get(tanim.get("id", ""))
        track = self._catalog.track(track_id) if track_id else None
        if track is not None:
            renkler += [track.color, track.color]
        katman = Confetti(self._central, renkler)
        QTimer.singleShot(250, katman.burst)

    # --- kutlama kartları -------------------------------------------------

    def _toast_anchor(self) -> tuple[int, int]:
        """Kartların dizildiği yer: üst çubuğun hemen altında, ortada (taslak §4.3)."""
        from .header import HEADER_HEIGHT

        return self._central.width() // 2, HEADER_HEIGHT + 12

    def _toast(self, veri: ToastData) -> None:
        if not self._toast_ready:
            self._pending_toasts.append(veri)
            return
        self._toasts.show(veri)
        self._queue_sound(veri.kind)

    def _flush_toasts(self) -> None:
        self._toast_ready = True
        bekleyen, self._pending_toasts = self._pending_toasts, []
        for veri in bekleyen:
            self._toasts.show(veri)
            self._queue_sound(veri.kind)

    def _queue_sound(self, kind: str) -> None:
        if not self._sound_kinds:
            QTimer.singleShot(0, self._play_sound)
        self._sound_kinds.add(kind)

    def _play_sound(self) -> None:
        turler, self._sound_kinds = self._sound_kinds, set()
        # Seviye atlamanın kendi sesi var ve öbürlerinin önüne geçiyor.
        if "level" in turler:
            self._sound.play("level")
        elif turler == {"timer"}:
            self._sound.play("timer")
        else:
            self._sound.play("badge" if turler & {"badge", "tag"} else "section")

    def _open_review(self) -> None:
        """Tekrar kutusu penceresi; kapanınca kart ve seri yenileniyor."""
        from .modal import Backdrop
        from .review_dialog import ReviewDialog

        perde = Backdrop(self)
        perde.show()
        dialog = ReviewDialog(self._language, self._store, self._catalog,
                              self._theme.effective_mode, self)
        self.review_dialog = dialog

        def kapandi(_sonuc) -> None:
            perde.deleteLater()
            self._journey.refresh()
            if dialog.answered:
                self._refresh_progress()

        dialog.finished.connect(kapandi)
        dialog.spot_requested.connect(self._on_search)
        dialog.open()

    def _goal_toast(self, goal) -> ToastData:
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        return ToastData(
            kind="goal",
            eyebrow=self._language.t_upper("toast.goal_eyebrow"),
            title=self._language.t("toast.goal_title"),
            subtitle=self._language.t(f"toast.goal_text_{goal.kind}", n=goal.done),
            icon="target",
            color=p["success"],
            color2=p["accent"],
            payload=("goal",),
        )

    def _badge_toast(self, tanim: dict) -> ToastData:
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        return ToastData(
            kind="badge",
            eyebrow=self._language.t_upper("toast.badge_eyebrow"),
            title=self._language.pick(tanim.get("title"), tanim.get("id", "")),
            subtitle=self._language.pick(tanim.get("description"), ""),
            icon=tanim.get("icon", "award"),
            color=TIER_ACCENTS.get(tier_of(tanim), (p["accent"],))[0],
            color2=TIER_ACCENTS.get(tier_of(tanim), (p["accent"], p["accent_second"]))[1],
            payload=("badge", tanim.get("id", "")),
            medal=(*(tanim.get("medal") or ["circle", "bronze"])[:2], tanim.get("icon", "star")),
        )

    def _level_toast(self, level: int) -> ToastData:
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        return ToastData(
            kind="level",
            eyebrow=self._language.t_upper("toast.level_eyebrow"),
            title=self._language.t("toast.level_title", level=level),
            subtitle=self._language.t("toast.level_text", level=level),
            icon="award",
            color=p["accent"],
            color2=p["accent_second"],
            payload=("level", level),
            text=str(level),
        )

    def _tag_toast(self, unvan: dict) -> ToastData:
        altin = TIER_ACCENTS["gold"]
        return ToastData(
            kind="tag",
            eyebrow=self._language.t_upper("toast.tag_eyebrow"),
            title=self._language.pick(unvan.get("title"), unvan.get("id", "")),
            subtitle=self._language.t("toast.tag_text"),
            icon="award",
            color=altin[0],
            color2=altin[1],
            payload=("tag", unvan.get("id", "")),
        )

    def _section_toast(self, chapter_id: str, section_id: str) -> ToastData | None:
        chapter = self._catalog.chapter(chapter_id)
        section = self._catalog.section(chapter_id, section_id)
        if chapter is None or section is None:
            return None
        kisa = self._language.pick(chapter.raw.get("short"), "")
        modul = self._language.pick(chapter.title, "")
        return ToastData(
            kind="section",
            eyebrow=self._language.t_upper("toast.section_eyebrow"),
            title=self._language.pick(section.title, section_id),
            subtitle=f"{kisa} · {modul}" if kisa else modul,
            icon=chapter.icon,
            color=chapter.color,
            color2=QColor(chapter.color).lighter(140).name(),
            payload=("section", chapter_id, section_id),
            logo=logo_key(chapter.icon, chapter.id),
        )

    def _on_toast(self, veri: ToastData) -> None:
        """Karta tıklandı: rozet, seviye ve unvanda profil açılıyor; bölümde
        yalnızca kapanıyor."""
        if veri.payload and veri.payload[0] == "timer":
            if not self._timer_panel.isVisible():
                self._toggle_timer()
            return
        if veri.payload and veri.payload[0] in ("badge", "level", "tag"):
            self._navigate("profile")

    # --- GitHub yıldızı ---------------------------------------------------

    def _check_stars(self) -> None:
        """Yıldız sayısını arka planda sorar.

        Güncelleme denetimi ayarlardan kapatıldıysa hiç sorulmuyor: o ayar
        "program ağa çıkmasın" demek. Son bilinen sayı görünmeye devam ediyor.
        """
        import time

        if self._shutting_down or not updates.enabled(self._store):
            return
        if self._star_worker is not None and self._star_worker.isRunning():
            return
        if time.monotonic() - self._star_checked_at < github_stars.MIN_INTERVAL_SEC and self._star_checked_at:
            return
        self._star_checked_at = time.monotonic()
        self._star_worker = StarWorker(parent=self)
        self._star_worker.finished_with.connect(self._on_stars)
        self._star_worker.start()

    def _on_stars(self, count: int) -> None:
        if count < 0 or self._shutting_down:
            return
        github_stars.remember(self._store, count)
        self._stars = count
        if "about" in self._views:
            self._views["about"].set_meta(self._about_meta())

    def changeEvent(self, event) -> None:  # noqa: N802
        # Tarayıcıda yıldız verip geri dönen kişi sayıyı hemen güncel görsün.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and self._star_timer.isActive():
            self._check_stars()
        # "Bugün açıldı" (hatırlatmalar için); gece yarısını geçen oturumda da.
        if (event.type() == QEvent.Type.ActivationChange and self.isActiveWindow()
                and not getattr(self, "_shutting_down", False)):
            self._store.mark_seen()
        super().changeEvent(event)

    def _refresh_release_dot(self) -> None:
        """Sadaktaki sürüm notu noktası (kapalıyken baloncukta).

        Nokta süs değil: `CHANGELOG.md`'deki en yeni sürüm, kullanıcının en
        son baktığı sürümden farklıysa çıkıyor.
        """
        latest = latest_release(self._language)
        seen = self._store.setting("seen_version", "")
        self._quiver.set_notification("releases", bool(latest) and latest != seen)

    def _install_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+,"), self, self._open_settings)
        QShortcut(QKeySequence("Ctrl+K"), self, self._search.toggle)
        # Ekranlar Ctrl+1…5 (Mac'te Qt bunu ⌘'ye çeviriyor), sadak Ctrl+J.
        for numara, ekran in enumerate(("journey", "roadmap", "interview", "notes", "profile"), 1):
            QShortcut(QKeySequence(f"Ctrl+{numara}"), self, lambda e=ekran: self._navigate(e))
        QShortcut(QKeySequence("Ctrl+J"), self, self._quiver.toggle)
        QShortcut(QKeySequence(Qt.Key.Key_F1), self, self._toggle_shortcuts)
        QShortcut(QKeySequence(Qt.Key.Key_F11), self, self.toggle_focus_mode)
        QShortcut(QKeySequence(Qt.Key.Key_Escape), self, self._escape)
        QShortcut(QKeySequence("Ctrl+R"), self, self._toggle_reference)

    def _toggle_reference(self) -> None:
        """Hızlı başvuru kartı; bölümdeyken o bölümün, değilse son bölümün
        parçaları üstte."""
        if self._reference is not None and self._reference.is_open:
            self._reference.close_drawer()
            return
        if self._reference is None:
            from .reference_drawer import ReferenceDrawer

            self._reference = ReferenceDrawer(self._catalog, self._store, self._language, self._central)
            self._reference.set_mode(self._theme.effective_mode)
            self._reference.note_requested.connect(self._open_reference_note)
            self._reference.section_requested.connect(self._open_reference_section)
        acik = self._topic_view is not None and self._stack.currentWidget() is self._topic_view
        bolum = self._topic_view.section if acik else None
        anahtar = (bolum.chapter_id, bolum.id) if bolum is not None else self._store.last_visited()
        self._reference.reposition(0)
        self._reference.open_for(anahtar)

    def _open_reference_section(self, chapter_id: str, section_id: str) -> None:
        """Karttaki bir parçanın bölümüne gider; kart açık kalır, sekmesi o bölüme döner."""
        self._open_section(chapter_id, section_id)
        if self._reference is not None and self._reference.is_open:
            self._reference.open_for((chapter_id, section_id))

    def _refresh_reference(self) -> None:
        if self._reference is not None and self._reference.is_open:
            self._reference.refresh()

    def _open_reference_note(self, chapter_id: str, section_id: str, index: int) -> None:
        """Boş karttaki bağlantı: bölümün başvuru notu, Ders Notu sekmesinde."""
        self._reference.close_drawer()
        acik = self._topic_view is not None and self._stack.currentWidget() is self._topic_view
        bolum = self._topic_view.section if acik else None
        if bolum is not None and (bolum.chapter_id, bolum.id) == (chapter_id, section_id):
            self._topic.focus("notes", index)
            return
        self._on_search({"type": "course_note", "chapter": chapter_id, "section": section_id,
                         "document": index})

    def _toggle_shortcuts(self) -> None:
        """Kısayol listesini açar ya da kapatır (klavye düğmesi, F1)."""
        if self._shortcut_panel.isVisible():
            self._shortcut_panel.close()
            return
        self._shortcut_panel.show_beside(self._quiver_side(), self._quiver.widget_for("shortcuts"))

    # --- tanıtım turu ------------------------------------------------------

    tour_active = False

    def start_tour(self) -> None:
        """Tanıtım turunu başlatır (ilk açılışta evet denince ya da Ayarlar'dan)."""
        from .tour import TourOverlay, mark, steps_for

        if self.tour_active:
            return
        for panel in (self._shortcut_panel, self._timer_panel):
            if panel.isVisible():
                panel.close()
        if self._reference is not None:
            self._reference.close_drawer()
        self.tour_active = True
        # Tur sadağı açıyor; bitince kişinin bıraktığı hâline dönüyor.
        sadak_acikti = self._quiver.is_open
        katman = TourOverlay(self._language, steps_for(self), self._theme.effective_mode, self._central)
        self._tour = katman

        def bitti(tamam: bool) -> None:
            self.tour_active = False
            self._tour = None
            mark(self._store, "done" if tamam else "skipped")
            self._navigate("journey")
            self._quiver.set_open(sadak_acikti, animate=False)

        katman.finished.connect(bitti)
        katman.start()

    def _tour_navigate(self, key: str) -> None:
        if self._stack.currentWidget() is self._topic_view or key != getattr(self, "_tour_screen", ""):
            self._navigate(key)
        self._tour_screen = key

    def _tour_open_section(self, chapter_id: str, section_id: str, pane: str) -> None:
        """Turun bir bölümü (kilitliyse de) yalnızca göstermesi; hiçbir şey
        kaydedilmiyor. Bölüm zaten açıksa yalnızca sekme değişiyor."""
        topic = self._topic
        acik = (topic._section is not None and topic._section.id == section_id  # noqa: SLF001
                and self._stack.currentWidget() is topic)
        if not acik:
            topic.show_section(chapter_id, section_id)
            self._stack.slide_to(topic, _FORWARD)
            self._quiver.set_current("journey")
        self._tour_screen = ""
        if pane in topic._panes:  # noqa: SLF001
            topic._segments.set_current(topic._panes.index(pane))  # noqa: SLF001

    # --- çalışma zamanlayıcısı ------------------------------------------

    def _toggle_timer(self) -> None:
        if self._timer_panel.isVisible():
            self._timer_panel.close()
            return
        if self._timer_chip.isVisible():
            self._timer_panel.show_above(self._timer_chip)
        else:
            self._timer_panel.show_beside(self._quiver_side(), self._quiver.widget_for("timer"))

    def _on_timer_phase(self, phase: str) -> None:
        """Odak ya da mola bitti: kart, ses ve (pencere öndeyse değilse)
        Windows bildirimi. Odak bitince gün çalışma günü sayılıyor."""
        t = self._language.t
        if phase == "focus":
            baslik = t("timer.done_focus_title")
            metin = (t("timer.done_focus_break", minutes=round(self._timer.length / 60))
                     if self._timer.phase == "break" else t("timer.done_focus_text"))
        else:
            baslik = t("timer.done_break_title")
            metin = t("timer.done_break_text")
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        renk = p["success"] if phase == "focus" else p["accent"]
        self._toast(ToastData(
            kind="timer",
            eyebrow=self._language.t_upper("timer.toast_eyebrow"),
            title=baslik,
            subtitle=metin,
            icon="clock",
            color=renk,
            color2=renk,
            payload=("timer",),
        ))
        if not self.isActiveWindow() or self.isMinimized():
            from ..core import notify, reminder_service

            try:
                notify.show(baslik, metin, reminder_service.icon_path())
            except Exception:  # noqa: BLE001 — bildirim gösterilemezse kart yeter
                from ..core import log

                log.get(__name__).exception("Zamanlayıcı bildirimi gösterilemedi")
        if phase == "focus":
            self._journey.refresh()
            self._refresh_progress()

    # --- genel arama ------------------------------------------------------

    def start_search_index(self) -> None:
        """Katalogun arama dizinini arka planda kurar.

        Kurmak 1.0'da ~2,6 sn (her dersin, notun ve yönergenin okunması).
        Önce `warm_up` içinde, pencere görünmeden kuruluyordu ve açılışı o
        kadar geciktiriyordu; açılış animasyonu bitip "Hazırlanıyor"da
        bekliyordu. Artık pencere göründükten sonra ayrı iş parçacığında.
        """
        if self._index_thread is not None:
            return
        dil = self._language.language

        def build() -> None:
            try:
                items = self._load_index(dil)
            except Exception:
                from ..core import log

                log.get(__name__).exception("Arama dizini kurulamadı")
                return
            # Kurulurken dil değiştiyse dizin karışık dilde olabilir; atılıyor.
            if self._language.language == dil:
                self._search_index = (dil, items)

        self._index_thread = threading.Thread(target=build, name="search-index", daemon=True)
        self._index_thread.start()

    def _catalog_index(self) -> list[SearchItem]:
        """Katalogun arama dizini; seçili dilde, dil başına bir kez kuruluyor.

        Arka plandaki kurulum (`start_search_index`) sürüyorsa önce o
        bekleniyor; dil değişince ilk aramada yeniden kuruluyor.
        """
        if self._index_thread is not None:
            self._index_thread.join()
        dil = self._language.language
        if self._search_index[0] != dil:
            self._search_index = (dil, self._load_index(dil))
        return self._search_index[1]

    def _load_index(self, language: str) -> list[SearchItem]:
        """Dizin diskteki önbellekten; yoksa kurulup kaydediliyor (bkz. `search.cached_index`)."""
        key = {"app": APP_VERSION, "content": CONTENT_VERSION, "language": language}
        if not is_frozen():
            # Geliştirirken içerik sürüm numarası değişmeden düzenleniyor.
            key["files"] = content_signature(content_dir())
        path = user_data_dir() / "cache" / f"search-index-{language}.json"
        return cached_index(self._catalog, language, self._language.pick, path, key)

    def _search_items(self) -> list[SearchItem]:
        """Aranabilecek her şey: ekranlar, kullanıcının notları, katalog."""
        t = self._language.t
        katalog = self._catalog_index()

        ekranlar: list[SearchItem] = []
        son = self._store.last_visited()
        if son is not None:
            bolum = self._catalog.section(*son)
            ekranlar.append(
                SearchItem(
                    "screen",
                    t("nav.continue"),
                    self._language.pick(bolum.title) if bolum else "",
                    {"type": "screen", "key": "continue", "icon": "play"},
                )
            )
        for key, simge, anahtar in (
            ("journey", "compass", "nav.path"),
            ("roadmap", "route", "nav.roadmap"),
            ("interview", "briefcase", "nav.interview"),
            ("notes", "notebook", "nav.notes"),
            ("profile", "user", "nav.profile"),
            ("releases", "scroll-text", "nav.releases"),
            ("about", "info", "nav.about"),
            ("settings", "sliders", "settings.title"),
        ):
            ekranlar.append(
                SearchItem("screen", t(anahtar), t("search.go"), {"type": "screen", "key": key, "icon": simge})
            )
        # Komutlar (Alican istedi): adı yazınca iş yapılıyor. Boş aramada
        # görünmüyorlar (yalnızca ekranlar ve patikalar), yazınca çıkıyorlar.
        for key, simge in (("theme", "moon"), ("language", "globe"), ("timer", "clock"),
                           ("tour", "compass"), ("shortcuts", "keyboard"), ("rail", "layers")):
            ekranlar.append(SearchItem("command", t(f"search.cmd_{key}"), t("search.command"),
                                       {"type": "action", "key": key, "icon": simge}))

        # Terimler sözlüğü: seçilince Hakkında › Sözlük'te o terime gidiliyor.
        from ..core.glossary import search_entries

        terimler = [
            SearchItem("term", baslik, t("search.term_sub"), {"type": "term", "id": kimlik}, body=metin)
            for kimlik, baslik, metin in search_entries(self._language.language)
        ]

        klasorler = {f["id"]: f["name"] for f in self._store.notebook_folders()}
        notlar = []
        for entry in self._store.notebook_entries_with_body():
            chapter = self._catalog.chapter(entry["chapter_id"])
            yer = klasorler.get(entry["folder_id"]) or (
                self._language.pick(chapter.title) if chapter else t("notebook.other")
            )
            notlar.append(
                SearchItem(
                    "note",
                    entry["title"],
                    f"{t('nav.notes')}  ›  {yer}",
                    {"type": "note", "id": entry["id"]},
                    body=plain(entry["body"]),
                )
            )
        # Patikalar (prototip: arama boşken en üstte, "Patika" etiketiyle).
        patikalar = [
            SearchItem("track", self._language.pick(track.title), self._language.pick(track.description),
                       {"type": "track", "track": track.id, "logo": logo_key(track.icon, track.id),
                        "color": track.color})
            for track in self._catalog.tracks if not track.locked
        ]
        return patikalar + ekranlar + notlar + terimler + katalog

    def _search_locked(self, target: dict) -> bool:
        """Sonuç kilitli bir bölüme mi götürüyor?"""
        if "chapter" not in target:
            return False
        return not is_unlocked(self._catalog, self._store, target["chapter"], target["section"])

    def toggle_focus_mode(self) -> None:
        """Okuma odağı: tam ekran, yalnızca bölümün içeriği.

        Alican istedi; alışmamış biri nasıl çıkacağını unutmasın diye
        girerken üstte birkaç saniye "Esc ya da F11 ile çık" yazıyor.
        Yalnızca bir bölüm açıkken; çıkınca pencere eski hâline dönüyor.
        """
        durum = getattr(self, "_focus_state", None)
        if durum is None:
            if self._stack.currentWidget() is not self._topic_view:
                return
            self._focus_state = {"maximized": self.isMaximized(), "fullscreen": self.isFullScreen()}
            self._quiver.set_suppressed(True)
            self._timer_chip.hide()
            self._topic.set_focus_mode(True)
            self.showFullScreen()
            self._show_focus_hint()
            return
        self._focus_state = None
        self._topic.set_focus_mode(False)
        self._quiver.set_suppressed(False)
        self._place_timer_chip()
        if not durum["fullscreen"]:
            self.showMaximized() if durum["maximized"] else self.showNormal()
        hint = getattr(self, "_focus_hint", None)
        if hint is not None:
            hint.hide()

    def _show_focus_hint(self) -> None:
        """Ekranın üst ortasında birkaç saniye görünen çıkış hatırlatması."""
        from PySide6.QtWidgets import QLabel

        hint = getattr(self, "_focus_hint", None)
        if hint is None:
            hint = QLabel(self._central)
            hint.setProperty("role", "focus-hint")
            hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self._focus_hint = hint
            self._focus_hint_timer = QTimer(self)
            self._focus_hint_timer.setSingleShot(True)
            self._focus_hint_timer.timeout.connect(hint.hide)
        p = PALETTES.get(self._theme.effective_mode, PALETTES["dark"])
        hint.setStyleSheet(
            f"QLabel {{ background: {p['surface']}; color: {p['text']}; border: 1px solid {p['border_strong']};"
            f" border-radius: 10px; padding: 10px 18px; font-size: 14px; font-weight: 600; }}")
        hint.setText(self._language.t("focus.exit_hint"))
        hint.adjustSize()
        QTimer.singleShot(60, lambda: (hint.move((self._central.width() - hint.width()) // 2, 18),
                                       hint.show(), hint.raise_()))
        self._focus_hint_timer.start(4500)

    def _run_command(self, key: str) -> None:
        """Aramadan seçilen komut (`_search_items` → `search.cmd_*`)."""
        if key == "theme":
            self._theme.set_mode("light" if self._theme.effective_mode == "dark" else "dark")
            # Ayarlar penceresi kapanırken yazıyordu; komut kendisi kaydediyor.
            self._store.set_setting("theme", self._theme.mode)
        elif key == "language":
            self._language.set_language("en" if self._language.language == "tr" else "tr")
            self._store.set_setting("language", self._language.language)
        elif key == "timer":
            QTimer.singleShot(0, self._toggle_timer)
        elif key == "tour":
            QTimer.singleShot(150, self.start_tour)
        elif key == "shortcuts":
            QTimer.singleShot(0, self._toggle_shortcuts)
        elif key == "rail":
            self._quiver.toggle()

    def _on_search(self, target: dict) -> None:
        """Arama kutusunda seçilen sonuca gider."""
        kind = target.get("type")
        if kind == "screen":
            key = target["key"]
            if key == "continue":
                son = self._store.last_visited()
                if son is not None:
                    self._open_section(*son)
            else:
                self._navigate(key)
            return
        if kind == "note":
            self._open_note(target["id"])
            return
        if kind == "action":
            self._run_command(target["key"])
            return
        if kind == "track":
            self._open_track(target["track"])
            return
        if kind == "term":
            self._navigate("about")
            if self._stack.currentWidget() is self._about_screen:
                self._about.show_term(target["id"])
            return

        self._open_section(target["chapter"], target["section"])
        if self._stack.currentWidget() is not self._topic:
            return
        if kind == "lesson":
            self._topic.focus("lesson", anchor=target.get("anchor", ""))
        elif kind == "course_note":
            self._topic.focus("notes", target.get("document", 0), target.get("anchor", ""))
        elif kind == "exercise":
            self._topic.focus("exercise", target.get("exercise", 0))

    # --- gezinme ----------------------------------------------------------

    def _practice_page(self):
        """Açık alıştırma tekrarı sayfası (ekran alanının üstünde) ya da None."""
        sayfa = getattr(self._journey.path, "exercise_practice_dialog", None)
        return sayfa if sayfa is not None and sayfa.isVisible() else None

    def _leaving_topic_ok(self) -> bool:
        """Bölümden çıkılacak: sınav sürüyorsa kişiye soruluyor.

        Başka ekrana geçilirken açık alıştırma tekrarı da kapanıyor (çözülenler
        her çözümde kaydedildi)."""
        sayfa = self._practice_page()
        if sayfa is not None:
            sayfa.reject()
        if self._stack.currentWidget() is self._interview_screen:
            return self._confirm_leave_interview()
        if self._stack.currentWidget() is not self._topic_view:
            return True
        tamam = self._topic.confirm_leave_quiz()
        # Bölümden çıkılıyorsa okuma odağı da bitiyor (tam ekran geri alınıyor).
        if tamam and getattr(self, "_focus_state", None) is not None:
            self.toggle_focus_mode()
        return tamam

    def _confirm_leave_interview(self) -> bool:
        """Prova sürüyorsa sorar; çıkılacaksa provayı yarıda bırakıp True döner."""
        view = self._views.get("interview")
        if view is None or not view.running:
            return True
        from .confirm_dialog import ConfirmDialog

        t = self._language.t
        perde = Backdrop(self)
        perde.show()
        dialog = ConfirmDialog(t("interview.leave_title"), t("interview.leave_message"),
                               t("interview.leave_confirm"), t("interview.leave_cancel"), self)
        titlebar.apply(dialog, self._theme.effective_mode)
        kabul = dialog.exec() == ConfirmDialog.DialogCode.Accepted
        perde.deleteLater()
        if kabul:
            view.abandon()
        return kabul

    def _navigate(self, key: str, remember: bool = True) -> None:
        if key == "settings":
            self._open_settings()
            return
        if key == "search":
            self._search.toggle()
            return
        if key == "interview" and self._stack.currentWidget() is self._interview_screen:
            return  # zaten burada (prova sürüyorsa çıkış onayı sorulmasın)
        if not self._leaving_topic_ok():
            return
        # Geri düğmesiyle dönüşte hedef yeniden yazılmıyor; yoksa iki ekran
        # arasında gidip gelen bir geri düğmesi oluyordu.
        if remember:
            self._remember_origin(key)

        if key == "journey":
            self._journey.show_modules()
            self._stack.slide_to(self._journey_screen)
        elif key == "roadmap":
            # İlerleme bölümlerde değişiyor; rota her gelişte yeniden çiziliyor.
            self._roadmap.refresh(keep_scroll=True, animate=True)
            self._slide_screen(self._roadmap_screen)
        elif key == "interview":
            self._interview.refresh()
            self._stack.slide_to(self._interview_screen)
        elif key == "notes":
            self._notebook.refresh()
            self._slide_screen(self._notebook_screen)
        elif key == "profile":
            self._profile.refresh()
            self._stack.slide_to(self._profile_screen)
        elif key == "about":
            self._about.refresh()
            self._slide_screen(self._about_screen)
        elif key == "releases":
            self._releases.refresh()
            self._slide_screen(self._releases_screen)
            # Bakıldı: bildirim noktası sönsün ve bir daha çıkmasın.
            self._store.set_setting("seen_version", self._releases.latest_version())
            self._quiver.set_notification("releases", False)

        self._quiver.set_current(key)
        # Bu geçişlerin hepsi bölümden çıkmak demek; Discord'da bölüm adı
        # kalırsa kullanıcı çoktan başka ekrandayken orada donmuş görünüyor.
        self._presence_screen = key
        self._set_presence_location()
        self._update_headers()

    def _menu_headers(self) -> tuple:
        """Menüden açılan ekranların başlıkları (geri düğmesi bunlarda)."""
        return (
            ("roadmap", self._roadmap_header),
            ("interview", self._interview_header),
            ("notes", self._notebook_header),
            ("profile", self._profile_header),
            ("about", self._about_header),
            ("releases", self._releases_header),
        )

    def _remember_origin(self, key: str) -> None:
        """`key` ekranı açılırken şu anki ekranı geri düğmesinin hedefi yapar."""
        current = self._stack.currentWidget()
        if self._topic_view is not None and current is self._topic_view:
            origin = "topic"
            self._topic_presence = self._presence_where
        else:
            origin = next((k for widget, k in self._screen_keys if widget is current), "")
        if origin and origin != key:
            self._back_for[key] = origin

    def _screen_back(self, key: str) -> None:
        """Menü ekranındaki geri düğmesi: ekranın açıldığı yere döner."""
        origin = self._back_for.get(key, "journey")
        if origin == "topic":
            if self._topic_view is None:
                origin = "journey"
            else:
                if not self._leaving_topic_ok():
                    return
                self._stack.slide_to(self._topic_view, BACK)
                self._quiver.set_current("journey")
                self._set_presence_location(*self._topic_presence)
                self._update_headers()
                return
        self._navigate(origin, remember=False)

    def _back_label(self, key: str) -> str:
        """Geri düğmesinin yazısı: dönülecek ekranın adı."""
        origin = self._back_for.get(key, "journey")
        if origin == "topic":
            return self._language.t("header.back_lesson")
        adlar = {"journey": "nav.path", "interview": "quiver.interview",
                 "profile": "profile.title", "releases": "release.title"}
        return self._language.t(adlar.get(origin, f"nav.{origin}"))

    def _slide_screen(self, screen) -> None:
        """Belge içeren ekrana geçiş: belge çizilmeye hazır olunca başlıyor."""
        from ..widgets.document_view import when_documents_ready
        self._stack.slide_to(screen, wait=lambda basla: when_documents_ready(screen, basla, 400))

    def _open_section(self, chapter_id: str, section_id: str) -> None:
        # Kilitli bölüm açılmıyor. Yol ekranındaki halka zaten tıklanmıyor;
        # bu kontrol, bölümü başka bir yerden açan bir çağrı eklenirse
        # kilidin arkadan dolanılmamasını sağlıyor.
        if not is_unlocked(self._catalog, self._store, chapter_id, section_id):
            return
        if not self._leaving_topic_ok():
            return

        self._topic.show_section(chapter_id, section_id)
        self._set_presence_location(chapter_id, section_id)
        if badge_core.note_section_opened(self._store, chapter_id):
            self._refresh_progress()
        # Geçiş ders sayfası yüklenince oynuyor: bölüm içeriğiyle birlikte
        # kayarak giriyor (prototip `pgFwd`); o ana kadar eski ekranın
        # görüntüsü üstte duruyor.
        kaynak, self._journey.morph_source = self._journey.morph_source, None
        topic = self._topic

        def kaydir() -> None:
            self._stack.slide_to(topic, FORWARD, wait=lambda basla: topic.when_ready(basla, 400))

        # Kap dönüşümü: bölümü açan kart sayfaya büyüyüp öyle geçiyor.
        morph_into(self._stack, kaynak if self._stack.currentWidget() is self._journey_screen else None,
                   kaydir)
        self._quiver.set_current("journey")

    def _open_track(self, track_id: str) -> None:
        """Rotadaki "Patikaya git": Öğrenme Yolu'nda o patikayı açar."""
        self._navigate("journey")
        self._journey.open_track(track_id)

    def _open_note(self, entry_id: int) -> None:
        """Bölümdeki not panelinden "Notlarım'da aç"."""
        self._navigate("notes")
        self._notebook.open_note(entry_id)

    def _on_presence_changed(self) -> None:
        self._presence.refresh_setting()
        self._refresh_presence()

    def _set_presence_location(
        self, chapter_id: str = "", section_id: str = ""
    ) -> None:
        """Kullanıcının nerede olduğunu kaydeder ve Discord'a yansıtır.

        Argümansız çağrılmak "artık bir bölümde değil" demek. Bu ayrım
        önemli: eskiden konum yalnızca **doluysa** yazılıyordu, dolayısıyla
        bölümden çıkınca eski bölüm saklı kalıyor ve Discord'daki yazı
        orada donuyordu.
        """
        self._presence_where = (chapter_id, section_id)
        self._refresh_presence()

    def _refresh_presence(self) -> None:
        """Saklanan konumu, kullanıcının dilinde metne çevirip gönderir.

        Konumu değiştirmiyor; yalnızca yeniden üretiyor. Dil değişiminde
        `retranslate` buraya geliyor, yoksa Discord'da eski dil kalıyor.
        """
        chapter_id, section_id = self._presence_where

        t = self._language.t
        details = "Odyssey"
        state = t("presence.browsing")

        chapter = self._catalog.chapter(chapter_id) if chapter_id else None
        if chapter is None and self._presence_screen in SCREEN_PRESENCE:
            # Bölümde değil, şeritteki bir ekranda: ekranın adı ve ne yaptığı.
            # Notlarım'da notun adı ya da içeriği gönderilmiyor, kişisel.
            details = t(f"nav.{self._presence_screen}")
            if self._presence_screen == "roadmap":
                rotalar = self._roadmap.route_labels()
                if rotalar:
                    state = t("presence.route", name=rotalar[self._roadmap.route_index])
            else:
                state = t(SCREEN_PRESENCE[self._presence_screen])
        if chapter is not None:
            details = self._language.pick(chapter.title) or "Odyssey"
            section = (
                self._catalog.section(chapter_id, section_id)
                if section_id
                else None
            )
            if section is not None:
                state = self._language.pick(section.title) or state

        self._presence.set_activity(
            details,
            state,
            large_text=f"Odyssey {APP_VERSION}",
            buttons=[
                # "GitHub" marka adı, çevrilmiyor; "İndir" bir eylem,
                # kullanıcının dilinde yazılıyor.
                {"label": BUTTON_LABEL, "url": PROJECT_URL},
                {"label": t("presence.download"), "url": RELEASES_URL},
            ],
        )

    def _topic_back(self) -> None:
        """Bölümden yola dön; ilerleme değişmiş olabilir, yenile."""
        if not self._leaving_topic_ok():
            return
        self._journey.refresh()
        self._stack.slide_to(self._journey_screen, BACK)
        self._update_headers()
        self._presence_screen = "journey"
        self._set_presence_location()

    def _on_journey_tab(self, index: int) -> None:
        chapters = self._journey.chapter_tabs
        if 0 <= index < len(chapters):
            self._journey.open_module(chapters[index].id)

    def _journey_back(self) -> None:
        """Bir seviye yukarı: yoldan modüllere, modüllerden patikalara."""
        self._journey.back()
        self._update_headers()
        self._set_presence_location()

    def _escape(self) -> None:
        """Kaçış tuşu bir seviye geri gider.

        Arama kutusu açıksa yalnızca onu kapatıyor. Bu kısayol pencere
        genelinde ve kutunun kendi Esc'inden önce yakalıyor; burada
        bakılmasaydı Esc kutuyu kapatmak yerine bölümden çıkarıyordu.
        """
        if self._search.isVisible():
            self._search.close_palette()
            return
        # Alıştırma tekrarı sayfası açıksa yalnızca onu kapatıyor.
        tekrar = self._practice_page()
        if tekrar is not None:
            if tekrar.view.tracing:
                tekrar.view.close_trace()
            else:
                tekrar.reject()
            return
        if getattr(self, "_focus_state", None) is not None:
            self.toggle_focus_mode()
            return
        tur = getattr(self, "_tour", None)
        if tur is not None:
            tur.finish(False)
            return
        for panel in (self._shortcut_panel, self._timer_panel):
            if panel.isVisible():
                panel.close()
                return
        if self._reference is not None and self._reference.is_open:
            self._reference.close_drawer()
            return
        current = self._stack.currentWidget()
        if current is self._topic_view and self._topic_view.close_popups():
            return
        if current is self._topic_view:
            self._topic_back()
        elif current is self._interview_screen:
            self._confirm_leave_interview()
        elif current is self._journey_screen and not self._journey.showing_tracks:
            self._journey_back()

    def _update_headers(self) -> None:
        # Üç katman var: patikalar -> modüller -> yol. Geri düğmesi en üst
        # katman dışında hep görünüyor ve bir seviye yukarı çıkarıyor.
        en_ustte = self._journey.showing_tracks
        # Modül listesi atlanmışsa geri düğmesi doğrudan patikalara dönüyor;
        # "Modüllere dön" yazması, görülmemiş bir ekrana gidecekmiş gibi
        # duruyordu.
        self._journey_header.set_back(
            not en_ustte,
            self._language.t(
                # Prototip: "← Patikalar".
                "header.tracks" if self._journey.back_goes_to_tracks else "path.back"
            ),
        )

        tabs = self._journey.chapter_tabs
        self._journey_subbar.setVisible(bool(tabs))
        if tabs:
            acik = self._catalog.chapter(self._journey.path.chapter_id)
            self._journey_tabs.set_accent(acik.color if acik else None)
            self._journey_tabs.set_labels([self._language.pick(c.short) for c in tabs])
            ids = [c.id for c in tabs]
            current = self._journey.path.chapter_id
            if current in ids:
                self._journey_tabs.set_current(ids.index(current), notify=False)

        if self._journey.showing_path:
            # Yoldayken başlık modülün adını göstersin; "Öğrenme Yolu" yazmak
            # kullanıcıya hangi modülde olduğunu söylemiyor.
            chapter = self._catalog.chapter(self._journey.path.chapter_id)
            # Üst satır prototipteki gibi grup ve bölüm sayısı: "Temeller · 19 bölüm".
            grup = self._language.pick(self._journey.group_title)
            ust = (
                self._language.t("header.track_meta", group=grup, count=len(chapter.sections))
                if grup and chapter else self._language.t("nav.path")
            )
            self._journey_header.set_titles(
                self._language.pick(chapter.title) if chapter else "", ust
            )
        elif not en_ustte:
            # Modül listesindeyken patikanın adı yazıyor.
            self._journey_header.set_titles(
                self._language.pick(self._journey.track_title),
                self._language.t("nav.path"),
            )
        else:
            self._journey_header.set_titles(
                self._language.t("nav.path"), self._language.t("app.title")
            )
        self._profile_header.set_titles(
            self._language.t("profile.title"), self._language.t("app.title")
        )
        self._notebook_header.set_titles(
            self._language.t("nav.notes"), self._language.t("app.title")
        )
        self._roadmap_header.set_titles(
            self._language.t("nav.roadmap"), self._language.t("app.title")
        )
        self._interview_header.set_titles(
            self._language.t("quiver.interview"), self._language.t("app.title")
        )
        if "roadmap" in self._views:
            self._roadmap_segments.set_labels(self._roadmap.route_labels())
        # Başlıkta ekranın adı sabit; hangi sekmede olduğumuzu sağdaki
        # seçici zaten gösteriyor.
        self._about_header.set_titles(
            self._language.t("nav.about"), self._language.t("app.title")
        )
        # `set_labels` seçimi bozmadan yalnızca metinleri değiştiriyor;
        # `notify=False` ise seçiciyi güncellemenin tekrar bu metodu
        # çağırmasını engelliyor.
        self._about_segments.set_labels(
            [self._language.t(f"nav.{name}") for name in ABOUT_SECTIONS]
        )
        if "about" in self._views:
            self._about_segments.set_current(self._about.section_index, notify=False)
        self._releases_header.set_titles(
            self._language.t("release.title"), self._language.t("app.title")
        )
        for key, header in self._menu_headers():
            header.set_back(True, self._back_label(key))

    # --- ayarlar ----------------------------------------------------------

    def _open_settings(self, page: str = "") -> None:
        """Ayarlar penceresi; `page` verilirse o sayfada açılıyor (profildeki
        "Haftalık hedef · kapalı" Öğrenme'yi açıyor)."""
        dialog = SettingsDialog(self._language, self._theme, self._store, self)
        if page:
            dialog.show_page(page)
        self._language.language_changed.connect(dialog.retranslate)
        # Kilit ayarı değişir değişmez ekranlar yenileniyor: yol ekranındaki
        # halkalar ve açık bölümün alt gezinme düğmeleri o an güncelleniyor.
        dialog.lock_changed.connect(self._on_lock_changed)
        # Ayarlar pencere kapandıktan sonra açılıyor (kip pencere açıkken
        # tur arkada kalırdı).
        dialog.tour_requested.connect(lambda: QTimer.singleShot(250, self.start_tour))
        if self._update_info is not None:
            dialog.set_update(self._update_info.version)
        dialog.update_requested.connect(lambda: (dialog.accept(), self._on_footer_update()))
        # İçe aktarılan ilerleme açılışta yerine konuyor: program yeniden başlıyor.
        dialog.restart_requested.connect(lambda: QTimer.singleShot(150, self.restart_app))
        # Süre ayarı da aynı şekilde: açık bir sınav varsa sayaç o an
        # duruyor ya da geri geliyor.
        dialog.timing_changed.connect(self._on_timing_changed)
        dialog.goal_changed.connect(self._journey.refresh)
        dialog.goal_changed.connect(self._profile.refresh_goal)
        # Discord ayarı da anında uygulanıyor: kapatıldığında yazı hemen
        # siliniyor, açıldığında hemen görünüyor. Ayarın etkisini görmek
        # için uygulamayı kapatıp açmak gerekmiyor.
        dialog.presence_changed.connect(self._on_presence_changed)
        # Animasyonlar ayarı da anında: döngüsel hareketler hemen duruyor.
        dialog.animations_changed.connect(motion.set_enabled)
        dialog.text_size_changed.connect(text_scale.set_scale)
        # Elle denetim yapıldıysa sonucu şeride de yansıt.
        dialog.update_found.connect(self._on_update_checked)
        # Ayarlardan "Güncelle" denince kutu açılıyor: kullanıcı orada
        # güncelleme olduğunu öğrenip hiçbir şey yapamıyordu.
        dialog.update_requested.connect(self._show_update_notice)
        dialog.exec()

        # Seçimler kalıcı olsun diye veritabanına yazılıyor.
        self._store.set_setting("language", self._language.language)
        self._store.set_setting("theme", self._theme.mode)

        # Pencere kapandı: dil bağı koparılıyor ve pencere siliniyor. Yoksa
        # her açılışta bir pencere daha birikiyor ve hepsi her dil
        # değişiminde boş yere yeniden çevriliyordu (ölçüldü: iki açılışta
        # iki pencere yaşıyordu). Süren işçileri pencere kendisi devrediyor.
        try:
            self._language.language_changed.disconnect(dialog.retranslate)
        except (RuntimeError, TypeError):
            pass
        dialog.deleteLater()

    def _on_lock_changed(self) -> None:
        """Kilit ayarı değişti; kilide bakan her ekran yenileniyor."""
        self._journey.refresh()
        if self._topic_view is not None:
            self._topic_view.refresh_navigation()

    def _on_timing_changed(self) -> None:
        """Sınav süresi ayarı değişti; açık sınav o an güncelleniyor."""
        if self._topic_view is not None:
            self._topic_view.refresh_quiz_timing()

    # --- olaylar ----------------------------------------------------------

    def _on_language_changed(self, _code: str) -> None:
        self.retranslate()

    def _on_theme_changed(self, mode: str) -> None:
        # Windows başlık çubuğu Qt'nin dışında kalıyor; koyu temada pencere
        # koyu, çubuk açık kalıp ekran ikiye bölünmüş gibi duruyordu.
        titlebar.apply(self, mode)

        self._quiver.set_mode(mode)
        self._stack.set_background(PALETTES[mode]["bg"])
        self._journey.set_mode(mode)
        self._journey_header.set_mode(mode)
        tekrar = self._practice_page()
        if tekrar is not None:
            tekrar.set_mode(mode)
        if self._topic_view is not None:
            self._topic_view.set_mode(mode)
        for view in self._views.values():
            view.set_mode(mode)
        self._roadmap_header.set_mode(mode)
        self._interview_header.set_mode(mode)
        self._notebook_header.set_mode(mode)
        self._profile.set_mode(mode)
        self._profile_header.set_mode(mode)
        self._about_header.set_mode(mode)
        self._releases_header.set_mode(mode)
        self._toasts.set_mode(mode)
        self._shortcut_panel.set_mode(mode)
        self._timer_panel.set_mode(mode)
        if self._reference is not None:
            self._reference.set_mode(mode)
        self._timer_chip.set_mode(mode)
        self._search.set_mode(mode)

    def retranslate(self) -> None:
        self.setWindowTitle(self._language.t("app.title"))
        self._quiver.retranslate()
        self._refresh_progress()
        self._journey.retranslate()
        if self._topic_view is not None:
            self._topic_view.retranslate()
        for view in self._views.values():
            view.retranslate()
        self._profile.retranslate()
        self._search.retranslate()
        self._shortcut_panel.retranslate()
        self._timer_panel.retranslate()
        if self._reference is not None:
            self._reference.retranslate()
        self._update_headers()
        # Discord'daki yazı da kullanıcının dilinde; `retranslate` onu
        # yeniden üretmezse orada eski dil kalıyor.
        self._refresh_presence()

    # --- sadak ve başlıktaki sayaç ----------------------------------------

    def _on_quiver_tool(self, key: str) -> None:
        """Sadağın araç satırı: zamanlayıcı, başvuru kartım, kısayollar, ara."""
        {"timer": self._toggle_timer, "reference": self._toggle_reference,
         "shortcuts": self._toggle_shortcuts, "search": self._search.toggle}[key]()

    def _quiver_side(self) -> QRect:
        """Sadaktan açılan panellerin solunda kalacak alan (pencerenin koordinatında).

        Paneller menünün üstünü örtmesin, yanında açılsın (Alican 12 Aralık).
        """
        alan = self._quiver.side_area()
        return QRect(self._central.mapTo(self, alan.topLeft()), alan.size())

    def _current_header(self):
        ekran = self._stack.currentWidget()
        return getattr(ekran, "header", None)

    def _place_timer_chip(self) -> None:
        """Zamanlayıcı çalışırken sayacı başlıktaki düğmelerin soluna koyar."""
        header = self._current_header()
        bos = self._timer.phase == "idle" or getattr(self, "_focus_state", None) is not None
        if header is None or bos:
            self._timer_chip.hide()
            return
        sol = header.mapTo(self._central, header.controls_rect().topLeft())
        merkez = header.mapTo(self._central, header.controls_rect().center()).y()
        self._timer_chip.move(sol.x() - 8 - self._timer_chip.width(),
                              round(merkez - self._timer_chip.height() / 2))
        self._timer_chip.show()
        self._timer_chip.raise_()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._place_timer_chip()
        if not self._toast_ready:
            # Açılış animasyonu bitsin, sonra bekleyen kartlar gelsin.
            QTimer.singleShot(1200, self._flush_toasts)
        if not getattr(self, "_warmed", False):
            self._warmed = True
            QTimer.singleShot(1500, self._warm_documents)

    def _warm_documents(self) -> None:
        """Henüz hiç sayfa yüklememiş belge alanlarına boş sayfa yükler.

        Bir belge alanının **ilk** yüklemesi 620 ms sürüyordu (tarayıcı
        tarafı ilk kez kuruluyor), sonrakiler ~90 ms (ölçüldü). Bölüme ilk
        girişte ders sayfası geç geliyor, ekran boş kayıyordu. Açılıştan
        sonra boşta, birer birer ısıtılıyor.
        """
        from ..widgets.document_view import DocumentView

        belgeler = [d for d in self.findChildren(DocumentView) if not getattr(d, "_body", "")]

        def sirayla(kalan=belgeler) -> None:
            if not kalan:
                return
            belge = kalan.pop(0)
            if not getattr(belge, "_body", ""):
                belge.setHtml("<!doctype html><html><body></body></html>")
            QTimer.singleShot(120, self, lambda: sirayla(kalan))

        sirayla()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place_timer_chip()
        # Üstte duran katmanlar pencerenin tamamını kaplıyor; pencereyle
        # birlikte büyüyorlar.
        if self._search.isVisible():
            self._search.setGeometry(self.rect())
        self._shortcut_panel.reposition()
        self._timer_panel.reposition()
        if self._reference is not None:
            self._reference.reposition(0)
        tur = getattr(self, "_tour", None)
        if tur is not None:
            tur.reposition()
        self._toasts.reposition()

    def restart_app(self) -> None:
        """Programı yeniden başlatır (onay sormadan; kişi zaten kabul etti).

        Yeni süreç, bu süreç veritabanını kapatana kadar içe aktarmayı
        uygulamak için bekliyor (`transfer.apply_pending`).
        """
        import subprocess
        import sys

        from ..paths import install_root, is_frozen

        komut = [sys.executable] if is_frozen() else [sys.executable, str(install_root() / "app" / "main.py")]
        try:
            subprocess.Popen(komut, close_fds=True, cwd=str(install_root()))
        except OSError:
            from ..core import log

            log.get(__name__).exception("Program yeniden başlatılamadı")
        self.close_for_update()

    def fit_to_screen(self) -> None:
        """Pencere bulunduğu ekrana sığmıyorsa küçültür ve içeri alır.

        1400×900 pencere, Windows ölçeği %125 olan 1920×1200'lük dizüstü
        ekranında (kullanılabilir boy 912) başlık çubuğuyla sığmıyordu;
        Windows üstünü ekranın dışına itiyor, pencere tutulup taşınamıyordu
        (Alican 28 Ekim). `show()`'dan sonra, pencere daha görünmezken
        çağrılıyor: çerçevenin boyu ancak o zaman belli.
        """
        ekran = self.screen()
        if ekran is None or self.isMaximized() or self.isFullScreen():
            return
        alan = ekran.availableGeometry()
        cerceve, ic = self.frameGeometry(), self.geometry()
        pay_w, pay_h = cerceve.width() - ic.width(), cerceve.height() - ic.height()
        genislik = max(self.minimumWidth(), min(ic.width(), alan.width() - pay_w))
        boy = max(self.minimumHeight(), min(ic.height(), alan.height() - pay_h))
        if (genislik, boy) != (ic.width(), ic.height()):
            self.resize(genislik, boy)
            cerceve = self.frameGeometry()
        # Başlık çubuğu ekranın içinde kalsın; sığmayan pencerede sol üst köşe öncelikli.
        x = max(alan.left(), min(cerceve.left(), alan.right() + 1 - cerceve.width()))
        y = max(alan.top(), min(cerceve.top(), alan.bottom() + 1 - cerceve.height()))
        if (x, y) != (cerceve.left(), cerceve.top()):
            self.move(x, y)

    def close_for_update(self) -> None:
        """Güncelleme yardımcısına yer açmak için onay sormadan kapanır.

        `QApplication.quit()` Qt 6'da önce pencereleri kapatmaya çalışıyor,
        bu da çıkış onayını açıyordu. Kutu "güncelleniyor" penceresinin
        arkasında kalıyor ve fark edilmiyordu; yardımcı ise uygulamanın
        kapanmasını en fazla 60 saniye bekleyip vazgeçiyor. Kullanıcı
        "Güncelle"ye basarak kapanmayı zaten kabul etti, ikinci kez
        sorulmuyor.
        """
        self._closing_for_update = True
        QApplication.quit()

    def closeEvent(self, event) -> None:  # noqa: N802
        """Kapatmadan önce onay sorar, sonra veritabanını kapatır.

        Uygulama uzun süre açık kalıyor; kapatma düğmesine yanlışlıkla
        basmak, okunan yerin kaybolması demek. Kutu, verinin kaydedildiğini
        de söylüyor — asıl merak edilen o.
        """
        if not self._closing_for_update:
            # Çerçevesiz, sahneli kutu (`exit_dialog.py`); arka kararıyor.
            perde = Backdrop(self)
            perde.show()
            dialog = ExitDialog(self._language, self._store, self)
            kabul = dialog.exec() == ExitDialog.DialogCode.Accepted
            perde.deleteLater()
            if not kabul:
                event.ignore()
                return

        # Yıldız denetimi burada kesiliyor. Çıkış onayı kapanınca pencere
        # yeniden etkin oluyor ve `changeEvent` yıldızı soruyordu; kapanışın
        # sonunda veritabanı kapatıldıktan sonra da bir etkinleşme geliyor ve
        # ayar okuması "Cannot operate on a closed database" veriyordu
        # (Alican, 25 Eylül). Yolda olan bir cevap da artık yazılmıyor.
        self._shutting_down = True
        self._star_timer.stop()
        # Süren odak yarıda kalıyor; en az iki dakika sürdüyse kaydediliyor.
        self._timer.stop()

        # Güncelleme penceresi ayrı bir pencere; program kapatılırsa o da
        # kapanıyor (indirme iptal, yarım dosya siliniyor), yoksa uygulama
        # görünmez bir indirmeyle açık kalırdı.
        pencere = getattr(self, "_update_window", None)
        if pencere is not None and not self._closing_for_update:
            try:
                pencere.close()
            except RuntimeError:
                pass

        # Notta yazılıp henüz kaydedilmemiş son harfler (Notlarım ve
        # bölümdeki not paneli).
        if "notes" in self._views:
            self._notebook.flush()
        if "interview" in self._views and self._views["interview"].running:
            self._views["interview"].abandon()
        if self._topic_view is not None:
            self._topic_view.flush_note()
            # Sınavın ortasında kapatıldıysa o ana kadarki cevaplar geçmişe.
            self._topic_view.save_partial_quiz()

        # Discord'daki yazı silinsin; yoksa kapatılan uygulama hâlâ
        # kullanılıyor gibi görünüyor.
        self._presence.stop()
        self._wait_for_workers()
        self._store.close()
        super().closeEvent(event)

    def _wait_for_workers(self) -> None:
        """Kapanmadan önce arka plan işlerinin bitmesini kısa süre bekler.

        Güncelleme denetimi (en fazla `updates.TIMEOUT_SEC`) ya da çalışan
        bir alıştırma bitmeden pencere yok edilince Qt "QThread: Destroyed
        while thread is still running" uyarısı veriyor ve süreç çökebiliyor
        (Alican bildirdi). Pencere önce gizleniyor: kişi beklemeyi görmüyor.
        """
        running = [t for t in self.findChildren(QThread) if t.isRunning()]
        if not running:
            return
        self.hide()
        QApplication.processEvents()
        limit_ms = (updates.TIMEOUT_SEC + 1) * 1000
        for thread in running:
            thread.requestInterruption()
            thread.wait(limit_ms)
