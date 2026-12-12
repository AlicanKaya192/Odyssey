"""Sadak: sol alttaki baloncuk ve bütün menü (yeni tasarım taslağı §3).

Baloncuğa basınca yukarı doğru hap düğmeler açılıyor: Yol, Rotalar,
Mülakat, Notlar, Profil; ayraç; Ayarlar, Sürüm notları, Hakkında; ayraç;
araç satırı (zamanlayıcı, başvuru kartım, kısayollar, ara). Bir hapa
tıklamak menüyü kapatmıyor; menünün dışına tıklamak, baloncuk ve Ctrl+J
kapatıyor (Alican 12 Aralık: "bir yere tıklayınca kapansın"). Dışarıdaki
tıklamayı menü açıkken sayfanın üstünü kaplayan görünmez katman (`_Catcher`)
alıyor; tıklanan yer bir düğmeyse o da çalışıyor. Açıkken sayfa yerinde kalıyor; menü
sayfanın üstünde yüzüyor.

Görünüş ve açılış prototiple birebir (Alican 10 Aralık: "beğendiğim şekli
nasılsa öyle kalsın, animasyon da dahil"): her öğe 22 ms arayla, saydamlık
180 ms prototipin çıkış eğrisiyle, konum (10 px aşağıdan, %92 boydan) 240 ms
prototipin yayıyla geliyor. Gecikmeler prototipteki öğe sırasından:
yukarıdan aşağı, araç satırı en son (330 ms; prototipte araç satırıyla
ayracın arasında görünmeyen beş öğe sırayı dolduruyordu).

**Nasıl:** hepsi tek bir katmanda çiziliyor (`_Canvas`, fareyi geçiriyor);
tıklama alanları her hapın tam üstünde duran görünmez düğmeler (`_Hit`).
Böylece hapların arasındaki boşluk ve gölgeler sayfaya gelen tıklamaları
yutmuyor; tur ve açılır paneller de bu düğmelere tutunuyor. Uygulama
düzeyinde olay süzgeci yok (Mac'te sorun çıkarıyordu): yalnız ana pencerenin
iç alanının boyutu izleniyor.
"""

from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QApplication, QWidget

from ..core.language import LanguageManager
from ..resources.icons import icon
from ..resources.theme.motion import EASING
from ..resources.theme.tokens import FONTS, PALETTES
from ..widgets import motion
from ..widgets.effects import shadow_pixmap

# --- ölçüler (prototip, 1280×800'de ölçüldü) ------------------------------
EDGE = 18             # baloncuğun pencerenin sol ve alt kenarına uzaklığı
BUBBLE = 44
LIST_GAP = 10         # menünün altı ile baloncuğun üstü arası
WIDTH = 204
ITEM_HEIGHT = 34
TOOL_HEIGHT = 36
GAP = 4
SEPARATOR_MARGIN = (2, 8)   # ayraç çizgisinin dikey ve yatay payı
RADIUS = 8
PAD_LEFT = 10         # hapın içi: simge, aralık, yazı
ICON = 16
BUBBLE_ICON = 22
ICON_GAP = 10
KEY_PAD = (3, 5)      # kısayol etiketinin iç payı (dikey, yatay)
STROKE = 1.75

# Gölge (prototip `--golge`): 0 12px 32px, üstüne 1 px ince halka.
SHADOW_BLUR = 32
SHADOW_OFFSET = 12
RING = {"dark": (255, 255, 255, 13), "light": (30, 28, 20, 15)}
# Çizim katmanının gölgeler için kenar payı.
CANVAS_PAD = SHADOW_BLUR + SHADOW_OFFSET

# --- hareket (prototip `sadakAc`) ------------------------------------------
STAGGER_MS = 22
FADE_MS = 180         # --t-kisa
MOVE_MS = 240         # --t-taban
HOVER_MS = 120        # --t-mikro
RISE = 10.0
SHRINK = 0.92
TURN = -35.0          # açıkken baloncuktaki simgenin dönüşü
TOOLS_DELAY = 15 * STAGGER_MS

NAV = (
    ("journey", "ui-compass", "quiver.journey", "1"),
    ("roadmap", "ui-route", "quiver.roadmap", "2"),
    ("interview", "ui-briefcase", "quiver.interview", "3"),
    ("notes", "ui-note", "quiver.notes", "4"),
    ("profile", "ui-user", "quiver.profile", "5"),
)
RARE = (
    ("settings", "ui-sliders", "quiver.settings", ","),
    ("releases", "ui-note", "quiver.releases", ""),
    ("about", "ui-info", "quiver.about", ""),
)
TOOLS = (
    ("timer", "ui-timer", "quiver.timer"),
    ("reference", "ui-card", "quiver.reference"),
    ("shortcuts", "ui-keyboard", "quiver.shortcuts"),
    ("search", "ui-search", "quiver.search"),
)


def shortcut_label(key: str) -> str:
    """Kısayol etiketi: prototipte "Ctrl 1"; Mac'te Komut tuşu."""
    return f"⌘{key}" if sys.platform == "darwin" else f"Ctrl {key}"


def _font(px: float, weight: QFont.Weight) -> QFont:
    font = QFont(FONTS["ui"].strip('"'))
    # Yarım piksel (13,5) yalnız nokta cinsinden verilebiliyor: 96 dpi'de 0,75.
    font.setPointSizeF(px * 0.75)
    font.setWeight(weight)
    return font


@dataclass
class _Item:
    """Menünün bir öğesi: hap, ayraç ya da araç satırının düğmesi."""

    key: str
    kind: str              # "pill", "separator", "tool"
    icon: str = ""
    label_key: str = ""
    shortcut: str = ""
    delay: int = 0
    rect: QRectF = field(default_factory=QRectF)
    hover: float = 0.0
    pressed: bool = False


class _Hit(QAbstractButton):
    """Hapın üstündeki görünmez tıklama alanı."""

    def __init__(self, owner: "QuiverMenu", key: str, parent: QWidget) -> None:
        super().__init__(parent)
        self._owner = owner
        self.key = key
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.pressed.connect(lambda: owner._set_pressed(key, True))
        self.released.connect(lambda: owner._set_pressed(key, False))

    def paintEvent(self, event) -> None:  # noqa: N802
        pass

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.size()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self._owner._hover(self.key, True)

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._owner._hover(self.key, False)


class _Catcher(QWidget):
    """Menü açıkken sayfayı kaplayan görünmez katman: tıklanınca menü kapanır."""

    def __init__(self, owner: "QuiverMenu", parent: QWidget) -> None:
        super().__init__(parent)
        self._owner = owner
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.hide()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        """Menüyü kapatır; tıklanan yer bir düğmeyse o da çalışır (popover gibi)."""
        self._owner.set_open(False)
        event.accept()
        hedef = QApplication.widgetAt(event.globalPosition().toPoint())
        if isinstance(hedef, QAbstractButton) and hedef is not self._owner.bubble:
            hedef.click()


class _Canvas(QWidget):
    """Bütün sadağı çizen, fareyi geçiren katman."""

    def __init__(self, owner: "QuiverMenu", parent: QWidget) -> None:
        super().__init__(parent)
        self._owner = owner
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.translate(-self.x(), -self.y())
        self._owner._paint(painter)
        painter.end()


class QuiverMenu(QObject):
    """Sadak; ana pencerenin iç alanının (`host`) sol altında yüzer."""

    # Ekran ya da pencere: journey, roadmap, interview, notes, profile,
    # settings, releases, about.
    navigate = Signal(str)
    # Araç: timer, reference, shortcuts, search.
    tool = Signal(str)
    # Baloncuk ya da Ctrl+J ile açıldı / kapandı.
    toggled = Signal(bool)

    def __init__(self, language: LanguageManager, host: QWidget) -> None:
        super().__init__(host)
        self._language = language
        self._host = host
        self._mode = "dark"
        self._open = False
        self._current = ""
        self._dots: set[str] = set()
        self._suppressed = False
        # Animasyonun başladığı an (ms) ve yönü; `_clock` ilerleyen zaman.
        self._clock = 0.0
        self._opening = False
        self._turn = 0.0
        self._turn_from = 0.0
        self._bubble_hover = 0.0
        self._icons: dict[tuple[str, str, int], QPixmap] = {}

        self._items = self._build_items()
        self._catcher = _Catcher(self, host)
        self._canvas = _Canvas(self, host)
        self._hits: dict[str, _Hit] = {}
        for item in self._items:
            if item.kind == "separator":
                continue
            hit = _Hit(self, item.key, host)
            hit.clicked.connect(lambda _=False, k=item.key: self._activate(k))
            hit.hide()
            self._hits[item.key] = hit
        self.bubble = _Hit(self, "bubble", host)
        self.bubble.clicked.connect(self.toggle)

        self._ticker = QTimer(self)
        self._ticker.setInterval(16)
        self._ticker.setTimerType(Qt.TimerType.PreciseTimer)
        self._ticker.timeout.connect(self._tick)
        self._started_at = 0.0

        host.installEventFilter(self)
        self.retranslate()
        self._place()

    # --- kurulum -----------------------------------------------------------

    def _build_items(self) -> list[_Item]:
        """Yukarıdan aşağı öğeler ve prototipteki açılış gecikmeleri."""
        items: list[_Item] = []
        sira = 0

        def ekle(item: _Item) -> None:
            nonlocal sira
            item.delay = sira * STAGGER_MS
            items.append(item)
            sira += 1

        for key, ikon, metin, kisa in NAV:
            ekle(_Item(key, "pill", ikon, metin, shortcut_label(kisa)))
        ekle(_Item("sep-nav", "separator"))
        for key, ikon, metin, kisa in RARE:
            ekle(_Item(key, "pill", ikon, metin, shortcut_label(kisa) if kisa else ""))
        ekle(_Item("sep-rare", "separator"))
        for key, ikon, metin in TOOLS:
            items.append(_Item(key, "tool", ikon, metin, delay=TOOLS_DELAY))
        return items

    def _place(self) -> None:
        """Öğeleri pencerenin sol altına, aşağıdan yukarı yerleştirir."""
        h = self._host.height()
        bubble = QRect(EDGE, h - EDGE - BUBBLE, BUBBLE, BUBBLE)
        self.bubble.setGeometry(bubble)

        alt = bubble.top() - LIST_GAP
        araclar = [i for i in self._items if i.kind == "tool"]
        genislik = (WIDTH - GAP * (len(araclar) - 1)) / len(araclar)
        for n, item in enumerate(araclar):
            item.rect = QRectF(EDGE + n * (genislik + GAP), alt - TOOL_HEIGHT, genislik, TOOL_HEIGHT)
        y = alt - TOOL_HEIGHT
        for item in reversed([i for i in self._items if i.kind != "tool"]):
            if item.kind == "separator":
                dikey, yatay = SEPARATOR_MARGIN
                cizgi = y - GAP - dikey - 1
                item.rect = QRectF(EDGE + yatay, cizgi, WIDTH - 2 * yatay, 1)
                y = cizgi - dikey
            else:
                y -= GAP + ITEM_HEIGHT
                item.rect = QRectF(EDGE, y, WIDTH, ITEM_HEIGHT)

        for item in self._items:
            hit = self._hits.get(item.key)
            if hit is not None:
                hit.setGeometry(item.rect.toRect())
        self._catcher.setGeometry(self._host.rect())
        ust = min(i.rect.top() for i in self._items)
        self._canvas.setGeometry(
            QRect(0, int(ust) - CANVAS_PAD, EDGE + WIDTH + CANVAS_PAD,
                  h - int(ust) + CANVAS_PAD)
        )
        self.raise_()

    def raise_(self) -> None:
        """Sadağı sayfanın ve geçiş katmanlarının üstüne çıkarır."""
        self._catcher.raise_()
        self._canvas.raise_()
        for hit in self._hits.values():
            hit.raise_()
        self.bubble.raise_()

    def eventFilter(self, watched, event) -> bool:  # noqa: N802
        if watched is self._host and event.type() == QEvent.Type.Resize:
            self._place()
        return False

    # --- durum -------------------------------------------------------------

    @property
    def is_open(self) -> bool:
        return self._open

    def side_area(self) -> QRect:
        """Yanında panel açılacak alan (`host`'un koordinatında): açıksa menü, değilse baloncuk."""
        if not self._open:
            return self.bubble.geometry()
        ust = min(i.rect.top() for i in self._items)
        alt = max(i.rect.bottom() for i in self._items)
        return QRect(EDGE, int(ust), WIDTH, int(alt - ust))

    def widget_for(self, key: str) -> QWidget | None:
        """Bir hapın tıklama alanı (tur ve açılır paneller buna tutunuyor)."""
        return self.bubble if key == "bubble" else self._hits.get(key)

    def toggle(self) -> None:
        self.set_open(not self._open)

    def set_open(self, value: bool, animate: bool = True) -> None:
        if value == self._open and not self._ticker.isActive():
            return
        self._open = value
        self._opening = value
        for hit in self._hits.values():
            hit.setVisible(value and not self._suppressed)
        self._catcher.setVisible(value and not self._suppressed)
        self.bubble.setToolTip(self._language.t("quiver.bubble"))
        self.raise_()
        if animate and motion.enabled():
            self._clock = 0.0
            self._started_at = self._now()
            self._turn_from = self._turn
            self._ticker.start()
        else:
            self._ticker.stop()
            self._clock = self._total()
            self._turn = TURN if value else 0.0
        self._canvas.update()
        self.toggled.emit(value)

    def set_current(self, key: str) -> None:
        """İşaretli hap (bulunulan ekran); ekran menüde yoksa hiçbiri."""
        if key != self._current:
            self._current = key
            self._canvas.update()

    def set_notification(self, key: str, on: bool) -> None:
        """Hapta (kapalıyken baloncukta) küçük nokta: okunmamış sürüm notu."""
        (self._dots.add if on else self._dots.discard)(key)
        self._canvas.update()

    def set_suppressed(self, hidden: bool) -> None:
        """Odak kipi: sadak tamamen gizlenir, durumu korunur."""
        self._suppressed = hidden
        self._catcher.setVisible(self._open and not hidden)
        self._canvas.setVisible(not hidden)
        self.bubble.setVisible(not hidden)
        for hit in self._hits.values():
            hit.setVisible(self._open and not hidden)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._icons.clear()
        self._canvas.update()

    def retranslate(self) -> None:
        t = self._language.t
        for item in self._items:
            hit = self._hits.get(item.key)
            if hit is None:
                continue
            ad = t(item.label_key)
            hit.setAccessibleName(ad)
            if item.kind == "tool":
                hit.setToolTip(ad)
        self.bubble.setAccessibleName(t("quiver.bubble"))
        self.bubble.setToolTip(t("quiver.bubble"))
        self._canvas.update()

    # --- etkileşim ---------------------------------------------------------

    def _activate(self, key: str) -> None:
        if key in {k for k, *_ in TOOLS}:
            self.tool.emit(key)
        else:
            self.navigate.emit(key)

    def _item(self, key: str) -> _Item | None:
        return next((i for i in self._items if i.key == key), None)

    def _hover(self, key: str, on: bool) -> None:
        hedef = 1.0 if on else 0.0
        if key == "bubble":
            motion.animate(self, "bubble-hover", self._bubble_hover, hedef,
                           self._set_bubble_hover, HOVER_MS, "linear")
            return
        item = self._item(key)
        if item is None:
            return

        def ayarla(v: float, it: _Item = item) -> None:
            it.hover = v
            self._canvas.update()

        motion.animate(self, f"hover-{key}", item.hover, hedef, ayarla, HOVER_MS, "linear")

    def _set_bubble_hover(self, v: float) -> None:
        self._bubble_hover = v
        self._canvas.update()

    def _set_pressed(self, key: str, on: bool) -> None:
        item = self._item(key)
        if item is not None:
            item.pressed = on
            self._canvas.update()

    # --- zaman -------------------------------------------------------------

    @staticmethod
    def _now() -> float:
        return time.monotonic() * 1000

    def _total(self) -> float:
        return (TOOLS_DELAY if self._opening else 0) + MOVE_MS

    def _tick(self) -> None:
        self._clock = self._now() - self._started_at
        k = min(1.0, self._clock / MOVE_MS)
        hedef = TURN if self._opening else 0.0
        self._turn = self._turn_from + (hedef - self._turn_from) * EASING["settle"](k)
        if self._clock >= self._total():
            self._clock = self._total()
            self._turn = hedef
            self._ticker.stop()
        self._canvas.update()

    def _phase(self, delay: int, duration: int, curve: str) -> float:
        """Öğenin açıklık oranı (0 kapalı, 1 açık), eğriden geçmiş."""
        bas = delay if self._opening else 0
        k = (self._clock - bas) / duration
        k = max(0.0, min(1.0, k))
        v = EASING[curve](k)
        return v if self._opening else 1.0 - v

    # --- çizim -------------------------------------------------------------

    def _pixmap(self, name: str, color: str, size: int) -> QPixmap:
        anahtar = (name, color, size)
        if anahtar not in self._icons:
            self._icons[anahtar] = icon(name, color, size, stroke=STROKE).pixmap(size, size)
        return self._icons[anahtar]

    def _paint(self, p: QPainter) -> None:
        pal = PALETTES.get(self._mode, PALETTES["dark"])
        if self._open or self._ticker.isActive():
            # Prototipte alttaki öğeler önce boyanıyor (DOM sırası): üstteki
            # hapın gölgesi alttakinin üstüne düşüyor, ayraçlar görünür kalıyor.
            for item in reversed(self._items):
                self._paint_item(p, item, pal)
        self._paint_bubble(p, pal)

    def _shadow(self, p: QPainter, rect: QRectF, radius: float) -> None:
        pal = PALETTES.get(self._mode, PALETTES["dark"])
        oran = p.device().devicePixelRatioF() if p.device() else 1.0
        golge = shadow_pixmap(round(rect.width()), round(rect.height()), radius, SHADOW_BLUR,
                               tuple(pal["shadow"]), oran)
        p.drawPixmap(QPointF(rect.left() - SHADOW_BLUR, rect.top() - SHADOW_BLUR + SHADOW_OFFSET), golge)
        halka = QColor(*RING.get(self._mode, RING["dark"]))
        p.setPen(QPen(halka, 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(-0.5, -0.5, 0.5, 0.5), radius + 0.5, radius + 0.5)

    def _paint_item(self, p: QPainter, item: _Item, pal: dict) -> None:
        if item.kind == "separator":
            # Prototipte ayracın geçişi yok: açılınca hemen, kapanınca hemen.
            if self._open:
                p.fillRect(item.rect, QColor(pal["border"]))
            return

        if item.kind == "tool":
            # Araç satırı bir bütün olarak geliyor (saydamlık CSS `ease`, konum
            # yay); kapanırken düğmeler kendi geçişleriyle de sönüyor.
            satir = self._phase(item.delay, FADE_MS, "ease")
            yukselme = RISE * (1 - self._phase(item.delay, MOVE_MS, "settle"))
            saydam, olcek = satir, 1.0
            if not self._opening:
                saydam *= self._phase(0, FADE_MS, "soft_out")
                olcek = SHRINK + (1 - SHRINK) * self._phase(0, MOVE_MS, "settle")
        else:
            saydam = self._phase(item.delay, FADE_MS, "soft_out")
            hareket = self._phase(item.delay, MOVE_MS, "settle")
            yukselme = RISE * (1 - hareket)
            olcek = SHRINK + (1 - SHRINK) * hareket
        if saydam <= 0.001:
            return
        if item.kind == "tool" and item.pressed:
            olcek *= 0.97

        rect = item.rect
        p.save()
        p.setOpacity(saydam)
        # Dönüşümün merkezi hapın sol ortası (`transform-origin: left center`).
        p.translate(rect.left(), rect.center().y() + yukselme)
        p.scale(olcek, olcek)
        p.translate(-rect.left(), -rect.center().y())

        secili = item.key == self._current
        self._shadow(p, rect, RADIUS)
        zemin = QColor(pal["accent_soft"] if secili else pal["surface"])
        if not secili and item.hover > 0:
            zemin = _blend(QColor(pal["surface"]), QColor(pal["surface_alt"]), item.hover)
        p.setBrush(zemin)
        p.setPen(QPen(QColor(pal["accent_mark"] if secili else pal["border_strong"]), 1))
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), RADIUS, RADIUS)

        renk = pal["accent_text"] if secili else pal["text_muted"]
        if item.kind == "tool":
            pix = self._pixmap(item.icon, renk, ICON)
            p.drawPixmap(QPointF(rect.center().x() - ICON / 2, rect.center().y() - ICON / 2), pix)
            p.restore()
            return

        x = rect.left() + 1 + PAD_LEFT
        p.drawPixmap(QPointF(x, rect.center().y() - ICON / 2), self._pixmap(item.icon, renk, ICON))
        x += ICON + ICON_GAP
        p.setFont(_font(13.5, QFont.Weight.Normal))
        p.setPen(QColor(pal["text"]))
        metin = self._language.t(item.label_key)
        p.drawText(QRectF(x, rect.top(), rect.right() - x, rect.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, metin)
        if item.shortcut:
            self._paint_key(p, item.shortcut, rect, pal)
        elif item.key in self._dots:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(pal["accent"]))
            p.drawEllipse(QPointF(rect.right() - 1 - PAD_LEFT - 4, rect.center().y()), 3.75, 3.75)
        p.restore()

    def _paint_key(self, p: QPainter, text: str, rect: QRectF, pal: dict) -> None:
        """Kısayol etiketi (prototip `.kap`): 11 px, alt kenarı 2 px."""
        font = _font(11, QFont.Weight.DemiBold)
        olcu = QFontMetricsF(font)
        dikey, yatay = KEY_PAD
        w = olcu.horizontalAdvance(text) + 2 * yatay + 2
        h = 11 + 2 * dikey + 3
        kutu = QRectF(rect.right() - 1 - PAD_LEFT - w, rect.center().y() - h / 2, w, h)
        cizgi = QColor(pal["border_strong"])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(cizgi)
        p.drawRoundedRect(kutu, 4, 4)
        p.setBrush(QColor(pal["surface"]))
        p.drawRoundedRect(kutu.adjusted(1, 1, -1, -2), 3, 3)
        p.setFont(font)
        p.setPen(QColor(pal["text_muted"]))
        p.drawText(kutu.adjusted(0, 0, 0, -1), Qt.AlignmentFlag.AlignCenter, text)

    def _paint_bubble(self, p: QPainter, pal: dict) -> None:
        rect = QRectF(self.bubble.geometry())
        self._shadow(p, rect, BUBBLE / 2)
        zemin = _blend(QColor(pal["surface_alt"]), QColor(pal["surface_3"]), self._bubble_hover)
        p.setBrush(zemin)
        p.setPen(QPen(QColor(pal["border_strong"]), 1))
        p.drawEllipse(rect.adjusted(0.5, 0.5, -0.5, -0.5))
        p.save()
        p.translate(rect.center())
        p.rotate(self._turn)
        pix = self._pixmap("ui-quiver", pal["text"], BUBBLE_ICON)
        p.drawPixmap(QPointF(-BUBBLE_ICON / 2, -BUBBLE_ICON / 2), pix)
        p.restore()
        if self._dots and not self._open:
            p.setPen(QPen(QColor(pal["bg"]), 2))
            p.setBrush(QColor(pal["accent"]))
            p.drawEllipse(QPointF(rect.right() - 7, rect.top() + 7), 4.5, 4.5)


def _blend(a: QColor, b: QColor, k: float) -> QColor:
    k = max(0.0, min(1.0, k))
    return QColor(
        round(a.red() + (b.red() - a.red()) * k),
        round(a.green() + (b.green() - a.green()) * k),
        round(a.blue() + (b.blue() - a.blue()) * k),
    )
