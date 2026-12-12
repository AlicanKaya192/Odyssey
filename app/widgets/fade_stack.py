"""Geçişli sayfa yığını (ui-taslak.md A3).

`QStackedWidget` sayfayı anında değiştiriyor. Bu sınıf aynı işi bir geçişle
yapıyor: eski sayfa söner, yeni sayfa `page` kadar aşağıdan (ya da ileri
gidişte sağdan, geri dönüşte soldan) yay eğrisiyle gelir.

**Nasıl:** sayfalar yerinden oynatılmıyor (yerleşim her an geri yazabilir).
Eski ve yeni sayfanın görüntüsü (`grab`) yığının üstündeki bir katmanda
çiziliyor; gerçek yeni sayfa altta zaten gösteriliyor. Katman fareyi
geçirdiği için geçiş sürerken tıklamalar yeni sayfaya ulaşıyor. Bitince
katman kalkıyor.

Animasyonlar kapalıysa (`motion.enabled()`) sayfa anında değişiyor.

**Tarayıcı içeren sayfanın görüntüsü alınmıyor.** Ders, not, rota gibi
belgeler `QWebEngineView`; yeni gösterilen böyle bir sayfanın `grab`'i o anda
henüz çizilmemiş ya da yarım çıkıyor ve geçişin ilk karelerinde eski ile yeni
sayfanın parçaları karışık görünüyordu (ölçüldü). O durumda katman yeni
sayfayı çizmiyor: gerçek sayfanın üstünde zemin renginde bir örtü söner
(`reveal`), eski sayfanın görüntüsü de hızla kaybolur.

Sekme içi geçişte (`subtle`) eski sekme hemen kalkıyor, yenisi belirir
(prototip: `panes.innerHTML = ''` ve `pgIn`).

**Başlık şeridi yerinde duruyor** (yeni prototip: `#ust` sabit, yalnız
`#sahne` değişiyor). Yeni sayfanın en üstünde bir `header` varsa örtü onun
altından başlıyor ve yalnız başlığın altındaki parçalar kayıyor; başlığın
yazısı anında değişiyor. Önce bütün ekran, başlıkla birlikte kararıp
beliriyordu (12 Aralık, Alican: "geçiş taslaktaki gibi değil").
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap, QRegion
from PySide6.QtWidgets import QStackedWidget, QWidget

import sys

from ..resources.theme.motion import DISTANCE, DURATION, TRANSITION, in_cubic, out_cubic, soft_out, spring
from . import motion

NONE, FORWARD, BACK = "none", "forward", "back"


class _Overlay(QWidget):
    """Geçiş boyunca eski ve yeni sayfanın görüntüsünü çizen katman."""

    def __init__(self, parent: QWidget, old: QPixmap, new: QPixmap | None, direction: str,
                 background: QColor, total_ms: int, fade_ms: int) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.reset(old, new, direction, background, total_ms, fade_ms)

    def reset(self, old: QPixmap, new: QPixmap | None, direction: str,
              background: QColor, total_ms: int, fade_ms: int) -> None:
        """Katmanı yeni bir geçiş için kurar.

        Katman her geçişte **yeniden kullanılıyor**: yeni bir widget ilk kez
        gösterilirken uygulamanın stil dosyasıyla eşleştiriliyor ve bu tek
        başına 43 ms sürüyordu (sınavda sonraki soruya geçerken takılma).
        """
        # `new` yoksa örtü kipi: altta gerçek yeni sayfa, üstünde sönen zemin.
        self._old, self._new, self._dir = old, new, direction
        self._bg = background
        # Örtünün başladığı yükseklik (başlık şeridinin altı); `slide_to` veriyor.
        self._top = 0
        self._t = 0.0
        self._fade_part = fade_ms / max(1, total_ms)
        # Kayma mesafesi ve eğrisi; `slide_to` yeni tasarımın değerlerini veriyor.
        self._dist = float(DISTANCE["depth"] if direction in (FORWARD, BACK) else DISTANCE["page"])
        self._curve = spring
        self.setGeometry(self.parentWidget().rect())
        # Zemin doluysa katman opak: Qt altındaki sayfayı her karede yeniden
        # çizmiyor. Önce çiziyordu; kare başına 10 ms katman + 11–24 ms sayfa
        # ile geçişler takılıyordu (ölçüldü).
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent,
                          background.alpha() == 255 and new is not None)

    def set_t(self, t: float) -> None:
        self._t = t
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt adlandırması)
        p = QPainter(self)
        if self._new is None:
            self._paint_reveal(p)
            p.end()
            return
        if self._bg.alpha():
            p.fillRect(self.rect(), self._bg)
        t = self._t
        eski = 1.0 - in_cubic(min(1.0, t / self._fade_part)) if self._fade_part > 0 else 0.0
        if eski > 0:
            p.setOpacity(eski)
            p.drawPixmap(QPointF(0, 0), self._old)
        k = self._curve(t)
        if self._dir == FORWARD:
            ofs = QPointF(self._dist * (1 - k), 0)
        elif self._dir == BACK:
            ofs = QPointF(-self._dist * (1 - k), 0)
        elif self._dir == "fade":
            ofs = QPointF(0, 0)
        else:
            ofs = QPointF(0, self._dist * (1 - k))
        p.setOpacity(k if self._curve is soft_out else out_cubic(min(1.0, t * 1.6)))
        p.drawPixmap(ofs, self._new)
        p.end()

    def _paint_reveal(self, p: QPainter) -> None:
        """Örtü kipi: zemin renginde örtü söner, eski görüntü önce kaybolur."""
        t = self._t
        ortu = QColor(self._bg if self._bg.alpha() else QColor(0, 0, 0, 0))
        if ortu.alpha():
            # Prototip: sekmede `pgIn` 180 ms out, ekranda `pgFwd` 420 ms yay;
            # saydamlık da aynı eğriyle.
            k = min(1.0, self._curve(t))
            ortu.setAlphaF(max(0.0, 1.0 - k))
            p.fillRect(self.rect(), ortu)
        eski = 1.0 - in_cubic(min(1.0, t / self._fade_part)) if self._fade_part > 0 else 0.0
        if eski > 0 and not self._old.isNull():
            p.setOpacity(eski)
            kay = {FORWARD: -1, BACK: 1}.get(self._dir, 0) * self._dist * 0.5 * out_cubic(t)
            p.drawPixmap(QPointF(kay, -self._top), self._old)


def grab_clear(widget: QWidget) -> QPixmap:
    """Widget'ın görüntüsü, zemini saydam.

    `grab()` kendi zemini olmayan widget'ın arkasını pencere rengiyle
    dolduruyor; kartın üstünde koyu bir dikdörtgen olarak görünüyordu
    (rozet sayfası).
    """
    oran = widget.devicePixelRatioF()
    pix = QPixmap(max(1, round(widget.width() * oran)), max(1, round(widget.height() * oran)))
    pix.setDevicePixelRatio(oran)
    pix.fill(Qt.GlobalColor.transparent)
    widget.render(pix, QPoint(), QRegion(), QWidget.RenderFlag.DrawChildren)
    return pix


def play_swap(widget: QWidget, old: QPixmap, direction: str = NONE, background: str | None = None) -> None:
    """Bir widget'ın içeriği değişti: eski görüntü söner, yenisi kayarak gelir.

    Sayfalı ızgaralar (rozet duvarı) için; yığın değil, aynı widget yeniden
    dolduruluyor. Katman **opak** (kartın rengi): saydamken altındaki gerçek
    yeni sayfa da görünüyor, eski ve kayan yeni görüntüyle üst üste
    biniyordu.
    """
    if not motion.enabled() or not widget.isVisible():
        return
    from .effects import theme_palette

    yeni = grab_clear(widget)
    zemin = QColor(background or theme_palette()["surface"])
    katman = getattr(widget, "_swap_overlay", None)
    if katman is None:
        katman = _Overlay(widget, old, yeni, direction, zemin, DURATION["spring"], 0)
        widget._swap_overlay = katman
    else:
        motion.stop(katman, "t")
        katman.reset(old, yeni, direction, zemin, DURATION["spring"], 0)
    katman.show()
    katman.raise_()
    motion.animate(katman, "t", 0.0, 1.0, katman.set_t, DURATION["spring"], "linear",
                   on_done=katman.hide)


def after_reveal(widget: QWidget, fn) -> None:
    """`fn`'i, `widget` bekleyen bir geçişin içindeyse geçiş başlarken, değilse hemen çağırır.

    Geçiş belge hazır olana kadar eski ekranın görüntüsünü gösteriyor
    (`slide_to(wait=...)`). Ekranın giriş animasyonları (başlık, sıralı
    satırlar, boş durum simgesi) o sırada başlarsa görünmeden bitiyordu.
    """
    ata = widget.parentWidget()
    while ata is not None:
        if isinstance(ata, FadeStack) and ata._holding is not None and (  # noqa: SLF001
                ata._holding is widget or ata._holding.isAncestorOf(widget)):  # noqa: SLF001
            ata._held_calls.append(fn)  # noqa: SLF001
            return
        ata = ata.parentWidget()
    fn()


class FadeStack(QStackedWidget):
    """`slide_to` ile geçişli sayfa değiştiren yığın."""

    # Geçiş kurulurken doğru: o sırada gösterilen ekranlar (başlık gibi)
    # kendi giriş animasyonlarını oynatmasın. Geçiş katmanı ekranın
    # görüntüsünü alıyor; ekranın içinde ayrıca bir şey hareket ederse
    # katman kalkınca o parça yerinden sıçrıyordu (Notlarım başlığı).
    transitioning = False

    def __init__(self, parent: QWidget | None = None, subtle: bool = False,
                 drop_old: bool = False) -> None:
        super().__init__(parent)
        # `drop_old`: eski sayfa hemen kalkıyor, yenisi kayarak geliyor
        # (sınav sorusu, prototip `.qbody.in`).
        self._drop_old = drop_old
        # `subtle`: sekme içi geçiş — kayma yok, yalnızca kısa bir çapraz sönme.
        self._subtle = subtle
        self._overlay: _Overlay | None = None
        self._spare: _Overlay | None = None
        # Canlı geçişte kaydırılan parçalar ve yerleşimdeki yerleri.
        self._moved: list = []
        # Bekleyen geçişin sayfası ve başlarken çağrılacaklar (`after_reveal`).
        self._holding: QWidget | None = None
        self._held_calls: list = []
        # Zemin verilmemişse katman saydam: yığının arkasındaki kart (sınav,
        # ayarlar) görünür. Önce koyu varsayılan renkti ve kartın üstünde
        # siyah kutu olarak görünüyordu.
        self._background = QColor(0, 0, 0, 0)

    def set_background(self, color: str) -> None:
        """Katmanın zemini (tema değişince çağrılır)."""
        self._background = QColor(color)

    @staticmethod
    def _below_header(widget: QWidget) -> tuple[int, list[QWidget]]:
        """Sabit kalan başlığın altı ve geçişte kayacak parçalar.

        Sayfanın `header`'ı yoksa başlık yok sayılıyor: bütün sayfa kayıyor.
        """
        baslik = getattr(widget, "header", None)
        if baslik is None or not baslik.isVisibleTo(widget) or baslik.parentWidget() is not widget:
            return 0, [widget]
        ust = baslik.geometry().bottom() + 1
        parcalar = [c for c in widget.findChildren(QWidget, options=Qt.FindChildOption.FindDirectChildrenOnly)
                    if c is not baslik and c.isVisibleTo(widget) and not c.isWindow()]
        return ust, parcalar

    @staticmethod
    def _has_web(widget: QWidget) -> bool:
        # Tarayıcı bileşeni burada içe aktarılmıyor: açılışta 203 MB'lık
        # DLL'i yüklüyordu (15 Ekim). Henüz yüklenmediyse hiçbir sayfada
        # belge alanı yok demektir.
        module = sys.modules.get("PySide6.QtWebEngineWidgets")
        if module is None:
            return False
        QWebEngineView = module.QWebEngineView  # noqa: N806 (Qt sınıf adı)
        if isinstance(widget, QWebEngineView):
            return True
        return any(v.isVisibleTo(widget) for v in widget.findChildren(QWebEngineView))

    def slide_to(self, widget: QWidget, direction: str = NONE, wait=None) -> None:
        """Sayfayı geçişle değiştirir.

        `wait`: verilirse geçiş hemen başlamıyor; eski ekranın görüntüsü
        yeni sayfanın üstünde donuk duruyor, `wait(basla)` hazır olunca
        `basla()`'yı çağırıyor. Tarayıcı içeren sayfa gizliyken yavaş
        yükleniyor (476 ms, görünürken 48 ms; ölçüldü); sayfa görünür
        yapılıp donuk görüntünün altında yükleniyor, içerik hazır olunca
        kayarak giriyor.
        """
        eski = self.currentWidget()
        if widget is eski or eski is None or not self.isVisible() or not motion.enabled():
            self._drop_overlay()
            self.setCurrentWidget(widget)
            return

        # Opak zeminli yığında (ana ekranlar, bölüm sekmeleri) yeni sayfa
        # **canlı** giriyor: görüntüsü alınmıyor, örtünün altından beliriyor.
        # Görüntü alınınca sayfanın kendi giriş animasyonları (kartların
        # sırayla gelmesi, boş durum simgesi, yol düğümleri) katmanın altında
        # boşa oynuyor, katman kalkınca sıçrıyordu. Tarayıcı içeren sayfanın
        # görüntüsü zaten yarım çıkıyordu. Kartın içindeki yığınlar (sınav)
        # görüntüyle kayıyor.
        ortu = self._background.alpha() == 255 and not self._drop_old
        # Canlı geçişte eski ekranın görüntüsü alınmıyor: örtü ilk karede zemin
        # renginde tam kapalı. Görüntü almak (karşılama kartı, gölgeler) tek
        # başına 60–86 ms sürüyordu; patikaya tıklayınca takılma buydu.
        eski_goruntu = QPixmap() if ortu and wait is None else grab_clear(eski)
        self._drop_overlay()
        FadeStack.transitioning = not ortu
        if wait is not None:
            self._release_held()
            self._holding = widget
        try:
            self.setCurrentWidget(widget)
        finally:
            FadeStack.transitioning = False
        # Yeni sayfa ilk kez görünüyorsa yerleşimi şimdi kurulsun ki görüntüsü doğru çıksın.
        if widget.layout() is not None:
            widget.layout().activate()
        yeni_goruntu = None if ortu else grab_clear(widget)

        # Yeni tasarım (prototip): eski sayfa hemen kalkıyor, yenisi prototipin
        # çıkış eğrisiyle geliyor. Ekranlar arası 6 px aşağıdan, derine inip
        # çıkarken 28 px yandan, sekmede sekmenin yönünde 10 px yandan.
        egri = soft_out
        if self._subtle:
            toplam, mesafe = TRANSITION["tab"]
            sonme = 0
        elif self._drop_old:
            # Sınav sorusu: eski davranış (Aşama 3'te sınavla birlikte).
            toplam, sonme, egri = DURATION["spring"], 0, spring
            mesafe = DISTANCE["depth"] if direction in (FORWARD, BACK) else DISTANCE["page"]
        else:
            toplam, mesafe = TRANSITION["axis" if direction in (FORWARD, BACK) else "screen"]
            sonme = 0
        zemin = self._background
        if not zemin.alpha() and yeni_goruntu is not None:
            from .effects import theme_palette

            zemin = QColor(theme_palette()["surface"])
        yon = direction
        if self._spare is None:
            self._spare = _Overlay(self, eski_goruntu, yeni_goruntu, yon, zemin, toplam, sonme)
        else:
            self._spare.reset(eski_goruntu, yeni_goruntu, yon, zemin, toplam, sonme)
        katman = self._spare
        katman._dist, katman._curve = float(mesafe), egri  # noqa: SLF001
        if self._subtle and direction == NONE:
            katman._dir = "fade"  # noqa: SLF001 — yönsüz sekme: yalnız belirme
        ust, parcalar = self._below_header(widget) if ortu else (0, [widget])
        if ust:
            katman._top = ust  # noqa: SLF001
            katman.setGeometry(self.rect().adjusted(0, ust, 0, 0))
        katman.show()
        katman.raise_()
        self._overlay = katman

        # Canlı geçişte gerçek sayfa kayıyor (görüntüsü değil): ileri
        # giderken 24 px sağdan, geri dönerken soldan (`pgFwd`/`pgBack`),
        # sekmede ve yönsüz geçişte 16 px aşağıdan (`pgIn`). Yerleşim
        # sayfayı araya girip yerine koyarsa bir sonraki kare yeniden taşıyor.
        dx = dy = 0
        if ortu:
            if katman._dir == FORWARD:  # noqa: SLF001
                dx = mesafe
            elif katman._dir == BACK:  # noqa: SLF001
                dx = -mesafe
            elif katman._dir != "fade":  # noqa: SLF001
                dy = mesafe

        # Kayan parçaların yerleşimdeki yeri; her karede ona göre taşınıyor.
        # Geçiş yarıda kesilirse `_finish` onları yerine koyuyor.
        yerler = [(p, p.pos()) for p in parcalar]
        self._moved = yerler if (dx or dy) else []

        def ilerle(t: float, k=katman) -> None:
            k.set_t(t)
            if dx or dy:
                e = egri(t)
                for parca, yer in yerler:
                    parca.move(yer.x() + round(dx * (1 - e)), yer.y() + round(dy * (1 - e)))

        def bitti(k=katman) -> None:
            self._finish(k)

        ilerle(0.0)

        def basla(k=katman) -> None:
            if self._overlay is not k:
                self._release_held()
                return
            motion.animate(k, "t", 0.0, 1.0, ilerle, toplam, "linear", on_done=bitti)
            self._release_held()

        if wait is None:
            basla()
        else:
            wait(basla)

    def _release_held(self) -> None:
        cagrilar, self._held_calls = self._held_calls, []
        self._holding = None
        for fn in cagrilar:
            try:
                fn()
            except RuntimeError:
                pass  # widget bu arada silinmiş

    def _finish(self, katman: _Overlay) -> None:
        if self._overlay is katman:
            self._overlay = None
            for parca, yer in self._moved:
                parca.move(yer)
            self._moved = []
        katman.hide()
        # Görüntüler bırakılıyor; katman bir sonraki geçişte yeniden kullanılır.
        katman._old = katman._new = None  # noqa: SLF001

    def _drop_overlay(self) -> None:
        if self._overlay is not None:
            motion.stop(self._overlay, "t")
            self._finish(self._overlay)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # Pencere geçiş sırasında boyut değiştirirse eski görüntü artık uymuyor.
        self._drop_overlay()


class _Morph(QWidget):
    """Kap dönüşümü (prototip `.kap-dones`): kartın kutusu sayfaya büyür.

    Kutu kartın yerinden başlıyor, 320 ms'de bütün alanı kaplıyor; köşesi
    düzleşiyor, rengi yüzeyden sayfa zeminine dönüyor. 300 ms'de sayfa
    değişiyor (`then`), kutu 160 ms'de sönüp kalkıyor.
    """

    def __init__(self, host: QWidget, start: QRectF) -> None:
        super().__init__(host)
        from .effects import theme_palette

        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setGeometry(host.rect())
        pal = theme_palette()
        self._start = start
        self._surface, self._bg, self._line = QColor(pal["surface"]), QColor(pal["bg"]), QColor(pal["border"])
        self._k = 0.0
        self._fade = 1.0

    def set_k(self, k: float) -> None:
        self._k = k
        self.update()

    def set_fade(self, v: float) -> None:
        self._fade = v
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        k, a, b = self._k, self._start, QRectF(self.rect())
        rect = QRectF(a.left() + (b.left() - a.left()) * k, a.top() + (b.top() - a.top()) * k,
                      a.width() + (b.width() - a.width()) * k, a.height() + (b.height() - a.height()) * k)
        renk = QColor(
            round(self._surface.red() + (self._bg.red() - self._surface.red()) * k),
            round(self._surface.green() + (self._bg.green() - self._surface.green()) * k),
            round(self._surface.blue() + (self._bg.blue() - self._surface.blue()) * k),
        )
        kose = 12 * (1 - k)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._fade)
        p.setBrush(renk)
        p.setPen(QPen(self._line, 1))
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), kose, kose)
        p.end()


def morph_into(host: QWidget, source: QWidget | None, then) -> None:
    """Tıklanan kart (`source`) `host`'u kaplayacak kadar büyür, sonra `then()`.

    Animasyonlar kapalıysa ya da kart görünmüyorsa `then()` hemen çağrılır.
    """
    from ..resources.theme.motion import MORPH_FADE_MS, MORPH_SWITCH_MS

    if source is None or not motion.enabled() or not source.isVisible() or not host.isVisible():
        then()
        return
    sol_ust = source.mapTo(host, QPoint(0, 0))
    kutu = _Morph(host, QRectF(sol_ust.x(), sol_ust.y(), source.width(), source.height()))
    kutu.show()
    kutu.raise_()
    sure = TRANSITION["morph"][0]

    def degistir() -> None:
        then()
        kutu.raise_()
        motion.animate(kutu, "fade", 1.0, 0.0, kutu.set_fade, MORPH_FADE_MS, "linear",
                       on_done=kutu.deleteLater)

    motion.animate(kutu, "k", 0.0, 1.0, kutu.set_k, sure, "soft_out")
    QTimer.singleShot(MORPH_SWITCH_MS, kutu, degistir)
