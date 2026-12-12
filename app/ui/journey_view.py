"""Öğrenme Yolu: ana ekran ("Yol") ve patika yolu (yeni tasarım taslağı §6, §7).

Ana ekranda solda **Kaldığın yer** (bölümün adı, dört adımı, işi söyleyen tek
birincil düğme), sağda **Bu hafta** (Yay takımyıldızı: bu hafta biten her
bölüm bir yıldız), altında gruplara ayrılmış, iki sütunlu patika satırları.
Seri ve bitirilen bölüm sayısı yalnızca "Bu hafta"da yazıyor (aynı sayı iki
yerde gösterilmez).

Patikaya girince solda patikanın açıklaması, ilerlemesi, seviye tespit ve
tekrar sınavı satırları; sağda bölümleri kıvrılan bir yol üzerinde sıralayan
düğümler. Bölümler sırayla açılıyor: bir bölüm, önündeki bölüm bitmeden
açılmıyor (`core.unlock`).

Renkler yalnızca paletten ve durum belirtecinden (`tokens.STATUS`); gradyan,
renkli parıltı ve ekran başına renk yok. Patika rengi yalnızca logosunda.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import date, timedelta
from html import unescape

from PySide6.QtCore import Property, QEvent, QPoint, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core import new_tracks, review_box, weekly_goal
from ..core.catalog import Catalog, Chapter, Section, Track, TrackGroup
from ..core.completion import is_completed
from ..core.language import LanguageManager
from ..core.progress import ProgressStore
from ..core.unlock import blocking_section
from ..resources.icons import icon, pixmap
from ..resources.logos import logo_key, logo_pixmap
from ..resources.theme.motion import EASING
from ..resources.theme.tokens import NEW_DOT, PAGE, PALETTES, status_colors
from ..widgets import motion
from ..widgets.common import section_label
from ..widgets.effects import repolish
from ..widgets.fade_stack import BACK, FORWARD, NONE, FadeStack, morph_into
from ..widgets.lift_card import GlowCard, LiftSlot
from ..widgets.logo_mark import LogoMark
from ..widgets.path_node import HALF as MARK_HALF, NodeMark
from ..widgets.progress_bar import ProgressBar
from ..widgets.streak_flame import next_tier, tier_for

# --- ölçüler (prototip `stil.css`; sayfa kenarları `tokens.PAGE`) --------------
# Ana ekranın üst sırası: "Bu hafta" sütunu ve iki panel arası.
WEEK_WIDTH = 360
TOP_GAP = 16
TOP_BOTTOM = 36
# Patika satırları: iki sütun arası, satırın sağındaki ilerleme sütunu, logo.
ROW_COLUMN_GAP = 24
ROW_PROGRESS = 120
ROW_LOGO = 34
GROUP_BOTTOM = 26
PAGE_BOTTOM = 88
# Patika yolu: sol sütun ve yol arası.
INFO_WIDTH = 360
INFO_GAP = 56
# Kalınlıklar: satır ve adım çizgisi 3, patika sütunundaki çubuk 4 px.
THIN_BAR = 3
INFO_BAR = 4

# Henüz yazılmamış bölümün solukluğu: okunacak kadar açık, yazılmışlarla
# karışmayacak kadar soluk.
PLANNED_OPACITY = 0.45


def scroll_page(widget: QWidget) -> QScrollArea:
    """İçeriği kaydırılabilir bir yüzeye koyar."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    area.setWidget(widget)
    return area


def page_column(inner: QWidget) -> QWidget:
    """Geniş düzenin kabı: en çok `PAGE["max"]`, ortada; kenarlar `inner`'ın.

    Prototip `.icerik { max-width: 1600px; margin: 0 auto }`; kenar boşlukları
    kabın içinde (sol 88: sol alttaki sadak düğmesi yazının üstüne binmesin).
    """
    holder = QWidget()
    holder.setProperty("role", "bare")
    row = QHBoxLayout(holder)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(0)
    inner.setMaximumWidth(PAGE["max"])
    inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    row.addStretch(1)
    row.addWidget(inner, 1000)
    row.addStretch(1)
    return holder


# --- Türkçe ek ----------------------------------------------------------------
_ONES = ("sıfır", "bir", "iki", "üç", "dört", "beş", "altı", "yedi", "sekiz", "dokuz")
_TENS = ("", "on", "yirmi", "otuz", "kırk", "elli", "altmış", "yetmiş", "seksen", "doksan")
_BACK_VOWELS = "aıou"
_HARD_CONSONANTS = "fstkçşhp"


def ablative(number: int) -> str:
    """Sayının ayrılma hâli eki, kesme işaretsiz: 4 → "ten", 6 → "dan".

    Ek sayının okunuşunun son kelimesine uyuyor (ünlü uyumu ve sertleşme).
    Bin ve üstünde son kelime "bin" sayılıyor; alıştırma numarası için yeter.
    """
    n = abs(number)
    if n == 0 or n % 10:
        kelime = _ONES[n % 10]
    elif n % 100:
        kelime = _TENS[(n % 100) // 10]
    elif n % 1000:
        kelime = "yüz"
    else:
        kelime = "bin"
    unlu = next(h for h in reversed(kelime) if h in "aeıioöuü")
    ek = "dan" if unlu in _BACK_VOWELS else "den"
    return ("t" + ek[1:]) if kelime[-1] in _HARD_CONSONANTS else ek


# --- bölümün adımları -------------------------------------------------------------


@dataclass(frozen=True)
class Step:
    """Bölümün bir adımı: anlatım, ders notu, sınav ya da alıştırma."""

    kind: str
    done: bool
    count: str          # "0/2", "100", "3/7" ya da ""
    fraction: float     # adımın altındaki çizginin doluluğu
    current: bool = False


def section_steps(store: ProgressStore, section: Section) -> list[Step]:
    """Bölümün adımları ve hangisinde olunduğu.

    "Şu an" adımı başlanmış ama bitmemiş ilk adım; yoksa bitmemiş ilk adım
    (prototip: anlatım ✓, ders notu 0/2, sınav 100 iken şu an alıştırma 3/7).
    """
    state = store.section_state(section.chapter_id, section.id, section.exercise_ids)
    turler = {block.type for block in section.blocks}
    adimlar: list[Step] = []
    if "lesson" in turler:
        adimlar.append(Step("lesson", state.lesson_read, "", 1.0 if state.lesson_read else 0.0))
    notlar = [d.get("id", "") for block in section.blocks if block.type == "notes"
              for d in (block.documents or []) if d.get("id")]
    if notlar:
        okunan = store.notes_read(section.chapter_id, section.id)
        sayi = sum(1 for kimlik in notlar if kimlik in okunan)
        adimlar.append(Step("notes", sayi >= len(notlar), f"{sayi}/{len(notlar)}", sayi / len(notlar)))
    if "quiz" in turler:
        puan = "" if state.quiz_score is None else str(state.quiz_score)
        adimlar.append(Step("quiz", state.quiz_passed, puan, 1.0 if state.quiz_passed else 0.0))
    toplam = len(section.exercise_ids)
    if toplam:
        cozulen = min(state.exercises_solved, toplam)
        adimlar.append(Step("exercise", cozulen >= toplam, f"{cozulen}/{toplam}", cozulen / toplam))

    def basladi(adim: Step) -> bool:
        return adim.fraction > 0 or (adim.kind == "quiz" and bool(adim.count))

    bitmemis = [i for i, adim in enumerate(adimlar) if not adim.done]
    simdi = next((i for i in bitmemis if basladi(adimlar[i])), bitmemis[0] if bitmemis else -1)
    return [Step(a.kind, a.done, a.count, a.fraction, i == simdi) for i, a in enumerate(adimlar)]


def track_of(catalog: Catalog, chapter_id: str) -> Track | None:
    return next((t for t in catalog.tracks if any(c.id == chapter_id for c in t.chapters)), None)


# --- küçük parçalar ----------------------------------------------------------------


class ElidedLabel(QLabel):
    """Tek satırlık etiket: sığmazsa sonu "…" ile kesilir, tamamı `full_text`."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)

    def full_text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:  # noqa: N802 (Qt adlandırması)
        self._full = text
        self._elide()

    def _elide(self) -> None:
        kisa = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(0, self.width()))
        if kisa != super().text():
            super().setText(kisa)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._elide()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self._elide()


def styled_label(role: str, text: str = "") -> QLabel:
    etiket = QLabel(text)
    etiket.setProperty("role", role)
    return etiket


class StatusMark(QWidget):
    """Adımın 18 px'lik "bitti" işareti: altın daire, koyu tik (`tokens.STATUS`)."""

    SIZE = 18

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:  # noqa: N802
        from ..widgets.effects import theme_mode

        renk = status_colors("done", theme_mode())
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.SIZE / 2
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(renk["fill"]))
        g.drawEllipse(QPointF(r, r), r, r)
        if renk["mark"] != renk["fill"]:
            g.setBrush(Qt.BrushStyle.NoBrush)
            g.setPen(QPen(QColor(renk["mark"]), 1))
            g.drawEllipse(QPointF(r, r), r - 0.5, r - 0.5)
        # Prototip `.isaret.done::after`: 8×4 px'lik, 2 px'lik çizgili tik.
        g.setPen(QPen(QColor(renk["on"]), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap,
                      Qt.PenJoinStyle.MiterJoin))
        g.drawPolyline(QPolygonF([QPointF(5.2, 8.6), QPointF(7.9, 11.3), QPointF(13, 6.2)]))


class LabeledButton(QPushButton):
    """Simge, yazı ve isteğe bağlı soluk sayıdan oluşan düğme (prototip `.dg`).

    Yazı ile sayının rengi ayrı (prototip: "Tekrar kutusu" metin, "13"
    ikincil); `QPushButton`'ın kendi yazısı tek renk olduğu için parçalar
    ayrı etiketler. Yükseklik 36, iç kenar 16, simge ile yazı arası 8.
    """

    HEIGHT = 36

    def __init__(self, variant: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("variant", variant)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._icon_name = icon_name
        satir = QHBoxLayout(self)
        satir.setContentsMargins(16, 0, 16, 0)
        satir.setSpacing(8)
        self._icon = QLabel()
        self._icon.setFixedSize(16, 16)
        self._label = styled_label("button-text")
        self._count = styled_label("button-count")
        self._count.hide()
        for parca in (self._icon, self._label, self._count):
            parca.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            satir.addWidget(parca, 0, Qt.AlignmentFlag.AlignVCenter)

    def label_text(self) -> str:
        return self._label.text()

    def set_label(self, text: str, count: str = "") -> None:
        self._label.setText(text)
        self._count.setText(count)
        self._count.setVisible(bool(count))
        self.updateGeometry()

    def set_icon_color(self, color: str) -> None:
        self._icon.setPixmap(pixmap_for(self._icon_name, color, 16))

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.layout().sizeHint().width(), self.HEIGHT)

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.sizeHint()


def pixmap_for(name: str, color: str, size: int):
    """Prototip simgesi: çizgi 1,75, yalnızca oynat dolu."""
    return icon(name, color, size, filled=name == "ui-play", stroke=1.75).pixmap(QSize(size, size))


# --- Kaldığın yer ---------------------------------------------------------------------


class StepView(QWidget):
    """Adımın adı (bittiyse işaretle), sayısı ve altında ince çizgi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(9)
        ust = QHBoxLayout()
        ust.setContentsMargins(0, 0, 0, 0)
        ust.setSpacing(7)
        self._mark = StatusMark()
        self._name = styled_label("step-name")
        self._count = styled_label("step-count")
        ust.addWidget(self._mark, 0, Qt.AlignmentFlag.AlignVCenter)
        ust.addWidget(self._name, 0, Qt.AlignmentFlag.AlignVCenter)
        ust.addWidget(self._count, 0, Qt.AlignmentFlag.AlignVCenter)
        ust.addStretch(1)
        duzen.addLayout(ust)
        self._bar = ProgressBar()
        self._bar.setFixedHeight(THIN_BAR)
        duzen.addWidget(self._bar)
        self._step: Step | None = None

    def show_step(self, step: Step, name: str, mode: str) -> None:
        self._step = step
        self._mark.setVisible(step.done)
        self._name.setText(name)
        self._count.setText(step.count)
        palette = PALETTES.get(mode, PALETTES["dark"])
        # Şu anki adımın çizgisi mavi; ötekiler altın (prototip `.adim.simdi`).
        self._bar.set_color(palette["now"] if step.current else palette["accent"])
        self._bar.set_mode(mode)
        self._bar.set_percent(step.fraction * 100, animate=False)
        self._mark.update()


class ResumePanel(QFrame):
    """"Kaldığın yer" paneli: tıklanınca bölüm açılır (kap dönüşümünün kaynağı)."""

    resume = Signal()
    review = Signal()

    STEP_NAMES = {"lesson": "home.step_lesson", "notes": "home.step_notes",
                  "quiz": "home.step_quiz", "exercise": "home.step_exercise"}

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = language
        self._mode = "dark"
        self._steps: list[Step] = []
        self._section_title = ""
        self._place = ("", 0)
        self._started = True
        self._reviews = 0
        self.setProperty("role", "journey-panel")
        self.setProperty("clickable", "true")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(26, 24, 26, 22)
        duzen.setSpacing(0)
        self._label = styled_label("resume-label")
        self._title = styled_label("resume-title")
        self._place_label = styled_label("resume-place")
        # Prototipte satır yüksekliği yazının 1,45 katı (13, 30, 14 px); Qt
        # etiketi yazı ölçüsü kadar kalınca kart 7 px kısa çıkıyordu (ölçüldü).
        for etiket, boy in ((self._label, 19), (self._title, 44), (self._place_label, 20)):
            etiket.setFixedHeight(boy)
        duzen.addWidget(self._label)
        duzen.addSpacing(4)
        duzen.addWidget(self._title)
        duzen.addSpacing(2)
        duzen.addWidget(self._place_label)
        duzen.addSpacing(22)
        self._grid = QGridLayout()
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(10)
        self._step_views: list[StepView] = []
        duzen.addLayout(self._grid)
        duzen.addSpacing(22)
        duzen.addStretch(1)
        eylem = QHBoxLayout()
        eylem.setSpacing(10)
        self._primary = LabeledButton("resume-primary", "ui-play")
        self._primary.clicked.connect(self.resume)
        self._review = LabeledButton("resume-ghost", "ui-repeat")
        self._review.clicked.connect(self.review)
        self._review.hide()
        eylem.addWidget(self._primary)
        eylem.addWidget(self._review)
        eylem.addStretch(1)
        duzen.addLayout(eylem)

    # --- okuma (testler ve tur) ---------------------------------------------------
    def title_text(self) -> str:
        return self._title.text()

    def place_text(self) -> str:
        return self._place_label.text()

    def steps(self) -> list[Step]:
        return list(self._steps)

    def primary_text(self) -> str:
        return self._primary.label_text()

    def primary_button(self) -> QPushButton:
        return self._primary

    def review_visible(self) -> bool:
        return self._review.isVisibleTo(self)

    # --- veri ---------------------------------------------------------------------
    def show_section(self, title: str, chapter_title: str, number: int, steps: list[Step],
                     started: bool, reviews: int) -> None:
        self._section_title = title
        self._place = (chapter_title, number)
        self._steps = steps
        self._started = started
        self._reviews = reviews
        while len(self._step_views) < len(steps):
            view = StepView()
            self._grid.addWidget(view, 0, len(self._step_views))
            self._grid.setColumnStretch(len(self._step_views), 1)
            self._step_views.append(view)
        for i, view in enumerate(self._step_views):
            view.setVisible(i < len(steps))
            self._grid.setColumnStretch(i, 1 if i < len(steps) else 0)
        self._review.setVisible(reviews > 0)
        self.retranslate()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.retranslate()

    def _primary_label(self) -> str:
        t = self._language.t
        simdi = next((adim for adim in self._steps if adim.current), None)
        if simdi is None:
            return t("home.open_section")
        if simdi.kind == "exercise":
            sira = int(simdi.count.split("/")[0]) + 1
            return t("home.continue_exercise", n=sira, ek=ablative(sira))
        if not self._started:
            return t("home.begin_section")
        return t(f"home.continue_{simdi.kind}")

    def retranslate(self) -> None:
        t = self._language.t
        palette = PALETTES.get(self._mode, PALETTES["dark"])
        self._label.setText(t("home.left_off" if self._started else "home.start_here"))
        self._title.setText(self._section_title)
        baslik, sira = self._place
        self._place_label.setText(t("home.place", chapter=baslik, n=sira) if baslik else "")
        for view, adim in zip(self._step_views, self._steps):
            view.show_step(adim, t(self.STEP_NAMES[adim.kind]), self._mode)
        self._primary.set_label(self._primary_label())
        self._primary.set_icon_color(palette["on_accent"])
        self._primary.setVisible(bool(self._section_title))
        self._review.set_label(t("home.review_box"), str(self._reviews))
        self._review.set_icon_color(palette["text"])
        self._review.setToolTip(t("home.review_tip"))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if (event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos())
                and self._section_title):
            self.resume.emit()
        super().mouseReleaseEvent(event)


# --- Bu hafta: takımyıldızlar --------------------------------------------------------

# Biten her bölüm bir yıldız; takımyıldızlar Yay'dan başlayarak sırayla
# doluyor (`core/constellations.py`, 12 Aralık Alican: "biri bitince yenisi
# gelsin, bölüm sayısına göre tam olsun"). Çizim alanı 310×160; şekil
# üstteki 286×124'lük kutuya oranı korunarak sığdırılıyor, alt yazı y = 158.
VIEW = (310.0, 160.0)
SHAPE_BOX = QRectF(12, 10, 286, 124)
# Yıldız yarıçapı (yanık, sönük) takımyıldızın kalabalığına göre.
STAR_RADII = ((8, 7.0, 4.5), (16, 5.5, 3.5), (999, 4.5, 3.0))
# Sıralı yanışın bütün süresi bu kadarı geçmesin (25 yıldızlı Yay'da 3 sn olurdu).
STAGGER_TOTAL = 1500
DUST = 26
DUST_SEED = 7
# Hareket (prototip `parilti` 900 ms, çizgi 700 ms; yıldızlar 120, çizgiler
# 60 ms arayla). Yeni yanan yıldız %60'ta 1,35 kat büyüyüp oturuyor.
STAR_MS, STAR_STAGGER, LINE_MS, LINE_DELAY, LINE_STAGGER = 900, 120, 700, 300, 60
STAR_PEAK, STAR_PEAK_AT, STAR_FROM = 1.35, 0.6, 0.2

# Oturum boyunca en son gösterilen (takımyıldızın sırası, yanık yıldız). Ekran
# yeniden açılınca yalnızca o zamandan beri yananlar parlıyor.
_SKY_SHOWN: dict[str, int] = {}


def _dust() -> list[tuple[float, float, float, float]]:
    """Arkadaki sönük yıldızlar: sabit tohumlu sayı üreteci (prototipteki gibi)."""
    r = DUST_SEED
    noktalar = []

    def rnd() -> float:
        nonlocal r
        r = (r * 16807) % 2147483647
        return r / 2147483647

    for _ in range(DUST):
        x, y = rnd() * VIEW[0], rnd() * (VIEW[1] - 10)
        noktalar.append((x, y, rnd() * 0.9 + 0.3, rnd() * 0.5 + 0.2))
    return noktalar


def _star_path(x: float, y: float, radius: float) -> QPainterPath:
    """Sekiz köşeli yıldız: dış uçlar `radius`, iç köşeler onun 0,38'i."""
    yol = QPainterPath()
    for k in range(8):
        aci = math.pi / 4 * k - math.pi / 2
        rr = radius * 0.38 if k % 2 else radius
        nokta = QPointF(x + math.cos(aci) * rr, y + math.sin(aci) * rr)
        if k == 0:
            yol.moveTo(nokta)
        else:
            yol.lineTo(nokta)
    yol.closeSubpath()
    return yol


class ConstellationView(QWidget):
    """Sıradaki takımyıldız: biten bölümler yanan yıldız ve altın çizgi."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._lit = 0
        self._points: list[tuple[float, float]] = []
        self._links: tuple[tuple[int, int], ...] = ()
        self._caption = ""
        self._dust = _dust()
        # Hareket: hangi yıldızlar ve çizgiler yeni, saat (ms; None = durgun).
        self._new_stars: dict[int, int] = {}
        self._new_links: dict[int, int] = {}
        self._clock: float | None = None

    def set_constellation(self, item) -> None:
        """Takımyıldızın yıldızlarını çizim alanına yerleştirir."""
        gen, boy = item.size
        olcek = min(SHAPE_BOX.width() / max(gen, 0.01), SHAPE_BOX.height() / max(boy, 0.01))
        merkez = SHAPE_BOX.center()
        self._points = [(merkez.x() + (x - 0.5) * olcek, merkez.y() + (y - 0.5) * olcek) for x, y in item.stars]
        self._links = item.links
        self.update()

    @property
    def star_count(self) -> int:
        return len(self._points)

    def set_lit(self, lit: int) -> None:
        self._lit = max(0, min(len(self._points), lit))
        self.update()

    def set_caption(self, text: str) -> None:
        self._caption = text
        self.update()

    def state_of(self, star: int) -> str:
        return "done" if star < self._lit else "next" if star == self._lit else "off"

    def play(self, shown_before: int) -> None:
        """`shown_before` yıldızdan sonra yananlar sırayla parlar."""
        baslangic = min(shown_before, self._lit)
        yeni = list(range(baslangic, min(self._lit + 1, len(self._points))))
        if self._lit == baslangic:
            yeni = []
        aralik = min(STAR_STAGGER, STAGGER_TOTAL / max(1, len(yeni)))
        self._new_stars = {k: round((k - baslangic) * aralik) for k in yeni}
        once = set(range(baslangic))
        simdi = set(range(self._lit))
        acilan = [n for n, (a, b) in enumerate(self._links) if {a, b} <= simdi and not {a, b} <= once]
        cizgi_araligi = min(LINE_STAGGER, STAGGER_TOTAL / max(1, len(acilan)))
        self._new_links = {n: round(LINE_DELAY + j * cizgi_araligi) for j, n in enumerate(acilan)}
        if not self._new_stars and not self._new_links:
            self._clock = None
            self.update()
            return
        son = max([d + STAR_MS for d in self._new_stars.values()]
                  + [d + LINE_MS for d in self._new_links.values()])
        self._clock = 0.0
        motion.animate(self, "play", 0.0, float(son), self._tick, son, "linear", on_done=self._settle)

    def _tick(self, value: float) -> None:
        self._clock = value
        self.update()

    def _settle(self) -> None:
        self._clock = None
        self.update()

    def _star_motion(self, star: int) -> tuple[float, float]:
        """(saydamlık, ölçek) yeni yıldızın şu anki karesi."""
        if self._clock is None or star not in self._new_stars:
            return 1.0, 1.0
        gecen = self._clock - self._new_stars[star]
        if gecen <= 0:
            return 0.0, STAR_FROM
        egri = EASING["soft_out"]
        tepe = STAR_MS * STAR_PEAK_AT
        if gecen < tepe:
            k = egri(gecen / tepe)
            return k, STAR_FROM + (STAR_PEAK - STAR_FROM) * k
        k = egri(min(1.0, (gecen - tepe) / (STAR_MS - tepe)))
        return 1.0, STAR_PEAK + (1.0 - STAR_PEAK) * k

    def _link_drawn(self, link: int) -> float:
        if self._clock is None or link not in self._new_links:
            return 1.0
        return EASING["soft_out"](max(0.0, min(1.0, (self._clock - self._new_links[link]) / LINE_MS)))

    def paintEvent(self, event) -> None:  # noqa: N802
        from ..widgets.effects import theme_palette

        palette = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        # SVG'deki gibi: çizim alanı oranını koruyarak ortada (`meet`).
        olcek = min(self.width() / VIEW[0], self.height() / VIEW[1])
        ox = (self.width() - VIEW[0] * olcek) / 2
        oy = (self.height() - VIEW[1] * olcek) / 2
        g.save()
        g.translate(ox, oy)
        g.scale(olcek, olcek)
        soluk = QColor(palette["text_subtle"])
        g.setPen(Qt.PenStyle.NoPen)
        for x, y, r, saydam in self._dust:
            renk = QColor(soluk)
            renk.setAlphaF(saydam)
            g.setBrush(renk)
            g.drawEllipse(QPointF(x, y), r, r)
        sayi = len(self._points)
        yanik_r, sonuk_r = next((r1, r2) for ust, r1, r2 in STAR_RADII if sayi <= ust)
        for n, (a, b) in enumerate(self._links):
            pa, pb = QPointF(*self._points[a]), QPointF(*self._points[b])
            if self.state_of(a) == "done" and self.state_of(b) == "done":
                k = self._link_drawn(n)
                g.setPen(QPen(QColor(palette["accent"]), 1.6))
                g.drawLine(pa, pa + (pb - pa) * k)
            else:
                kalem = QPen(QColor(palette["border_strong"]), 1.0)
                kalem.setDashPattern([2, 5])
                g.setPen(kalem)
                g.drawLine(pa, pb)
        renkler = {"done": palette["accent"], "next": palette["now"], "off": palette["border_strong"]}
        for i, (x, y) in enumerate(self._points):
            durum = self.state_of(i)
            saydam, buyume = self._star_motion(i)
            g.save()
            g.setOpacity(saydam)
            if durum == "next":
                halka = QColor(palette["now"])
                halka.setAlphaF(0.55)
                g.setPen(QPen(halka, 1.4))
                g.setBrush(Qt.BrushStyle.NoBrush)
                g.drawEllipse(QPointF(x, y), yanik_r + 4, yanik_r + 4)
            g.translate(x, y)
            g.scale(buyume, buyume)
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(QColor(renkler[durum]))
            g.drawPath(_star_path(0, 0, sonuk_r if durum == "off" else yanik_r))
            g.restore()
        g.restore()
        # Alt yazı çizimin içinde (prototip: y = 158), ölçekle birlikte.
        f = QFont(self.font())
        f.setPixelSize(max(9, round(11.5 * olcek)))
        g.setFont(f)
        g.setPen(soluk)
        g.drawText(QPointF(ox, oy + 158 * olcek), self._caption)


class WeekPanel(QFrame):
    """"Bu hafta": sıradaki takımyıldız, bu hafta biten bölüm sayısı ve günlük seri."""

    def __init__(self, language: LanguageManager, store: ProgressStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = language
        self._store = store
        self._sections = 0
        # Bütün bölümlerden bitenler ve toplam: takımyıldız dizisi bunlardan.
        self._done = 0
        self._total = 0
        self._sky: list = []
        self._sky_index = 0
        self._streak = 0
        self._studied_today = False
        self._goal = None
        self._monday = date.today()
        self.setProperty("role", "journey-panel")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(20, 18, 20, 18)
        duzen.setSpacing(0)
        ust = QHBoxLayout()
        ust.setSpacing(8)
        self._title = styled_label("week-title")
        self._range = styled_label("week-range")
        ust.addWidget(self._title, 0, Qt.AlignmentFlag.AlignBaseline)
        ust.addStretch(1)
        ust.addWidget(self._range, 0, Qt.AlignmentFlag.AlignBaseline)
        duzen.addLayout(ust)
        self._scene = ConstellationView()
        duzen.addWidget(self._scene, 1)
        alt = QHBoxLayout()
        alt.setSpacing(18)
        self._items = {}
        for anahtar in ("sections", "streak", "goal"):
            parca = QWidget()
            parca.setProperty("role", "bare")
            satir = QHBoxLayout(parca)
            satir.setContentsMargins(0, 0, 0, 0)
            satir.setSpacing(4)
            sayi = styled_label("week-num")
            ad = styled_label("week-word")
            satir.addWidget(sayi, 0, Qt.AlignmentFlag.AlignBaseline)
            satir.addWidget(ad, 0, Qt.AlignmentFlag.AlignBaseline)
            alt.addWidget(parca)
            self._items[anahtar] = (parca, sayi, ad)
        alt.addStretch(1)
        duzen.addLayout(alt)
        # Serinin ipucu fare üstüne gelince hesaplanıyor (geri sayım güncel kalsın).
        self._items["streak"][0].installEventFilter(self)

    # --- okuma ---------------------------------------------------------------------
    def sections_done(self) -> int:
        return self._sections

    def star_states(self) -> list[str]:
        return [self._scene.state_of(i) for i in range(self._scene.star_count)]

    def constellation(self):
        """Şu an gösterilen takımyıldız (dizi boşsa `None`)."""
        return self._sky[self._sky_index] if self._sky else None

    def range_text(self) -> str:
        return self._range.text()

    # --- veri ----------------------------------------------------------------------
    def refresh(self, today: date | None = None, done: int | None = None, total: int | None = None) -> None:
        """`done`/`total`: bütün bölümlerden biten ve toplam (verilmezse eskisi)."""
        from ..core import constellations

        if total is not None and (total != self._total or not self._sky):
            self._total = total
            self._sky = constellations.sequence(total)
        if done is not None:
            self._done = done
        bugun = today or date.today()
        self._monday = bugun - timedelta(days=bugun.weekday())
        self._sections = self._store.week_totals(self._monday)["sections"]
        self._streak = self._store.streak()
        self._studied_today = self._store.last_study_day() == bugun
        self._goal = weekly_goal.current(self._store)
        if self._sky:
            from ..core import constellations

            self._sky_index, yanik = constellations.locate(self._done, self._sky)
            self._scene.set_constellation(self._sky[self._sky_index])
            self._scene.set_lit(yanik)
        self.retranslate()
        if self.isVisible():
            self._play()

    def _play(self) -> None:
        if not self._sky:
            return
        yanik = self.star_states().count("done")
        once = _SKY_SHOWN.get("lit", 0) if _SKY_SHOWN.get("index") == self._sky_index else 0
        _SKY_SHOWN.update(index=self._sky_index, lit=yanik)
        self._scene.play(once)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._play()

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        if obj is self._items["streak"][0] and event.type() == QEvent.Type.Enter:
            obj.setToolTip(self._streak_tooltip())
        return False

    def _range_label(self) -> str:
        t = self._language.t
        pazar = self._monday + timedelta(days=6)
        if pazar.month == self._monday.month:
            return t("home.week_range_same", d1=self._monday.day, d2=pazar.day,
                     month=t(f"month_long.{pazar.month}"))
        return t("home.week_range", d1=self._monday.day, m1=t(f"month_long.{self._monday.month}"),
                 d2=pazar.day, m2=t(f"month_long.{pazar.month}"))

    def retranslate(self) -> None:
        t = self._language.t
        self._title.setText(t("home.week_title"))
        self._range.setText(self._range_label())
        item = self.constellation()
        if item is not None:
            yanik = sum(1 for durum in self.star_states() if durum == "done")
            self._scene.set_caption(t("home.sky_caption", name=item.name(self._language.language), lit=yanik,
                                      count=item.count, n=self._sky_index + 1, all=len(self._sky)))
        self._scene.setToolTip(t("home.sky_tip"))
        _, sayi, ad = self._items["sections"]
        sayi.setText(str(self._sections))
        ad.setText(t("home.week_sections"))
        _, sayi, ad = self._items["streak"]
        sayi.setText(str(self._streak))
        ad.setText(t("home.stat_streak"))
        parca, sayi, ad = self._items["goal"]
        # Haftalık hedef yalnızca açıksa (`core/weekly_goal.py`; prototipte yok, korundu).
        parca.setVisible(self._goal is not None)
        if self._goal is not None:
            sayi.setText(f"{self._goal.done}/{self._goal.target}")
            ad.setText(t(f"home.stat_goal_{self._goal.kind}"))
            parca.setToolTip(self._goal_tooltip())

    def _goal_tooltip(self) -> str:
        from ..widgets import tips

        t = self._language.t
        goal = self._goal
        if goal.reached:
            durum, ton = t("goal.tip_done"), "success"
        else:
            durum, ton = t(f"goal.tip_left_{goal.kind}", n=goal.target - goal.done), "accent"
        return tips.rich(t("goal.tip_title"), t("goal.tip_body"), durum, ton)

    def _streak_tooltip(self) -> str:
        """Serinin ipucu: ne zaman biteceği (geri sayım), aşaması, bir günün neyle sayıldığı."""
        from datetime import datetime

        from ..widgets import tips

        t = self._language.t
        simdi = datetime.now()
        gece = datetime.combine(simdi.date() + timedelta(days=1), datetime.min.time())

        def sure(bitis: datetime) -> str:
            dakika = max(1, int((bitis - simdi).total_seconds() // 60))
            saat, dakika = divmod(dakika, 60)
            if saat >= 24:
                return t("streak.dh", d=saat // 24, h=saat % 24)
            return t("streak.hm", h=saat, m=dakika) if saat else t("streak.m", m=dakika)

        tier = tier_for(self._streak)
        if self._streak <= 0:
            baslik = t("streak.title_none")
            durum, ton = t("streak.start"), "accent"
        else:
            ad = t(f"streak.tier_{tier.key}") if tier else ""
            baslik = t("streak.title", days=self._streak, tier=ad)
            if self._studied_today:
                durum, ton = t("streak.safe", time=sure(gece + timedelta(days=1))), "success"
            else:
                durum, ton = t("streak.ends_in", time=sure(gece)), "warning"
        govde = []
        sonraki = next_tier(self._streak)
        if sonraki is not None:
            govde.append(t("streak.next", days=sonraki.min_days - self._streak,
                           name=t(f"streak.tier_{sonraki.key}")))
        govde.append(t("streak.counts"))
        return tips.rich(baslik, "\n\n".join(govde), durum, ton)


# --- patika satırları ---------------------------------------------------------------


class TrackRow(QFrame):
    """Patika satırı (prototip `.ptk`): renkli logo, ad, tek satır açıklama,
    sağda "9 / 19" ve ince çizgi. Ön koşul notu ("Önce: Python") açıklamanın
    yanında; yeni patikada adın yanında küçük nokta; kilitli patikada
    açıklamanın yerinde neden açılmadığı, tıklayınca kilit sallanıyor."""

    clicked = Signal()

    def __init__(self, track: Track, language: LanguageManager, prerequisite: Track | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._track = track
        self._language = language
        self._prerequisite = prerequisite
        self._completed = 0
        self._total = sum(len(chapter.sections) for chapter in track.chapters)
        self._started = False
        self._prerequisite_done = False
        self._new = False
        self.setProperty("role", "track-row")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        if not track.locked:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        satir = QHBoxLayout(self)
        satir.setContentsMargins(8, 10, 8, 10)
        satir.setSpacing(12)
        self._logo = QLabel()
        self._logo.setFixedSize(ROW_LOGO, ROW_LOGO)
        self._logo.setPixmap(logo_pixmap(logo_key(track.icon, track.id), track.color, ROW_LOGO,
                                         locked=track.locked))
        satir.addWidget(self._logo, 0, Qt.AlignmentFlag.AlignVCenter)

        orta = QVBoxLayout()
        orta.setSpacing(0)
        ust = QHBoxLayout()
        ust.setSpacing(6)
        self._name = styled_label("row-name")
        ust.addWidget(self._name)
        self._dot = QWidget()
        self._dot.setProperty("role", "new-dot")
        self._dot.setFixedSize(7, 7)
        self._dot.hide()
        ust.addWidget(self._dot, 0, Qt.AlignmentFlag.AlignVCenter)
        self._lock = QLabel()
        self._lock.setFixedSize(14, 14)
        # Üst parçası yokken `setVisible(True)` onu bir anlığına ayrı pencere
        # olarak açıyordu; yalnızca gizlenmesi gereken gizleniyor.
        if not track.locked:
            self._lock.hide()
        ust.addWidget(self._lock, 0, Qt.AlignmentFlag.AlignVCenter)
        ust.addStretch(1)
        orta.addLayout(ust)
        alt = QHBoxLayout()
        alt.setSpacing(8)
        self._desc = ElidedLabel()
        self._desc.setProperty("role", "row-desc")
        alt.addWidget(self._desc, 1)
        self._pre = styled_label("row-pre")
        self._pre.hide()
        alt.addWidget(self._pre, 0)
        orta.addLayout(alt)
        satir.addLayout(orta, 1)

        sag = QWidget()
        sag.setProperty("role", "bare")
        sag.setFixedWidth(ROW_PROGRESS)
        sag_duzen = QVBoxLayout(sag)
        sag_duzen.setContentsMargins(0, 0, 0, 0)
        sag_duzen.setSpacing(6)
        self._count = styled_label("row-count")
        self._count.setAlignment(Qt.AlignmentFlag.AlignRight)
        self._bar = ProgressBar(f"row:{track.id}")
        self._bar.setFixedHeight(THIN_BAR)
        sag_duzen.addStretch(1)
        sag_duzen.addWidget(self._count)
        sag_duzen.addWidget(self._bar)
        sag_duzen.addStretch(1)
        if track.locked:
            sag.hide()
        satir.addWidget(sag, 0, Qt.AlignmentFlag.AlignVCenter)

    @property
    def track_id(self) -> str:
        return self._track.id

    @property
    def started(self) -> bool:
        return self._started

    def count_text(self) -> str:
        return self._count.text()

    def prerequisite_text(self) -> str:
        return self._pre.text() if self._pre.isVisibleTo(self) else ""

    def click(self) -> None:
        if not self._track.locked:
            self.clicked.emit()

    def update_progress(self, completed: int, total: int, started: bool) -> None:
        self._completed, self._total, self._started = completed, total, started
        self._bar.set_percent(round(completed * 100 / total) if total else 0)
        self._render()

    def set_prerequisite_done(self, done: bool) -> None:
        self._prerequisite_done = done
        self._render()

    def set_new(self, new: bool) -> None:
        self._new = new
        self._dot.setVisible(new and not self._track.locked)

    def _shows_prerequisite(self) -> bool:
        return (self._prerequisite is not None and not self._track.locked
                and not self._started and not self._prerequisite_done)

    def _reason(self) -> str:
        t = self._language.t
        if self._track.unavailable:
            return t("track.unavailable")
        return t("track.prerequisite") if self._track.prerequisite else t("track.locked")

    def _render(self) -> None:
        from ..widgets import tips

        t = self._language.t
        pick = self._language.pick
        self._name.setText(pick(self._track.title))
        self._count.setText(f"{self._completed} / {self._total}")
        aciklama = pick(self._track.description)
        kisa = pick(self._track.tagline)
        self._desc.setText(self._reason() if self._track.locked else kisa)
        on_kosul = self._shows_prerequisite()
        self._pre.setVisible(on_kosul)
        if self._prerequisite is not None:
            self._pre.setText(t("track.before", name=pick(self._prerequisite.title)))
        # İpucu: açıklamanın tamamı (satırda tek satıra kısalıyor); kilitliyse neden.
        if self._track.locked:
            durum, ton = self._reason(), "warning"
        else:
            durum, ton = "", "muted"
        self.setToolTip(tips.rich(pick(self._track.title), aciklama, durum, ton))

    def set_mode(self, mode: str) -> None:
        palette = PALETTES.get(mode, PALETTES["dark"])
        self._bar.set_color(palette["accent"])
        self._bar.set_mode(mode)
        self._lock.setPixmap(pixmap("lock", palette["text_subtle"], 14))

    def retranslate(self) -> None:
        self._render()

    def _shake_lock(self) -> None:
        """Kilit ±4 px üç kez sallanır (kilitli patikaya tıklanınca)."""
        from ..resources.theme.motion import DISTANCE

        kilit = self._lock
        genlik = DISTANCE["shake"]

        def adim(k: float) -> None:
            x = round(genlik * math.sin(k * math.pi * 6) * (1 - k))
            kilit.setContentsMargins(x, 0, -x, 0)

        motion.animate(kilit, "shake", 0.0, 1.0, adim, 300, "linear",
                       on_done=lambda: kilit.setContentsMargins(0, 0, 0, 0))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            if self._track.locked:
                self._shake_lock()
            else:
                self.clicked.emit()
        super().mouseReleaseEvent(event)


class TrackGroupSection(QWidget):
    """Grup başlığı ("Temeller") ve altında iki sütun satır."""

    COLUMNS = 2

    def __init__(self, group: TrackGroup, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        self._group = group
        self._language = language
        self.cards: list[TrackRow] = []
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 0, 0, GROUP_BOTTOM)
        duzen.setSpacing(8)
        self._title = styled_label("group-name")
        if not group.title:
            self._title.hide()
        duzen.addWidget(self._title)
        self._grid = QGridLayout()
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(ROW_COLUMN_GAP)
        self._grid.setVerticalSpacing(0)
        for sutun in range(self.COLUMNS):
            self._grid.setColumnStretch(sutun, 1)
        duzen.addLayout(self._grid)

    @property
    def group(self) -> TrackGroup:
        return self._group

    @property
    def group_id(self) -> str:
        return self._group.id

    def header_text(self) -> str:
        return self._title.text()

    def add_card(self, row: TrackRow) -> None:
        sira = len(self.cards)
        self._grid.addWidget(row, sira // self.COLUMNS, sira % self.COLUMNS)
        self.cards.append(row)

    def retranslate(self) -> None:
        self._title.setText(self._language.pick(self._group.title))
        for row in self.cards:
            row.retranslate()


class JumpLink(QPushButton):
    """Grup adına atlama bağlantısı (hap değil; prototip `.atla a`).

    Grupta yeni patika varsa adın yanında küçük nokta.
    """

    DOT = 6

    def __init__(self, key: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self._dot = False
        self.setProperty("variant", "jump-link")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    @property
    def has_dot(self) -> bool:
        return self._dot

    def set_dot(self, on: bool) -> None:
        self._dot = on
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        boy = super().sizeHint()
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + (self.DOT + 5 if self._dot else 0) + 2,
                     boy.height())

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._dot:
            return
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(NEW_DOT))
        g.drawEllipse(QPointF(self.width() - self.DOT / 2 - 1, self.height() / 2 - 1), self.DOT / 2, self.DOT / 2)


class JumpRow(QWidget):
    """"Patikalar" başlığı ve grup adlarına atlama bağlantıları."""

    def __init__(self, keys: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        satir = QHBoxLayout(self)
        satir.setContentsMargins(0, 0, 0, 0)
        satir.setSpacing(18)
        self._title = styled_label("tracks-title")
        satir.addWidget(self._title, 0, Qt.AlignmentFlag.AlignBaseline)
        self.links: dict[str, JumpLink] = {}
        for key in keys:
            link = JumpLink(key)
            self.links[key] = link
            satir.addWidget(link, 0, Qt.AlignmentFlag.AlignBaseline)
        satir.addStretch(1)

    def set_title(self, text: str) -> None:
        self._title.setText(text)


class TracksView(QWidget):
    """Ana ekran (taslak §6): Kaldığın yer, Bu hafta, gruplu patika satırları."""

    track_opened = Signal(str)
    resume_requested = Signal()
    review_requested = Signal()

    def __init__(self, catalog: Catalog, language: LanguageManager, store: ProgressStore,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._language = language
        self._store = store
        self._mode = "dark"
        self._cards: list[TrackRow] = []
        self._groups: list[TrackGroupSection] = []
        self._progress: dict[str, tuple[int, int, bool]] = {}
        self._new: set[str] = set()
        # Patikayı açan satır (kap dönüşümünün kaynağı; JourneyView okuyor).
        self.opened_from: QWidget | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        column = QWidget()
        column.setProperty("role", "bare")
        sayfa = QVBoxLayout(column)
        sayfa.setContentsMargins(PAGE["left"], PAGE["top"], PAGE["right"], PAGE_BOTTOM)
        sayfa.setSpacing(0)

        ust = QHBoxLayout()
        ust.setSpacing(TOP_GAP)
        self._hero = ResumePanel(language)
        self._hero.resume.connect(self.resume_requested)
        self._hero.review.connect(self.review_requested)
        self._week = WeekPanel(language, store)
        self._week.setFixedWidth(WEEK_WIDTH)
        ust.addWidget(self._hero, 1)
        ust.addWidget(self._week, 0)
        sayfa.addLayout(ust)
        sayfa.addSpacing(TOP_BOTTOM)

        self._jump = JumpRow([g.id for g in catalog.groups if g.title])
        for key, link in self._jump.links.items():
            link.clicked.connect(lambda _=False, k=key: self.jump_to(k))
        sayfa.addWidget(self._jump)
        sayfa.addSpacing(14)
        self._build_rows(sayfa)
        sayfa.addStretch(1)

        self._scroll = scroll_page(page_column(column))
        outer.addWidget(self._scroll)
        # Tanıtım turunun "patikalar" adımı atlama satırını ve bu bölümü
        # gösteriyor. "Senin için" şeridi kalktı; yerinde ilk grup duruyor.
        self._for_you = self._groups[0] if self._groups else self._jump

    def _build_rows(self, sayfa: QVBoxLayout) -> None:
        by_id = {track.id: track for track in self._catalog.tracks}
        for group in self._catalog.groups:
            section = TrackGroupSection(group, self._language)
            for track in group.tracks:
                row = TrackRow(track, self._language, prerequisite=by_id.get(track.prerequisite))
                row.set_mode(self._mode)
                row.clicked.connect(lambda r=row: self._open_row(r))
                section.add_card(row)
                self._cards.append(row)
            sayfa.addWidget(section)
            self._groups.append(section)

    def _open_row(self, row: TrackRow) -> None:
        self.opened_from = row
        self.track_opened.emit(row.track_id)

    # --- gezinme -------------------------------------------------------------------
    def jump_names(self) -> list[str]:
        return [link.text() for link in self._jump.links.values()]

    def scroll_target(self, key: str) -> int:
        hedef = next((g for g in self._groups if g.group_id == key), None)
        cubuk = self._scroll.verticalScrollBar()
        if hedef is None:
            return cubuk.value()
        y = hedef.mapTo(self._scroll.widget(), QPoint(0, 0)).y()
        return max(0, min(cubuk.maximum(), y - PAGE["top"]))

    def jump_to(self, key: str, animate: bool = True) -> None:
        """Grup bağlantısı: sayfayı o gruba (yumuşakça) kaydırır."""
        cubuk = self._scroll.verticalScrollBar()
        hedef = self.scroll_target(key)
        if not animate:
            motion.stop(self, "jump")
            cubuk.setValue(hedef)
            return
        motion.animate(self, "jump", float(cubuk.value()), float(hedef),
                       lambda v: cubuk.setValue(round(v)), "long", "soft_out")

    def scroll_to_top(self) -> None:
        motion.stop(self, "jump")
        self._scroll.verticalScrollBar().setValue(0)

    def reveal(self, widget: QWidget) -> None:
        """Parçayı (tur için) görünür alana getirir."""
        self._scroll.ensureWidgetVisible(widget, 0, PAGE["top"])

    def note_opened(self, track_id: str) -> None:
        """Patika açıldı: yeni işareti kalıcı olarak söner."""
        if new_tracks.mark_opened(self._store, track_id) and track_id in self._new:
            self._new.discard(track_id)
            self._apply_marks()

    # --- veri ----------------------------------------------------------------------
    def _chapter_progress(self, chapter, active) -> tuple[int, int, bool]:
        biten = sum(1 for section in chapter.sections if is_completed(self._store, section, active))
        basladi = any((chapter.id, section.id) in active for section in chapter.sections)
        return biten, len(chapter.sections), basladi

    def _first_install(self) -> bool:
        from .welcome import SETTING_KEY

        return self._store.setting(SETTING_KEY, "") == ""

    def _prerequisite_done(self, track_id: str) -> bool:
        track = self._catalog.track(track_id)
        done, total, _ = self._progress.get(track.prerequisite if track else "", (0, 0, False))
        return total > 0 and done == total

    def _apply_marks(self) -> None:
        for row in self._cards:
            row.set_new(row.track_id in self._new)
            row.set_prerequisite_done(self._prerequisite_done(row.track_id))
        for section in self._groups:
            link = self._jump.links.get(section.group_id)
            if link is not None:
                link.set_dot(any(row.track_id in self._new for row in section.cards))

    def refresh(self) -> None:
        active = self._store.active_sections()
        for row in self._cards:
            track = self._catalog.track(row.track_id)
            if track is None:
                continue
            biten = toplam = 0
            basladi = False
            for chapter in track.chapters:
                b, s, ba = self._chapter_progress(chapter, active)
                biten, toplam, basladi = biten + b, toplam + s, basladi or ba
            self._progress[track.id] = (biten, toplam, basladi)
            row.update_progress(biten, toplam, basladi)

        from ..version import APP_VERSION

        self._new = new_tracks.refresh(
            self._store, [(t.id, t.since) for t in self._catalog.tracks if not t.locked],
            APP_VERSION, date.today(), self._first_install(),
            {kimlik for kimlik, (_, _, basladi) in self._progress.items() if basladi})
        self._apply_marks()
        self._show_resume()
        biten = sum(self._chapter_progress(chapter, active)[0] for chapter in self._catalog.chapters)
        self._week.refresh(done=biten, total=sum(len(chapter.sections) for chapter in self._catalog.chapters))
        self.retranslate()

    def resume_target(self) -> tuple[str, str] | None:
        """Devam düğmesinin açacağı bölüm: son çalışılan ya da ilk bölüm."""
        last = self._store.last_visited()
        if last is not None and self._catalog.section(*last) is not None:
            return last
        sections = self._catalog.all_sections
        return (sections[0].chapter_id, sections[0].id) if sections else None

    def _show_resume(self) -> None:
        hedef = self.resume_target()
        section = self._catalog.section(*hedef) if hedef else None
        if section is None:
            self._hero.show_section("", "", 0, [], True, 0)
            return
        chapter = self._catalog.chapter(section.chapter_id)
        sira = next((i for i, s in enumerate(chapter.sections) if s.id == section.id), 0) + 1 if chapter else 0
        pick = self._language.pick
        self._hero.show_section(
            pick(section.title), pick(chapter.title) if chapter else "", sira,
            section_steps(self._store, section),
            # Hiç bölüm açılmamışsa "kaldığı yer" yok (Mac deneme raporu, 13 Kasım).
            self._store.last_visited() is not None,
            review_box.today_count(self._store))

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._hero.set_mode(mode)
        for row in self._cards:
            row.set_mode(mode)
        self._week.update()

    def retranslate(self) -> None:
        t = self._language.t
        self._jump.set_title(t("home.tracks_title"))
        for section in self._groups:
            link = self._jump.links.get(section.group_id)
            if link is not None:
                link.setText(self._language.pick(section.group.title))
            section.retranslate()
        # Bölüm adı dile bağlı; **`refresh()` çağrılmıyor:** o da sonunda
        # `retranslate` çağırıyor, ikisi birbirini sonsuza tetikliyordu.
        self._show_resume()
        self._week.retranslate()


# --- modül listesi (birden çok modüllü, sekmesiz patika) -----------------------------


class ModuleCard(GlowCard):
    """Tek bir modülün tıklanabilir kartı (modül listesi)."""

    clicked = Signal()

    def __init__(self, chapter: Chapter, language: LanguageManager, mode: str,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._chapter = chapter
        self._language = language
        self.set_accent(chapter.color)
        self.set_card_mode(mode)
        self.setProperty("variant", "module")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(8)
        header = QHBoxLayout()
        header.setSpacing(8)
        self._icon = LogoMark(logo_key(chapter.icon, chapter.id), chapter.color, 40)
        self.hovered.connect(self._icon.set_hovered)
        header.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignVCenter)
        self._title = styled_label("subtitle")
        self._title.setWordWrap(True)
        header.addWidget(self._title, 1)
        layout.addLayout(header)
        self._description = styled_label("muted")
        self._description.setWordWrap(True)
        layout.addWidget(self._description)
        layout.addStretch(1)
        self._bar = ProgressBar(f"module:{chapter.id}")
        self._bar.setFixedHeight(INFO_BAR)
        self._bar.set_color(PALETTES.get(mode, PALETTES["dark"])["accent"])
        self._bar.set_mode(mode)
        layout.addWidget(self._bar)
        self._caption = styled_label("muted")
        layout.addWidget(self._caption)

    @property
    def chapter_id(self) -> str:
        return self._chapter.id

    def update_progress(self, completed: int, total: int) -> None:
        percent = round(completed * 100 / total) if total else 0
        self._bar.set_percent(percent)
        self._caption.setText(self._language.t("module.progress", done=completed, total=total, percent=percent))

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def set_mode(self, mode: str) -> None:
        self.set_card_mode(mode)
        self._bar.set_color(PALETTES.get(mode, PALETTES["dark"])["accent"])
        self._bar.set_mode(mode)

    def retranslate(self) -> None:
        self._title.setText(self._language.pick(self._chapter.title))
        self._description.setText(self._language.pick(self._chapter.description))


class ModulesView(QWidget):
    """Bir patikanın modül kartları. Bugün bütün çok modüllü patikalar sekmeli
    açıldığı için görünmüyor; sekmesiz yeni bir patika gelirse kullanılır."""

    module_opened = Signal(str)

    def __init__(self, catalog: Catalog, language: LanguageManager, store: ProgressStore,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._language = language
        self._store = store
        self._mode = "dark"
        self._cards: list[ModuleCard] = []
        self._track_id = ""
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        column = QWidget()
        column.setProperty("role", "bare")
        self._page_layout = QVBoxLayout(column)
        self._page_layout.setContentsMargins(PAGE["left"], PAGE["top"], PAGE["right"], PAGE_BOTTOM)
        self._page_layout.setSpacing(16)
        self._modules_label = section_label("")
        self._page_layout.addWidget(self._modules_label)
        self._grid = QGridLayout()
        self._grid.setSpacing(16)
        self._page_layout.addLayout(self._grid)
        self._page_layout.addStretch(1)
        outer.addWidget(scroll_page(page_column(column)))

    def show_track(self, track_id: str) -> None:
        self._track_id = track_id
        self._build_cards()
        self.refresh()

    def _build_cards(self) -> None:
        while self._grid.count():
            item = self._grid.takeAt(0)
            if item.widget():
                item.widget().setParent(None)
                item.widget().deleteLater()
        self._cards = []
        track = self._catalog.track(self._track_id)
        for index, chapter in enumerate(track.chapters if track else []):
            card = ModuleCard(chapter, self._language, self._mode)
            card.clicked.connect(lambda c=chapter.id: self.module_opened.emit(c))
            self._grid.addWidget(LiftSlot(card), index // 4, index % 4)
            self._cards.append(card)

    def refresh(self) -> None:
        active = self._store.active_sections()
        for card in self._cards:
            chapter = self._catalog.chapter(card.chapter_id)
            if chapter is None:
                continue
            done = sum(1 for s in chapter.sections if is_completed(self._store, s, active))
            card.update_progress(done, len(chapter.sections))
            card.retranslate()
        self._modules_label.setText(self._language.t("home.modules"))

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for card in self._cards:
            card.set_mode(mode)

    def retranslate(self) -> None:
        self.refresh()


# --- patika yolu -------------------------------------------------------------------------


class PathNode(QWidget):
    """Yol üzerindeki bölüm: daire (`NodeMark`) ve sağında adı, alt satırı.

    Alt satır duruma göre: bitti "Sınav 100 · 45 dk" (puan altın), şu an
    mavi etiket "Şu an buradasın · 3 / 4 adım", sıradaki "60 dk".
    """

    clicked = Signal()
    # Daire ile yazı arası (prototip `.dugum { gap: 16px }`, daire 60 px).
    TEXT_GAP = 16

    def __init__(self, state: str, number: int, title: str, caption: str, fraction: float = 0.0,
                 clickable: bool = False, rich: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state = state
        self.number = number
        self._clickable = clickable
        self.mark = NodeMark(state, number, fraction, self)
        self._title = styled_label("node-title", title)
        self._title.setProperty("current", "true" if state == "current" else "false")
        self._title.setParent(self)
        self._caption = styled_label("node-pill" if state == "current" else "node-caption")
        self._caption.setParent(self)
        self._caption.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
        self._caption.setText(caption)
        self._layout_text()
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        if clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        if state == "planned":
            solukluk = QGraphicsOpacityEffect(self)
            solukluk.setOpacity(PLANNED_OPACITY)
            self.setGraphicsEffect(solukluk)

    def caption_text(self) -> str:
        """Alt satırın düz metni (zengin metinde biçim etiketleri atılmış)."""
        return unescape(re.sub(r"<[^>]+>", "", self._caption.text()))

    def ring_fraction(self) -> float:
        return self.mark.fraction

    def click(self) -> None:
        if self._clickable:
            self.clicked.emit()

    def _layout_text(self) -> None:
        for etiket in (self._title, self._caption):
            etiket.ensurePolished()
            etiket.adjustSize()
        x = round(MARK_HALF + 30 + self.TEXT_GAP)
        aralik = 4 if self.state == "current" else 1
        yukseklik = self._title.height() + aralik + self._caption.height()
        y = round(MARK_HALF - yukseklik / 2)
        self._title.move(x, y)
        self._caption.move(x, y + self._title.height() + aralik)
        genislik = x + max(self._title.width(), self._caption.width()) + 2
        self.resize(genislik, self.mark.height())

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() in (QEvent.Type.StyleChange, QEvent.Type.FontChange):
            self._layout_text()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._layout_text()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        if self._clickable:
            self.mark.set_hovered(True)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.mark.set_hovered(False)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.click()
        super().mouseReleaseEvent(event)


class PathArea(QWidget):
    """Kıvrılan yol: noktalı taban çizgi, biten kısım kalın altın çizgi, düğümler.

    Düğümün yeri prototipteki formülle: x = W · 0,34 + sin(i · 1,05) · W · 0,2,
    y = 56 + i · 118 (seviye başlığı olan yerde 48 px daha). Altın çizgi
    açılışta 700 ms'de çiziliyor (`draw` 0 → 1).
    """

    STEP = 118
    TOP = 56
    BOTTOM = 90
    HEADER = 48
    X_BASE, X_SWING, X_FREQ = 0.34, 0.2, 1.05

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._nodes: list[PathNode] = []
        self._headers: dict[int, QLabel] = {}
        # Altın çizilen parçalar: i, (i - 1)'inci düğümden i'nciye giden parça.
        self._gold: list[int] = []
        self._draw = 1.0

    def _get_draw(self) -> float:
        return self._draw

    def _set_draw(self, value: float) -> None:
        self._draw = value
        self.update()

    draw = Property(float, _get_draw, _set_draw)

    def set_items(self, nodes: list[PathNode], headers: dict[int, QLabel], gold: list[int]) -> None:
        self._nodes = nodes
        self._headers = headers
        self._gold = gold
        for widget in [*nodes, *headers.values()]:
            widget.setParent(self)
            widget.show()
        self._place()

    def _offsets(self) -> list[float]:
        ek = 0.0
        sonuc = []
        for i in range(len(self._nodes)):
            if i in self._headers:
                ek += self.HEADER
            sonuc.append(ek)
        return sonuc

    def centers(self, width: int | None = None) -> list[QPointF]:
        w = float(self.width() if width is None else width)
        return [QPointF(w * self.X_BASE + math.sin(i * self.X_FREQ) * w * self.X_SWING,
                        self.TOP + i * self.STEP + ek)
                for i, ek in enumerate(self._offsets())]

    def content_height(self) -> int:
        merkezler = self.centers()
        return round(merkezler[-1].y() + self.BOTTOM) if merkezler else 0

    def _place(self) -> None:
        merkezler = self.centers()
        for node, merkez in zip(self._nodes, merkezler):
            node.move(round(merkez.x() - MARK_HALF), round(merkez.y() - MARK_HALF))
        for i, etiket in self._headers.items():
            etiket.adjustSize()
            etiket.move(0, round(merkezler[i].y() - 30 - self.HEADER + 8))
        self.update()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()

    @staticmethod
    def _segment(onceki: QPointF, simdiki: QPointF) -> QPainterPath:
        """İki düğüm arası: üstten dikey çıkıp alta dikey giren eğri (prototip)."""
        yol = QPainterPath(onceki)
        orta = (onceki.y() + simdiki.y()) / 2
        yol.cubicTo(QPointF(onceki.x(), orta), QPointF(simdiki.x(), orta), simdiki)
        return yol

    def paintEvent(self, event) -> None:  # noqa: N802
        from ..widgets.effects import theme_palette

        merkezler = self.centers()
        if not merkezler:
            return
        palette = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.setBrush(Qt.BrushStyle.NoBrush)
        # Kalan yol noktalı (prototip: 2 px, "2 7", yuvarlak uç).
        taban = QPen(QColor(palette["border_strong"]), 2)
        taban.setCapStyle(Qt.PenCapStyle.RoundCap)
        taban.setDashPattern([1, 3.5])
        parcalar = [self._segment(merkezler[i - 1], merkezler[i]) for i in range(1, len(merkezler))]
        tum = QPainterPath(merkezler[0])
        for parca in parcalar:
            tum.connectPath(parca)
        g.setPen(taban)
        g.drawPath(tum)
        if not self._gold or self._draw <= 0:
            return
        # Çizim yolun başından aşağı ilerliyor: `draw`, son altın parçanın
        # sonuna kadarki uzunluğun ne kadarının çizildiği.
        baslar = [0.0]
        for parca in parcalar:
            baslar.append(baslar[-1] + parca.length())
        cizilen = baslar[max(self._gold)] * self._draw
        for i in self._gold:
            parca, bas = parcalar[i - 1], baslar[i - 1]
            gorunen = cizilen - bas
            if gorunen <= 0:
                continue
            kalem = QPen(QColor(palette["accent"]), 3)
            kalem.setCapStyle(Qt.PenCapStyle.RoundCap)
            if gorunen < parca.length():
                # Kısmi parça: kesik çizginin tek, `gorunen` uzunluğundaki çizgisi.
                kalem.setDashPattern([max(0.01, gorunen / 3), parca.length() / 3 + 10])
            g.setPen(kalem)
            g.drawPath(parca)


class ActionRow(QFrame):
    """Patika sütunundaki satır (prototip `.yol-eylem button`): başlık, açıklama, ok."""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "action-row")
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        satir = QHBoxLayout(self)
        satir.setContentsMargins(2, 14, 2, 14)
        satir.setSpacing(12)
        yazi = QVBoxLayout()
        yazi.setSpacing(1)
        self._title = styled_label("action-title")
        self._hint = styled_label("action-hint")
        self._hint.setWordWrap(True)
        yazi.addWidget(self._title)
        yazi.addWidget(self._hint)
        satir.addLayout(yazi, 1)
        self._arrow = QLabel()
        self._arrow.setFixedSize(16, 16)
        satir.addWidget(self._arrow, 0, Qt.AlignmentFlag.AlignVCenter)

    def set_texts(self, title: str, hint: str, mode: str) -> None:
        self._title.setText(title)
        self._hint.setText(hint)
        self._arrow.setPixmap(pixmap_for("ui-next", PALETTES.get(mode, PALETTES["dark"])["text_subtle"], 16))

    def title_text(self) -> str:
        return self._title.text()

    def _set_hover(self, on: bool) -> None:
        self._title.setProperty("hover", "true" if on else "false")
        repolish(self._title)

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self._set_hover(True)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._set_hover(False)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
        super().mouseReleaseEvent(event)


class InfoColumn(QWidget):
    """Patika yolunun sol sütunu: açıklama, "9 / 19 bölüm · ~13 saat", çubuk, satırlar.

    Patikanın adı başlık şeridinde; burada tekrar etmiyor (prototip).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 4, 0, 0)
        duzen.setSpacing(0)
        self._desc = styled_label("path-desc")
        self._desc.setWordWrap(True)
        duzen.addWidget(self._desc)
        duzen.addSpacing(18)
        metrik = QHBoxLayout()
        metrik.setSpacing(4)
        self._count = styled_label("metric-strong")
        self._word = styled_label("metric")
        self._hours = styled_label("metric")
        metrik.addWidget(self._count)
        metrik.addWidget(self._word)
        metrik.addStretch(1)
        metrik.addWidget(self._hours)
        duzen.addLayout(metrik)
        duzen.addSpacing(8)
        self._bar = ProgressBar()
        self._bar.setFixedHeight(INFO_BAR)
        duzen.addWidget(self._bar)
        duzen.addSpacing(24)
        self._actions = QFrame()
        self._actions.setProperty("role", "action-list")
        self._actions_layout = QVBoxLayout(self._actions)
        self._actions_layout.setContentsMargins(0, 0, 0, 0)
        self._actions_layout.setSpacing(0)
        duzen.addWidget(self._actions)
        duzen.addStretch(1)

    def show_info(self, description: str, done: int, total: int, word: str, hours: str,
                  mode: str, key: str) -> None:
        self._desc.setText(description)
        self._count.setText(f"{done} / {total}")
        self._word.setText(word)
        self._hours.setText(hours)
        palette = PALETTES.get(mode, PALETTES["dark"])
        self._bar.set_key(key)
        self._bar.set_color(palette["accent"])
        self._bar.set_mode(mode)
        self._bar.set_percent(done * 100 / total if total else 0)

    def metric_text(self) -> str:
        return f"{self._count.text()} {self._word.text()} · {self._hours.text()}"

    def set_actions(self, rows: list[ActionRow]) -> None:
        while self._actions_layout.count():
            item = self._actions_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for row in rows:
            self._actions_layout.addWidget(row)
        self._actions.setVisible(bool(rows))

    def height_for(self, width: int) -> int:
        return self.layout().totalHeightForWidth(width)


class PathPage(QWidget):
    """Patika yolunun sayfası: geniş düzenin kabında solda sütun, sağda yol.

    Sol sütun prototipte `position: sticky`: sayfa kayarken üstte kalıyor.
    Burada sütun sayfanın çocuğu ama yerleşimde değil; kaydırma değerine
    göre yeri yeniden veriliyor (`set_scroll`). Fare tekerleği sütunun
    üstündeyken de sayfayı kaydırıyor.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        self.info = InfoColumn(self)
        self.area = PathArea(self)
        self._scroll = 0

    def set_scroll(self, value: int) -> None:
        self._scroll = value
        self._place()

    def relayout(self) -> None:
        self._place()

    def _place(self) -> None:
        genislik = self.width()
        kap = min(genislik, PAGE["max"])
        sol = (genislik - kap) // 2 + PAGE["left"]
        sag = (genislik - kap) // 2 + kap - PAGE["right"]
        yol_x = sol + INFO_WIDTH + INFO_GAP
        yol_w = max(200, sag - yol_x)
        self.area.setGeometry(yol_x, PAGE["top"], yol_w, max(1, self.area.content_height()))
        self.area.resize(yol_w, max(1, self.area.content_height()))
        bilgi_h = self.info.height_for(INFO_WIDTH)
        alt = max(self.area.geometry().bottom(), PAGE["top"] + bilgi_h) + PAGE_BOTTOM
        bilgi_y = max(PAGE["top"], min(self._scroll, alt - PAGE_BOTTOM - bilgi_h))
        self.info.setGeometry(sol, bilgi_y, INFO_WIDTH, bilgi_h)
        if self.minimumHeight() != alt:
            self.setMinimumHeight(alt)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._place()


# Oturum boyunca: hangi modülün hangi bölümleri bitmiş görüldü. Yola dönülünce
# aradaki fark "yeni biten" sayılıp tiki esneyerek beliriyor.
_SEEN_DONE: dict[str, set[str]] = {}


class PathView(QWidget):
    """Bir modülün bölümlerini kıvrılan yol hâlinde gösterir (taslak §7)."""

    section_opened = Signal(str, str)
    back_requested = Signal()
    # Seviye tespiti ya da tekrar kaydedildi: başka ekranlar tazelensin.
    placement_finished = Signal()
    # Tekrar sınavında "Derse git" (arama sonucu biçiminde hedef).
    spot_requested = Signal(dict)

    def __init__(self, catalog: Catalog, language: LanguageManager, store: ProgressStore,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._language = language
        self._store = store
        self._chapter_id = ""
        self._mode = "dark"
        self._nodes: list[tuple[str, PathNode]] = []
        self._placement: ActionRow | None = None
        self._practice: ActionRow | None = None
        self._pending_draw = False
        # Bölümü açan düğüm (kap dönüşümünün kaynağı; JourneyView okuyor).
        self.opened_from: QWidget | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._page = PathPage()
        self._scroll = scroll_page(self._page)
        self._scroll.verticalScrollBar().valueChanged.connect(self._page.set_scroll)
        outer.addWidget(self._scroll)

    @property
    def chapter_id(self) -> str:
        return self._chapter_id

    # --- okuma (testler ve tur) -----------------------------------------------------
    def nodes(self) -> list[PathNode]:
        return [node for _sid, node in self._nodes]

    def drawn(self) -> float:
        return self._page.area.draw

    def metric_text(self) -> str:
        return self._page.info.metric_text()

    # --- kurulum ---------------------------------------------------------------------
    def show_chapter(self, chapter_id: str) -> None:
        """Modülün yolunu kurar; altın çizgi görününce baştan çizilir."""
        self._chapter_id = chapter_id
        self._pending_draw = True
        self._rebuild()
        self._scroll.verticalScrollBar().setValue(0)
        if self.isVisible():
            self._play()

    def refresh(self) -> None:
        if self._chapter_id:
            self._rebuild()

    def _rebuild(self) -> None:
        motion.stop(self._page.area, "prop:draw")
        for _sid, node in self._nodes:
            node.deleteLater()
        for etiket in self._page.area._headers.values():  # noqa: SLF001
            etiket.deleteLater()
        self._nodes = []
        chapter = self._catalog.chapter(self._chapter_id)
        if chapter is None:
            self._page.area.set_items([], {}, -1)
            return
        outline = chapter.outline
        current_index = self._current_index(outline, chapter.id)
        dugumler: list[PathNode] = []
        for index, section in enumerate(outline):
            node = self._node_for(chapter, section, index, current_index)
            dugumler.append(node)
            sid = section.get("id", "") if isinstance(section, dict) else section.id
            self._nodes.append((sid, node))
        # Yolun biten kısmı: biten bir bölümden bitene ya da "şu an"a giden parçalar.
        altin = [i for i in range(1, len(dugumler)) if dugumler[i - 1].state == "completed"
                 and dugumler[i].state in ("completed", "current")]
        self._page.area.set_items(dugumler, self._level_headers(chapter, outline), altin)
        self._show_info(chapter, outline)
        self._page.relayout()
        self._pop_new(chapter.id)

    def _node_for(self, chapter: Chapter, section, index: int, current_index: int) -> PathNode:
        t = self._language.t
        if isinstance(section, dict):
            # Henüz yazılmamış bölüm: soluk, tıklanmayan halka. Modülün nereye
            # gittiğini baştan göstermek "burası bu kadarmış" izlenimini önlüyor.
            return PathNode("planned", index + 1, self._language.pick(section.get("title")),
                            t("path.planned"))
        state = self._state_of(chapter.id, section)
        if index == current_index and state != "completed":
            state = "current"
        engel = blocking_section(self._catalog, self._store, chapter.id, section.id)
        if engel is not None:
            state = "locked"
        dakika = t("path.minutes", minutes=section.estimated_minutes)
        fraction, rich = 0.0, False
        if state == "current":
            adimlar = section_steps(self._store, section)
            biten = sum(1 for adim in adimlar if adim.done)
            fraction = biten / len(adimlar) if adimlar else 0.0
            yazi = t("path.here", done=biten, total=len(adimlar))
        elif state == "completed":
            puan = self._store.section_state(chapter.id, section.id, section.exercise_ids).quiz_score
            if puan is None:
                yazi = t("path.caption_completed", minutes=section.estimated_minutes)
            else:
                renk = PALETTES.get(self._mode, PALETTES["dark"])["accent_text"]
                yazi = (f"<span style='color:{renk};font-weight:600'>{t('path.quiz_score', score=puan)}"
                        f"</span> · {dakika}")
                rich = True
        elif state == "in_progress":
            durum = self._store.section_state(chapter.id, section.id, section.exercise_ids)
            yazi = t("path.caption_partial", done=durum.exercises_solved, total=max(durum.exercises_total, 1))
        else:
            yazi = dakika
        node = PathNode(state, index + 1, self._language.pick(section.title), yazi, fraction,
                        clickable=state != "locked", rich=rich)
        if engel is not None:
            # Kilidin nedeni ipucunda (prototipte yok, korundu).
            node.setToolTip(t("path.caption_locked", section=self._language.pick(engel.title)))
        node.clicked.connect(lambda n=node, s=section.id: self._open(n, s))
        return node

    def _open(self, node: PathNode, section_id: str) -> None:
        self.opened_from = node
        self.section_opened.emit(self._chapter_id, section_id)

    def _show_info(self, chapter: Chapter, outline: list) -> None:
        t = self._language.t
        pick = self._language.pick
        track = track_of(self._catalog, chapter.id)
        # Tek modüllü patikada patikanın açıklaması; sekmeli patikada (MAT 1 /
        # MAT 2) açık modülünki.
        aciklama = pick(track.description) if track is not None and len(track.chapters) == 1 \
            else pick(chapter.description)
        active = self._store.active_sections()
        biten = sum(1 for s in chapter.sections if is_completed(self._store, s, active))
        dakika = sum(s.estimated_minutes for s in chapter.sections)
        self._page.info.show_info(aciklama, biten, len(chapter.sections), t("path.sections_word"),
                                  t("path.hours", hours=max(1, round(dakika / 60))), self._mode,
                                  f"path:{chapter.id}")
        self._page.info.set_actions(self._action_rows(chapter, outline))

    def _action_rows(self, chapter: Chapter, outline: list) -> list[ActionRow]:
        """Seviye tespit ve tekrar sınavı satırları (eski kartların yerinde).

        Seviye tespiti modül bitene kadar; kilit kaldırılmışken de görünüyor
        (Alican: kişi nereden başlayacağını görsün). Tekrar sınavı en az üç
        bölüm bitince (Alican 27 Ekim); alıştırma tekrarı ayrı satır (Alican
        7 Kasım; prototipte yok, korundu).
        """
        from ..core import exercise_practice, placement, practice_exam

        t = self._language.t
        satirlar: list[ActionRow] = []
        self._placement = self._practice = None
        bolumler = [s for s in outline if not isinstance(s, dict)]
        hepsi_bitti = bool(bolumler) and all(self._state_of(chapter.id, s) == "completed" for s in bolumler)
        if placement.available(chapter, self._language.language) and not hepsi_bitti:
            if placement.load(self._store, chapter.id):
                acilan = placement.reach_index(self._store, chapter) + 1
                ipucu = t("placement.banner_done", count=acilan)
            else:
                ipucu = t("path.placement_hint")
            satir = ActionRow()
            satir.set_texts(t("path.placement_title"), ipucu, self._mode)
            satir.clicked.connect(lambda: self.open_placement(chapter.id))
            self._placement = satir
            satirlar.append(satir)
        biten = len(practice_exam.done_sections(chapter, self._store, self._language.language))
        if biten >= practice_exam.MIN_DONE:
            ipucu = t("path.practice_hint", count=biten, questions=practice_exam.TOTAL)
            son = practice_exam.load(self._store, chapter.id)
            if son:
                ipucu += t("path.last_result", done=son.get("correct", 0), total=son.get("total", 0))
            satir = ActionRow()
            satir.set_texts(t("practice.title"), ipucu, self._mode)
            satir.clicked.connect(lambda: self.open_practice(chapter.id))
            self._practice = satir
            satirlar.append(satir)
        if exercise_practice.available(chapter, self._store):
            ipucu = t("path.xpractice_hint", count=exercise_practice.TOTAL)
            son = exercise_practice.load(self._store, chapter.id)
            if son:
                ipucu += t("path.last_result", done=son.get("solved", 0), total=son.get("total", 0))
            satir = ActionRow()
            satir.set_texts(t("xpractice.title"), ipucu, self._mode)
            satir.clicked.connect(lambda: self.open_exercise_practice(chapter.id))
            # Tanıtım turu tekrar satırını gösteriyor; tekrar sınavı yoksa bunu.
            self._practice = self._practice or satir
            satirlar.append(satir)
        return satirlar

    def _level_headers(self, chapter: Chapter, outline: list) -> dict[int, QLabel]:
        """Seviyenin değiştiği her bölümün önüne başlık ("Orta Seviye · 2/6 ders").

        Bölümlerde `level` yazmıyorsa sözlük boş, yol kesintisiz akıyor
        (prototipte yok, korundu; büyük harfli etiket yerine cümle düzeni).
        """
        basliklar: dict[int, QLabel] = {}
        onceki = ""

        def seviyesi(entry) -> str:
            return entry.get("level", "") if isinstance(entry, dict) else entry.level

        for index, section in enumerate(outline):
            seviye = seviyesi(section)
            if not seviye or seviye == onceki:
                continue
            onceki = seviye
            grup = [s for s in outline if seviyesi(s) == seviye]
            biten = sum(1 for s in grup if not isinstance(s, dict)
                        and self._state_of(chapter.id, s) == "completed")
            basliklar[index] = styled_label(
                "level-label", f"{self._language.t(f'path.level_{seviye}')} · "
                               f"{self._language.t('path.level_count', done=biten, total=len(grup))}")
        return basliklar

    # --- hareket ---------------------------------------------------------------------
    def _play(self) -> None:
        """Altın çizgi 700 ms'de çizilir (prototip `yolCiz`)."""
        if not self._pending_draw:
            return
        self._pending_draw = False
        alan = self._page.area
        motion.animate_property(alan, "draw", 1.0, 700, "soft_out", start=0.0)

    def _pop_new(self, chapter_id: str) -> None:
        """Son görülüşten beri biten bölümlerin tiki esneyerek belirir."""
        biten = {sid for sid, node in self._nodes if node.state == "completed"}
        gorulen = _SEEN_DONE.get(chapter_id)
        _SEEN_DONE[chapter_id] = biten
        if gorulen is None:
            return
        yeni = [node for sid, node in self._nodes if sid in biten - gorulen]
        for sira, node in enumerate(yeni):
            node.mark.play_pop(delay=700 + sira * 120)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._pending_draw:
            QTimer.singleShot(0, self._play)

    # --- durum -------------------------------------------------------------------------
    def _state_of(self, chapter_id: str, section) -> str:
        state = self._store.section_state(chapter_id, section.id, section.exercise_ids)
        return state.status(section.requires_quiz, section.requires_exercises)

    def _current_index(self, outline: list, chapter_id: str) -> int:
        # Seviye tespitinde atlanan bölümler "şu an buradasın" olmuyor:
        # işaret bilinen son bölümün arkasındaki ilk tamamlanmamış bölümde.
        from ..core.placement import reach_index

        atla = reach_index(self._store, self._catalog.chapter(chapter_id))
        for index, section in enumerate(outline):
            if isinstance(section, dict) or index <= atla:
                continue
            if self._state_of(chapter_id, section) != "completed":
                return index
        return -1

    # --- pencereler ----------------------------------------------------------------------
    def open_practice(self, chapter_id: str, rng=None):
        """Tekrar sınavı penceresi; kapanınca satır son sonucu gösteriyor."""
        from .modal import Backdrop
        from .review_dialog import PracticeDialog

        chapter = self._catalog.chapter(chapter_id)
        if chapter is None:
            return None
        kok = self.window()
        perde = Backdrop(kok)
        perde.show()
        dialog = PracticeDialog(self._language, self._store, chapter, self._mode, kok, rng=rng)
        self.practice_dialog = dialog

        def kapandi(_sonuc) -> None:
            perde.deleteLater()
            if dialog.answered:
                self._rebuild()
                # Seri ve tekrar kutusu değişti: ana ekran da yenilensin.
                self.placement_finished.emit()
            dialog.deleteLater()
            self.practice_dialog = None

        dialog.finished.connect(kapandi)
        dialog.spot_requested.connect(self.spot_requested)
        dialog.open()
        return dialog

    def open_exercise_practice(self, chapter_id: str, rng=None, today=None):
        """Alıştırma tekrarı; ana pencerenin ekran alanını kaplayan sayfa."""
        from .exercise_practice_dialog import ExercisePracticeDialog

        chapter = self._catalog.chapter(chapter_id)
        if chapter is None:
            return None
        kok = self.window()
        sahip = getattr(kok, "_stack", None) or kok
        dialog = ExercisePracticeDialog(self._language, self._store, chapter, self._mode, sahip,
                                        today=today, rng=rng)
        self.exercise_practice_dialog = dialog
        hedef: list[tuple[str, str]] = []

        def kapandi(_sonuc) -> None:
            if dialog.solved_count:
                self._rebuild()
                self.placement_finished.emit()
            dialog.deleteLater()
            self.exercise_practice_dialog = None
            if hedef:
                self.section_opened.emit(*hedef[0])

        dialog.section_requested.connect(lambda c, s: hedef.append((c, s)))
        dialog.finished.connect(kapandi)
        dialog.show()
        dialog.raise_()
        dialog.setFocus()
        return dialog

    def open_placement(self, chapter_id: str, rng=None):
        """Seviye tespit penceresini açar; sonuç kaydedildiyse yolu yeniden kurar."""
        from .modal import Backdrop
        from .placement_dialog import PlacementDialog

        chapter = self._catalog.chapter(chapter_id)
        if chapter is None:
            return None
        kok = self.window()
        perde = Backdrop(kok)
        perde.show()
        dialog = PlacementDialog(self._language, self._store, chapter, self._mode, kok, rng=rng)
        self.placement_dialog = dialog
        dialog.finished.connect(lambda _r: self._placement_closed(perde, dialog))
        dialog.open()
        return dialog

    def _placement_closed(self, perde, dialog) -> None:
        perde.deleteLater()
        if dialog.done_sections:
            self._rebuild()
            self.placement_finished.emit()
        dialog.deleteLater()
        self.placement_dialog = None

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.refresh()

    def retranslate(self) -> None:
        self.refresh()


# --- kap ----------------------------------------------------------------------------------


class JourneyView(FadeStack):
    """Ana ekran, modül listesi ve patika yolu arasında geçiş yapan kapsayıcı."""

    section_opened = Signal(str, str)
    # Başlık şeridindeki geri düğmesi buna bakarak görünüp kayboluyor.
    view_changed = Signal()
    # "Tekrar kutusu": tekrar kutusu penceresi.
    review_requested = Signal()
    spot_requested = Signal(dict)

    def __init__(self, catalog: Catalog, language: LanguageManager, store: ProgressStore,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self.tracks = TracksView(catalog, language, store)
        self.modules = ModulesView(catalog, language, store)
        self.path = PathView(catalog, language, store)
        self.addWidget(self.tracks)
        self.addWidget(self.modules)
        self.addWidget(self.path)

        self.tracks.track_opened.connect(lambda track_id: self.open_track(track_id, self.tracks.opened_from))
        self.tracks.resume_requested.connect(self._resume)
        self.tracks.review_requested.connect(self.review_requested)
        self.modules.module_opened.connect(self.open_module)
        self.path.section_opened.connect(self._open_from_path)
        self.path.spot_requested.connect(self.spot_requested)

        # Kap dönüşümünün kaynağı: bölümü açan panel ya da düğüm (ana pencere
        # okuyup `fade_stack.morph_into` ile sayfaya büyütüyor).
        self.morph_source = None
        self._track_id = ""
        self._skipped_modules = False

    def _resume(self) -> None:
        hedef = self.tracks.resume_target()
        if hedef is not None:
            self.morph_source = self.tracks._hero  # noqa: SLF001
            self.section_opened.emit(*hedef)

    def _open_from_path(self, chapter_id: str, section_id: str) -> None:
        self.morph_source = self.path.opened_from
        self.section_opened.emit(chapter_id, section_id)

    def open_track(self, track_id: str, source: QWidget | None = None) -> None:
        """Patikayı açar; `source` verildiyse (patika satırı) kutusu sayfaya büyür.

        Patikada tek modül varsa ya da modüller sekmeliyse modül listesi
        atlanıyor: tek kartlık bir ekrana bir kez daha tıklatmanın faydası yok.
        """
        self._track_id = track_id
        # Satırdan da Rotalar'dan da açılınca yeni işareti söner.
        self.tracks.note_opened(track_id)
        self.tracks.opened_from = None
        track = self._catalog.track(track_id)
        chapters = track.chapters if track else []
        if len(chapters) == 1 or (track is not None and track.chapter_tabs and chapters):
            self._skipped_modules = True
            self.path.show_chapter(chapters[0].id)
            hedef = self.path
        else:
            self._skipped_modules = False
            self.modules.show_track(track_id)
            hedef = self.modules
        morph_into(self, source, lambda: self.slide_to(hedef, FORWARD))
        self.view_changed.emit()

    def open_module(self, chapter_id: str) -> None:
        # Sekmeli patikada modül değişince (MAT 1 → MAT 2) yön yok, yalnızca geçiş.
        yon = NONE if self.currentWidget() is self.path else FORWARD
        self.path.show_chapter(chapter_id)
        self.slide_to(self.path, yon)
        self.view_changed.emit()

    def show_modules(self) -> None:
        """Ana ekrana döner: sadaktaki "Öğrenme Yolu" buraya gidiyor."""
        self.tracks.refresh()
        self.slide_to(self.tracks, NONE if self.currentWidget() is self.tracks else BACK)
        self.view_changed.emit()

    def back(self) -> None:
        """Bir seviye yukarı; modül listesi atlanmışsa geri de atlıyor."""
        if self.currentWidget() is self.path and not self._skipped_modules:
            self.modules.refresh()
            self.slide_to(self.modules, BACK)
        else:
            self.tracks.refresh()
            self.slide_to(self.tracks, BACK)
        self.view_changed.emit()

    @property
    def showing_path(self) -> bool:
        return self.currentWidget() is self.path

    @property
    def back_goes_to_tracks(self) -> bool:
        """Geri düğmesi patikalara mı dönüyor (modül listesi atlandıysa)?"""
        return self.currentWidget() is self.modules or self._skipped_modules

    @property
    def showing_tracks(self) -> bool:
        return self.currentWidget() is self.tracks

    @property
    def chapter_tabs(self) -> list:
        """Yoldayken başlıkta gösterilecek modül sekmeleri; yoksa boş liste."""
        track = self._catalog.track(self._track_id)
        if track is None or not track.chapter_tabs or not self.showing_path:
            return []
        return list(track.chapters)

    @property
    def track_title(self) -> dict:
        track = self._catalog.track(self._track_id)
        return track.title if track else {}

    @property
    def group_title(self) -> dict:
        """Açık patikanın ana ekrandaki grubu ("Temeller"); grupsuzsa boş."""
        for group in self._catalog.groups:
            if any(track.id == self._track_id for track in group.tracks):
                return group.title
        return {}

    def refresh(self) -> None:
        self.tracks.refresh()
        self.modules.refresh()
        self.path.refresh()

    def set_mode(self, mode: str) -> None:
        self.set_background(PALETTES[mode]["bg"])
        self.tracks.set_mode(mode)
        self.modules.set_mode(mode)
        self.path.set_mode(mode)

    def retranslate(self) -> None:
        self.tracks.retranslate()
        self.modules.retranslate()
        self.path.retranslate()
