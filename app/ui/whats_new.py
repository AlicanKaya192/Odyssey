"""Güncellemeden sonraki ilk açılışta "Neler yeni?" penceresi.

Alican istedi: güncellemeden sonra beta uyarısı yerine üstte "ODYSSEY X.Y.Z
GÜNCELLEMESİ" yazan bir banner, altında en önemli beş yenilik ve "tüm
sürüm notları" bağlantısı (programın Sürüm Notları ekranına götürüyor).
İlk kez kuran kişi hoş geldiniz penceresini görüyor (`main.py`, `welcome.py`).

Yenilikler sürüm notundan (`CHANGELOG.<dil>.md`) okunuyor: bu sürümün
kalın başlıklı maddeleri, yazıldıkları sırayla (sürüm notunda en önemli
olan en üstte yazılıyor; önce içerik, sonra program).
"""

from __future__ import annotations

import re

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..core.language import LanguageManager
from ..paths import install_root
from ..resources.theme.tokens import SPACING
from ..version import APP_VERSION
from . import modal

LIMIT = 5
WIDTH = 620
BANNER_RATIO = 480 / 1600
BANNER_FIGURE = (481.0, 269.0, 303.0, 261.0)  # x, y, genişlik, yükseklik
_BOLD = re.compile(r"^\*\*(.+?)\*\*\s*(.*)$", re.S)


def _plain(text: str) -> str:
    return re.sub(r"[`*]", "", text).strip()


def total_changes(language: str) -> int:
    """Bu sürümün sürüm notundaki bütün maddeler (kalın başlıklı ya da değil)."""
    from .release_view import parse_changelog

    ad = "CHANGELOG.md" if language == "tr" else f"CHANGELOG.{language}.md"
    yol = install_root() / ad
    if not yol.exists():
        yol = install_root() / "CHANGELOG.md"
    for surum in parse_changelog(yol):
        if surum.version == APP_VERSION:
            return sum(len(maddeler) for _grup, maddeler in surum.groups)
    return 0


def highlights(language: str, limit: int = LIMIT) -> list[tuple[str, str]]:
    """Bu sürümün en fazla `limit` kalın başlıklı maddesi: (başlık, ilk cümle)."""
    from .release_view import parse_changelog

    ad = "CHANGELOG.md" if language == "tr" else f"CHANGELOG.{language}.md"
    yol = install_root() / ad
    if not yol.exists():
        yol = install_root() / "CHANGELOG.md"
    for surum in parse_changelog(yol):
        if surum.version != APP_VERSION:
            continue
        sonuc: list[tuple[str, str]] = []
        for _grup, maddeler in surum.groups:
            for madde in maddeler:
                m = _BOLD.match(madde.strip())
                if not m:
                    continue
                baslik = _plain(m.group(1)).rstrip(".")
                govde = _plain(m.group(2))
                cumle = re.split(r"(?<=[.!?])\s", govde, maxsplit=1)[0] if govde else ""
                if len(cumle) > 130:
                    cumle = cumle[:127].rsplit(" ", 1)[0].rstrip(",;:") + "…"
                sonuc.append((baslik, cumle))
                if len(sonuc) >= limit:
                    return sonuc
        return sonuc
    return []


def paint_update_banner(p: QPainter, w: float, h: float, version_text: str) -> None:
    """Pencerenin üst bandı: solda açılışın son karesindeki sentor ve Yay
    takımyıldızı, sağda "Odyssey" ve sürüm satırı; temanın düz zemininde.

    README banner'ı (açılışın son karesinin geniş bandı) buraya sığmıyor:
    620 piksel genişlikte alt yazı 7 pikselde kalıyordu. Burada figür bandın
    yüksekliğine göre ölçekleniyor, yazı sağdaki alanda ortalı.
    """
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QColor, QFont, QFontMetricsF

    from ..resources.theme.tokens import FONTS
    from ..widgets.effects import theme_palette
    from . import intro as I

    pal = theme_palette()
    p.fillRect(QRectF(0, 0, w, h), QColor(pal["bg"]))

    # Sentorla takımyıldızın çizilen kutusu sahne biriminde (1280 x 800
    # düzeninde ölçüldü); bandın %80'i kadar yüksek, dikeyde ortalı.
    x0, y0, kw, kh = BANNER_FIGURE
    k = h * .80 / kh
    pay = h * .16
    p.save()
    p.setClipRect(QRectF(0, 0, w, h))
    p.translate(pay - x0 * k, (h - kh * k) / 2 - y0 * k)
    p.scale(k, k)
    sahne = I.IntroScene(pal, I.IntroTexts("", "", "", "", ""), reduced=True)
    sahne._paint_still(p, k * (p.device().devicePixelRatioF() if p.device() else 1.0))  # noqa: SLF001
    p.restore()

    sol = pay + kw * k + h * .10
    orta = (sol + w - h * .12) / 2
    baslik = QFont(FONTS["display"].split(",")[0].strip().strip('"'))
    baslik.setPixelSize(int(h * .24))
    baslik.setWeight(QFont.Weight(650))
    baslik.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, h * .24 * I.TITLE_SPACING)
    surum = QFont(FONTS["ui"].split(",")[0].strip().strip('"'))
    surum.setPixelSize(max(11, int(h * .075)))
    surum.setWeight(QFont.Weight.DemiBold)
    surum.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, h * .006)
    mb, ms = QFontMetricsF(baslik), QFontMetricsF(surum)
    bosluk = h * .05
    blok = mb.ascent() + mb.descent() + bosluk + ms.ascent()
    taban = (h - blok) / 2 + mb.ascent()

    p.setFont(baslik)
    p.setPen(QColor(pal["text"]))
    p.drawText(QPointF(orta - mb.horizontalAdvance("Odyssey") / 2, taban), "Odyssey")
    p.setFont(surum)
    p.setPen(QColor(pal["accent_text"]))
    p.drawText(QPointF(orta - ms.horizontalAdvance(version_text) / 2, taban + mb.descent() + bosluk + ms.ascent()),
               version_text)


class _Banner(QWidget):
    """Pencerenin üst bandı (`paint_update_banner`)."""

    def __init__(self, tagline: str) -> None:
        super().__init__()
        self._tagline = tagline
        self.setFixedHeight(int(WIDTH * BANNER_RATIO))

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        # Pencerenin üst köşeleri yuvarlak (modal, 22 px); band taşmasın.
        yol = QPainterPath()
        r, w, h = 21.0, float(self.width()), float(self.height())
        yol.moveTo(0, h)
        yol.lineTo(0, r)
        yol.quadTo(0, 0, r, 0)
        yol.lineTo(w - r, 0)
        yol.quadTo(w, 0, w, r)
        yol.lineTo(w, h)
        yol.closeSubpath()
        p.setClipPath(yol)
        paint_update_banner(p, w, h, self._tagline)
        p.end()


class WhatsNewDialog(QDialog):
    """Banner, en önemli yenilikler, "tüm sürüm notları" ve "devam et"."""

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = language
        self.wants_notes = False
        t = language.t
        modal.prepare(self)
        self.setFixedWidth(WIDTH)

        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(1, 1, 1, SPACING["lg"])
        duzen.setSpacing(0)
        duzen.addWidget(_Banner(t("whatsnew.banner", version=APP_VERSION)))

        govde = QVBoxLayout()
        govde.setContentsMargins(SPACING["lg"] + 4, SPACING["lg"], SPACING["lg"] + 4, 0)
        govde.setSpacing(SPACING["sm"])
        baslik = QLabel(t("whatsnew.heading"))
        baslik.setProperty("role", "dialog-title")
        govde.addWidget(baslik)

        from ..widgets.effects import theme_palette

        renk = theme_palette()
        maddeler = highlights(language.language)
        for ad, cumle in maddeler:
            satir = QLabel(
                f"<span style='color:{renk['text']}; font-weight:700'>•&nbsp;&nbsp;{ad}</span>"
                + (f"<br><span style='color:{renk['text_muted']}'>{cumle}</span>" if cumle else ""))
            satir.setTextFormat(Qt.TextFormat.RichText)
            satir.setWordWrap(True)
            satir.setProperty("role", "whatsnew-item")
            govde.addWidget(satir)
        if not maddeler:
            bos = QLabel(t("whatsnew.empty"))
            bos.setProperty("role", "muted")
            govde.addWidget(bos)
        # Beş madde "bu kadar mı?" dedirtmesin: kaç yenilik daha olduğu yazıyor.
        kalan = max(0, total_changes(language.language) - len(maddeler))
        if kalan:
            daha = QLabel(t("whatsnew.more", count=kalan))
            daha.setProperty("role", "whatsnew-more")
            daha.setStyleSheet(f"color: {renk['accent_text']}; font-weight: 600; padding-top: 4px;")
            govde.addWidget(daha)

        govde.addSpacing(SPACING["md"])
        dugmeler = QHBoxLayout()
        self._notes_button = QPushButton(t("whatsnew.see_all") if kalan else t("whatsnew.all_notes"))
        self._notes_button.setProperty("variant", "ghost")
        self._notes_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._notes_button.clicked.connect(self._open_notes)
        dugmeler.addWidget(self._notes_button)
        dugmeler.addStretch(1)
        devam = QPushButton(t("whatsnew.continue"))
        devam.setProperty("variant", "primary")
        devam.setCursor(Qt.CursorShape.PointingHandCursor)
        devam.clicked.connect(self.accept)
        devam.setDefault(True)
        dugmeler.addWidget(devam)
        govde.addLayout(dugmeler)
        duzen.addLayout(govde)

    def showEvent(self, event) -> None:  # noqa: N802
        # Maddelerin yazı boyu QSS'ten gösterilince geliyor; satır sayısı ancak
        # ondan sonra doğru ölçülüyor. Pencere solukken boyutlanıp ortalanıyor.
        super().showEvent(event)
        QTimer.singleShot(0, self._fit)

    def _fit(self) -> None:
        # `adjustSize` pencereyi ekranın 2/3'üyle sınırlıyor; ekranın kendisi yeter.
        yukseklik = self.sizeHint().height()
        ekran = self.screen()
        if ekran is not None:
            yukseklik = min(yukseklik, ekran.availableGeometry().height() - 40)
        self.resize(WIDTH, yukseklik)
        modal.center(self)

    def _open_notes(self) -> None:
        self.wants_notes = True
        self.accept()

    def sizeHint(self) -> QSize:  # noqa: N802
        # Alt satıra geçen maddelerin boyu genişliğe bağlı; üst düzey pencere
        # bunu kendiliğinden sormuyor ve uzun maddeler tek satırda kesiliyordu.
        duzen = self.layout()
        if duzen is not None and duzen.hasHeightForWidth():
            return QSize(WIDTH, duzen.totalHeightForWidth(WIDTH))
        return QSize(WIDTH, super().sizeHint().height())
