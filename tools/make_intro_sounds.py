"""Açılış animasyonunun sesini üretir: `app/resources/sounds/intro.wav`.

Üç ses var, hepsi animasyonun kendi zamanlarına oturuyor (`app/ui/intro.py`):

- **Nal sesleri:** sentor soldan dörtnala gelirken toprakta dörtnal; her
  vuruş dörtnalın sekiz karesinde bir toynağın yere bastığı ana denk
  geliyor. Uzaktan yaklaşıyor, sentor durunca kesiliyor.
- **Çınlama:** her yıldız yanarken çok kısa, ince bir çınlama; yıldızlar yay
  elinden dışa doğru yandığı için çınlamalar da o sırayla geliyor, uzaktaki
  yıldız bir tık daha pes.
- **Rüzgâr:** ışık oku uçarken yumuşak bir hava sesi.

Sesler sentezleniyor: nal ve rüzgâr süzülmüş gürültüden (tonal bir gövde
yapay "bip" hissi veriyordu), çınlama iki kısmi sesli çok kısa bir sinüs.

`winsound` aynı anda tek ses çaldığı için sahnenin sesi tek kayıt. Animasyonun
zamanlaması değişirse bu araç yeniden çalıştırılır.

Kullanım: `.venv\\Scripts\\python tools\\make_intro_sounds.py`
"""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.ui import intro as I  # noqa: E402
from app.widgets import centaur as C  # noqa: E402

RATE = 44100
PEAK = 0.34
OUT = ROOT / "app" / "resources" / "sounds"
GALLOP_PERIOD = I.GALLOP_FRAME * I.GALLOP_FRAMES  # sekiz kare bir dörtnal döngüsü
CHIME_HIGH, CHIME_LOW = 3400.0, 2600.0            # yay elindeki yıldız en tiz
rng = np.random.default_rng(5)


def t_axis(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def place(track: np.ndarray, sound: np.ndarray, at: float, gain: float = 1.0) -> None:
    start = int(at * RATE)
    if start >= len(track):
        return
    end = min(len(track), start + len(sound))
    track[start:end] += sound[: end - start] * gain


def lowpass(x: np.ndarray, cutoff: float, poles: int = 1) -> np.ndarray:
    a = np.exp(-2 * np.pi * cutoff / RATE)
    for _ in range(poles):
        y = np.empty_like(x)
        acc = 0.0
        for i, v in enumerate(x):
            acc = (1 - a) * v + a * acc
            y[i] = acc
        x = y
    return x


def bandpass(x: np.ndarray, centre: float, q: float) -> np.ndarray:
    w0 = 2 * np.pi * centre / RATE
    alpha = np.sin(w0) / (2 * q)
    b0, a0, a1, a2 = alpha, 1 + alpha, -2 * np.cos(w0), 1 - alpha
    y = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for i, v in enumerate(x):
        out = (b0 * v - b0 * x2 - a1 * y1 - a2 * y2) / a0
        x2, x1, y2, y1 = x1, v, y1, out
        y[i] = out
    return y


def env(t: np.ndarray, attack: float, decay: float) -> np.ndarray:
    return np.clip(t / attack, 0, 1) * np.exp(-np.clip(t - attack, 0, None) / decay)


def norm(x: np.ndarray) -> np.ndarray:
    return x / (np.max(np.abs(x)) or 1.0)


def hoof() -> np.ndarray:
    """Toprakta bir toynak: boğuk güm, gövde tınısı, toprak serpintisi."""
    t = t_axis(0.14)
    noise = rng.uniform(-1, 1, len(t))
    thump = norm(lowpass(noise, 140, poles=2)) * env(t, 0.0015, 0.030)
    body = norm(bandpass(noise, 300 * rng.uniform(0.9, 1.1), 1.3)) * env(t, 0.001, 0.020)
    grit = norm(bandpass(rng.uniform(-1, 1, len(t)), 2300, 0.8)) * env(t, 0.0005, 0.009)
    return thump * 1.0 + body * 0.45 + grit * 0.16


def gallop(total: float) -> np.ndarray:
    """Sentor gelirken nallar; durduğu an (`T_AIM`) kesiliyor."""
    track = np.zeros(int(total * RATE))
    n = 0
    while n * GALLOP_PERIOD < I.T_AIM:
        for key in ("hf", "hn", "ff", "fn"):
            kind = "f" if key[0] == "f" else "h"
            at = (n + (C.STANCE[kind][0] - C.OFFSET[key]) % 1.0) * GALLOP_PERIOD
            at += rng.uniform(-0.005, 0.005)
            if not I.FIG_ENTER_AT * 0.5 < at < I.T_AIM:
                continue
            near = 0.3 + 0.7 * at / I.T_AIM  # uzaktan yaklaşıyor
            weight = 1.0 if kind == "f" else 0.85  # ön ayaklar biraz daha tok
            place(track, hoof(), at, near * weight * rng.uniform(0.85, 1.0))
        n += 1
    return track


def chime(freq: float) -> np.ndarray:
    """Bir yıldızın yanışı: çok kısa, ince; ikinci kısmi ses tınıyı camsı yapıyor."""
    t = t_axis(0.16)
    tone = np.sin(2 * np.pi * freq * t) + 0.3 * np.sin(2 * np.pi * freq * 2.41 * t + 1.1)
    return tone * env(t, 0.0015, 0.045)


def chimes(total: float) -> np.ndarray:
    track = np.zeros(int(total * RATE))
    stars, _lines = I.constellation()
    spread = I.STAR_SPREAD_MS / 1000
    for star in stars:
        freq = CHIME_HIGH + (CHIME_LOW - CHIME_HIGH) * star.delay / spread
        place(track, chime(freq), I.T_AIM + star.delay, rng.uniform(0.8, 1.0))
    return track


def wind(total: float) -> np.ndarray:
    """Işık oku uçarken hava: yumuşak, hafif esintili; ok ekrandan çıkınca çekiliyor."""
    t = t_axis(total)
    noise = rng.uniform(-1, 1, len(t))
    air = norm(lowpass(noise, 850, poles=2)) * 0.8 + norm(bandpass(noise, 520, 0.6)) * 0.35
    gust = 1 + 0.16 * np.sin(2 * np.pi * 2.3 * t + 1.0) + 0.08 * np.sin(2 * np.pi * 5.1 * t)
    on = np.clip((t - I.T_RELEASE) / 0.05, 0, 1)
    off = np.clip((I.T_RELEASE + I.ARROW + 0.12 - t) / 0.3, 0, 1)
    return air * gust * on * off


def room(x: np.ndarray) -> np.ndarray:
    """Çok hafif bir oda yansıması: sesler birbirine yapışsın, kuru durmasın."""
    y = x.copy()
    for delay, gain in ((0.019, 0.16), (0.031, 0.11), (0.047, 0.08), (0.071, 0.05)):
        d = int(delay * RATE)
        y[d:] += lowpass(x[:-d], 2500) * gain
    return y


def write(name: str, x: np.ndarray) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    x = x - np.mean(x)
    x = x / (np.max(np.abs(x)) or 1.0) * PEAK
    fade = int(0.04 * RATE)
    x[-fade:] *= np.linspace(1, 0, fade)
    x[:64] *= np.linspace(0, 1, 64)
    path = OUT / name
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    print(f"{path.name}: {len(x) / RATE:.2f} sn, {path.stat().st_size // 1024} KB")


def main() -> None:
    total = I.T_RELEASE + I.ARROW + 0.5
    mix = gallop(total) * 0.95 + chimes(total) * 0.15 + wind(total) * 0.36
    write("intro.wav", room(mix))


if __name__ == "__main__":
    main()
