"""Mülakat provasının oturum sayfası ve madde kartları (plan §3, §7).

Sorular tek tek; cevaplar oturum sonuna kadar gösterilmiyor. Bölüm sınavıyla
aynı düzen: soru solda, yan panelde kalan süre, soru haritası, klavye notu ve
**Bitir**. Süre yumuşak (karar K8): dolunca prova
kesilmiyor, sayaç uyarı renginde artı yönde saymaya devam ediyor ve sonuçta
yazılıyor.

Her madde gösterildiği an kaydediliyor (`interview_items`, cevapsız):
yarıda bırakılan provada gösterilen madde görülmüş sayılıyor, kişi oturumu
kapatıp açarak istediği soruyu seçemiyor. Cevap, sonraki maddeye geçerken
yazılıyor.

Madde metni oturum dilinde kalıyor (İngilizce prova Türkçe arayüzde de
İngilizce), düğmeler arayüz dilinde. Arayüz dili oturum ortasında değişirse
yalnızca düğmeler çevriliyor, cevaplar kaybolmuyor.

Klavye: ÇS'de 1–4 / A–D; D/Y'de D / Y (İngilizce arayüzde T / F) ya da 1 / 2;
eşleştirmede ↑ ↓ ile terim, A–F ile tanım; sesli provada 1–6 işaret, M örnek
cevap; Boşluk "tahmin ediyorum"; Enter sonraki.
"""

from __future__ import annotations

import json
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from ..core import interview_grade
from ..core.language import LanguageManager
from ..resources.theme.tokens import PAGE, PALETTES, RADIUS, SPACING, status_colors
from ..widgets import richtext
from ..widgets.timer_ring import format_clock
from .quiz_view import OptionTile, QuestionCard

MATCH_LETTERS = "ABCDEF"
# Soru sütunu: bölüm sınavındaki gibi (prototip `.sinav`, 720 px). Kodlu
# soruda kod solda, şıklar sağda (`SplitQuestionCard`); o zaman ve uzun
# cevaplı davranışsal soruda sütun yan panele kadar açılıyor.
QUESTION_WIDTH = 720
CARD_WIDTH_LONG = 1120
CARD_WIDTH_CODE = 1120
# Yan panel (prototip `.sinav-yan`) ve soruyla arasındaki en az boşluk.
SIDE_WIDTH = 220
SIDE_GAP = 24
# Sayfanın üst boşluğu (prototip `.sinav` 36 px); alçak pencerede daralıyor.
TOP_GAP = 36
TOP_GAP_COMPACT = 16
# Sayfa bundan alçaksa sıkı düzen (1280×800'de prova sayfası ~660 piksel).
COMPACT_BELOW = 640
# Şıklar sütununun genişliği (kodlu soruda). Kod sütunu yan panelle
# birlikte daraldı: 1280×800'de en uzun kod satırı (639 px, 13 px yazıyla;
# `bugs.json`) 12 px yazıyla bu genişlikte sığıyor (ölçüldü, 12 Aralık).
OPTIONS_WIDTH = 280
SPLIT_GAP = 20
CODE_FONT_PX = 12
# Soru haritası (prototip `.harita`): beş sütun, 30 px kare, 6 px aralık.
MAP_COLUMNS = 5
MAP_CELL_HEIGHT = 30
MAP_GAP = 6
FENCE = "`" * 3


def centered_row(inner: QWidget) -> QHBoxLayout:
    """Geniş sayfa kabı (`tokens.PAGE["max"]`): pencere daha genişse ortada
    (prototip `.icerik { margin: 0 auto }`), değilse bütün genişlikte."""
    inner.setMaximumWidth(PAGE["max"] - PAGE["left"] - PAGE["right"])
    inner.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
    satir = QHBoxLayout()
    satir.setContentsMargins(0, 0, 0, 0)
    satir.addStretch(0)
    satir.addWidget(inner, 1)
    satir.addStretch(0)
    return satir


def has_code(question: dict) -> bool:
    metin = question.get("text") or {}
    return any(FENCE in (v or "") for v in metin.values()) if isinstance(metin, dict) else False


class SplitQuestionCard(QuestionCard):
    """Kodlu çoktan seçmeli soru ve vaka adımı: metin, kod ya da senaryo
    solda, şıklar sağda.

    Tek sütunda 18 satırlık kodun altına dört şık gelince kart 1280×800'de
    ~300 piksel taşıyordu (ölçüldü); yan yana kod ve şıklar birlikte görünüyor.
    """

    def __init__(self, index: int, question: dict, language, mode: str = "light") -> None:
        super().__init__(index, question, language, mode)
        if question.get("split"):  # vaka adımı
            self._text.setProperty("role", "question-case")
        duzen = self.layout()
        while duzen.count():
            duzen.takeAt(0)
        yan = QHBoxLayout()
        yan.setSpacing(SPLIT_GAP)
        sol = QVBoxLayout()
        sol.setSpacing(0)
        sol.addWidget(self._text)
        sol.addStretch(1)
        yan.addLayout(sol, 1)
        sag = QVBoxLayout()
        sag.setSpacing(SPACING["sm"] + 1)
        for tile in self._tiles:
            sag.addWidget(tile)
        sag.addStretch(1)
        kap = QWidget()
        kap.setProperty("role", "bare")
        kap.setLayout(sag)
        kap.setFixedWidth(OPTIONS_WIDTH)
        yan.addWidget(kap)
        duzen.addLayout(yan)
        duzen.addWidget(self._feedback)

    def retranslate(self, total: int = 0) -> None:
        super().retranslate(total)
        self._text.setText(_compact_code(self._text.text()))


def _compact_code(html: str) -> str:
    """Yan sütundaki kodlu soru metni: metinle kod arasındaki iki boş satır
    boşa yer kaplıyordu; kod editör boyunda (soru metninin büyük yazısıyla 20
    satırlık kod 1280×800'de sığmıyordu, ölçüldü)."""
    return (html.replace("<br><br><table", "<br><table")
            .replace("<pre style=\"", f"<pre style=\"font-size:{CODE_FONT_PX}px; "))


class PinnedLanguage:
    """İçerik metnini oturum dilinde, arayüz metnini uygulamanın dilinde veren
    sarmalayıcı (`QuestionCard` `pick` ve `t` kullanıyor)."""

    def __init__(self, language: LanguageManager, code: str) -> None:
        self._language = language
        self.language = code

    def t(self, key: str, **kwargs) -> str:
        return self._language.t(key, **kwargs)

    def pick(self, values, default=""):
        if not values:
            return default
        return values.get(self.language) or values.get("tr") or default


class TfCard(QFrame):
    """Doğru/yanlış maddesi: soru kökü, önerilen cevap, iki düğme.

    Soruda kod varsa iki sütun: kod solda, önerilen cevap ve düğmeler sağda
    (`SplitQuestionCard` gibi). Tek sütunda kodlu ders sorusu 1280×800'de
    kaydırma çubuğu çıkarıyordu (ölçüldü).
    """

    picked = Signal()

    def __init__(self, number: int, item, language: LanguageManager, code: str, mode: str) -> None:
        super().__init__()
        self.setProperty("role", "bare")
        self._item = item
        self._language = language
        self._pinned = PinnedLanguage(language, code)
        self._mode = mode
        self._number = number
        self.selected: bool | None = None
        self.split = has_code(item.payload["question"])
        dis = QHBoxLayout(self) if self.split else QVBoxLayout(self)
        dis.setContentsMargins(0, 0, 0, 0)
        dis.setSpacing(SPLIT_GAP if self.split else SPACING["sm"] + 1)
        self._text = QLabel()
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setProperty("role", "question")
        if self.split:
            sol = QVBoxLayout()
            sol.addWidget(self._text)
            sol.addStretch(1)
            dis.addLayout(sol, 1)
            sag = QWidget()
            sag.setProperty("role", "bare")
            sag.setFixedWidth(OPTIONS_WIDTH)
            duzen = QVBoxLayout(sag)
            duzen.setContentsMargins(0, 0, 0, 0)
            duzen.setSpacing(SPACING["sm"] + 1)
            dis.addWidget(sag)
        else:
            duzen = dis
            duzen.addWidget(self._text)
        kutu = QFrame()
        kutu.setProperty("role", "qwhy")
        ic = QVBoxLayout(kutu)
        ic.setContentsMargins(SPACING["md"], 10, SPACING["md"], 12)
        ic.setSpacing(4)
        self._proposed_label = QLabel()
        self._proposed_label.setProperty("role", "eyebrow")
        ic.addWidget(self._proposed_label)
        self._statement = QLabel()
        self._statement.setWordWrap(True)
        self._statement.setTextFormat(Qt.TextFormat.RichText)
        self._statement.setProperty("role", "qwhy-text")
        ic.addWidget(self._statement)
        duzen.addWidget(kutu)
        self._tiles = []
        for deger in (True, False):
            tile = OptionTile(0 if deger else 1)
            tile.picked.connect(lambda _i, d=deger: self.pick(d))
            self._tiles.append(tile)
            duzen.addWidget(tile)
        if self.split:
            duzen.addStretch(1)
        self.retranslate()

    def pick(self, value: bool) -> None:
        self.selected = value
        self._tiles[0].set_selected(value is True)
        self._tiles[1].set_selected(value is False)
        self.picked.emit()

    def retranslate(self) -> None:
        t = self._language.t
        soru = self._pinned.pick(self._item.payload["question"].get("text"))
        metin = f"{self._number}. " + richtext.render(soru, self._mode)
        if self.split:
            metin = _compact_code(metin)
        self._text.setText(metin)
        self._proposed_label.setText(t("interview.proposed"))
        self._statement.setText(richtext.render(self._item.payload["statement"], self._mode))
        harfler = t("interview.tf_keys")  # "DY" ya da "TF"
        for tile, anahtar, harf in zip(self._tiles, ("interview.true", "interview.false"), harfler):
            tile.letter = harf
            tile.label.setText(t(anahtar))
            tile.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.retranslate()


class MatchBoard(QFrame):
    """Terim eşleştirme: solda harfli tanımlar, altta her terim için A–F."""

    picked = Signal()

    def __init__(self, number: int, item, language: LanguageManager, mode: str) -> None:
        super().__init__()
        self.setProperty("role", "bare")
        self._item = item
        self._language = language
        self._mode = mode
        self._number = number
        self.pairs: dict[str, int] = {}
        self.active = 0
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(SPACING["sm"])
        self._title = QLabel()
        self._title.setWordWrap(True)
        self._title.setProperty("role", "question")
        duzen.addWidget(self._title)
        # Tanımlar solda, terimler sağda: alt alta 1280×800'de ~130 piksel
        # taşıyordu (ölçüldü).
        yan = QHBoxLayout()
        yan.setSpacing(SPACING["lg"])
        tanim_sutun = QVBoxLayout()
        tanim_sutun.setSpacing(SPACING["xs"] + 2)  # uzun İngilizce tanımlar 1280×800'de taşmasın
        terim_sutun = QVBoxLayout()
        terim_sutun.setSpacing(SPACING["sm"])
        yan.addLayout(tanim_sutun, 3)
        yan.addLayout(terim_sutun, 2)
        duzen.addLayout(yan)
        self._definitions = []
        for i, tanim in enumerate(item.payload["definitions"]):
            etiket = QLabel()
            etiket.setWordWrap(True)
            etiket.setTextFormat(Qt.TextFormat.RichText)
            etiket.setProperty("role", "muted")
            etiket.setText(f"<b>{MATCH_LETTERS[i]}.</b> " + richtext.render(tanim["text"], mode))
            self._definitions.append(etiket)
            tanim_sutun.addWidget(etiket)
        tanim_sutun.addStretch(1)
        self._rows: list[tuple[QFrame, QLabel, list[QPushButton]]] = []
        for r, term in enumerate(item.payload["terms"]):
            satir = QFrame()
            satir.setProperty("role", "option-row")
            yatay = QHBoxLayout(satir)
            yatay.setContentsMargins(SPACING["sm"], 6, SPACING["sm"], 6)
            yatay.setSpacing(6)
            ad = QLabel(term["title"])
            ad.setProperty("role", "subtitle")
            yatay.addWidget(ad, 1)
            dugmeler = []
            for i in range(len(item.payload["definitions"])):
                d = QPushButton(MATCH_LETTERS[i])
                d.setCheckable(True)
                d.setProperty("variant", "toggle-chip")
                d.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                d.setCursor(Qt.CursorShape.PointingHandCursor)
                d.setFixedWidth(44)  # toggle-chip iç boşluğuyla harf sığsın
                d.clicked.connect(lambda _c=False, rr=r, ii=i: self.assign(rr, ii))
                dugmeler.append(d)
                yatay.addWidget(d)
            satir.mousePressEvent = lambda _e, rr=r: self.set_active(rr)
            self._rows.append((satir, ad, dugmeler))
            terim_sutun.addWidget(satir)
        terim_sutun.addStretch(1)
        self.retranslate()
        self.set_active(0)

    def set_active(self, row: int) -> None:
        self.active = max(0, min(row, len(self._rows) - 1))
        for r, (_satir, ad, _d) in enumerate(self._rows):
            ad.setText(("▸ " if r == self.active else "   ") + self._item.payload["terms"][r]["title"])

    def assign(self, row: int, index: int) -> None:
        term = self._item.payload["terms"][row]["id"]
        self.pairs[term] = index
        for i, d in enumerate(self._rows[row][2]):
            d.setChecked(i == index)
        self.set_active(row + 1 if row + 1 < len(self._rows) else row)
        self.picked.emit()

    @property
    def complete(self) -> bool:
        return len(self.pairs) == len(self._rows)

    def retranslate(self) -> None:
        self._title.setText(f"{self._number}. " + self._language.t("interview.match_prompt"))

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for etiket, tanim, i in zip(self._definitions, self._item.payload["definitions"],
                                    range(len(self._definitions))):
            etiket.setText(f"<b>{MATCH_LETTERS[i]}.</b> " + richtext.render(tanim["text"], mode))


class CheckTile(QFrame):
    """Sesli provadaki işaret maddesi: düğme gibi açılıp kapanıyor ama yazısı
    satır kırabiliyor. `QPushButton` tek satır çiziyor; Türkçe uzun madde
    ("Ne öğrendiğimi ya da bir dahakine ...") iki ucundan kesiliyordu."""

    toggled = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "vcheck")
        self.setProperty("on", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        ic = QVBoxLayout(self)
        ic.setContentsMargins(SPACING["md"], 9, SPACING["md"], 9)
        self._label = QLabel()
        self._label.setWordWrap(True)
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setProperty("role", "vcheck-text")
        self._label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        ic.addWidget(self._label)
        self._on = False

    def setText(self, text: str) -> None:  # noqa: N802 (QPushButton ile aynı ad)
        self._label.setText(text)

    def text(self) -> str:
        return self._label.text()

    def isChecked(self) -> bool:  # noqa: N802
        return self._on

    def setChecked(self, value: bool) -> None:  # noqa: N802
        if value == self._on:
            return
        self._on = value
        self.setProperty("on", value)
        for w in (self, self._label):
            w.style().unpolish(w)
            w.style().polish(w)
        self.toggled.emit(value)

    def toggle(self) -> None:
        self.setChecked(not self._on)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.toggle()


class VoiceCard(QFrame):
    """Sesli prova maddesi: davranışsal soru, kişi cevabını yüksek sesle
    söylüyor ve söylediklerini listeden işaretliyor (öz değerlendirme, puana
    girmiyor). İstenirse örnek güçlü cevap açılıyor; önce açılırsa kişi onu
    okuyup tekrar ederdi, düğme işaretlemeden sonra da kullanılabiliyor."""

    picked = Signal()
    CHECKS = 6
    # Cevap için önerilen süre (saniye); aşınca sayaç uyarı renginde.
    TARGET_SECONDS = 120

    def __init__(self, number: int, item, language: LanguageManager, code: str, mode: str) -> None:
        super().__init__()
        self.setProperty("role", "bare")
        self._item = item
        self._language = language
        self._pinned = PinnedLanguage(language, code)
        self._mode = mode
        self._number = number
        self._seconds = 0
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(SPACING["sm"] + 1)
        self._text = QLabel()
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setProperty("role", "question")
        duzen.addWidget(self._text)
        self._guide = QLabel()
        self._guide.setWordWrap(True)
        self._guide.setProperty("role", "muted")
        duzen.addWidget(self._guide)
        self._timer = QLabel()
        self._timer.setProperty("role", "qtime")
        duzen.addWidget(self._timer)
        self._checks_title = QLabel()
        self._checks_title.setProperty("role", "eyebrow")
        duzen.addWidget(self._checks_title)
        # İki sütun: alt alta altı satır, örnek cevap açılınca 1280×800'de
        # sayfayı taşırıyordu.
        izgara = QGridLayout()
        izgara.setHorizontalSpacing(SPACING["sm"])
        izgara.setVerticalSpacing(SPACING["sm"])
        self._checks: list[CheckTile] = []
        for i in range(self.CHECKS):
            d = CheckTile()
            d.toggled.connect(lambda _on: self.picked.emit())
            izgara.addWidget(d, i // 2, i % 2)
            self._checks.append(d)
        duzen.addLayout(izgara)
        self._model_button = QPushButton()
        self._model_button.setProperty("variant", "ghost")
        self._model_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._model_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._model_button.clicked.connect(self.show_model)
        duzen.addWidget(self._model_button, 0, Qt.AlignmentFlag.AlignLeft)
        self._model = QFrame()
        self._model.setProperty("role", "qwhy")
        ic = QVBoxLayout(self._model)
        ic.setContentsMargins(SPACING["md"], 10, SPACING["md"], 12)
        ic.setSpacing(4)
        self._model_title = QLabel()
        self._model_title.setProperty("role", "eyebrow")
        ic.addWidget(self._model_title)
        self._model_text = QLabel()
        self._model_text.setWordWrap(True)
        self._model_text.setProperty("role", "qwhy-text")
        ic.addWidget(self._model_text)
        self._model.hide()
        duzen.addWidget(self._model)
        self.model_seen = False
        self.retranslate()

    @property
    def selected(self) -> list[bool]:
        return [d.isChecked() for d in self._checks]

    def toggle(self, index: int) -> None:
        if 0 <= index < len(self._checks):
            self._checks[index].toggle()

    def show_model(self) -> None:
        self.model_seen = True
        self._model.show()
        self._model_button.hide()

    def set_elapsed(self, seconds: int) -> None:
        self._seconds = seconds
        renk = PALETTES.get(self._mode, PALETTES["light"])
        self._timer.setText(format_clock(seconds) + " / " + format_clock(self.TARGET_SECONDS))
        self._timer.setStyleSheet(f"color: {renk['warning']};" if seconds > self.TARGET_SECONDS else "")

    def retranslate(self) -> None:
        t = self._language.t
        soru = self._item.payload["question"]
        self._text.setText(f"{self._number}. " + richtext.render(self._pinned.pick(soru.get("text")),
                                                                  self._mode))
        self._guide.setText(t("interview.voice_guide"))
        self._checks_title.setText(t("interview.voice_checks"))
        for i, d in enumerate(self._checks):
            d.setText(t(f"interview.voice_check_{i + 1}"))
        self._model_button.setText(t("interview.voice_model"))
        self._model_title.setText(t("interview.voice_model_title"))
        secenekler = (soru.get("options") or {}).get(self._pinned.language) or []
        cevap = soru.get("answer", 0)
        self._model_text.setText(secenekler[cevap] if 0 <= cevap < len(secenekler) else "")
        self.set_elapsed(self._seconds)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.retranslate()


class TimeBar(QWidget):
    """Kalan sürenin inen ince çizgisi (prototip `.sure-iz`, 3 px)."""

    HEIGHT = 3

    def __init__(self) -> None:
        super().__init__()
        self.setFixedHeight(self.HEIGHT)
        self._ratio = 1.0
        self._colors = (QColor(PALETTES["dark"]["surface_3"]), QColor(PALETTES["dark"]["text"]))

    def set_ratio(self, ratio: float) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self.update()

    def set_colors(self, track: str, fill: str) -> None:
        self._colors = (QColor(track), QColor(fill))
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        boya = QPainter(self)
        boya.setRenderHint(QPainter.RenderHint.Antialiasing)
        boya.setPen(Qt.PenStyle.NoPen)
        iz, dolu = self._colors
        boya.setBrush(iz)
        boya.drawRoundedRect(QRectF(self.rect()), 1.5, 1.5)
        if self._ratio > 0:
            boya.setBrush(dolu)
            boya.drawRoundedRect(QRectF(0, 0, self.width() * self._ratio, self.height()), 1.5, 1.5)


class RunMap(QWidget):
    """Provanın soru haritası (prototip `.harita`): geçilen sorular "bitti",
    şu anki soru "şu an", gelecekler çizgili kare.

    Cevaplar prova bitene kadar gösterilmiyor; harita doğru/yanlış değil,
    yalnızca nerede olunduğunu söylüyor.
    """

    def __init__(self) -> None:
        super().__init__()
        self._count = 0
        self._current = 0
        self._mode = "dark"

    def set_state(self, count: int, current: int) -> None:
        self._count = count
        self._current = current
        satir = -(-count // MAP_COLUMNS) if count else 0
        self.setFixedHeight(max(0, satir * (MAP_CELL_HEIGHT + MAP_GAP) - MAP_GAP))
        self.update()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802
        if not self._count:
            return
        renk = PALETTES.get(self._mode, PALETTES["light"])
        bitti = status_colors("done", self._mode)
        simdi = status_colors("current", self._mode)
        boya = QPainter(self)
        boya.setRenderHint(QPainter.RenderHint.Antialiasing)
        yazi = QFont(self.font())
        yazi.setPixelSize(12)
        yazi.setWeight(QFont.Weight.DemiBold)
        boya.setFont(yazi)
        genislik = (self.width() - (MAP_COLUMNS - 1) * MAP_GAP) / MAP_COLUMNS
        for i in range(self._count):
            satir, sutun = divmod(i, MAP_COLUMNS)
            kutu = QRectF(sutun * (genislik + MAP_GAP), satir * (MAP_CELL_HEIGHT + MAP_GAP),
                          genislik, MAP_CELL_HEIGHT)
            if i < self._current:
                # Açık temada altın dolgu yüzeyden az ayrılıyor; kenarı işaret tonunda.
                kenar = bitti["mark"] != bitti["fill"]
                boya.setPen(QPen(QColor(bitti["mark"]), 1) if kenar else Qt.PenStyle.NoPen)
                if kenar:
                    kutu = kutu.adjusted(0.5, 0.5, -0.5, -0.5)
                boya.setBrush(QColor(bitti["fill"]))
                yazi_rengi = bitti["on"]
            elif i == self._current:
                boya.setPen(QPen(QColor(simdi["ring"]), 2))
                boya.setBrush(Qt.BrushStyle.NoBrush)
                kutu = kutu.adjusted(1, 1, -1, -1)
                yazi_rengi = simdi["ring"]
            else:
                boya.setPen(QPen(QColor(renk["border_strong"]), 1))
                boya.setBrush(Qt.BrushStyle.NoBrush)
                kutu = kutu.adjusted(0.5, 0.5, -0.5, -0.5)
                yazi_rengi = renk["text_subtle"]
            boya.drawRoundedRect(kutu, RADIUS["xs"], RADIUS["xs"])
            boya.setPen(QColor(yazi_rengi))
            boya.drawText(kutu, Qt.AlignmentFlag.AlignCenter, str(i + 1))


class SessionPage(QWidget):
    """Bir provanın maddeleri, sırayla."""

    # Prova bitti: yarıda bırakıldı mı.
    finished = Signal(bool)

    def __init__(self, language: LanguageManager, store, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("role", "bare")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._language = language
        self._store = store
        self._mode = "light"
        self._items = []
        self._answers: dict[int, dict] = {}
        self._index = 0
        self._session_id = 0
        self._code = "tr"
        self._minutes = 0
        self._kind = ""
        self._started = 0.0
        self._shown_at = 0.0
        self._card = None
        self._running = False

        # Bölüm sınavının diliyle (prototip `.sinav`): soru solda, kartsız;
        # sağda dar yan panelde kalan süre, ince süre çizgisi, soru haritası,
        # klavye notu ve "Bitir". Yan panel sayfanın sağ kenarına yaslı.
        kok = QVBoxLayout(self)
        kok.setContentsMargins(0, 0, 0, 0)
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self._scroll.setProperty("role", "bare")
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        kok.addWidget(self._scroll)
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        dis = QVBoxLayout(sayfa)
        self._outer = dis
        kap = QWidget()
        kap.setProperty("role", "bare")
        satir = QHBoxLayout(kap)
        satir.setContentsMargins(0, 0, 0, 0)
        satir.setSpacing(0)
        self._frame = QWidget()
        self._frame.setProperty("role", "bare")
        self._frame.setMaximumWidth(QUESTION_WIDTH)
        self._frame.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        satir.addWidget(self._frame, 1, Qt.AlignmentFlag.AlignTop)
        satir.addSpacing(SIDE_GAP)
        satir.addStretch(0)
        satir.addWidget(self._build_side(), 0, Qt.AlignmentFlag.AlignTop)
        dis.addLayout(centered_row(kap))
        # Soru üstte sabit: sorular farklı boyda, ortalansa her soruda zıplardı.
        dis.addStretch(1)
        self._scroll.setWidget(sayfa)
        govde = QVBoxLayout(self._frame)
        govde.setContentsMargins(0, 0, 0, 0)
        govde.setSpacing(SPACING["sm"])
        # Sıra satırı (prototip `.soru-no`): "Teknik · 3 / 13".
        ust = QHBoxLayout()
        ust.setSpacing(SPACING["sm"])
        self._kind_label = QLabel()
        self._kind_label.setProperty("role", "run-position")
        ust.addWidget(self._kind_label)
        self._progress = QLabel()
        self._progress.setProperty("role", "run-position")
        ust.addWidget(self._progress)
        self._repeat = QLabel()
        self._repeat.setProperty("role", "chip")
        self._repeat.hide()
        ust.addWidget(self._repeat)
        ust.addStretch(1)
        govde.addLayout(ust)
        govde.addSpacing(2)
        self._card_slot = QVBoxLayout()
        self._card_slot.setContentsMargins(0, 0, 0, 0)
        govde.addLayout(self._card_slot)
        govde.addSpacing(SPACING["md"])

        alt = QHBoxLayout()
        # Güven açık seçim: "Eminim", "Tahmin ediyorum" ya da hiçbiri.
        self._sure = QPushButton()
        self._guess = QPushButton()
        for dugme, diger in ((self._sure, self._guess), (self._guess, self._sure)):
            dugme.setCheckable(True)
            dugme.setProperty("variant", "toggle-chip")
            dugme.setCursor(Qt.CursorShape.PointingHandCursor)
            dugme.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            dugme.toggled.connect(lambda on, d=diger: on and d.setChecked(False))
            alt.addWidget(dugme)
        alt.addStretch(1)
        self._next_button = QPushButton()
        self._next_button.setProperty("variant", "primary")
        self._next_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._next_button.clicked.connect(self.advance)
        alt.addWidget(self._next_button)
        govde.addLayout(alt)

        self._tick = QTimer(self)
        self._tick.setInterval(500)
        self._tick.timeout.connect(self._render_clock)
        self._fit_density()
        self.retranslate()

    def _build_side(self) -> QWidget:
        """Yan panel (prototip `.sinav-yan`): kalan süre, ince süre çizgisi,
        soru haritası, klavye notu ve "Bitir"."""
        yan = QWidget()
        yan.setProperty("role", "bare")
        yan.setFixedWidth(SIDE_WIDTH)
        duzen = QVBoxLayout(yan)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(0)
        self._clock_title = QLabel()
        self._clock_title.setProperty("role", "run-clock-title")
        duzen.addWidget(self._clock_title)
        self._clock = QLabel()
        self._clock.setProperty("role", "run-clock")
        duzen.addWidget(self._clock)
        duzen.addSpacing(8)
        self._time_bar = TimeBar()
        duzen.addWidget(self._time_bar)
        duzen.addSpacing(22)
        self._map = RunMap()
        duzen.addWidget(self._map)
        duzen.addSpacing(18)
        # Klavye notu (prototip `.alt-not`): dar sütunda satır kırıyor.
        self._hint = QLabel()
        self._hint.setProperty("role", "run-hint")
        self._hint.setWordWrap(True)
        duzen.addWidget(self._hint)
        duzen.addSpacing(SPACING["md"])
        self._finish_button = QPushButton()
        self._finish_button.setProperty("variant", "run-finish")
        self._finish_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._finish_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._finish_button.clicked.connect(self.request_finish)
        duzen.addWidget(self._finish_button)
        return yan

    # --- durum ---------------------------------------------------------------

    @property
    def running(self) -> bool:
        return self._running

    @property
    def items(self) -> list:
        return self._items

    @property
    def session_id(self) -> int:
        return self._session_id

    @property
    def elapsed(self) -> int:
        return int(time.monotonic() - self._started) if self._started else 0

    @property
    def shown_items(self) -> list:
        """Gösterilen maddeler. Erken "Bitir"de arkası hiç gösterilmedi:
        puana, tekrar kutusuna ve dökümlere girmiyor."""
        return self._items[:self._index + 1] if self._items else []

    def results(self, finished: bool) -> list[list[dict]]:
        return [interview_grade.grade(item, self._answers.get(i), finished)
                for i, item in enumerate(self.shown_items)]

    # --- akış ----------------------------------------------------------------

    def start(self, session_id: int, items: list, kind: str, code: str, minutes: int) -> None:
        self._session_id = session_id
        self._items = items
        self._kind = kind
        self._code = code
        self._minutes = minutes
        self._answers = {}
        self._index = 0
        self._started = time.monotonic()
        self._running = True
        self._tick.start()
        self._show()

    def _positions(self, index: int) -> int:
        return sum(len(item.keys) for item in self._items[:index])

    def _save(self, index: int, finished: bool = False) -> None:
        """Maddenin satırlarını yazar (gösterildiğinde cevapsız, sonra cevabıyla)."""
        item = self._items[index]
        sonuclar = interview_grade.grade(item, self._answers.get(index), finished)
        bas = self._positions(index)
        for k, (anahtar, kavram, yer, sonuc) in enumerate(
                zip(item.keys, item.concepts, item.places, sonuclar)):
            self._store.save_interview_item(
                self._session_id, bas + k, anahtar, kavram, item.type,
                json.dumps(yer, ensure_ascii=False), json.dumps(sonuc, ensure_ascii=False))

    def _show(self) -> None:
        item = self._items[self._index]
        self._shown_at = time.monotonic()
        self._save(self._index)
        numara = self._index + 1
        genislik = QUESTION_WIDTH
        if item.type == "mc":
            soru = item.payload["question"]
            # Kodlu soruda kod, vaka adımında senaryo solda; şıklar sağda.
            iki_sutun = has_code(soru) or bool(soru.get("split"))
            sinif = SplitQuestionCard if iki_sutun else QuestionCard
            kart = sinif(self._index, soru, PinnedLanguage(self._language, self._code), self._mode)
            kart.picked.connect(self._sync)
            if iki_sutun:
                genislik = CARD_WIDTH_CODE
            elif self._kind in ("behavioral", "english"):
                genislik = CARD_WIDTH_LONG
        elif item.type == "tf":
            kart = TfCard(numara, item, self._language, self._code, self._mode)
            kart.picked.connect(self._sync)
            if kart.split:
                genislik = CARD_WIDTH_CODE
        elif item.type == "voice":
            kart = VoiceCard(numara, item, self._language, self._code, self._mode)
            kart.picked.connect(self._sync)
        else:
            kart = MatchBoard(numara, item, self._language, self._mode)
            kart.picked.connect(self._sync)
            genislik = CARD_WIDTH_CODE
        self._card = kart
        self._frame.setMaximumWidth(genislik)
        while self._card_slot.count():
            eski = self._card_slot.takeAt(0).widget()
            if eski is not None:
                eski.deleteLater()
        self._card_slot.addWidget(kart)
        self._scroll.verticalScrollBar().setValue(0)
        for dugme in (self._sure, self._guess):
            dugme.setChecked(False)
            dugme.setVisible(item.type not in ("match", "voice"))
        self._repeat.setVisible(item.repeat)
        self._map.set_state(len(self._items), self._index)
        self.retranslate()
        self.setFocus()

    def _answer_now(self) -> dict:
        kart, item = self._card, self._items[self._index]
        cevap: dict = {"ms": int(1000 * (time.monotonic() - self._shown_at)),
                       "confidence": (interview_grade.GUESS if self._guess.isChecked()
                                      else interview_grade.SURE if self._sure.isChecked() else None)}
        if item.type == "match":
            cevap["pairs"] = dict(kart.pairs)
        elif item.type == "voice":
            cevap["checks"] = kart.selected
            cevap["model_seen"] = kart.model_seen
            cevap["confidence"] = None
        else:
            cevap["chosen"] = kart.selected
        return cevap

    def advance(self) -> None:
        if not self._running or self._card is None:
            return
        self._answers[self._index] = self._answer_now()
        self._save(self._index)
        if self._index + 1 >= len(self._items):
            self._end(False)
            return
        self._index += 1
        self._show()

    def request_finish(self) -> None:
        """"Bitir": kalan maddeler cevapsız kalır, prova bitmiş sayılır."""
        if not self._running:
            return
        self._answers[self._index] = self._answer_now()
        self._save(self._index)
        self._end(False)

    def abandon(self) -> None:
        """Ekrandan çıkılıyor: gösterilenler kayıtlı, prova yarıda bırakıldı."""
        if not self._running:
            return
        if self._card is not None:
            self._answers[self._index] = self._answer_now()
            self._save(self._index)
        self._end(True)

    def _end(self, abandoned: bool) -> None:
        self._running = False
        self._tick.stop()
        if not abandoned:
            for i in range(self._index + 1):
                self._save(i, finished=True)
        self.finished.emit(abandoned)

    def _sync(self) -> None:
        self._render_hint()

    # --- görünüm -------------------------------------------------------------

    def _render_clock(self) -> None:
        t = self._language.t
        toplam = self._minutes * 60
        kalan = toplam - self.elapsed
        renk = PALETTES.get(self._mode, PALETTES["light"])
        self._time_bar.set_colors(renk["surface_3"], renk["text"])
        self._time_bar.set_ratio(kalan / toplam if toplam else 0.0)
        if kalan >= 0:
            self._clock_title.setText(t("interview.time_left"))
            self._clock.setText(format_clock(kalan))
            self._clock.setStyleSheet("")
        else:
            # Süre yumuşak (K8): prova kesilmiyor, sayaç uyarı renginde artıya sayıyor.
            self._clock_title.setText(t("interview.time_over"))
            self._clock.setText("+" + format_clock(-kalan))
            self._clock.setStyleSheet(f"color: {renk['warning']};")
        if isinstance(self._card, VoiceCard) and self._running:
            self._card.set_elapsed(int(time.monotonic() - self._shown_at))

    def _render_hint(self) -> None:
        t = self._language.t
        if not self._items:
            return
        item = self._items[self._index]
        anahtar = {"mc": "interview.keys_mc", "tf": "interview.keys_tf",
                   "match": "interview.keys_match", "voice": "interview.keys_voice"}[item.type]
        self._hint.setText(t(anahtar))

    def _position(self) -> dict:
        """Başlıktaki sayaç: madde sırası; vaka provasında vaka sırası ("Vaka 2 / 3").

        Vakanın adımları kartta "Adım 1 / 4" diye yazıyor; başlık madde sayarsa
        iki sayaç aynı ekranda birbirine karışıyordu.
        """
        if self._kind != "case":
            return {"n": self._index + 1, "total": len(self._items)}
        vakalar = [m.concepts[0].split("#")[0] for m in self._items]
        sira = list(dict.fromkeys(vakalar))
        return {"n": sira.index(vakalar[self._index]) + 1, "total": len(sira)}

    def retranslate(self) -> None:
        t = self._language.t
        self._finish_button.setText(t("interview.finish"))
        self._sure.setText(t("interview.sure"))
        self._guess.setText(t("interview.guess"))
        self._repeat.setText(t("interview.repeat_tag"))
        if self._items:
            self._kind_label.setText(t(f"interview.kind_{self._kind}") + "  ·")
            self._progress.setText(t("interview.progress", **self._position()))
            son = self._index + 1 >= len(self._items)
            self._next_button.setText(t("interview.done") if son else t("interview.next"))
            if self._card is not None:
                self._card.retranslate()
            self._render_hint()
            self._render_clock()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self._map.set_mode(mode)
        if self._card is not None:
            self._card.set_mode(mode)
        self._render_clock()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._fit_density()

    def _fit_density(self) -> None:
        """Sayfa kenarları geniş düzenden (`tokens.PAGE`); alçak pencerede üst
        ve alt boşluk daralıyor (uzun davranışsal sorular taşmasın)."""
        dikey = TOP_GAP_COMPACT if self.height() < COMPACT_BELOW else TOP_GAP
        self._outer.setContentsMargins(PAGE["left"], dikey, PAGE["right"], SPACING["lg"])

    # --- klavye --------------------------------------------------------------

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if not self._running or self._card is None:
            super().keyPressEvent(event)
            return
        tus = event.key()
        harf = event.text().upper()
        item = self._items[self._index]
        if tus in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.advance()
            return
        if item.type == "voice":
            if Qt.Key.Key_1 <= tus <= Qt.Key.Key_6:
                self._card.toggle(tus - Qt.Key.Key_1)
                return
            if harf == "M":
                self._card.show_model()
                return
            super().keyPressEvent(event)
            return
        if tus == Qt.Key.Key_Space and item.type != "match":
            # Boşluk sırayla: emin → tahmin → seçilmedi.
            if self._sure.isChecked():
                self._guess.setChecked(True)
            elif self._guess.isChecked():
                self._guess.setChecked(False)
            else:
                self._sure.setChecked(True)
            return
        if item.type == "mc":
            secenek = None
            if Qt.Key.Key_1 <= tus <= Qt.Key.Key_9:
                secenek = tus - Qt.Key.Key_1
            elif len(harf) == 1 and "A" <= harf <= "H":
                secenek = ord(harf) - ord("A")
            if secenek is not None and secenek < len(self._card._tiles):  # noqa: SLF001
                self._card._pick(secenek)  # noqa: SLF001
                return
        elif item.type == "tf":
            dogru, yanlis = self._language.t("interview.tf_keys")
            if harf == dogru or tus == Qt.Key.Key_1:
                self._card.pick(True)
                return
            if harf == yanlis or tus == Qt.Key.Key_2:
                self._card.pick(False)
                return
        else:
            if tus == Qt.Key.Key_Up:
                self._card.set_active(self._card.active - 1)
                return
            if tus == Qt.Key.Key_Down:
                self._card.set_active(self._card.active + 1)
                return
            if len(harf) == 1 and harf in MATCH_LETTERS[:len(self._item_definitions())]:
                self._card.assign(self._card.active, MATCH_LETTERS.index(harf))
                return
        super().keyPressEvent(event)

    def _item_definitions(self) -> list:
        return self._items[self._index].payload.get("definitions", [])
