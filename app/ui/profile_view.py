"""Profil ekranı.

Bütün bilgiler kullanıcının kendi bilgisayarında, `%APPDATA%\\Odyssey\\progress.db`
içinde duruyor — sunucu yok, hesap yok, hiçbir veri dışarı çıkmıyor.

**Neden yeniden yazıldı?** Önceki hâli bir profil değil, bir **formdu**: ad
ve soyad giriş kutularının içinde duruyordu, yani kişi kendi adını hiçbir
zaman "görmüyordu"; en önemli sayı olan genel ilerleme diğer dördüyle aynı
boyuttaydı; ve geniş ekranda içerik dar bir sütuna sıkışıp altta koca bir
boşluk bırakıyordu.

Şimdiki düzen:

- **Solda kimlik kartı** — fotoğraf, ad, başlangıç tarihi ve ilerleme
  çubuğu. Yalnızca gösteriyor; düzenleme ayrı bir pencerede
  (`profile_edit_dialog.py`), çünkü form alanları bu dar sütuna
  sığmıyordu ve yazılar kırpılıyordu.
- **Sağ üstte sayı şeridi**, altında **rozet duvarı**.
- **Altta tam genişlikte etkinlik ızgarası** ve sağında yıl seçici.
"""

from __future__ import annotations

import html
from pathlib import Path

from datetime import date

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QVBoxLayout,
    QWidget,
)

from ..core.avatar import load_avatar
from ..core import badges as badge_core
from ..core import levels as level_core
from ..core import weekly_goal
from ..core.catalog import Catalog
from ..core.language import LanguageManager
from ..core.progress import ProgressStore
from ..paths import content_dir
from ..resources.icons import icon
from ..resources.medals import medal_pixmap
from ..resources.theme.tokens import PAGE, PALETTES, SPACING, mix
from ..widgets.activity_graph import ActivityGraph
from ..widgets.avatar import AvatarView
from ..widgets.badge_wall import BadgeWall
from ..widgets import motion
from ..widgets.segmented import SegmentedControl
from ..widgets.terminal_view import UnderlineTabs
from .journey_view import ablative


# Rozet duvarının sayfa okları ve "1 / 2" yazısı.
# Düğmenin ölçüsü stil dosyasındaki `variant="page-nav"` kuralında.
PAGE_ICON = 16
PAGE_LABEL_PX = 13

# Kimlik kartındaki fotoğrafın çapı (prototip `.kimlik .av`, 1280×800'e
# sığan son hâli 76 px).
AVATAR_SIZE = 76
# Kısa ekranda (`ProfileView._fit_density`).
AVATAR_SIZE_COMPACT = 64

# Sol sütunun genişliği. Artık yalnızca gösteriyor — düzenleme ayrı bir
# pencerede olduğu için buraya form sığdırmak gerekmiyor.
IDENTITY_WIDTH = 320



class WeekStrip(QWidget):
    """Haftalık hedefin son haftaları: tutan hafta dolu, tutmayan boş;
    sonuncusu bu hafta (henüz tutmadıysa kesik değil ince çerçeveli)."""

    CELL = 12
    GAP = 4

    def __init__(self) -> None:
        super().__init__()
        self._weeks: tuple[bool, ...] = ()
        self._colors = (PALETTES["dark"]["success"], PALETTES["dark"]["surface_alt"], PALETTES["dark"]["accent"])
        self.setFixedHeight(self.CELL)

    def set_weeks(self, weeks: tuple[bool, ...]) -> None:
        self._weeks = weeks
        self.setFixedWidth(max(0, len(weeks) * (self.CELL + self.GAP) - self.GAP))
        self.update()

    def set_colors(self, met: str, empty: str, current: str) -> None:
        self._colors = (met, empty, current)
        self.update()

    def set_off(self, off: bool, outline: str = "") -> None:
        """Hedef kapalı: kutular yalnızca soluk çerçeve."""
        self._off = outline if off else ""
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        boya = QPainter(self)
        boya.setRenderHint(QPainter.RenderHint.Antialiasing)
        dolu, bos, simdi = (QColor(c) for c in self._colors)
        kapali = getattr(self, "_off", "")
        for i, tuttu in enumerate(self._weeks):
            kutu = QRectF(i * (self.CELL + self.GAP) + 0.5, 0.5, self.CELL - 1, self.CELL - 1)
            if kapali:
                boya.setPen(QColor(kapali))
                boya.setBrush(Qt.BrushStyle.NoBrush)
                boya.drawRoundedRect(kutu, 3, 3)
                continue
            son = i == len(self._weeks) - 1
            boya.setPen(simdi if son and not tuttu else Qt.PenStyle.NoPen)
            boya.setBrush(dolu if tuttu else bos)
            boya.drawRoundedRect(kutu, 3, 3)


class ProgressBar(QFrame):
    """İnce ilerleme çubuğu."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "progress-track")
        self.setFixedHeight(8)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._fill = QFrame()
        self._fill.setProperty("role", "progress-fill")
        layout.addWidget(self._fill)
        self._spacer = QWidget()
        layout.addWidget(self._spacer)

        self.set_ratio(0.0)

    def set_ratio(self, ratio: float) -> None:
        """0 ile 1 arasında doluluk."""
        ratio = max(0.0, min(1.0, ratio))
        # Esneme paylarıyla veriliyor: sabit piksel yazılsaydı pencere
        # genişleyince çubuk yerinde kalırdı.
        self.layout().setStretch(0, max(1, int(ratio * 1000)))
        self.layout().setStretch(1, max(1, int((1 - ratio) * 1000)))
        self._fill.setVisible(ratio > 0)


# Profilde en son görülen kazanılmış rozetler (virgüllü); fark "yeni" sayılır.
SEEN_BADGES_KEY = "profile_seen_badges"


class PagerDots(QWidget):
    """Sayfa noktaları: açık sayfa uzun ve vurgu renginde (C9)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._count = 1
        self._pos = 0.0
        self.setFixedHeight(8)

    def set_pages(self, count: int, current: int) -> None:
        ilk = self._count != count
        self._count = count
        self.setFixedWidth(max(1, count) * 12 + 14)
        if ilk:
            self._pos = float(current)
            self.update()
            return
        motion.animate(self, "pos", self._pos, float(current), self._set_pos, "spring", "spring")

    def _set_pos(self, v: float) -> None:
        self._pos = v
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        from ..widgets.effects import theme_palette

        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        x = 0.0
        for i in range(self._count):
            yakinlik = max(0.0, 1 - abs(self._pos - i))
            w = 6 + 14 * yakinlik
            renk = QColor(mix(p["border_strong"], p["accent"], yakinlik))
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(renk)
            g.drawRoundedRect(QRectF(x, 1, w, 6), 3, 3)
            x += w + 6


# Profil sütununun en geniş hâli: 1280 px pencerede kenar paylarından kalan.
PROFILE_MAX = 1280 - PAGE["left"] - PAGE["right"]


class ProfileView(QWidget):
    """Kullanıcının profili, ilerleme özeti ve etkinlik geçmişi."""

    saved = Signal()
    # Hedef kapalıyken satırdaki bağlantı: Ayarlar bu sayfada açılsın.
    settings_requested = Signal(str)

    def __init__(
        self,
        catalog: Catalog,
        language: LanguageManager,
        store: ProgressStore,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._language = language
        self._store = store
        self._mode = "light"
        self._badge_list: list = []
        self._badge_filter = "earned"
        self._badge_progress: dict = {}
        self._tracks_done = self._tracks_total = 0
        self._levels = level_core.Update(level_core.level_state(0))
        self._tag_list = level_core.load_tags(content_dir() / "tags.json")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        self._scroll = scroll
        # Boşluklar: (olağan, sıkı); bkz. `_apply_density`.
        self._spacers: list[tuple[QSpacerItem, int, int]] = []
        self._compact = False
        self._normal_need = 0
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(PAGE["left"], 14, PAGE["right"], 10)
        self._page_row = row
        # Kenar boşlukları `tokens.PAGE`; yanlardaki esneyen boşluk yalnız kap
        # `PROFILE_MAX`'ı aşınca açılıyor.
        row.addStretch(0)

        column = QWidget()
        # Geniş pencerede de 1280 px'teki genişlik (Alican 12 Aralık: rozet
        # duvarı ve takvim çok genişliyordu; eski tasarımdaki gibi olsun).
        column.setMaximumWidth(PROFILE_MAX)
        column.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._column = QVBoxLayout(column)
        self._column.setContentsMargins(0, 0, 0, 0)
        self._column.setSpacing(16)

        # Üst alan iki sütun: solda kimlik, sağda rozetler.
        #
        # Arada bir de sayı kartı vardı — çözülen alıştırma, tamamlanan
        # bölüm, seri, ilerleme. Dördü de öğrenme yolu ekranının
        # karşılama şeridinde zaten duruyor; profilde ikinci kez
        # göstermek yer kaplamaktan başka bir şey yapmıyordu. Rozet
        # duvarı onun yerine geçti ve sığmayanlar için sayfa geçişi
        # kazandı.
        ust = QHBoxLayout()
        ust.setSpacing(24)

        kimlik = self._build_identity()
        kimlik.setFixedWidth(IDENTITY_WIDTH)
        ust.addWidget(kimlik, 0)
        ust.addWidget(self._build_badges(), 1)

        self._column.addLayout(ust)
        self._column.addWidget(self._build_activity())
        self._column.addStretch(1)

        row.addWidget(column, 1)
        row.addStretch(0)
        scroll.setWidget(container)
        layout.addWidget(scroll)

        self.refresh()

    # --- kimlik kartı -----------------------------------------------------

    def _panel(self, padding: tuple[int, int, int, int]) -> QFrame:
        """Düz kart (prototip `.kart`): yüzey, 1 px çizgi, 12 px köşe; gölge
        yok (taslak §2.4). İçerik `body` düzeninde."""
        kart = QFrame()
        kart.setProperty("role", "journey-panel")
        govde = QVBoxLayout(kart)
        govde.setContentsMargins(*padding)
        govde.setSpacing(0)
        kart.body = govde
        return kart

    def _build_identity(self) -> QWidget:
        """Kimlik kartı (prototip `.profil .kimlik`): avatar, ad, unvan,
        başlangıç; çizgilerle ayrılmış iki sayı (unvan, biten patika); seviye
        ve XP çubuğu; "Paylaşım kartı" ve "Profili düzenle"."""
        card = self._panel((22, 22, 22, 22))
        self._identity_card = card
        sag = card.body

        self._avatar = AvatarView(AVATAR_SIZE)
        self._avatar.clicked.connect(self._open_editor)
        sag.addWidget(self._avatar, 0, Qt.AlignmentFlag.AlignHCenter)
        self._spacer(sag, 12, 6)

        self._name_label = QLabel()
        self._name_label.setProperty("role", "pcard-name")
        self._name_label.setWordWrap(True)
        self._name_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        sag.addWidget(self._name_label)
        sag.addSpacing(4)
        # Unvan: altın yazı; tıklanınca unvan penceresi. Seçili unvan yoksa
        # "Unvan seç".
        self._tag_button = QPushButton()
        self._tag_button.setProperty("variant", "tag-link")
        self._tag_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._tag_button.clicked.connect(self._open_tags)
        sag.addWidget(self._tag_button, 0, Qt.AlignmentFlag.AlignHCenter)
        sag.addSpacing(4)
        self._started = QLabel()
        self._started.setProperty("role", "pcard-since")
        self._started.setWordWrap(True)
        self._started.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        sag.addWidget(self._started)
        self._spacer(sag, 18, 8)

        # İki sayı (prototip `.kimlik .sayilar`): üstte ve altta çizgi, arada
        # dikey çizgi.
        sag.addWidget(self._divider())
        sayilar = QHBoxLayout()
        sayilar.setContentsMargins(0, 0, 0, 0)
        sayilar.setSpacing(0)
        self._identity_stats: list[tuple[QLabel, QLabel]] = []
        for index in range(2):
            if index:
                dikey = QFrame()
                dikey.setProperty("role", "divider-v")
                dikey.setFixedWidth(1)
                sayilar.addWidget(dikey)
            hucre = QVBoxLayout()
            hucre.setContentsMargins(0, 14, 0, 14)
            hucre.setSpacing(2)
            deger = QLabel()
            deger.setProperty("role", "pstat-value")
            deger.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            ad = QLabel()
            ad.setProperty("role", "pstat-label")
            ad.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            hucre.addWidget(deger)
            hucre.addWidget(ad)
            sayilar.addLayout(hucre, 1)
            self._identity_stats.append((deger, ad))
        sag.addLayout(sayilar)
        sag.addWidget(self._divider())
        self._spacer(sag, 18, 8)

        # Seviye ve o seviyenin içindeki XP.
        satir = QHBoxLayout()
        self._progress_caption = QLabel()
        self._progress_caption.setProperty("role", "pcard-level")
        self._progress_percent = QLabel()
        self._progress_percent.setProperty("role", "pcard-percent")
        satir.addWidget(self._progress_caption)
        satir.addStretch(1)
        satir.addWidget(self._progress_percent)
        sag.addLayout(satir)
        sag.addSpacing(8)
        self._progress = ProgressBar()
        sag.addWidget(self._progress)
        self._spacer(sag, 22, 10)

        # Paylaşım kartı: seviye, unvan, sayılar ve rozetler tek bir PNG'de
        # (`ui/profile_card.py`).
        self._card_button = QPushButton()
        self._card_button.setProperty("variant", "outline")
        self._card_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._card_button.clicked.connect(self._save_card)
        sag.addWidget(self._card_button)
        sag.addSpacing(6)
        self._edit_button = QPushButton()
        self._edit_button.setProperty("variant", "text-muted")
        self._edit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._edit_button.clicked.connect(self._open_editor)
        sag.addWidget(self._edit_button)
        sag.addStretch(1)
        return card

    @staticmethod
    def _divider() -> QFrame:
        cizgi = QFrame()
        cizgi.setProperty("role", "divider")
        cizgi.setFixedHeight(1)
        return cizgi

    # --- yoğunluk ----------------------------------------------------------

    def _spacer(self, layout, normal: int, compact: int) -> None:
        bosluk = QSpacerItem(0, normal, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        layout.addItem(bosluk)
        self._spacers.append((bosluk, normal, compact))

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_density()

    def _fit_density(self) -> None:
        """Sayfa görünür alana sığmıyorsa sıkı düzen, sığıyorsa olağan.

        Alican'ın dizüstü ekranında (1536×912, pencere sığdırılınca) profil
        77 px kayıyordu (28 Ekim, "scrollbar olmasın"). Sıkı düzen kenar ve
        kart içi boşlukları, fotoğrafı küçültüyor; büyük ekranda tasarım
        olduğu gibi. Olağan düzenin boyu bir kez ölçülüp saklanıyor, ikisi
        arasında gidip gelmesin.
        """
        if not self._compact:
            self._normal_need = self._scroll.widget().sizeHint().height()
        sikis = self._scroll.viewport().height() < self._normal_need
        if sikis != self._compact:
            self._apply_density(sikis)

    def _apply_density(self, compact: bool) -> None:
        self._compact = compact
        # Sıkı değerler 1280×800'e göre (3 Kasım): orada sayfa 40 px taşıyordu.
        self._page_row.setContentsMargins(PAGE["left"], 6 if compact else 14, PAGE["right"], 6 if compact else 10)
        self._column.setSpacing(10 if compact else 16)
        self._identity_card.body.setContentsMargins(*(4 * [14 if compact else 22]))
        self._avatar.setFixedSize(*(2 * [AVATAR_SIZE_COMPACT if compact else AVATAR_SIZE]))
        self._badges_card.body.setContentsMargins(22, 10 if compact else 20, 22, 10 if compact else 20)
        yatay, dikey = (18, 10) if compact else (22, 18)
        self._activity_card.body.setContentsMargins(yatay, dikey, yatay, dikey)
        for bosluk, olagan, siki in self._spacers:
            bosluk.changeSize(0, siki if compact else olagan, QSizePolicy.Policy.Minimum,
                              QSizePolicy.Policy.Fixed)
        for duzen in (self._identity_card.body, self._badges_card.body, self._column, self._page_row):
            duzen.invalidate()

    # --- rozetler ---------------------------------------------------------

    def _build_badges(self) -> QWidget:
        """Rozet kartı (prototip `.profil .rozetler`): başlık, sayı ve
        "Kazanılanlar · Tümü" sekmeleri; altı sütunlu duvar; en altta
        "Sıradaki" satırı. Altındaki üç büyük sayı kalktı (taslak §1)."""
        card = self._panel((22, 20, 22, 20))
        self._badges_card = card
        govde = card.body

        ust = QHBoxLayout()
        ust.setSpacing(10)
        self._badges_title = QLabel()
        self._badges_title.setProperty("role", "card-head")
        ust.addWidget(self._badges_title)
        self._badges_count = QLabel()
        self._badges_count.setProperty("role", "pcard-since")
        ust.addWidget(self._badges_count)
        ust.addSpacing(12 - 10)
        self._badge_tabs = UnderlineTabs(pad=0, gap=16)
        self._badge_tabs.changed.connect(self._on_badge_tab)
        ust.addWidget(self._badge_tabs, 0, Qt.AlignmentFlag.AlignVCenter)
        ust.addStretch(1)
        self._badge_prev = self._page_button("chevron-left", -1)
        self._badge_next = self._page_button("chevron-right", 1)
        ust.addWidget(self._badge_prev)
        ust.addWidget(self._badge_next)
        govde.addLayout(ust)
        self._spacer(govde, 10, 4)

        self._badge_wall = BadgeWall()
        self._badge_wall.paging_changed.connect(self._refresh_paging)
        govde.addWidget(self._badge_wall)
        self._badge_page_label = PagerDots()
        govde.addWidget(self._badge_page_label, 0, Qt.AlignmentFlag.AlignHCenter)
        govde.addStretch(1)
        self._spacer(govde, 12, 6)

        # Sıradaki rozet (prototip `.siradaki`): soluk madalya, adı, nasıl
        # kazanılacağı ve ilerlemesi.
        self._next_row = QFrame()
        self._next_row.setProperty("role", "next-badge")
        satir = QHBoxLayout(self._next_row)
        satir.setContentsMargins(14, 10, 14, 10)
        satir.setSpacing(14)
        self._next_medal = QLabel()
        self._next_medal.setFixedSize(44, 44)
        satir.addWidget(self._next_medal)
        metin = QVBoxLayout()
        metin.setSpacing(2)
        self._next_title = QLabel()
        self._next_title.setProperty("role", "next-badge-title")
        self._next_text = QLabel()
        self._next_text.setProperty("role", "next-badge-text")
        metin.addWidget(self._next_title)
        metin.addWidget(self._next_text)
        satir.addLayout(metin, 1)
        self._next_bar = ProgressBar()
        self._next_bar.setFixedWidth(160)
        satir.addWidget(self._next_bar, 0, Qt.AlignmentFlag.AlignVCenter)
        govde.addWidget(self._next_row)
        return card

    def _on_badge_tab(self, index: int) -> None:
        self._badge_filter = "all" if index == 1 else "earned"
        self._fill_wall()

    def _fill_wall(self) -> None:
        """Duvar seçili sekmenin rozetleriyle: kazanılanlar ya da hepsi."""
        p = PALETTES.get(self._mode, PALETTES["light"])
        liste = (self._badge_list if self._badge_filter == "all"
                 else [b for b in self._badge_list if b.earned])
        self._badge_wall.set_badges(
            liste,
            lambda b: self._language.pick(b.title),
            self._badge_tooltip,
            (p["text_inverse"], p["text_muted"]),
        )
        self._badge_wall.set_page(0)
        self._refresh_paging()

    def _render_next_badge(self) -> None:
        """İlerlemesi sayılabilen kazanılmamış rozetlerden bitmeye en yakını."""
        t = self._language.t
        adaylar = [
            (simdi / hedef, b, simdi, hedef)
            for b in self._badge_list
            if not b.earned and b.id in self._badge_progress
            for simdi, hedef in [self._badge_progress[b.id]]
            if hedef
        ]
        self._next_row.setVisible(bool(adaylar))
        if not adaylar:
            return
        oran, rozet, simdi, hedef = max(adaylar, key=lambda a: a[0])
        self._next_title.setText(t("profile.next_badge", name=self._language.pick(rozet.title)))
        self._next_text.setText(f"{self._language.pick(rozet.description)} · {simdi} / {hedef}")
        self._next_bar.set_ratio(oran)
        self._next_medal.setPixmap(medal_pixmap(*(list(rozet.medal) + ["bronze"])[:2], rozet.icon, 44, earned=False))

    def _page_button(self, icon_name: str, step: int) -> QPushButton:
        """Rozet duvarının sayfa oku."""
        button = QPushButton()
        button.setProperty("variant", "round-nav")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(
            lambda _=False, s=step: self._badge_wall.set_page(
                (self._badge_wall.page + s) % self._badge_wall.page_count, animate=True
            )
        )
        button.setProperty("icon_name", icon_name)
        return button

    def _refresh_paging(self) -> None:
        """Okları ve "1 / 2" yazısını duvarın durumuna göre günceller."""
        duvar = self._badge_wall
        tek_sayfa = duvar.page_count <= 1
        for parca in (self._badge_prev, self._badge_page_label, self._badge_next):
            parca.setVisible(not tek_sayfa)
        if tek_sayfa:
            return
        self._badge_page_label.set_pages(duvar.page_count, duvar.page)
        self._paint_page_buttons()

    def _paint_page_buttons(self) -> None:
        """Ok simgelerini tema rengiyle çizer.

        Simge bir `QIcon`; QSS ona ulaşamıyor, tema değişince elle
        yenileniyor (anahtar ve ızgarayla aynı sebep).
        """
        p = PALETTES.get(self._mode, PALETTES["light"])
        for button in (self._badge_prev, self._badge_next):
            renk = p["text"]
            button.setIcon(icon(button.property("icon_name"), renk, PAGE_ICON))
            button.setIconSize(QSize(17, 17))

    def _nice_date(self, iso: str) -> str:
        """`2026-09-30` → "30 Eylül 2026" / "30 September 2026"."""
        try:
            gun = date.fromisoformat(iso[:10])
        except (TypeError, ValueError):
            return ""
        t = self._language.t
        return t("profile.activity_date", d=gun.day, month=t(f"month_long.{gun.month}"), y=gun.year)

    def _badge_tooltip(self, badge) -> str:
        """Rozetin üstüne gelince görünen kart: ad, durum, nasıl kazanılır.

        Kart `widgets/tips.py`: renkler gösterilirken temadan, metin kartın
        genişliğinde kendiliğinden sarılıyor (eskiden satırlar elle
        bölünüyor, renkler HTML'e gömülüyordu).
        """
        from ..widgets import tips

        if badge.earned:
            durum = "✓  " + self._language.t("profile.badge_earned", date=self._nice_date(badge.earned_at))
            ton = "success"
        else:
            durum = "○  " + self._language.t("profile.badge_locked")
            ton = "muted"
        return tips.rich(
            self._language.pick(badge.title),
            self._language.pick(badge.description),
            durum,
            ton,
        )

    # --- etkinlik ---------------------------------------------------------

    def _build_activity(self) -> QWidget:
        card = self._panel((22, 18, 22, 18))
        self._activity_card = card

        bas = QHBoxLayout()
        bas.setSpacing(10)
        self._activity_title = QLabel()
        self._activity_title.setProperty("role", "card-head")
        bas.addWidget(self._activity_title)
        self._activity_summary = QLabel()
        self._activity_summary.setProperty("role", "pcard-since")
        bas.addWidget(self._activity_summary)
        bas.addStretch(1)
        card.body.addLayout(bas)
        card.body.addSpacing(SPACING["sm"])

        # Izgara solda, yıllar sağında dikey. Yıl seçici üstte yatay
        # duruyordu; ızgaranın dışında, yanında olması hem GitHub'daki
        # yerleşim hem de ızgaranın genişliğini bölmüyor.
        orta = QHBoxLayout()
        orta.setSpacing(SPACING["lg"])

        self._graph = ActivityGraph()
        self._graph.set_tooltip_maker(self._activity_tooltip)
        orta.addWidget(self._graph, 1, Qt.AlignmentFlag.AlignTop)

        self._year_picker = None
        self._year_holder = QWidget()
        # Kartın içinde: kendi zeminini boyamamalı, yoksa kartta delik
        # açıyor (genel `QWidget` kuralı sayfa zeminini veriyor).
        self._year_holder.setProperty("role", "bare")
        tutucu = QVBoxLayout(self._year_holder)
        tutucu.setContentsMargins(0, 0, 0, 0)
        tutucu.setSpacing(0)
        self._year_layout = tutucu
        orta.addWidget(self._year_holder, 0, Qt.AlignmentFlag.AlignTop)
        card.body.addLayout(orta)

        # Solda haftalık hedefin geçmişi (yalnızca hedef açıksa; üst üste
        # tutan hafta ve son haftaların şeridi, `core.weekly_goal.history`),
        # sağda renk ölçeği açıklaması. Hedef, açıklamanın boş duran sol
        # yanında: kimlik kartına konunca sayfa uzuyor, 1280 piksellik
        # pencerede kaydırma çubuğu büyüyordu (ölçüldü, 28 Ekim).
        legend = QHBoxLayout()
        legend.setSpacing(SPACING["xs"])
        self._goal_box = QWidget()
        self._goal_box.setProperty("role", "bare")
        hedef = QHBoxLayout(self._goal_box)
        hedef.setContentsMargins(0, 0, 0, 0)
        hedef.setSpacing(SPACING["sm"])
        self._goal_caption = QLabel()
        self._goal_caption.setProperty("role", "muted")
        self._goal_caption.linkActivated.connect(self.settings_requested)
        hedef.addWidget(self._goal_caption)
        self._goal_weeks = WeekStrip()
        hedef.addWidget(self._goal_weeks, 0, Qt.AlignmentFlag.AlignVCenter)
        self._goal_box.hide()
        legend.addWidget(self._goal_box)
        legend.addStretch(1)
        self._legend_less = QLabel()
        self._legend_less.setProperty("role", "muted")
        legend.addWidget(self._legend_less)
        self._legend_cells = []
        for _ in range(4):
            hucre = QFrame()
            hucre.setFixedSize(14, 14)
            self._legend_cells.append(hucre)
            legend.addWidget(hucre)
        self._legend_more = QLabel()
        self._legend_more.setProperty("role", "muted")
        legend.addWidget(self._legend_more)
        card.body.addSpacing(SPACING["xs"])
        card.body.addLayout(legend)
        return card

    def _rebuild_years(self) -> None:
        """Yıl düğmelerini kurar.

        Yıllar veriye göre değişebildiği için (yeni yıla geçmek, eski
        kayıtların gelmesi) seçici her yenilemede baştan kuruluyor.
        """
        yillar = self._store.activity_years()
        current_year = date.today().year
        if current_year not in yillar:
            yillar.append(current_year)
        yillar = sorted(list(set(yillar)), reverse=True)

        if self._year_picker is not None:
            if [int(v) for v, _ in self._year_options] == yillar:
                self._year_picker.set_value(str(self._graph.year))
                return
            self._year_layout.removeWidget(self._year_picker)
            self._year_picker.deleteLater()

        self._year_options = [(str(y), str(y)) for y in yillar]
        self._year_picker = SegmentedControl(self._year_options, vertical=True)
        self._year_picker.set_value(str(self._graph.year))
        self._year_picker.selected.connect(self._on_year)
        self._year_layout.addWidget(self._year_picker)
        # Tek yıl varken de gösteriliyor: seçici hiç görünmeyince "yıl
        # seçme diye bir şey var mı" sorusunun cevabı yok, çalışıp
        # çalışmadığı anlaşılmıyor.

    def _on_year(self, value: str) -> None:
        yil = int(value)
        self._graph.set_year(yil)
        self._graph.set_counts(self._store.activity_for_year(yil))
        self._refresh_activity_summary()

    def _refresh_activity_summary(self) -> None:
        yil = self._graph.year
        gun = sum(1 for v in self._store.activity_for_year(yil).values() if v)
        self._activity_summary.setText(
            # "2026'da 33 gün": bulunma eki ayrılma ekinden ("dan" → "da").
            self._language.t("profile.activity_days", count=gun, year=yil, suffix=ablative(yil)[:-1])
        )

    def _activity_tooltip(self, day: date, count: int) -> str:
        from ..widgets import tips

        t = self._language.t
        tarih = t("profile.activity_date", d=day.day, month=t(f"month_long.{day.month}"), y=day.year)
        if count == 0:
            return tips.rich(tarih, "", t("profile.activity_none"), "muted")
        return tips.rich(tarih, "", t("profile.activity_count", count=count), "success")

    # --- veri -------------------------------------------------------------

    def refresh(self) -> None:
        profile = self._store.profile()
        self._refresh_avatar()
        self._refresh_name()

        self._started_raw = profile.get("started_at", "")
        self._render_started()

        total = 0
        completed = 0
        # Etkinliği olmayan bölüm tamamlanmış olamaz; ona sorulmuyor.
        active = self._store.active_sections()
        for chapter in self._catalog.chapters:
            for section in chapter.sections:
                total += 1
                if (chapter.id, section.id) not in active:
                    continue
                state = self._store.section_state(
                    chapter.id, section.id, section.exercise_ids
                )
                if state.status(section.requires_quiz, section.requires_exercises) == "completed":
                    completed += 1

        self._completed = completed
        self._total = total

        self._rebuild_years()
        self._graph.set_counts(self._store.activity_for_year(self._graph.year))

        # Rozetler her yenilemede yeniden değerlendiriliyor; yeni kazanılan
        # varsa tarihi bu çağrıda kaydediliyor.
        self._badge_list = badge_core.collect(
            self._catalog, self._store, content_dir() / "badges.json"
        )
        self._badge_progress = badge_core.progress(self._catalog, self._store)
        biten = badge_core.completed_sections(self._catalog, self._store)
        patikalar = [tr for tr in self._catalog.tracks if any(c.sections for c in tr.chapters)]
        self._tracks_total = len(patikalar)
        self._tracks_done = sum(
            1 for tr in patikalar
            if all((c.id, s.id) in biten for c in tr.chapters for s in c.sections))

        # Profil ekranına her dönüşte rozet duvarı 1. sayfadan başlasın; son
        # ziyaretten beri kazanılan rozet varsa onun sayfasından.
        kazanilan = {b.id for b in self._badge_list if b.earned}
        kayit = self._store.setting(SEEN_BADGES_KEY, None)
        gorulen = set(filter(None, kayit.split(","))) if kayit is not None else kazanilan
        self._fresh_badges = kazanilan - gorulen
        self._store.set_setting(SEEN_BADGES_KEY, ",".join(sorted(kazanilan)))
        self._badge_wall.set_page(0)

        # Rozetler kaydedildikten sonra: XP onlardan toplanıyor. Burada
        # kaydedilmiyor (`record=False`); seviye atlama kartını ana pencere
        # çıkarıyor, burada tüketilirse kart hiç çıkmazdı.
        self._levels = level_core.refresh(
            self._catalog, self._store, content_dir(), record=False
        )
        self._progress.set_ratio(self._levels.state.ratio)
        self._goal_history = weekly_goal.history(self._store)

        self.retranslate()
        if self._fresh_badges:
            ilk = sorted(self._fresh_badges, key=lambda i: self._badge_wall.page_of(i))[0]
            self._badge_wall.set_page(self._badge_wall.page_of(ilk))
            QTimer.singleShot(250, lambda: self._badge_wall.celebrate(
                self._fresh_badges, self._language.t_upper("profile.badge_new")))

    def _render_started(self) -> None:
        """"Başlangıç: 2 Eylül 2026" — ay adı dilde yazılı (prototip)."""
        ham = getattr(self, "_started_raw", "")
        try:
            gun = date.fromisoformat(ham[:10])
        except ValueError:
            self._started.setText("")
            return
        t = self._language.t
        if self._language.language == "tr":
            metin = f"{gun.day} {t(f'month_long.{gun.month}')} {gun.year}"
        else:
            metin = f"{t(f'month_long.{gun.month}')} {gun.day}, {gun.year}"
        # "26 Ağustos 2026'dan beri": ek yılın okunuşuna uyuyor.
        self._started.setText(t("profile.member_since", date=metin, suffix=ablative(gun.year)))

    # --- düzenleme --------------------------------------------------------

    def _open_editor(self) -> None:
        """Düzenleme penceresini açar; arkayı karartır."""
        from .modal import Backdrop
        from .profile_edit_dialog import ProfileEditDialog

        kok = self.window()
        perde = Backdrop(kok)
        perde.show()

        dialog = ProfileEditDialog(self._language, self._store, self._mode, kok)
        kabul = dialog.exec()
        perde.deleteLater()

        if kabul:
            self._store.set_profile(dialog.first_name, dialog.last_name)
            from .profile_card import GITHUB_KEY

            self._store.set_setting(GITHUB_KEY, dialog.github_username)
            self.refresh()
            self.saved.emit()
        elif dialog.photo_changed:
            # Vazgeçilse bile fotoğraf dosyaya yazılmış oluyor; ekranın
            # onu göstermesi gerekiyor.
            self.refresh()
            self.saved.emit()

    def card_data(self):
        """Paylaşım kartının verisi (testte de kullanılıyor)."""
        from ..core.avatar import avatar_path
        from ..resources.medals import medal_pixmap
        from .profile_card import GITHUB_KEY, CardData

        t = self._language.t
        profil = self._store.profile()
        ad = " ".join(s for s in (profil.get("first_name", ""), profil.get("last_name", "")) if s).strip()
        secili = level_core.selected_tag(self._store, self._levels.tags)
        tanim = next((u for u in self._tag_list if u.get("id") == secili), None)
        unvan = self._language.pick(tanim.get("title"), "") if tanim else ""
        durum = self._levels.state
        toplam = sum(len(c.sections) for c in self._catalog.chapters)
        biten = len(badge_core.completed_sections(self._catalog, self._store))
        kazanilan = [b for b in self._badge_list if b.earned]
        kazanilan.sort(key=lambda b: b.earned_at or "", reverse=True)
        madalyalar = []
        for b in kazanilan[:8]:
            sekil, kademe = (list(b.medal) + ["bronze"])[:2]
            madalyalar.append(medal_pixmap(sekil, kademe, b.icon, 72, True))
        return CardData(
            name=ad, tag=unvan, level=durum.level, xp=durum.xp, into=durum.into, need=durum.need,
            sections_done=biten, sections_total=toplam,
            exercises_solved=self._store.solved_exercise_count(), streak=self._store.streak(),
            badges_earned=len(kazanilan), badges_total=len(self._badge_list), medals=madalyalar,
            avatar=avatar_path(),
            activity=self._store.activity_by_day(380),
            github=self._store.setting(GITHUB_KEY, ""),
            labels={
                "level": t("card.level"), "xp": t("card.xp"), "sections": t("card.sections"),
                "exercises": t("card.exercises"), "streak": t("card.streak"), "badges": t("card.badges"),
                "anonymous": t("card.anonymous"), "activity": t("card.activity"),
                "active_days": t("card.active_days"), "less": t("profile.activity_less"),
                "more": t("profile.activity_more"),
            },
        )

    def _save_card(self) -> None:
        from PySide6.QtCore import QStandardPaths, QTimer
        from PySide6.QtWidgets import QFileDialog

        from . import profile_card

        t = self._language.t
        klasor = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.PicturesLocation)
        oneri = str(Path(klasor) / "Odyssey-profile.png")
        yol, _ = QFileDialog.getSaveFileName(self, t("card.save"), oneri, "PNG (*.png)")
        if not yol:
            return
        if not yol.lower().endswith(".png"):
            yol += ".png"
        tamam = profile_card.render(self.card_data()).save(yol, "PNG")
        self._card_button.setText(" " + t("card.saved" if tamam else "card.failed"))
        QTimer.singleShot(3000, lambda: self._card_button.setText(" " + t("card.save")))

    def _render_level(self) -> None:
        """Seviye satırı, XP çubuğunun ipucu ve unvan düğmesi."""
        t = self._language.t
        durum = self._levels.state
        self._progress_caption.setText(t("level.label", level=durum.level))
        from ..widgets import tips

        if durum.need:
            self._progress_percent.setText(t("level.xp", into=durum.into, need=durum.need))
            ipucu = tips.rich(t("level.label", level=durum.level), t("level.tooltip", xp=durum.xp),
                              t("level.tip_left", left=durum.need - durum.into), "accent")
        else:
            self._progress_percent.setText(t("level.max"))
            ipucu = tips.rich(t("level.label", level=durum.level), t("level.tooltip_max", xp=durum.xp),
                              t("level.max"), "success")
        for parca in (self._progress, self._progress_caption, self._progress_percent):
            parca.setToolTip(ipucu)

        secili = level_core.selected_tag(self._store, self._levels.tags)
        tanim = next((u for u in self._tag_list if u.get("id") == secili), None)
        self._tag_button.setText(
            self._language.pick(tanim.get("title"), secili) if tanim else t("tags.choose")
        )
        self._tag_button.setToolTip(t("tags.button_tip"))
        bos = "false" if tanim else "true"
        if self._tag_button.property("empty") != bos:
            self._tag_button.setProperty("empty", bos)
            self._tag_button.style().unpolish(self._tag_button)
            self._tag_button.style().polish(self._tag_button)

    def refresh_goal(self) -> None:
        """Ayarlarda hedef değişti: yalnızca hedef satırı yeniden hesaplanıyor."""
        self._goal_history = weekly_goal.history(self._store)
        self._render_goal()

    def _render_goal(self) -> None:
        """Haftalık hedef satırı. Hedef kapalıyken de görünüyor: "kapalı" ve
        nereden açılacağı yazıyor, şerit soluk (Alican 28 Ekim: sürüm notunu
        okuyan "nerede" demesin)."""
        from ..widgets import tips

        gecmis = getattr(self, "_goal_history", None)
        t = self._language.t
        p = PALETTES.get(self._mode, PALETTES["light"])
        self._goal_box.show()
        if gecmis is None:
            # "Ayarlar › Öğrenme" tıklanınca o sayfa açılıyor.
            self._goal_caption.setTextFormat(Qt.TextFormat.RichText)
            bag = (f"<a href='learning' style='color:{p['accent']}; text-decoration:none'>"
                   f"{html.escape(t('profile.goal_off_link'))}</a>")
            self._goal_caption.setText(
                f"{html.escape(t('profile.goal_title'))} · {html.escape(t('profile.goal_off_short'))} ({bag})")
            self._goal_caption.setCursor(Qt.CursorShape.PointingHandCursor)
            self._goal_weeks.set_weeks((False,) * weekly_goal.RECENT_WEEKS)
            self._goal_weeks.set_off(True, p["border"])
            ipucu = tips.rich(t("profile.goal_title"), t("profile.goal_off_tip"), t("profile.goal_off"), "muted")
            for parca in (self._goal_caption, self._goal_weeks):
                parca.setToolTip(ipucu)
            return
        self._goal_weeks.set_off(False)
        self._goal_caption.setTextFormat(Qt.TextFormat.PlainText)
        self._goal_caption.unsetCursor()
        self._goal_caption.setText(f"{t('profile.goal_title')} · {t('profile.goal_streak', n=gecmis.streak)}")
        self._goal_weeks.set_weeks(gecmis.recent)
        self._goal_weeks.set_colors(p["success"], p["surface_alt"], p["accent"])
        tuttu = sum(gecmis.recent)
        ipucu = tips.rich(t("profile.goal_title"),
                          t("profile.goal_tip", met=tuttu, weeks=len(gecmis.recent)),
                          t("profile.goal_best", n=gecmis.best),
                          "success" if gecmis.streak else "muted")
        for parca in (self._goal_caption, self._goal_weeks):
            parca.setToolTip(ipucu)

    def _open_tags(self) -> None:
        """Unvan penceresini açar; seçilen unvan hemen kullanılıyor."""
        from .modal import Backdrop
        from .tag_dialog import TagDialog

        kok = self.window()
        perde = Backdrop(kok)
        perde.show()
        onceki = level_core.selected_tag(self._store, self._levels.tags)
        dialog = TagDialog(
            self._language, self._tag_list, self._levels.tags, onceki, self._mode, kok
        )
        kabul = dialog.exec()
        perde.deleteLater()
        if kabul and dialog.selected != onceki:
            level_core.select_tag(self._store, dialog.selected)
            self._render_level()

    def _refresh_name(self) -> None:
        profile = self._store.profile()
        ad = " ".join(
            part for part in
            (profile.get("first_name", ""), profile.get("last_name", ""))
            if part
        ).strip()
        self._name_label.setText(ad or self._language.t("profile.no_name"))

    def _refresh_avatar(self) -> None:
        """Karttaki fotoğrafı ve baş harfleri günceller.

        Fotoğrafın seçilmesi artık düzenleme penceresinde; burada yalnızca
        gösteriliyor.
        """
        profile = self._store.profile()
        harfler = "".join(
            parca[:1]
            for parca in (profile.get("first_name", ""), profile.get("last_name", ""))
            if parca
        )
        self._avatar.set_initials(harfler)
        self._avatar.set_photo(load_avatar())
        self._avatar.set_mode(self._mode)

    # --- tema ve dil ------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._refresh_avatar()
        self._paint_graph()
        # Rozet ipuçları zengin metin ve sayfa okları birer `QIcon`;
        # ikisinin de renkleri paletten geliyor ve QSS onlara ulaşmıyor,
        # tema değişince yeniden üretilmeleri gerekiyor.
        self.retranslate()

    def _paint_graph(self) -> None:
        """Izgaranın renklerini temadan alır.

        QSS bir widget'ın `paintEvent` çizimine ulaşamıyor; renkler elle
        veriliyor ve tema değişince yenileniyor.
        """
        p = PALETTES.get(self._mode, PALETTES["light"])
        # Üç koyuluk, boş kare renginden vurgu rengine doğru harmanlanıyor.
        # Önce paletten üç ayrı ton alınıyordu; ölçüldü, son iki ton
        # arasındaki fark açık temada ΔE 14 çıkıyordu (25'in altı "zor ayırt
        # edilir") ve üç basamak iki gibi görünüyordu. Harmanla adımlar
        # 23-38 arasında, düzenli.
        olcek = [mix(p["surface_alt"], p["accent"], oran) for oran in (0.35, 0.65, 1.0)]
        self._graph.set_colors(p["surface_alt"], olcek, p["text_muted"])

        for index, hucre in enumerate(self._legend_cells):
            renk = p["surface_alt"] if index == 0 else olcek[index - 1]
            hucre.setStyleSheet(f"background-color: {renk}; border-radius: 3px;")

    def retranslate(self) -> None:
        t = self._language.t
        self._edit_button.setText(t("profile.edit_title"))
        self._card_button.setText(" " + t("profile.share_card"))
        renkler = PALETTES.get(self._mode, PALETTES["light"])
        self._card_button.setIcon(icon("ui-download", renkler["text"], 15))
        self._render_started()
        self._refresh_avatar()
        self._refresh_name()

        self._render_level()
        self._render_goal()

        self._badges_title.setText(t("profile.badges"))
        kazanilan = sum(1 for b in self._badge_list if b.earned)
        self._badges_count.setText(f"{kazanilan} / {len(self._badge_list)}")
        p = PALETTES.get(self._mode, PALETTES["light"])
        self._badge_tabs.set_colors(p["text"], p["text_muted"], p["text_subtle"])
        self._badge_tabs.set_items([(t("profile.badges_earned_tab"), ""), (t("profile.badges_all_tab"), "")])
        self._badge_tabs.set_current(1 if self._badge_filter == "all" else 0, notify=False)
        self._fill_wall()
        self._render_next_badge()
        # Kimlik kartındaki iki sayı: kazanılan unvan, biten patika.
        for (deger, ad), (sayi, toplam, anahtar) in zip(self._identity_stats, (
                (len(self._levels.tags), len(self._tag_list), "profile.titles_count"),
                (self._tracks_done, self._tracks_total, "profile.tracks_done"))):
            deger.setText(f"{sayi} / {toplam}")
            ad.setText(t(anahtar))

        self._activity_title.setText(t("profile.activity"))
        self._refresh_activity_summary()
        self._legend_less.setText(t("profile.activity_less"))
        self._legend_more.setText(t("profile.activity_more"))

        # Prototip `.isi`: yalnız ay adları, gün adları yok.
        self._graph.set_labels(
            [t(f"month.{i}") for i in range(1, 13)],
            [t(f"weekday.{i}") for i in range(7)],
        )
        self._paint_graph()
