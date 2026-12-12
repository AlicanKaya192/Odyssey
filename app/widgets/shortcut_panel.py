"""Klavye kısayolları paneli.

Sadaktaki klavye düğmesine (ya da `F1`) basınca sadağın yanında açılıyor;
iki sütunda, kaydırmadan sığıyor (Alican 12 Aralık: menünün üstünde
açılmasın, küçük ve işlevsel olsun). Kısayollar bir yerde yazılı olmasa kimse
bilmiyordu: `Ctrl+K` arama, `Ctrl+N` not, `Ctrl+Enter` kodu çalıştırma
hiçbir ekranda görünmüyordu.

Liste **kodun kendisinden** değil buradaki tablodan geliyor; yeni bir
kısayol eklenince (`QShortcut`) buraya da bir satır eklenir.
"""

from __future__ import annotations

import sys

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.language import LanguageManager
from ..resources.icons import icon
from ..resources.theme.tokens import PALETTES, SPACING
from .popover import EDGE_GAP, Popover

PANEL_WIDTH = 600
# Sol sütunda genel kısayollar, sağda ekranlara özgü olanlar.
LEFT_GROUPS = ("general",)

# (grup anahtarı, [(tuşlar, açıklama anahtarı)])
# Tuşlar olduğu gibi yazılıyor; çevrilmiyorlar.
SHORTCUTS = [
    ("general", [
        (["Ctrl", "K"], "shortcut.search"),
        (["Ctrl", "N"], "shortcut.note"),
        (["Ctrl", "R"], "shortcut.reference"),
        (["Ctrl", ","], "shortcut.settings"),
        (["Ctrl", "J"], "shortcut.menu"),
        (["Ctrl", "1–5"], "shortcut.screens"),
        (["F11"], "shortcut.focus"),
        (["F1"], "shortcut.list"),
        (["Esc"], "shortcut.back"),
        (["Ctrl", "Z"], "shortcut.undo"),
        (["Ctrl", "Y"], "shortcut.redo"),
    ]),
    ("exercise", [
        (["Ctrl", "Enter"], "shortcut.run"),
        (["Tab"], "shortcut.indent"),
        (["Shift", "Tab"], "shortcut.dedent"),
        (["Ctrl", "/"], "shortcut.comment"),
        (["Ctrl", "PgUp", "PgDn"], "shortcut.files"),
    ]),
    ("quiz", [
        (["1–4", "A–D"], "shortcut.quiz_pick"),
        (["Enter"], "shortcut.quiz_answer"),
    ]),
    ("notes", [
        (["Ctrl", "B"], "shortcut.bold"),
        (["↑", "↓", "Enter"], "shortcut.pick"),
    ]),
    ("video", [
        (["C"], "shortcut.captions"),
    ]),
]


def key_text(key: str) -> str:
    """Tuşun panelde yazılan adı.

    Qt macOS'ta `Ctrl` kısayollarını Command tuşuna bağlıyor; orada `Ctrl`
    yazmak yanlış tuşu gösterirdi.
    """
    if key == "Ctrl" and sys.platform == "darwin":
        return "⌘"
    return key


class ShortcutPanel(Popover):
    """Kısayolların listesi."""

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(PANEL_WIDTH, parent)
        self._language = language

        self._title = QLabel()
        self._title.setProperty("role", "popover-title")
        self._title.setContentsMargins(
            SPACING["md"], SPACING["sm"], SPACING["md"], SPACING["sm"]
        )
        self.content.addWidget(self._title)

        divider = QFrame()
        divider.setProperty("role", "divider")
        divider.setFixedHeight(1)
        self.content.addWidget(divider)

        self._body = QWidget()
        self._body.setProperty("role", "bare")
        sutunlar = QHBoxLayout(self._body)
        sutunlar.setContentsMargins(SPACING["md"], SPACING["sm"], SPACING["md"], SPACING["md"])
        sutunlar.setSpacing(SPACING["lg"])
        self._columns = (QVBoxLayout(), QVBoxLayout())
        for sutun in self._columns:
            sutun.setSpacing(0)
            sutunlar.addLayout(sutun, 1)
        # Liste uzayınca (Video grubu, 23 Ekim) 1280×800 pencerede panel
        # pencereden taşıyordu; sığmayan kısım kendi içinde kayıyor.
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setProperty("role", "bare")
        self._scroll.viewport().setProperty("role", "bare")
        self._scroll.setWidget(self._body)
        self.content.addWidget(self._scroll)

        self._labels: list[tuple[QLabel, str]] = []
        self._build()
        self.retranslate()

    def _build(self) -> None:
        for grup, satirlar in SHORTCUTS:
            sutun = self._columns[0 if grup in LEFT_GROUPS else 1]
            baslik = QLabel()
            baslik.setProperty("role", "shortcut-group")
            baslik.setContentsMargins(0, SPACING["sm"] if sutun.count() else 0, 0, 2)
            sutun.addWidget(baslik)
            self._labels.append((baslik, f"shortcut.group.{grup}"))
            for tuslar, anahtar in satirlar:
                sutun.addWidget(self._row(tuslar, anahtar))
        for sutun in self._columns:
            sutun.addStretch(1)

    def _row(self, keys: list[str], anahtar: str) -> QWidget:
        satir = QWidget()
        satir.setProperty("role", "bare")
        duzen = QHBoxLayout(satir)
        duzen.setContentsMargins(0, 1, 0, 1)
        duzen.setSpacing(SPACING["xs"])

        aciklama = QLabel()
        aciklama.setProperty("role", "popover-text")
        aciklama.setWordWrap(True)
        duzen.addWidget(aciklama, 1)
        self._labels.append((aciklama, anahtar))

        for tus in keys:
            etiket = QLabel(key_text(tus))
            etiket.setProperty("role", "key")
            etiket.setAlignment(Qt.AlignmentFlag.AlignCenter)
            duzen.addWidget(etiket, 0, Qt.AlignmentFlag.AlignVCenter)
        return satir

    def _open(self) -> None:
        ust = self._title.sizeHint().height() + 1
        istenen = ust + self._body.sizeHint().height()
        parent = self.parentWidget()
        if parent is not None:
            # Pencereye sığmayan kısım kendi içinde kayıyor.
            istenen = min(istenen, parent.height() - 2 * EDGE_GAP)
        self.fit_height(max(ust + 80, istenen))
        super()._open()

    def retranslate(self) -> None:
        self._title.setText(self._language.t("shortcut.title"))
        for etiket, anahtar in self._labels:
            etiket.setText(self._language.t(anahtar))


class ShortcutButton(QPushButton):
    """Alt şeridin sağ ucundaki klavye düğmesi (başka simgeyle başvuru düğmesi)."""

    SIZE = 18
    ICON = 14

    def __init__(self, icon_name: str = "keyboard", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "dark"
        self._icon_name = icon_name
        self.setProperty("variant", "footer-icon")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.set_mode(self._mode)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        palette = PALETTES.get(mode, PALETTES["dark"])
        self.setIcon(icon(self._icon_name, palette["text_muted"], self.ICON))
        self.setIconSize(QSize(self.ICON, self.ICON))
