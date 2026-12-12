"""Çıkış penceresinin sahnesi: alacakaranlıkta el sallayan sentor.

Gökte hilal ve yıldızlar; sentor yayını
indirmiş, çeken elini başının üstüne kaldırıp sallıyor; arada bir ön
toynağıyla yeri eşeliyor. Başka hiçbir yerde olmayan bir duruş (Alican:
"farklı modelle").

Boya yeni kimlikten (taslak §2.5): temanın düz zemini, tek renk sentor,
düz hilal; mor gök, menderes ve parıltı yok.

Döngü kısa (`CYCLE`): kutu çoğu zaman birkaç saniye açık kalıyor, el
sallama ilk yarım saniyede başlıyor ki görülmeden kapanmasın.
"""

from __future__ import annotations

import math
import random
import time
from dataclasses import replace

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..widgets import centaur as C
from .update_scene import SceneColors, _alpha

CYCLE = 5.2               # sn: el sallama + eşeleme + dinlenme
FIG_TOP = 128.0           # figürün en üstü (kalkık el), figür biriminde
FIG_CENTER = 330.0        # figürün yatay ortası, figür biriminde

# Kalkık ön toynak: diz katlanmış, toynak karnın altına doğru.
PAW_LEG = (26.0, 34.0, -98.0, -6.0, 8.0)


def _ease(t: float) -> float:
    return C.smoothstep(t)


class FarewellScene(QWidget):
    """El sallayan sentor, hilal ve yıldızlar."""

    def __init__(self, radius: float = 18.0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._radius = radius
        self._t = 0.0
        self._base = replace(C.aim_pose(), draw=0.0, hand_rest=1.0, bow_lower=38.0)
        rnd = random.Random(11)
        # (x oranı, y oranı, boy, evre, hız): yıldızlar gökyüzünün üst üçte ikisinde.
        self._stars = [(rnd.uniform(.02, .98), rnd.uniform(.05, .55), rnd.uniform(.7, 1.7),
                        rnd.uniform(0, 2 * math.pi), rnd.uniform(.8, 1.9)) for _ in range(26)]
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._last = time.monotonic()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self._last = time.monotonic()
        self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self) -> None:
        simdi = time.monotonic()
        self._t += min(0.05, simdi - self._last)
        self._last = simdi
        self.update()

    # --- duruş ---------------------------------------------------------------------------

    def pose(self, t: float) -> C.Pose:
        """`t` anındaki duruş (test ve görüntü için dışarıdan da çağrılıyor)."""
        k = t % CYCLE

        def ara(a: float, b: float) -> float:
            return _ease((k - a) / (b - a))

        # El: 0,15'te kalkıyor, 2,5'e kadar sallanıyor, 3,0'da iniyor.
        wave = ara(.15, .6) - ara(2.5, 3.0)
        swing = math.sin((k - .45) * 2 * math.pi * 1.6) if .45 < k < 2.8 else 0.0
        # Ön toynak: 3,4–4,4 arası kalkıp iki kez eşeliyor.
        paw = ara(3.4, 3.65) - ara(4.2, 4.5)
        eselme = 6 * math.sin((k - 3.65) * 2 * math.pi * 2.2) if 3.65 < k < 4.2 else 0.0
        legs = dict(self._base.legs)
        if paw > 0:
            yere = legs["fn"]
            kalkik = list(PAW_LEG)
            kalkik[0] += eselme
            legs["fn"] = [C.lerp(a, b, paw) for a, b in zip(yere, kalkik)]
        return replace(
            self._base,
            legs=legs,
            wave=wave,
            wave_swing=swing * min(1.0, wave * 1.4),
            head_tilt=-3 * wave + 2 * paw,
            lean=0.8 * math.sin(t * 2 * math.pi / 4.4) - 1.5 * wave,
            tail=4 * math.sin(t * 2 * math.pi / 3.1) + 2 + 5 * paw,
        )

    # --- çizim ---------------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        self.paint_at(QPainter(self), self._t, self.width(), self.height())

    def paint_at(self, p: QPainter, t: float, w: float, h: float) -> None:
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(0, 0, w, h), self._radius, self._radius)
        p.setClipPath(shape)
        ground = h - 30.0
        s = (ground - 10.0) / (C.GROUND - FIG_TOP)

        r = SceneColors.current()
        p.fillRect(QRectF(0, 0, w, h), r.ground)

        self._paint_stars(p, t, w, ground, r.dust)
        self._paint_moon(p, QPointF(w * .8, h * .3), h * .15, r.style.far)

        # uzak ve yakın tepeler
        for oran, yuk, saydam in ((.55, 34, .45), (.8, 20, .8)):
            yol = QPainterPath(QPointF(0, ground))
            adim = w * oran
            x = -adim * .3
            while x < w + adim:
                yol.cubicTo(x + adim * .2, ground - yuk, x + adim * .4, ground - yuk * 1.1, x + adim * .55, ground - yuk * .3)
                yol.cubicTo(x + adim * .7, ground, x + adim * .85, ground - yuk * .6, x + adim, ground)
                x += adim
            yol.lineTo(w, ground + 2)
            yol.lineTo(0, ground + 2)
            yol.closeSubpath()
            p.fillPath(yol, _alpha(r.hill, saydam))

        p.setPen(QPen(r.line, 1.6))
        p.drawLine(QPointF(0, ground), QPointF(w, ground))

        pose = self.pose(t)
        fig_x = w * .36 - FIG_CENTER * s
        p.save()
        p.translate(fig_x, ground - C.GROUND * s)
        p.scale(s, s)
        C.draw_centaur(p, pose, r.style)
        p.restore()
        p.end()

    def _paint_stars(self, p: QPainter, t: float, w: float, ground: float, color: QColor) -> None:
        p.setPen(Qt.PenStyle.NoPen)
        for xo, yo, boy, evre, hiz in self._stars:
            yanip_sonme = .45 + .55 * (.5 + .5 * math.sin(t * hiz * 2.2 + evre))
            p.setBrush(_alpha(color, .85 * yanip_sonme))
            p.drawEllipse(QPointF(xo * w, yo * ground), boy, boy)

    def _paint_moon(self, p: QPainter, c: QPointF, r: float, color: QColor) -> None:
        dolu = QPainterPath()
        dolu.addEllipse(c, r, r)
        golge = QPainterPath()
        golge.addEllipse(c + QPointF(r * .45, -r * .2), r * .92, r * .92)
        p.fillPath(dolu.subtracted(golge), color)
