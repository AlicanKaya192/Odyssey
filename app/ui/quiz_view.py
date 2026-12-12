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

from ..core.highlight import highlight_code, language_for_tag
from ..core.language import LanguageManager
from ..core.quiz_shuffle import prepare
from ..core.quiz_spots import WEAK_LIMIT, QuizSpots
from .attempt_history import REVIEW_NOTE, REVIEW_SPOT, quiz_answers, quiz_markdown, when
from ..resources.icons import icon, pixmap
from ..resources.theme.motion import DISTANCE, bounce, out_cubic
from ..resources.theme.tokens import PAGE, PALETTES, SPACING, mix, status_colors
from ..widgets import motion, richtext
from ..widgets.common import Card
from ..widgets.effects import theme_mode, theme_palette
from ..widgets.fade_stack import FORWARD, FadeStack
from ..widgets.timer_ring import format_clock

LETTERS = "ABCDEFGH"

# Soru ekranının ölçüleri (prototip `.sinav`): soru sütunu en çok 720, sağ
# sütun 220, arası en az 56; üstte 36, altta 40 px.
QUIZ_COLUMN = 720
QUIZ_SIDE = 220
QUIZ_GAP = 56
# Soru sütunu ile yan sütunun birlikte durduğu blok; geniş pencerede ortalanıyor
# (Alican 12 Aralık: sayfalar çok solda kalıyordu).
QUIZ_MAX = PAGE["left"] + QUIZ_COLUMN + QUIZ_GAP + QUIZ_SIDE + PAGE["right"]
QUIZ_TOP = 36
QUIZ_BOTTOM = 40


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

        # Prototip `.sik`: 30 px tuş sütunu, metin, 22 px işaret sütunu;
        # aralar 12, iç boşluk 10 / 14.
        row = QHBoxLayout(self)
        row.setContentsMargins(56, 10, 48, 10)
        row.setSpacing(0)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.label.setTextFormat(Qt.TextFormat.RichText)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.label.setStyleSheet("background: transparent;")
        row.addWidget(self.label, 1)
        self.setMinimumHeight(54)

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
        if result == "wrong":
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
        """Prototip `.sik`: yüzey zemini, 1 px çizgi, 8 px köşe; solda tuş
        görünümünde harf (`.kap`). Doğru şık altın kenar ve zemin, sağında
        durum işareti; yanlış seçilen kırmızı (`.dogru`, `.yanlis`)."""
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        zemin = QColor(p["surface"])
        cerceve = QColor(p["border_strong"] if self._hover and self._enabled else p["border"])
        if self._selected and not self._result:
            zemin = QColor(p["surface_alt"])
            cerceve = QColor(p["border_strong"])
        if self._result == "right":
            zemin, cerceve = QColor(p["accent_soft"]), QColor(p["accent_mark"])
        elif self._result == "wrong":
            zemin, cerceve = QColor(p["danger_soft"]), QColor(p["danger"])
        g.setBrush(zemin)
        g.setPen(QPen(cerceve, 1))
        g.drawRoundedRect(r, 8, 8)

        # Tuş görünümündeki harf (prototip `.kap`): 11 px, alt kenarı kalın.
        f = QFont(self.font())
        f.setPixelSize(11)
        f.setWeight(QFont.Weight.DemiBold)
        g.setFont(f)
        harf = self.letter or LETTERS[self._index]
        genislik = max(18.0, g.fontMetrics().horizontalAdvance(harf) + 10.0)
        kutu = QRectF(14, self.height() / 2 - 9, genislik, 18)
        if self._selected and not self._result:
            olcek = bounce(self._pop)
            g.save()
            g.translate(kutu.center())
            g.scale(olcek, olcek)
            g.translate(-kutu.center())
        g.setBrush(QColor(p["surface"]))
        g.setPen(QPen(QColor(p["border_strong"]), 1))
        g.drawRoundedRect(kutu.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        g.drawLine(QPointF(kutu.left() + 3, kutu.bottom() - 0.5), QPointF(kutu.right() - 3, kutu.bottom() - 0.5))
        g.setPen(QColor(p["text"] if self._selected or self._result == "right" else p["text_muted"]))
        g.drawText(kutu, Qt.AlignmentFlag.AlignCenter, harf)
        if self._selected and not self._result:
            g.restore()

        # Doğru şıkkın sağında durum işareti (altın dolu daire + tik).
        if self._result == "right":
            renk = status_colors("done", theme_mode())
            daire = QRectF(self.width() - 14 - 18, self.height() / 2 - 9, 18, 18)
            g.setPen(Qt.PenStyle.NoPen)
            g.setBrush(QColor(renk["fill"]))
            g.drawEllipse(daire)
            g.setPen(QPen(QColor(renk["on"]), 1.8, Qt.PenStyle.SolidLine,
                          Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            c = daire.center()
            g.drawPolyline([QPointF(c.x() - 3.6, c.y()), QPointF(c.x() - 1.0, c.y() + 2.6),
                            QPointF(c.x() + 3.8, c.y() - 2.6)])


class QuestionCard(QFrame):
    """Tek bir soru: metin, şıklar, cevaplayınca açıklama."""

    answered = Signal(bool)  # doğru mu
    picked = Signal()        # şık seçildi ("Cevapla" etkinleşsin)

    def __init__(self, index: int, question: dict, language: LanguageManager, mode: str = "light",
                 split_code: bool = False) -> None:
        super().__init__()
        # Sınavda sorudaki kod soru yazısından ayrı, koyu kod panelinde
        # (prototip `.sinav pre.kod`); yoksa 22 px'lik soru boyunu alıyordu.
        self._split_code = split_code
        self._question = question
        self._language = language
        self._mode = mode
        self._index = index
        self._total = 0
        self._selected: int | None = None
        self._answered = False
        # Sınavda şıkka tıklamak cevaplıyor (prototip); klavyede 1-4 seçer,
        # Enter onaylar. Mülakat provası kendi akışında seçip onaylatıyor.
        self.answer_on_click = False
        self.setProperty("role", "bare")

        # Prototip: soru ile şıklar arası 22, şıklar arası 8 px.
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._text = QLabel()
        self._text.setWordWrap(True)
        self._text.setTextFormat(Qt.TextFormat.RichText)
        self._text.setProperty("role", "question")
        layout.addWidget(self._text)
        self._code = QLabel()
        self._code.setTextFormat(Qt.TextFormat.RichText)
        self._code.setProperty("role", "quiz-code")
        self._code.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._code.hide()
        layout.addSpacing(22 - 8)
        layout.addWidget(self._code)
        layout.addSpacing(16 - 8)

        self._tiles: list[OptionTile] = []
        options = language.pick(question.get("options"), []) or []
        for position, _ in enumerate(options):
            tile = OptionTile(position)
            tile.picked.connect(self._on_tile)
            self._tiles.append(tile)
            layout.addWidget(tile)

        # Açıklama (prototip `.aciklama-k`): üstte kalın "💡 ..." satırı,
        # altında açıklama; cevaplanınca belirir.
        self._feedback = QFrame()
        self._feedback.setProperty("role", "qwhy")
        self._feedback.hide()
        fb = QVBoxLayout(self._feedback)
        fb.setContentsMargins(16, 14, 16, 14)
        fb.setSpacing(4)
        self._feedback_title = QLabel()
        self._feedback_title.setProperty("role", "qwhy-title")
        fb.addWidget(self._feedback_title)
        self._feedback_text = QLabel()
        self._feedback_text.setWordWrap(True)
        self._feedback_text.setTextFormat(Qt.TextFormat.RichText)
        self._feedback_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._feedback_text.setProperty("role", "qwhy-text")
        fb.addWidget(self._feedback_text, 1)
        layout.addSpacing(14 - 8)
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

    def _on_tile(self, index: int) -> None:
        self._pick(index)
        if self.answer_on_click:
            self.reveal()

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
        self._feedback_title.setText(f"💡 {bas}")
        self._feedback_text.setText(richtext.render(aciklama, self._mode))

    def retranslate(self, total: int = 0) -> None:
        self._total = total or self._total
        ham = self._language.pick(self._question.get("text")) or ""
        kod = richtext.FENCE_PATTERN.search(ham) if self._split_code else None
        if kod is not None:
            # Kod bloğu ayrı panelde, iki temada da koyu renklerle.
            renk = PALETTES["dark"]["code_text"]
            self._code.setText(
                f'<pre style="font-family:{richtext.MONO}; color:{renk}; margin:0; line-height:165%;">'
                f'{highlight_code(kod.group(2).rstrip(chr(10)), language_for_tag(kod.group(1)), "dark")}</pre>')
            ham = (ham[:kod.start()] + ham[kod.end():]).strip()
        self._code.setVisible(kod is not None)
        # Sıra numarası sayaçta ("Soru 4 / 10"), soru metninde değil.
        self._text.setText(richtext.render(ham, self._mode))
        options = self._language.pick(self._question.get("options"), []) or []
        for tile, option in zip(self._tiles, options):
            tile.label.setText(richtext.render(option, self._mode))
        if self._answered:
            self._render_feedback()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.retranslate(self._total)


class QuizMap(QWidget):
    """Soru haritası (prototip `.harita`): beşli sıralarda 30 px kareler;
    doğru altın, yanlış kırmızı, şu anki 2 px mavi çerçeve, kalanlar çizgili."""

    COLUMNS = 5
    CELL = 30
    GAP = 6

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._marks: list[str] = []
        self._current = 0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_state(self, marks: list[str], current: int) -> None:
        self._marks, self._current = list(marks), current
        sira = max(1, math.ceil(len(self._marks) / self.COLUMNS))
        self.setFixedHeight(sira * self.CELL + (sira - 1) * self.GAP)
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._marks:
            return
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = QFont(self.font())
        f.setPixelSize(12)
        f.setWeight(QFont.Weight(650))
        g.setFont(f)
        w = (self.width() - self.GAP * (self.COLUMNS - 1)) / self.COLUMNS
        for i, mark in enumerate(self._marks):
            x = (i % self.COLUMNS) * (w + self.GAP)
            y = (i // self.COLUMNS) * (self.CELL + self.GAP)
            kutu = QRectF(x, y, w, self.CELL).adjusted(0.5, 0.5, -0.5, -0.5)
            if mark == "ok":
                zemin, cizgi, yazi, kalin = p["accent"], p["accent_mark"], p["on_accent"], 1.0
            elif mark == "bad":
                zemin, cizgi, yazi, kalin = p["danger"], p["danger"], p["on_danger"], 1.0
            elif i == self._current:
                zemin, cizgi, yazi, kalin = None, p["now"], p["now"], 2.0
            else:
                zemin, cizgi, yazi, kalin = None, p["border_strong"], p["text_subtle"], 1.0
            g.setBrush(QColor(zemin) if zemin else Qt.BrushStyle.NoBrush)
            g.setPen(QPen(QColor(cizgi), kalin))
            g.drawRoundedRect(kutu.adjusted(kalin / 2, kalin / 2, -kalin / 2, -kalin / 2), 6, 6)
            g.setPen(QColor(yazi))
            g.drawText(kutu, Qt.AlignmentFlag.AlignCenter, str(i + 1))


class ClockBar(QWidget):
    """Kalan sürenin inen ince çizgisi (prototip `.sure-iz`): 3 px, üçüncü
    yüzey üstünde metin renginde."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._ratio = 1.0
        self.setFixedHeight(3)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_ratio(self, ratio: float) -> None:
        self._ratio = max(0.0, min(1.0, ratio))
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme_palette()
        g = QPainter(self)
        g.setRenderHint(QPainter.RenderHint.Antialiasing)
        g.setPen(Qt.PenStyle.NoPen)
        g.setBrush(QColor(p["surface_3"]))
        g.drawRoundedRect(QRectF(self.rect()), 1.5, 1.5)
        g.setBrush(QColor(p["text"]))
        g.drawRoundedRect(QRectF(0, 0, self.width() * self._ratio, self.height()), 1.5, 1.5)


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
        """Başlangıç (taslak §12): ortadaki kart, madalyon, halka sayaç ve
        çipler kalktı. Soru ekranının sol sütununda başlık, kısa yazı, soru
        sayısı · süre · geçme notu tek satır, önceki denemelerin özeti ve tek
        "Sınava başla" düğmesi."""
        sayfa = QWidget()
        sayfa.setProperty("role", "bare")
        dis = QHBoxLayout(sayfa)
        dis.setContentsMargins(0, 0, 0, 0)
        kap = QWidget()
        kap.setProperty("role", "bare")
        kap.setMaximumWidth(QUIZ_MAX)
        satir = QHBoxLayout(kap)
        satir.setContentsMargins(PAGE["left"], QUIZ_TOP, PAGE["right"], QUIZ_BOTTOM)
        dis.addWidget(kap)
        sol = QWidget()
        sol.setProperty("role", "bare")
        sol.setMaximumWidth(QUIZ_COLUMN)
        duzen = QVBoxLayout(sol)
        duzen.setContentsMargins(0, 0, 0, 0)
        duzen.setSpacing(0)
        satir.addWidget(sol, 1)
        satir.addStretch(0)
        satir.addSpacing(QUIZ_GAP + QUIZ_SIDE)

        self._start_title = QLabel()
        self._start_title.setProperty("role", "question")
        duzen.addWidget(self._start_title)
        duzen.addSpacing(6)
        self._start_text = QLabel()
        self._start_text.setProperty("role", "muted")
        self._start_text.setWordWrap(True)
        duzen.addWidget(self._start_text)
        duzen.addSpacing(14)
        # Soru sayısı · süre · geçme notu: tek satır (önce üç çipti).
        self._start_meta = QLabel()
        self._start_meta.setProperty("role", "quiz-number")
        duzen.addWidget(self._start_meta)
        duzen.addSpacing(6)
        self._previous_label = QLabel()
        self._previous_label.setWordWrap(True)
        self._previous_label.hide()
        duzen.addWidget(self._previous_label)
        # Önceki denemeler varsa özet satırı: en iyi, son, kaç deneme.
        self._start_summary = QLabel()
        self._start_summary.setProperty("role", "quiz-number")
        self._start_summary.hide()
        duzen.addWidget(self._start_summary)
        duzen.addSpacing(22)

        dugmeler = QHBoxLayout()
        dugmeler.setSpacing(10)
        self._start_button = QPushButton()
        self._start_button.setProperty("variant", "primary")
        self._start_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_button.clicked.connect(self._start)
        dugmeler.addWidget(self._start_button)
        # Geçmiş denemeler: hangi soruya ne cevap verildi, doğrusu ne.
        self._history_button = QPushButton()
        self._history_button.setProperty("variant", "ghost")
        self._history_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._history_button.clicked.connect(lambda: self._open_review(0))
        self._history_button.hide()
        dugmeler.addWidget(self._history_button)
        dugmeler.addStretch(1)
        duzen.addLayout(dugmeler)
        duzen.addSpacing(14)
        self._start_keys = QLabel()
        self._start_keys.setProperty("role", "quiz-note")
        duzen.addWidget(self._start_keys)
        duzen.addStretch(1)
        return sayfa

    def _build_quiz_page(self) -> QWidget:
        """Soru ekranı (prototip `.sinav`): solda 720 px'e kadar soru, sağda
        220 px sütunda kalan süre, inen çizgi, soru haritası ve klavye notu."""
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll = scroll

        icerik = QWidget()
        icerik.setProperty("role", "bare")
        dis = QHBoxLayout(icerik)
        dis.setContentsMargins(0, 0, 0, 0)
        kap = QWidget()
        kap.setProperty("role", "bare")
        kap.setMaximumWidth(QUIZ_MAX)
        satir = QHBoxLayout(kap)
        satir.setContentsMargins(PAGE["left"], QUIZ_TOP, PAGE["right"], QUIZ_BOTTOM)
        satir.setSpacing(0)
        dis.addWidget(kap)

        sol = QWidget()
        sol.setProperty("role", "bare")
        sol.setMaximumWidth(QUIZ_COLUMN)
        sol_duzen = QVBoxLayout(sol)
        sol_duzen.setContentsMargins(0, 0, 0, 0)
        sol_duzen.setSpacing(0)
        self._q_number = QLabel()
        self._q_number.setProperty("role", "quiz-number")
        sol_duzen.addWidget(self._q_number)
        sol_duzen.addSpacing(10)
        # Sorular yığında; sonraki soru sağdan kayarak geliyor.
        self._questions_stack = FadeStack(drop_old=True)
        self._questions_stack.setProperty("role", "bare")
        sol_duzen.addWidget(self._questions_stack)
        # Cevaptan sonra "Sonraki soru"; prototipte şıkka tıklamak cevaplıyor.
        alt = QHBoxLayout()
        alt.addStretch(1)
        self._answer_button = QPushButton()
        self._answer_button.setProperty("variant", "primary")
        self._answer_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._answer_button.clicked.connect(self._on_answer)
        alt.addWidget(self._answer_button)
        sol_duzen.addSpacing(16)
        sol_duzen.addLayout(alt)
        sol_duzen.addStretch(1)
        satir.addWidget(sol, 1)
        satir.addStretch(0)
        satir.addSpacing(QUIZ_GAP)

        yan = QWidget()
        yan.setProperty("role", "bare")
        yan.setFixedWidth(QUIZ_SIDE)
        yan_duzen = QVBoxLayout(yan)
        yan_duzen.setContentsMargins(0, 0, 0, 0)
        yan_duzen.setSpacing(0)
        self._clock_label = QLabel()
        self._clock_label.setProperty("role", "quiz-clock-label")
        yan_duzen.addWidget(self._clock_label)
        self._counter = QLabel()
        self._counter.setProperty("role", "quiz-clock")
        yan_duzen.addWidget(self._counter)
        yan_duzen.addSpacing(8)
        self._clock_bar = ClockBar()
        yan_duzen.addWidget(self._clock_bar)
        yan_duzen.addSpacing(22)
        self._dots = QuizMap()
        yan_duzen.addWidget(self._dots)
        yan_duzen.addSpacing(18)
        # Klavyeyle cevaplanabildiğini söyleyen not (prototip `.alt-not`).
        self._keys_hint = QLabel()
        self._keys_hint.setProperty("role", "quiz-note")
        self._keys_hint.setTextFormat(Qt.TextFormat.RichText)
        yan_duzen.addWidget(self._keys_hint)
        yan_duzen.addStretch(1)
        satir.addWidget(yan, 0, Qt.AlignmentFlag.AlignTop)

        scroll.setWidget(icerik)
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
        self._start_summary.setVisible(bool(biten))
        if biten:
            # Tek satır: büyük sayı kutuları kalktı (taslak §1, üç büyük sayı).
            t = self._language.t
            en_iyi = max(int(d.get("score", 0)) for d in biten)
            son = int(biten[0].get("score", 0))
            self._start_summary.setText(" · ".join((
                f"{t('quiz.stat_best')} {en_iyi}", f"{t('quiz.stat_last')} {son}",
                f"{len(biten)} {t('quiz.stat_attempts')}")))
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
        self.retranslate()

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
            card = QuestionCard(index, question, self._language, self._mode, split_code=True)
            card.answer_on_click = True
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
        """Sağ sütundaki kalan süre ve inen çizgi; son %10'da tehlike renginde."""
        p = PALETTES.get(self._mode, PALETTES["light"])
        sureli = not self._untimed and bool(self._time_limit)
        self._clock_bar.setVisible(sureli)
        if not sureli:
            self._counter.setText(self._language.t("quiz.chip_untimed"))
            self._counter.setStyleSheet("")
            return
        self._counter.setText(format_clock(self._left))
        oran = self._left / self._time_limit
        self._clock_bar.set_ratio(oran)
        self._counter.setStyleSheet(f"color: {p['danger']};" if oran <= 0.1 else "")

    def _sync_question_ui(self) -> None:
        self._dots.set_state(self._marks, self._current)
        self._q_number.setText(self._language.t("quiz.question", current=self._current + 1,
                                                total=len(self._cards)))
        self._render_clock()
        card = self._cards[self._current]
        if card.is_answered:
            son = self._current == len(self._cards) - 1
            self._answer_button.setText(self._language.t("quiz.see_result" if son else "quiz.next") + ("" if son else "  →"))
        # Cevaplamadan önce düğme yok: şıkka tıklamak ya da Enter cevaplıyor.
        self._answer_button.setVisible(card.is_answered)
        self._answer_button.setEnabled(True)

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
                if card.is_answered or card.selected is not None:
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
        self._result_card.set_mode(mode)
        palette = PALETTES.get(mode, PALETTES["light"])
        for card in self._cards:
            card.set_mode(mode)
        for kutu in self._result_stats:
            kutu.apply_palette()
        if self._review_view is not None:
            self._review_view.set_mode(mode)
        self._review_pick.set_arrow_color(palette["text_muted"])
        self._paint_chips()

    def _paint_chips(self) -> None:
        p = PALETTES.get(self._mode, PALETTES["light"])
        self._start_button.setIcon(icon("play", p["on_accent"], 16))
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
        # Prototip `.alt-not`: tuşlar kalın, iki satır.
        self._keys_hint.setText(f"<b>1</b>–<b>4</b> {t('quiz.keys_pick')}<br><b>Enter</b> {t('quiz.keys_confirm')}")
        self._clock_label.setText(t("quiz.time_left"))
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
        zamanli = self._time_limit and not self._untimed
        self._start_meta.setText(" · ".join((
            t("quiz.chip_questions", count=len(self._questions)),
            format_clock(self._time_limit) if zamanli else t("quiz.chip_untimed"),
            t("quiz.chip_pass", pass_score=self._pass_score))))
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
