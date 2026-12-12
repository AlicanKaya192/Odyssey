"""Açılış animasyonunu ayrı bir süreçte başlatır ve onunla konuşur.

Animasyon neden ayrı süreçte: ana pencere kurulurken arayüz iş parçacığı
saniyelerce kilitli (bkz. `app/ui/intro.py`). Program kendini `--intro`
bayrağıyla bir kez daha başlatıyor; o süreç yalnızca çiziyor.

Akış:
  1. `launch()` en başta, Qt kurulmadan önce çağrılıyor: iki süreç aynı anda
     açılıyor, animasyon ana pencereyi beklemeden başlıyor.
  2. Ana pencere hazır olunca `reveal(window)`: `ready` gönderiliyor ve
     animasyonun `reveal` demesi bekleniyor (kamera takımyıldızın içine
     dalarken). Pencere o an beliriyor, animasyon penceresi altında
     sönüyor.
  3. Animasyon hiç görünmediyse, çöktüyse ya da cevap vermiyorsa pencere
     beklemeden gösteriliyor. Açılış hiçbir koşulda animasyona takılmıyor.

Ana süreç kapanınca borunun öbür ucu kapanıyor ve animasyon da kapanıyor.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

INTRO_FLAG = "--intro"

# Animasyon `shown` demezse bu kadar beklenip vazgeçiliyor (süreç açılamadı).
SHOWN_TIMEOUT_S = 4.0
# `ready`'den sonra geçişin gelmesi için en uzun süre. Animasyonun kendisi
# en fazla ~5 sn; bunun ötesi bir takılmadır.
REVEAL_TIMEOUT_S = 9.0
FADE_IN_MS = 220


class IntroLink:
    """Animasyon sürecinin tutamağı."""

    def __init__(self, process: subprocess.Popen) -> None:
        self._process = process
        self._started = time.monotonic()
        self._shown = threading.Event()
        self._reveal = threading.Event()
        self._ended = threading.Event()
        # Animasyon penceresinin ekrana geldiği an (`time.monotonic`); açılış
        # süreleri günlüğü için.
        self.shown_at: float | None = None
        threading.Thread(target=self._read, daemon=True).start()

    @classmethod
    def launch(cls, theme: str, language: str, sound: bool = False) -> IntroLink | None:
        """Animasyonu başlatır; başlatılamazsa None (eski açılış ekranı kullanılır)."""
        if sys.platform == "darwin":
            # Alt süreç `.app`'i ikinci kez çalıştırır (Dock'ta ikinci simge);
            # ilk Mac sürümünde açılış ekranı yedeği kullanılıyor.
            return None
        payload = json.dumps({"theme": theme, "lang": language, "pid": os.getpid(), "sound": sound,
                              "reduced": not _animations_on()})
        if getattr(sys, "frozen", False):
            command = [sys.executable, INTRO_FLAG, payload]
        else:
            command = [sys.executable, str(Path(sys.argv[0]).resolve()), INTRO_FLAG, payload]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        except OSError:
            return None
        return cls(process)

    def _read(self) -> None:
        stream = self._process.stdout
        try:
            for raw in stream:
                line = raw.decode("utf-8", "replace").strip()
                if line == "shown":
                    self.shown_at = time.monotonic()
                    self._shown.set()
                elif line == "reveal":
                    self._reveal.set()
        except (OSError, ValueError):
            pass
        self._ended.set()
        self._reveal.set()  # süreç bitti: beklemenin anlamı yok

    def _send(self, message: str) -> None:
        try:
            self._process.stdin.write((message + "\n").encode())
            self._process.stdin.flush()
        except (OSError, ValueError):
            self._reveal.set()

    def reveal(self, window, steps=None) -> None:
        """Pencere hazır: animasyonun sonunu bekler, sonra pencereyi gösterir.

        Beklerken olay döngüsü dönüyor (pencerenin belge alanları ısınmaya
        devam ediyor); ama akış burada duruyor, hoş geldiniz gibi pencereler
        animasyon bitmeden açılmıyor.

        `steps` (üreteç) beklerken birer birer ilerletiliyor: pencere hâlâ
        görünmezken yapılacak işler (bkz. `MainWindow.warm_up_steps`).
        Animasyon `reveal` dediğinde kalanı bırakılıyor; pencere bir adımdan
        fazla bekletilmiyor.
        """
        from PySide6.QtCore import QEventLoop, QTimer

        self._send("ready")
        ready_at = time.monotonic()
        loop = QEventLoop()
        adimda = False

        def check() -> None:
            nonlocal steps, adimda
            now = time.monotonic()
            if self._reveal.is_set():
                loop.quit()
            elif not self._shown.is_set() and now - self._started > SHOWN_TIMEOUT_S:
                loop.quit()  # animasyon hiç görünmedi
            elif now - ready_at > REVEAL_TIMEOUT_S:
                loop.quit()
            elif steps is not None and not adimda:
                # Adımın içindeki `processEvents` bu zamanlayıcıyı yeniden
                # çağırabiliyor; iç içe adım atılmasın.
                adimda = True
                try:
                    next(steps)
                except StopIteration:
                    steps = None
                finally:
                    adimda = False

        timer = QTimer()
        timer.setInterval(10)
        timer.timeout.connect(check)
        timer.start()
        check()
        if not self._reveal.is_set():
            loop.exec()
        timer.stop()
        if steps is not None:
            steps.close()

        if not self._shown.is_set():
            self.stop()
        show_window(window, fade_ms=FADE_IN_MS if self._shown.is_set() else 0)

    def stop(self) -> None:
        try:
            self._process.stdin.close()
        except OSError:
            pass
        try:
            self._process.terminate()
        except OSError:
            pass


class _SavedSettings:
    """`ProgressStore.setting`in salt okunur karşılığı.

    `launch` ana sürecin deposunu almıyor (çağıran `main.py`); ayar
    veritabanından salt okunur okunuyor. Okunamazsa boş: varsayılan geçerli.
    """

    def setting(self, key: str, default: str = "") -> str:
        import sqlite3
        from contextlib import closing

        from ..paths import database_path

        try:
            with closing(sqlite3.connect(f"{database_path().as_uri()}?mode=ro", uri=True)) as db:
                row = db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        except sqlite3.Error:
            return default
        return row[0] if row else default


def _animations_on() -> bool:
    """Ayarlar › Görünüm › Animasyonlar; kapalıysa açılış son karesinde durur."""
    from . import animations

    return animations.enabled(_SavedSettings())


def show_window(window, fade_ms: int = 0) -> None:
    """Görünmez açılmış ana pencereyi görünür yapar (isteğe bağlı solarak)."""
    window.show()
    window.raise_()
    window.activateWindow()
    if fade_ms <= 0:
        window.setWindowOpacity(1.0)
        return
    from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QVariantAnimation

    anim = QVariantAnimation(window)
    anim.setDuration(fade_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.valueChanged.connect(window.setWindowOpacity)
    anim.finished.connect(lambda: window.setWindowOpacity(1.0))
    anim.start(QAbstractAnimation.DeletionPolicy.DeleteWhenStopped)
