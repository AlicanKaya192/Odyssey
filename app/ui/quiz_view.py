"""Sınav görünümü (ui-taslak.md C7, F5).

Üç ekran var:

1. **Başlangıç kartı.** Kaç soru, ne kadar süre, geçme puanı üç küçük
   çipte; süre halkası kart açılınca boştan dolarak geliyor; varsa önceki
   denemenin notu. Sorular sekmeye dokunur dokunmaz açılsaydı süre, kişi daha
   ne olduğunu anlamadan işlemeye başlardı.
2. **Sorular, teker teker.** Üstte her soru için bir nokta (sıradaki vurgulu,
   cevaplananlar yeşil ya da kırmızı), sağ üstte süre. Şık seçilince harf
   rozeti esneyerek dolar; "Cevapla" denince doğru şık soldan sağa yeşille
   dolar, yanlış seçilen şık sallanır, açıklama belirir. Sonraki soru sağdan
   kayarak gelir. (0.8.3'e kadar bütün sorular tek sayfada listeleniyor ve
   en sonda toplu gönderiliyordu; prototipte bu akış seçildi.)
3. **Sonuç.** Puan halkası dolar, puan sayar; geçtiyse halka yeşil.

Süre dolunca sınav kendiliğinden bitiyor; cevaplanmamış sorular yanlış
sayılıyor. Her denemede sorular ve şıklar yeniden karışıyor
(`app/core/quiz_shuffle.py`).
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import Property, QEvent, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpacerItem,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.language import LanguageManager
from ..core.quiz_shuffle import prepare
from ..core.quiz_spots import WEAK_LIMIT, QuizSpots
from .attempt_history import REVIEW_NOTE, REVIEW_SPOT, quiz_answers, quiz_markdown, when
from ..resources.icons import icon, pixmap
from ..resources.theme.motion import DISTANCE, bounce, out_cubic
from ..resources.theme.tokens import PALETTES, SPACING, mix
from ..widgets import motion, richtext
from ..widgets.common import Card
from ..widgets.effects import theme_mode, theme_palette
from ..widgets.fade_stack import FORWARD, FadeStack
from ..widgets.timer_ring import TimerRing, format_clock

LETTERS = "ABCDEFGH"


class OptionTile(QFrame):
    """Tek bir şık: harf rozeti ve (zengin) metin; durumu kendisi çiziyor."""

    picked = Signal(int)

    def __init__(self, index: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._index = index
        # Rozetteki harf; boşsa sıradan (A, B, ...). Mülakat provasında D/Y.
        self.letter = ""
        self._selected = False
        self._result = ""        # "", "right", "wrong"
        self._pop = 1.0          # harf rozetinin esnemesi
        self._sweep = 0.0        # doğru şıkta soldan sağa dolan yeşil
        self._shake = 0.0        # yanlış şıkta sallanma
        self._home_x = 0
        self._hover = False
        self._enabled = True
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        # Zemini `paintEvent` yuvarlak çiziyor; QSS'in dikdörtgen zemini köşelerde
        # koyu parçalar bırakıyordu.
        self.setProperty("role", "bare")

        row = QHBoxLayout(self)
        row.setContentsMargins(52, 12, 16, 12)
        row.setSpacing(0)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label.setStyleSheet("background: transparent;")
        row.addWidget(self.label, 1)
        self.setMinimumHeight(50)

    def _prop(name):  # noqa: N805
        def get(self):
            return getattr(self, "_" + name)

        def set_(self, v):
            setattr(self, "_" + name, v)
            if name == "shake":
                x = round(DISTANCE["shake"] * math.sin(v * math.pi * 6) * (1 - v))
                self.move(self._home_x + x, self.y())
            self.update()
        return Property(float, get, set_)

    pop = _prop("pop")
    sweep = _prop("sweep")
    shake = _prop("shake")
    del _prop

    def set_selected(self, value: bool) -> None:
        if value and not self._selected:
            motion.animate_property(self, "pop", 1.0, "bounce", "linear", start=0.0)
        self._selected = value
        self.update()

    def set_result(self, result: str) -> None:
        self._result = result
        self._enabled = False
        self.setCursor(Qt.CursorShape.ArrowCursor)
        if result == "right":
            motion.animate_property(self, "sweep", 1.0, "long", "out", start=0.0)
        elif result == "wrong":
            self._home_x = self.x()
            motion.animate_property(self, "shake", 1.0, 300, "linear", start=0.0,
                                    on_done=lambda: self.move(self._home_x, self.y()))
        self.update()

    def event(self, e) -> bool:  # noqa: N802
        if e.type() in (QEvent.Type.HoverEnter, QEvent.Type.HoverLeave):
            self._hover = e.type() == QEvent.Type.HoverEnter
            self.update()
        return super().event(e)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._enabled and event.button() == Qt.MouseButton.LeftButton:
            self.picked.emit(self._index)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        yol = QPainterPath()
        yol.addRoundedRect(r, 14, 14)
        zemin = QColor(p["surface_alt"])
        cerceve = QColor(p["border_strong"] if self._hover and self._enabled else p["border"])
        if self._selected and not self._result:
            zemin = QColor(mix(p["surface_alt"], p["accent"], 0.10))
            cerceve = QColor(p["accent"])
        if self._result == "wrong":
            zemin = QColor(p["danger_soft"])
            cerceve = QColor(p["danger"])
        if self._result == "right":
            cerceve = QColor(p["success"])
        g.fillPath(yol, zemin)
        if self._sweep > 0:
            yesil = QColor(p["success"])
            yesil.setAlphaF(0.16)
            g.save()
            g.setClipPath(yol)
            g.fillRect(QRectF(r.left(), r.top(), r.width() * out_cubic(min(1.0, self._sweep)), r.height()), yesil)
            g.restore()
        g.setPen(QPen(cerceve, 1.5))
        g.drawPath(yol)

        # Harf rozeti.
        kutu = QRectF(14, self.height() / 2 - 13, 26, 26)
        rozet = QColor(p["field"])
        yazi = QColor(p["text_muted"])
        olcek = 1.0
        if self._result == "right":
            rozet, yazi = QColor(p["success"]), QColor("#FFFFFF")
        elif self._result == "wrong":
            rozet, yazi = QColor(p["danger"]), QColor("#FFFFFF")
        elif self._selected:
            rozet, yazi = QColor(p["accent"]), QColor("#FFFFFF")
            olcek = bounce(self._pop)
        g.save()
        g.translate(kutu.center())
        g.scale(olcek, olcek)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(rozet)
        g.drawRoundedRect(QRectF(-13, -13, 26, 26), 8, 8)
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.Bold)
        g.setFont(f)
        g.setPen(yazi)
        g.drawText(QRectF(-13, -13, 26, 26), Qt.AlignmentFlag.AlignCenter,
                   self.letter or LETTERS[self._index])
        g.restore()


class QuestionCard(QFrame):
    """Tek bir soru: metin, şıklar, cevaplayınca açıklama."""

    answered = Signal(bool)  # doğru mu
    picked = Signal()        # şık seçildi ("Cevapla" etkinleşsin)

    def __init__(self, index: int, question: dict, language: LanguageManager, mode: str = "light") -> None:
        super().__init__()
        self._question = question
        self._language = language
        self._mode = mode
        self._index = index
        self._total = 0
        self._selected: int | None = None
        self._answered = False
        self.setProperty("role", "bare")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING["sm"] + 1)

        self._text = QLabel()
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setProperty("role", "question")
        layout.addWidget(self._text)
        layout.addSpacing(SPACING["sm"])

        self._tiles: list[OptionTile] = []
        options = language.pick(question.get("options"), []) or []
        for position, _ in enumerate(options):
            tile = OptionTile(position)
            tile.picked.connect(self._pick)
            self._tiles.append(tile)
            layout.addWidget(tile)

        # Açıklama ampullü, dolgulu bir kutuda; cevaplanınca belirir.
        self._feedback = QFrame()
        self._feedback.setProperty("role", "qwhy")
        self._feedback.hide()
        fb = QHBoxLayout(self._feedback)
        fb.setContentsMargins(SPACING["md"], 12, SPACING["md"], 12)
        fb.setSpacing(SPACING["sm"])
        ampul = QLabel("💡")
        ampul.setFixedWidth(20)
        ampul.setAlignment(Qt.AlignmentFlag.AlignTop)
        fb.addWidget(ampul)
        self._feedback_text = QLabel()
        self._feedback_text.setWordWrap(True)
        self._feedback_text.setTextFormat(Qt.TextFormat.RichText)
        self._feedback_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._feedback_text.setProperty("role", "qwhy-text")
        fb.addWidget(self._feedback_text, 1)
        layout.addSpacing(SPACING["xs"])
        layout.addWidget(self._feedback)
        self.retranslate()

    @property
    def question(self) -> dict:
        return self._question

    @property
    def selected(self) -> int | None:
        return self._selected

    @property
    def is_correct(self) -> bool:
        return self._selected == int(self._question.get("answer", -1))

    @property
    def is_answered(self) -> bool:
        return self._answered

    def _pick(self, index: int) -> None:
        if self._answered:
            return
        self._selected = index
        for tile in self._tiles:
            tile.set_selected(tile._index == index)  # noqa: SLF001
        self.picked.emit()

    def reveal(self) -> None:
        """Doğru cevabı ve açıklamayı gösterir."""
        if self._answered:
            return
        self._answered = True
        dogru = int(self._question.get("answer", -1))
        for tile in self._tiles:
            if tile._index == dogru:  # noqa: SLF001
                tile.set_result("right")
            elif tile._index == self._selected:  # noqa: SLF001
                tile.set_result("wrong")
            else:
                tile.set_result("")
        self._render_feedback()
        self._feedback.show()
        self.answered.emit(self.is_correct)

    def _render_feedback(self) -> None:
        dogru = int(self._question.get("answer", -1))
        bas = (self._language.t("quiz.correct") if self.is_correct
               else self._language.t("quiz.correct_is", letter=LETTERS[dogru] if 0 <= dogru < len(LETTERS) else "?"))
        aciklama = self._language.pick(self._question.get("explanation")) or ""
        renk = PALETTES.get(self._mode, PALETTES["light"])["text"]
        self._feedback_text.setText(
            f"<b style='color:{renk}'>{bas}</b> " + richtext.render(aciklama, self._mode))

    def retranslate(self, total: int = 0) -> None:
        self._total = total or self._total
        metin = richtext.render(self._language.pick(self._question.get("text")), self._mode)
        self._text.setText(f"{self._index + 1}. {metin}")
        options = self._language.pick(self._question.get("options"), []) or []
        for tile, option in zip(self._tiles, options):
            tile.label.setText(richtext.render(option, self._mode))
        if self._answered:
            self._render_feedback()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.retranslate(self._total)


class ProgressDots(QWidget):
    """Soru noktaları: sıradaki vurgulu, cevaplananlar yeşil/kırmızı."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._marks: list[str] = []
        self._current = 0
        self.setFixedHeight(6)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_state(self, marks: list[str], current: int) -> None:
        self._marks, self._current = list(marks), current
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        n = len(self._marks)
        if not n:
            return
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        bosluk = 6
        w = (self.width() - bosluk * (n - 1)) / n
        for i, mark in enumerate(self._marks):
            renk = {"ok": p["success"], "bad": p["danger"]}.get(mark) or (p["accent"] if i == self._current else p["surface_alt"])
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(QColor(renk))
            g.drawRoundedRect(QRectF(i * (w + bosluk), 0, w, 5), 2.5, 2.5)


class ScoreRing(QWidget):
    """Sonuç halkası: dolar, ortadaki puan sayar."""

    def __init__(self, size: int = 150, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self._passed = True
        self._caption = ""
        self.setFixedSize(size, size)

    def _get(self) -> float:
        return self._value

    def _set(self, v: float) -> None:
        self._value = v
        self.update()

    value = Property(float, _get, _set)

    def show_score(self, score: int, passed: bool, caption: str) -> None:
        self._passed, self._caption = passed, caption
        motion.animate_property(self, "value", float(score), 1100, "out", start=0.0)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        k = 9
        r = QRectF(k / 2 + 1, k / 2 + 1, self.width() - k - 2, self.height() - k - 2)
        g.setPen(QPen(QColor(p["surface_alt"]), k))
        g.drawEllipse(r)
        g.setPen(QPen(QColor(p["success"] if self._passed else p["danger"]), k,
                      Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self._value > 0:
            g.drawArc(r, 90 * 16, -int(360 * 16 * self._value / 100))
        f = QFont(self.font())
        f.setPixelSize(34)
        f.setWeight(QFont.Weight.Bold)
        g.setFont(f)
        g.setPen(QColor(p["text"]))
        g.drawText(QRectF(0, self.height() / 2 - 30, self.width(), 42), Qt.AlignmentFlag.AlignCenter, str(round(self._value)))
        f.setPixelSize(12)
        f.setWeight(QFont.Weight.DemiBold)
        g.setFont(f)
        g.setPen(QColor(p["text_muted"]))
        g.drawText(QRectF(0, self.height() / 2 + 12, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self._caption)


class QuizMedallion(QWidget):
    """Başlangıç kartının tepesindeki simgeli madalyon (rozet ve seviye
    kartlarındaki gibi): vurgu renginde yumuşak daire, içinde pano simgesi."""

    SIZE = 64

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.setPen(Qt.PenStyle.NoPen)
        dis = QColor(p["accent"])
        dis.setAlpha(36)
        g.setBrush(dis)
        g.drawEllipse(QRectF(0, 0, self.SIZE, self.SIZE))
        ic = QColor(p["accent"])
        ic.setAlpha(70)
        g.setBrush(ic)
        g.drawEllipse(QRectF(9, 9, self.SIZE - 18, self.SIZE - 18))
        simge = pixmap("clipboard-check", p["accent"], 26)
        g.drawPixmap(int((self.SIZE - 26) / 2), int((self.SIZE - 26) / 2), simge)


class StatTile(QFrame):
    """Küçük sayı kutusu: büyük değer, altında etiket (sonuç ve başlangıç)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("qstat")
        duzen = QVBoxLayout(self)
        duzen.setContentsMargins(10, 9, 10, 9)
        duzen.setSpacing(1)
        self._value = QLabel()
        self._value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        duzen.addWidget(self._value)
        self._caption = QLabel()
        self._caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        duzen.addWidget(self._caption)
        self._tone = "text"

    def set_values(self, value: str, caption: str, tone: str = "text") -> None:
        self._value.setText(value)
        self._caption.setText(caption)
        self._tone = tone
        self.apply_palette()

    def apply_palette(self) -> None:
        p = theme_palette()
        self.setStyleSheet(
            f"QFrame#qstat {{ background: {p['surface_alt']}; border-radius: 12px; }}"
            f"QFrame#qstat QLabel {{ background: transparent; }}"
        )
        self._value.setStyleSheet(f"color: {p[self._tone]}; font-size: 20px; font-weight: 700;")
        self._caption.setStyleSheet(f"color: {p['text_muted']}; font-size: 12px; font-weight: 600;")


class QuizView(QWidget):
    """Bir alt bölümün sınavı: başlangıç kartı, sorular, sonuç."""

    completed = Signal(int, bool)  # puan, geçti mi
    # Sonuç ekranındaki "devam" düğmesi: bölümün bir sonraki adımına geç.
    advance = Signal()
    # Sorular açıldı (True) ya da sınav bitti / bırakıldı (False); sınav
    # sürerken bölümün not paneli kapalı.
    running_changed = Signal(bool)
    # Zayıf konu: "Derse git" ile dersin bu çapasına (bkz. `core.quiz_spots`),
    # "Nota git" ile bölümün kaçıncı notunun hangi çapasına.
    lesson_requested = Signal(str)
    note_requested = Signal(int, str)

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._language = language
        self._cards: list[QuestionCard] = []
        self._questions: list[dict] = []
        self._advance_label: str | None = None
        self._pass_score = 70
        self._mode = "light"
        self._current = 0
        self._marks: list[str] = []

        self._time_limit = 0
        self._left = 0
        self._untimed = False
        self._finished = False
        self._previous_score: int | None = None
        self._previous_passed = False
        self._last_score = 0
        self._last_correct = 0
        # Geçmiş denemeler: bölüm ekranı sağlıyor (`set_history_provider`).
        self._history_provider = None
        # Zayıf konunun aranacağı ders metni: bölüm ekranı veriyor (genel
        # tekrarda boş). Başlıklar dil başına bir kez bulunuyor.
        self.lesson_source = lambda: ""
        self.notes_source = lambda: []
        self._spots: QuizSpots | None = None
        self._spots_language = ""
        self._review_view = None
        self._review_back = 0
        self._review_attempts: list[dict] = []

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self._stack = QStackedWidget()
        # Başlangıç ve sonuç kartları uzadı (0.9.2: madalyon, özet, sayı
        # kutuları); alçak pencerede kırpılmasınlar diye kaydırma alanında.
        self._stack.addWidget(self._scrolled(self._build_start_page()))
        self._stack.addWidget(self._build_quiz_page())
        self._stack.addWidget(self._scrolled(self._build_result_page()))
        self._stack.addWidget(self._build_review_page())
        layout.addWidget(self._stack)

    # --- sayfalar -------------------------------------------------------------

    def _centered(self, card: QWidget, width: int) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(SPACING["xl"], SPACING["xl"], SPACING["xl"], SPACING["xl"])
        outer.addStretch(1)
        row = QHBoxLayout()
        row.addStretch(1)
        card.setMaximumWidth(width)
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        row.addWidget(card, 10)
        row.addStretch(1)
        outer.addLayout(row)
        outer.addStretch(2)
        return page

    def _scrolled(self, page: QWidget) -> QScrollArea:
        alan = QScrollArea()
        alan.setWidgetResizable(True)
        alan.setFrameShape(QFrame.Shape.NoFrame)
        alan.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        alan.setWidget(page)
        return alan

    def _build_start_page(self) -> QWidget:
        card = Card(mode=self._mode, padding=30)
        card.setProperty("variant", "qcard")
        self._start_card = card
        # Diğer ekranların kartları gibi (rozet, seviye, neler yeni): üstte
        # madalyon, başlık, ne olacağını anlatan kısa yazı (0.9.2).
        card.body.addWidget(QuizMedallion(), 0, Qt.AlignmentFlag.AlignHCenter)
        card.body.addSpacing(SPACING["sm"])
        self._start_title = QLabel()
        self._start_title.setProperty("role", "qcard-title")
        self._start_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self._start_title)
        self._start_text = QLabel()
        self._start_text.setProperty("role", "muted")
        self._start_text.setWordWrap(True)
        self._start_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self._start_text)
        card.body.addSpacing(SPACING["sm"])

        # Soru sayısı, süre ve geçme puanı üç çipte (önce tek cümleydi).
        cips = QHBoxLayout()
        cips.setSpacing(SPACING["sm"])
        cips.addStretch(1)
        self._chip_count = QPushButton()
        self._chip_time = QPushButton()
        self._chip_pass = QPushButton()
        for c, v in ((self._chip_count, "chip"), (self._chip_time, "chip"), (self._chip_pass, "chip-accent")):
            c.setProperty("variant", v)
            c.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            c.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            cips.addWidget(c)
        cips.addStretch(1)
        card.body.addLayout(cips)
        # Alçak pencerede (1280×800) kart kaydırma çubuğu çıkarıyordu
        # (68 px, 28 Ekim); bu iki boşluk ve sayfa kenarı orada daralıyor
        # (`resizeEvent`).
        self._start_gaps = [QSpacerItem(0, SPACING["lg"]), QSpacerItem(0, 22)]
        card.body.addItem(self._start_gaps[0])

        self._preview_ring = TimerRing(132, 9)
        card.body.addWidget(self._preview_ring, 0, Qt.AlignmentFlag.AlignHCenter)
        card.body.addItem(self._start_gaps[1])

        self._previous_label = QLabel()
        self._previous_label.setWordWrap(True)
        self._previous_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._previous_label.hide()
        card.body.addWidget(self._previous_label)
        # Önceki denemeler varsa özet: en iyi, son, kaç deneme.
        self._start_stats_row = QWidget()
        self._start_stats_row.setProperty("role", "bare")
        satir = QHBoxLayout(self._start_stats_row)
        satir.setContentsMargins(0, 0, 0, 0)
        satir.setSpacing(SPACING["sm"])
        self._start_stats = [StatTile() for _ in range(3)]
        for kutu in self._start_stats:
            satir.addWidget(kutu, 1)
        self._start_stats_row.hide()
        card.body.addWidget(self._start_stats_row)
        card.body.addSpacing(SPACING["sm"])

        self._start_button = QPushButton()
        self._start_button.setProperty("variant", "primary")
        self._start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_button.clicked.connect(self._start)
        card.body.addWidget(self._start_button)
        # Geçmiş denemeler: hangi soruya ne cevap verildi, doğrusu ne.
        self._history_button = QPushButton()
        self._history_button.setProperty("variant", "ghost")
        self._history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._history_button.clicked.connect(lambda: self._open_review(0))
        self._history_button.hide()
        card.body.addWidget(self._history_button)
        self._start_keys = QLabel()
        self._start_keys.setProperty("role", "muted")
        self._start_keys.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addSpacing(SPACING["xs"])
        card.body.addWidget(self._start_keys)
        sayfa = self._centered(card, 460)
        self._start_outer = sayfa.layout()
        self._start_short = False
        return sayfa

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        # Olağan düzenin boyu bir kez ölçülüp saklanıyor (gidip gelmesin).
        alan = self._stack.widget(0)
        if not self._start_short:
            self._start_need = alan.widget().sizeHint().height()
        kisa = alan.viewport().height() < self._start_need
        if kisa == self._start_short:
            return
        self._start_short = kisa
        kenar = SPACING["sm"] if kisa else SPACING["xl"]
        self._start_outer.setContentsMargins(SPACING["xl"], kenar, SPACING["xl"], kenar)
        for bosluk, olagan in zip(self._start_gaps, (SPACING["lg"], 22)):
            bosluk.changeSize(0, SPACING["sm"] if kisa else olagan)
        self._start_card.body.setContentsMargins(*(4 * [22 if kisa else 30]))
        self._start_card.body.invalidate()

    def _build_quiz_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll = scroll

        card = Card(mode=self._mode, padding=30)
        card.setProperty("variant", "qcard")
        self._question_card = card
        ust = QHBoxLayout()
        ust.setSpacing(12)
        # "Soru 3 / 10": çubuktaki bölmeleri saymak gerekmesin.
        self._q_number = QLabel()
        self._q_number.setProperty("role", "qtime")
        ust.addWidget(self._q_number)
        self._dots = ProgressDots()
        ust.addWidget(self._dots, 1)
        # Kalan süre kartın içinde, saat simgesiyle (önce sağ üstte ayrı bir
        # halkaydı; prototipte sayaç sorunun başında duruyor).
        self._clock_icon = QLabel()
        self._clock_icon.setFixedSize(15, 15)
        ust.addWidget(self._clock_icon)
        self._counter = QLabel()
        self._counter.setProperty("role", "qtime")
        ust.addWidget(self._counter)
        card.body.addLayout(ust)
        card.body.addSpacing(18 - SPACING["sm"])

        # Sorular yığında; sonraki soru sağdan kayarak geliyor. Yığın kartın
        # zeminini göstermeli: genel `QWidget` kuralı onu sayfa zemininde
        # boyuyor ve kartın ortasında koyu bir dikdörtgen kalıyordu.
        self._questions_stack = FadeStack(drop_old=True)
        self._questions_stack.setProperty("role", "bare")
        card.body.addWidget(self._questions_stack)

        alt = QHBoxLayout()
        # Klavyeyle cevaplanabildiğini söyleyen küçük not (fare şart değil).
        self._keys_hint = QLabel()
        self._keys_hint.setProperty("role", "muted")
        alt.addWidget(self._keys_hint, 0, Qt.AlignmentFlag.AlignVCenter)
        alt.addStretch(1)
        self._answer_button = QPushButton()
        self._answer_button.setProperty("variant", "primary")
        self._answer_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._answer_button.clicked.connect(self._on_answer)
        alt.addWidget(self._answer_button)
        card.body.addSpacing(SPACING["md"])
        card.body.addLayout(alt)

        holder = self._centered(card, 640)
        scroll.setWidget(holder)
        layout.addWidget(scroll)
        return page

    def _build_result_page(self) -> QWidget:
        card = Card(mode=self._mode, padding=30)
        card.setProperty("variant", "qcard")
        self._result_card = card
        self._score_ring = ScoreRing(150)
        card.body.addWidget(self._score_ring, 0, Qt.AlignmentFlag.AlignHCenter)
        card.body.addSpacing(22 - SPACING["sm"])
        self._result_title = QLabel()
        self._result_title.setProperty("role", "qcard-title")
        self._result_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.body.addWidget(self._result_title)
        self._result_detail = QLabel()
        self._result_detail.setProperty("role", "muted")
        self._result_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._result_detail.setWordWrap(True)
        card.body.addWidget(self._result_detail)
        card.body.addSpacing(SPACING["md"])
        # Doğru / yanlış / boş / süre (0.9.2): tek sayı "neredeyim" demiyordu.
        satir = QHBoxLayout()
        satir.setSpacing(SPACING["sm"])
        self._result_stats = [StatTile() for _ in range(4)]
        for kutu in self._result_stats:
            satir.addWidget(kutu, 1)
        card.body.addLayout(satir)
        card.body.addSpacing(SPACING["md"])
        # Zayıf konu: yanlış soruların en çok gösterdiği ders başlıkları.
        self._weak_box = QWidget()
        self._weak_box.setProperty("role", "bare")
        zayif = QVBoxLayout(self._weak_box)
        zayif.setContentsMargins(0, 0, 0, SPACING["md"])
        zayif.setSpacing(2)
        self._weak_title = QLabel()
        self._weak_title.setProperty("role", "muted")
        zayif.addWidget(self._weak_title)
        zayif.addSpacing(SPACING["xs"])
        self._weak_buttons: list[QPushButton] = []
        for _ in range(WEAK_LIMIT):
            dugme = QPushButton()
            dugme.setProperty("variant", "toc")
            dugme.setCursor(Qt.CursorShape.PointingHandCursor)
            dugme.clicked.connect(lambda _=False, d=dugme: self._go_spot(d.property("spot")))
            zayif.addWidget(dugme)
            self._weak_buttons.append(dugme)
        self._weak_box.hide()
        card.body.addWidget(self._weak_box)
        # Üç düğme tek satırda dar kartta sığmıyor, yazılar kırpılıyordu
        # ("Yanlışlarımı gör" → "nlışlarımı g"). Üstte ikincil ikisi eşit
        # genişlikte yan yana, altta "devam" tam genişlikte.
        dugmeler = QHBoxLayout()
        dugmeler.setSpacing(SPACING["sm"])
        self._retry_button = QPushButton()
        self._retry_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._retry_button.clicked.connect(self._reset)
        dugmeler.addWidget(self._retry_button, 1)
        self._review_button = QPushButton()
        self._review_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._review_button.clicked.connect(lambda: self._open_review(2))
        self._review_button.hide()
        dugmeler.addWidget(self._review_button, 1)
        card.body.addLayout(dugmeler)
        self._advance_button = QPushButton()
        self._advance_button.setProperty("variant", "primary")
        self._advance_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._advance_button.clicked.connect(lambda: self.advance.emit())
        self._advance_button.hide()
        card.body.addSpacing(SPACING["sm"])
        card.body.addWidget(self._advance_button)
        return self._centered(card, 460)

    def _build_review_page(self) -> QWidget:
        """Geçmiş denemelerin dökümü: üstte geri, deneme seçimi ve "yalnızca
        yanlışlar"; altında soru soru belge."""
        page = QWidget()
        page.setProperty("role", "bare")
        duzen = QVBoxLayout(page)
        duzen.setContentsMargins(SPACING["lg"], SPACING["md"], SPACING["lg"], 0)
        duzen.setSpacing(SPACING["sm"])
        ust = QHBoxLayout()
        ust.setSpacing(SPACING["sm"])
        self._review_back_button = QPushButton()
        self._review_back_button.setProperty("variant", "ghost")
        self._review_back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._review_back_button.clicked.connect(lambda: self._stack.setCurrentIndex(self._review_back))
        ust.addWidget(self._review_back_button)
        self._review_title = QLabel()
        self._review_title.setProperty("role", "qcard-title")
        ust.addWidget(self._review_title)
        ust.addStretch(1)
        from ..widgets.common import DropdownBox

        self._review_pick = DropdownBox()
        self._review_pick.setMinimumWidth(240)
        self._review_pick.currentIndexChanged.connect(lambda _: self._render_review())
        ust.addWidget(self._review_pick)
        self._review_only_wrong = QPushButton()
        self._review_only_wrong.setCheckable(True)
        self._review_only_wrong.setProperty("variant", "toggle-chip")
        self._review_only_wrong.setChecked(True)
        self._review_only_wrong.setCursor(Qt.CursorShape.PointingHandCursor)
        self._review_only_wrong.toggled.connect(lambda _: self._render_review())
        ust.addWidget(self._review_only_wrong)
        duzen.addLayout(ust)
        self._review_holder = QVBoxLayout()
        duzen.addLayout(self._review_holder, 1)
        return page

    @property
    def in_progress(self) -> bool:
        """Sorular açık ve sınav bitmedi mi."""
        return bool(self._cards) and not self._finished and self._stack.currentIndex() == 1

    def abandon(self) -> None:
        """Süren denemeyi iptal eder (kaydedilmiyor); başlangıç kartına döner."""
        self._timer.stop()
        self._clear()
        self._show_start()

    def set_history_provider(self, provider) -> None:
        """Geçmiş denemeleri veren çağrı (en yenisi başta)."""
        self._history_provider = provider
        self._sync_history_button()

    def partial_answers(self) -> str:
        """Süren denemede cevaplanan soruların cevapları (JSON); hiç yoksa ""."""
        cevaplanan = [kart for kart in self._cards if kart.is_answered]
        return quiz_answers(cevaplanan) if cevaplanan else ""

    def last_answers(self) -> str:
        """Son bitirilen denemenin cevapları (JSON), kaydetmek için."""
        return quiz_answers(self._cards)

    def _attempts(self) -> list[dict]:
        return self._history_provider() if self._history_provider else []

    def _sync_history_button(self) -> None:
        denemeler = self._attempts()
        sayi = len(denemeler)
        self._history_button.setVisible(sayi > 0)
        if sayi:
            self._history_button.setText(self._language.t("quiz_history.open", count=sayi))
        # Başlangıç kartında özet: en iyi puan, son puan, deneme sayısı.
        # Yarıda bırakılan denemenin puanı sayılmıyor.
        biten = [d for d in denemeler if not d.get("abandoned")]
        self._start_stats_row.setVisible(bool(biten))
        if biten:
            t = self._language.t
            en_iyi = max(int(d.get("score", 0)) for d in biten)
            son = biten[0]
            ton = "success" if son.get("passed") else "danger"
            for kutu, (deger, ad, renk) in zip(self._start_stats, (
                    (str(en_iyi), t("quiz.stat_best"), "success" if en_iyi >= self._pass_score else "text"),
                    (str(int(son.get("score", 0))), t("quiz.stat_last"), ton),
                    (str(len(biten)), t("quiz.stat_attempts"), "text"))):
                kutu.set_values(deger, ad, renk)
        # Özet varken "önceki denemende %X" satırı tekrar olur.
        if biten:
            self._previous_label.hide()

    def _open_review(self, back: int) -> None:
        self._review_attempts = self._attempts()
        if not self._review_attempts:
            return
        self._review_back = back
        if self._review_view is None:
            from .lesson_view import LessonView

            self._review_view = LessonView(self._language, compact=False)
            self._review_view.action.connect(self._on_review_action)
            self._review_view.set_mode(self._mode)
            self._review_holder.addWidget(self._review_view)
        self._fill_review_pick()
        self._stack.setCurrentIndex(3)

    def _fill_review_pick(self) -> None:
        t = self._language.t
        self._review_pick.blockSignals(True)
        secili = max(0, self._review_pick.currentIndex())
        self._review_pick.clear()
        for deneme in self._review_attempts:
            zaman = when(self._language, deneme["created_at"])
            if deneme.get("abandoned"):
                self._review_pick.addItem(t("quiz_history.item_abandoned", when=zaman))
                continue
            isaret = "✓" if deneme["passed"] else "✕"
            self._review_pick.addItem(
                t("quiz_history.item", when=zaman, score=deneme["score"], mark=isaret))
        self._review_pick.setCurrentIndex(min(secili, len(self._review_attempts) - 1)
                                          if self._stack.currentIndex() == 3 else 0)
        self._review_pick.blockSignals(False)
        self._render_review()

    def _render_review(self) -> None:
        if self._review_view is None or not self._review_attempts:
            return
        i = max(0, self._review_pick.currentIndex())
        deneme = self._review_attempts[min(i, len(self._review_attempts) - 1)]
        self._review_view.show_text(quiz_markdown(
            self._language, self._questions, deneme, self._review_only_wrong.isChecked(),
            spot_for=self._spot_for))

    # --- yükleme --------------------------------------------------------------

    def show_quiz(self, path: Path, pass_score: int = 70, time_limit_sec: int = 0,
                  previous_score: int | None = None, previous_passed: bool = False,
                  untimed: bool = False) -> None:
        """Sınav dosyasını yükler ve başlangıç kartını gösterir."""
        self._pass_score = pass_score
        self._untimed = bool(untimed)
        self._time_limit = max(0, int(time_limit_sec))
        self._previous_score = previous_score
        self._previous_passed = previous_passed
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
        self._questions = data.get("questions", [])
        self._spots = None
        self._clear()
        self._show_start()

    def set_untimed(self, value: bool) -> None:
        """Süre ayarını o an uygular; sınav açıkken de (sayaç baştan başlar)."""
        value = bool(value)
        if value == self._untimed:
            return
        self._untimed = value
        if self._stack.currentIndex() == 0:
            self._show_start()
            return
        if self._finished:
            return
        if value:
            self._timer.stop()
        elif self._time_limit:
            self._left = self._time_limit
            self._timer.start()
        self._render_clock()

    def _show_start(self) -> None:
        self._timer.stop()
        self._stack.setCurrentIndex(0)
        self.running_changed.emit(False)
        self._sync_history_button()
        self._preview_ring.set_untimed(self._untimed)
        self._preview_ring.set_total(self._time_limit)
        self.retranslate()
        if self.isVisible():
            self._preview_ring.play_fill()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._stack.currentIndex() == 0:
            self._preview_ring.play_fill()

    def _clear(self) -> None:
        self._finished = False
        for card in self._cards:
            if self._questions_stack.indexOf(card) >= 0:
                self._questions_stack.removeWidget(card)
            card.deleteLater()
        self._cards = []
        self._marks = []
        self._current = 0

    # --- akış -----------------------------------------------------------------

    def _start(self) -> None:
        self._clear()
        # Sorunun dosyadaki sırası saklanıyor: geçmiş denemede hangi soru
        # olduğu karıştırmadan sonra da bilinsin.
        sirali = [dict(q, _index=i) for i, q in enumerate(self._questions)]
        for index, question in enumerate(prepare(sirali)):
            card = QuestionCard(index, question, self._language, self._mode)
            card.answered.connect(self._on_answered)
            card.picked.connect(self._sync_question_ui)
            self._cards.append(card)
        if not self._cards:
            return
        self._marks = [""] * len(self._cards)
        # Yığında yalnızca o anki soru duruyor. Hepsi dururken yığındaki her
        # değişiklikte Qt on kartın zengin metin yüksekliğini baştan
        # hesaplıyordu; sonraki soruya geçiş 60 ms takılıyordu (ölçüldü).
        self._questions_stack.addWidget(self._cards[0])
        self._questions_stack.setCurrentWidget(self._cards[0])
        self._stack.setCurrentIndex(1)
        self._started_at = time.monotonic()
        self.running_changed.emit(True)
        self._scroll.verticalScrollBar().setValue(0)
        self._sync_question_ui()
        # Klavyeyle cevaplanabilsin: tuşlar sınava gelsin (`keyPressEvent`).
        self.setFocus(Qt.FocusReason.OtherFocusReason)
        if not self._untimed and self._time_limit:
            self._left = self._time_limit
            self._timer.start()
        self._render_clock()

    def _render_clock(self) -> None:
        """Karttaki saat: kalan süre, azalınca uyarı ve tehlike renginde."""
        p = PALETTES.get(self._mode, PALETTES["light"])
        if self._untimed or not self._time_limit:
            self._counter.setText(self._language.t("quiz.chip_untimed"))
            renk = p["text_muted"]
        else:
            self._counter.setText(format_clock(self._left))
            oran = self._left / self._time_limit
            renk = p["danger"] if oran <= 0.1 else p["warning"] if oran <= 0.25 else p["text_muted"]
        self._counter.setStyleSheet(f"color: {renk};")
        self._clock_icon.setPixmap(pixmap("clock", renk, 15))

    def _sync_question_ui(self) -> None:
        self._dots.set_state(self._marks, self._current)
        self._q_number.setText(self._language.t("quiz.question", current=self._current + 1,
                                                total=len(self._cards)))
        self._render_clock()
        card = self._cards[self._current]
        if card.is_answered:
            son = self._current == len(self._cards) - 1
            self._answer_button.setText(self._language.t("quiz.see_result" if son else "quiz.next") + ("" if son else "  →"))
        else:
            self._answer_button.setText(self._language.t("quiz.answer"))
        self._answer_button.setEnabled(card.is_answered or card.selected is not None)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        """1-4 ya da A-D şık seçer, Enter / boşluk cevaplar ya da ilerletir.

        Alican istedi: fareyle tek tek tıklamak sınavı yavaşlatıyordu.
        Yalnızca sorular açıkken; odak bir yazı alanındaysa tuş oraya gider
        (yazı alanı olayı kendisi kullanıyor, buraya çıkmıyor).
        """
        if self.in_progress:
            card = self._cards[self._current]
            tus = event.key()
            secim = None
            if Qt.Key.Key_1 <= tus <= Qt.Key.Key_9:
                secim = tus - Qt.Key.Key_1
            elif Qt.Key.Key_A <= tus <= Qt.Key.Key_H and not event.modifiers() & (
                    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier):
                secim = tus - Qt.Key.Key_A
            if secim is not None:
                secenekler = self._language.pick(card.question.get("options"), []) or []
                if secim < len(secenekler) and not card.is_answered:
                    card._pick(secim)  # noqa: SLF001
                    self._sync_question_ui()
                event.accept()
                return
            if tus in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
                if self._answer_button.isEnabled():
                    self._on_answer()
                event.accept()
                return
        super().keyPressEvent(event)

    def _on_answer(self) -> None:
        card = self._cards[self._current]
        if not card.is_answered:
            if card.selected is None:
                return
            card.reveal()
            return
        if self._current + 1 < len(self._cards):
            self._current += 1
            eski = self._questions_stack.currentWidget()
            yeni = self._cards[self._current]
            if self._questions_stack.indexOf(yeni) < 0:
                self._questions_stack.addWidget(yeni)
            self._questions_stack.slide_to(yeni, FORWARD)
            if eski is not None and eski is not yeni:
                self._questions_stack.removeWidget(eski)
            self._sync_question_ui()
        else:
            self._finish()

    def _on_answered(self, correct: bool) -> None:
        self._marks[self._current] = "ok" if correct else "bad"
        self._sync_question_ui()
        # Sıradaki kart kişi açıklamayı okurken yığına girip hazırlanıyor:
        # ilk gösterimdeki stil eşleştirmesi geçişi takılttırıyordu.
        QTimer.singleShot(80, self, self._prepare_next)

    def _prepare_next(self) -> None:
        sira = self._current + 1
        if sira >= len(self._cards):
            return
        kart = self._cards[sira]
        if self._questions_stack.indexOf(kart) < 0:
            self._questions_stack.addWidget(kart)
        kart.ensurePolished()
        for cocuk in kart.findChildren(QWidget):
            cocuk.ensurePolished()
        if kart.layout() is not None:
            kart.layout().activate()


    def _tick(self) -> None:
        self._left -= 1
        self._render_clock()
        if self._left <= 0:
            self._timer.stop()
            self._finish(timed_out=True)

    def _finish(self, timed_out: bool = False) -> None:
        if not self._cards or self._finished:
            return
        self._timer.stop()
        self._finished = True
        self.running_changed.emit(False)
        correct = sum(1 for c in self._cards if c.is_answered and c.is_correct)
        score = round(correct * 100 / len(self._cards))
        passed = score >= self._pass_score
        self._last_score, self._last_correct = score, correct
        self._last_wrong = sum(1 for c in self._cards if c.is_answered and not c.is_correct)
        self._last_seconds = int(time.monotonic() - getattr(self, "_started_at", time.monotonic()))
        self._stack.setCurrentIndex(2)
        self._render_result(timed_out)
        self._score_ring.show_score(score, passed, self._language.t("quiz.points"))
        self._advance_button.setVisible(bool(self._advance_label))
        self._previous_score = score
        self._previous_passed = passed
        self.completed.emit(score, passed)
        # Kayıt `completed`'a bağlı olanlarda yapılıyor; ondan sonra.
        self._review_button.setVisible(correct < len(self._cards) and bool(self._attempts()))
        self._sync_history_button()

    def _render_result(self, timed_out: bool = False) -> None:
        passed = self._last_score >= self._pass_score
        baslik = self._language.t("quiz.result_pass" if passed else "quiz.result_fail")
        if timed_out:
            baslik = self._language.t("quiz.timed_out") + " · " + baslik
        self._result_title.setText(baslik)
        self._result_detail.setText(self._language.t(
            "quiz.result_detail", correct=self._last_correct, total=len(self._cards), pass_score=self._pass_score))
        t = self._language.t
        bos = len(self._cards) - self._last_correct - getattr(self, "_last_wrong", 0)
        for kutu, (deger, ad, ton) in zip(self._result_stats, (
                (str(self._last_correct), t("quiz.stat_correct"), "success"),
                (str(getattr(self, "_last_wrong", 0)), t("quiz.stat_wrong"), "danger"),
                (str(bos), t("quiz.stat_empty"), "text_muted"),
                (format_clock(getattr(self, "_last_seconds", 0)), t("quiz.stat_time"), "text"))):
            kutu.set_values(deger, ad, ton)
        self._render_weak()

    # --- zayıf konu -----------------------------------------------------------

    def _spot_finder(self) -> QuizSpots:
        """Ders başlıkları seçili dilde; dil değişince yeniden kuruluyor."""
        dil = self._language.language
        if self._spots is None or self._spots_language != dil:
            self._spots = QuizSpots(self.lesson_source() or "", dil, self.notes_source() or [])
            self._spots_language = dil
        return self._spots

    def _spot_for(self, index: int):
        if not (0 <= index < len(self._questions)):
            return None
        return self._spot_finder().spot(index, self._questions[index])

    def _render_weak(self) -> None:
        """Yanlış ya da boş soruların en çok gösterdiği başlıklar."""
        indeksler = [kart.question.get("_index", -1) for kart in self._cards
                     if not (kart.is_answered and kart.is_correct)]
        kacirilan = [(i, self._questions[i]) for i in indeksler if 0 <= i < len(self._questions)]
        zayif = self._spot_finder().weak(kacirilan) if kacirilan else []
        self._weak_box.setVisible(bool(zayif))
        if not zayif:
            return
        t = self._language.t
        self._weak_title.setText(t("quiz.weak_title"))
        olcu = self._weak_buttons[0].fontMetrics()
        genislik = max(160, self._result_card.width() - 90)
        for dugme, kayit in zip(self._weak_buttons, zayif + [None] * WEAK_LIMIT):
            dugme.setVisible(kayit is not None)
            if kayit is None:
                continue
            yer, sayi = kayit
            sayac = t("quiz.weak_count", count=sayi)
            baslik = olcu.elidedText(yer.title.replace("`", ""), Qt.TextElideMode.ElideRight,
                                     genislik - olcu.horizontalAdvance(f"  ·  {sayac}  →"))
            dugme.setText(f"{baslik}  ·  {sayac}  →")
            dugme.setToolTip(t("quiz.weak_tip_note" if yer.in_notes else "quiz.weak_tip",
                               title=yer.title.replace("`", "")))
            dugme.setProperty("spot", (yer.note, yer.anchor))

    def _go_spot(self, spot: tuple[int, str]) -> None:
        """(not sırası, çapa): not -1 ise ders."""
        note, anchor = spot
        if note >= 0:
            self.note_requested.emit(note, anchor)
        else:
            self.lesson_requested.emit(anchor)

    def _on_review_action(self, action: str) -> None:
        if action.startswith(REVIEW_SPOT):
            self.lesson_requested.emit(unquote(action[len(REVIEW_SPOT):]))
        elif action.startswith(REVIEW_NOTE):
            note, _, anchor = action[len(REVIEW_NOTE):].partition("/")
            if note.isdigit():
                self.note_requested.emit(int(note), unquote(anchor))

    def _reset(self) -> None:
        """Baştan dene: başlangıç kartına dönüyor, sorular yeniden karışıyor."""
        self._clear()
        self._show_start()

    # --- tema ve dil ----------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        for card in (self._start_card, self._question_card, self._result_card):
            card.set_mode(mode)
        palette = PALETTES.get(mode, PALETTES["light"])
        self._preview_ring.set_colors(palette["surface_alt"], palette["accent"], palette["warning"],
                                      palette["danger"], palette["text"], palette["accent_second"])
        self._preview_ring.set_caption_color(palette["text_muted"])
        for card in self._cards:
            card.set_mode(mode)
        for kutu in self._start_stats + self._result_stats:
            kutu.apply_palette()
        if self._review_view is not None:
            self._review_view.set_mode(mode)
        self._review_pick.set_arrow_color(palette["text_muted"])
        self._paint_chips()

    def _paint_chips(self) -> None:
        p = PALETTES.get(self._mode, PALETTES["light"])
        for chip, name, renk in ((self._chip_count, "clipboard", p["text_muted"]),
                                 (self._chip_time, "clock", p["text_muted"]),
                                 (self._chip_pass, "target", p["accent"])):
            chip.setIcon(icon(name, renk, 14))
        beyaz = "#FFFFFF"
        self._start_button.setIcon(icon("play", beyaz, 16))
        self._retry_button.setIcon(icon("refresh", p["text"], 16))
        if self._cards and self._stack.currentIndex() == 1:
            self._render_clock()

    def set_advance_label(self, label: str | None) -> None:
        """Sonuç ekranındaki "devam" düğmesinin adı; `None` ise düğme yok."""
        self._advance_label = label
        if label:
            self._advance_button.setText(f"{label}  →")
        self._advance_button.setVisible(bool(label) and self._finished)

    def retranslate(self) -> None:
        t = self._language.t
        self._keys_hint.setText(t("quiz.keys_hint"))
        self._retry_button.setText("  " + t("quiz.retry"))
        self._review_button.setText(t("quiz_history.review_wrong"))
        self._review_back_button.setText("←  " + t("common.back"))
        self._review_title.setText(t("quiz_history.title"))
        self._review_only_wrong.setText(t("quiz_history.only_wrong"))
        self._sync_history_button()
        if self._stack.currentIndex() == 3:
            self._fill_review_pick()
        self._start_button.setText("  " + t("quiz.start"))
        self._start_title.setText(t("quiz.ready_title"))
        self._start_text.setText(t("quiz.ready_text"))
        self._start_keys.setText(t("quiz.keys_hint"))
        self._preview_ring.set_caption(t("quiz.ring_time"))
        self._chip_count.setText(" " + t("quiz.chip_questions", count=len(self._questions)))
        zamanli = self._time_limit and not self._untimed
        self._chip_time.setText(" " + (format_clock(self._time_limit) if zamanli else t("quiz.chip_untimed")))
        self._chip_pass.setText(" " + t("quiz.chip_pass", pass_score=self._pass_score))
        self._paint_chips()
        if self._previous_score is None:
            self._previous_label.hide()
        else:
            self._previous_label.setText(t("quiz.previous", score=self._previous_score))
            self._previous_label.setProperty("tone", "success" if self._previous_passed else "danger")
            self._previous_label.style().unpolish(self._previous_label)
            self._previous_label.style().polish(self._previous_label)
            self._previous_label.show()
        self._sync_history_button()
        for card in self._cards:
            card.retranslate(len(self._cards))
        if self._cards and self._stack.currentIndex() == 1:
            self._sync_question_ui()
        if self._finished:
            self._render_result()
            self._score_ring._caption = t("quiz.points")  # noqa: SLF001
            self._score_ring.update()
