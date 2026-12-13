"""Tasarım belirteçleri: renkler, boşluklar, köşe yarıçapları, yazı tipleri.

Arayüzdeki hiçbir renk veya ölçü doğrudan widget'ın içine yazılmaz; hepsi
buradan gelir. Böylece tema değiştirmek veya boşlukları topluca ayarlamak
tek dosyayı düzenlemekle mümkün oluyor.

Değerler `Plan/tasarim/maket.html` maketiyle birebir aynı tutuluyor; maket
değişirse burası da değişir.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# --- Boşluk ölçeği (8px tabanlı) -------------------------------------------
SPACING = {
    "xs": 4,
    "sm": 8,
    "md": 16,
    "lg": 24,
    "xl": 32,
    "xxl": 48,
}

# --- Köşe yarıçapları ------------------------------------------------------
def mix(a: str, b: str, ratio: float) -> str:
    """İki rengi `ratio` oranında karıştırır (0 = a, 1 = b).

    Aynı hüzmenin kademeli tonlarını üretmek için. Palete elle üç ayrı ton
    yazmak yerine bu kullanılıyor: elle seçilen tonlar arasındaki fark
    düzensiz oluyordu — etkinlik ızgarasında ilk iki basamak arasında ΔE 76,
    son ikisi arasında ΔE 14 çıkmıştı, yani son iki koyuluk ayırt
    edilmiyordu.
    """
    def parcala(renk: str) -> tuple[int, int, int]:
        return tuple(int(renk[i:i + 2], 16) for i in (1, 3, 5))

    ar, ag, ab = parcala(a)
    br, bg, bb = parcala(b)
    return "#%02X%02X%02X" % (
        round(ar + (br - ar) * ratio),
        round(ag + (bg - ag) * ratio),
        round(ab + (bb - ab) * ratio),
    )


RADIUS = {
    # Segment düğmesi gibi kabın içine oturan küçük parçalar için.
    "xs": 6,
    "sm": 8,
    "md": 12,
    "lg": 18,
    "xl": 24,
    "pill": 999,
}

# --- Yazı tipleri ----------------------------------------------------------
FONTS = {
    # Sıra platforma göre çalışıyor: Windows ilk ikisini bulup duruyor,
    # macOS onları bulamayıp SF Pro'ya, Linux ise Inter/Ubuntu'ya düşüyor.
    # Sonda yalnızca `sans-serif` kalsaydı, Windows dışında Qt'nin varsayılan
    # yazı tipi çıkıyordu ve arayüz bambaşka görünüyordu.
    "ui": (
        '"Segoe UI Variable Text", "Segoe UI", '        # Windows
        '"SF Pro Text", "Helvetica Neue", '             # macOS
        '"Inter", "Ubuntu", "Noto Sans", '              # Linux
        "sans-serif"
    ),
    # Başlıklar (prototipte `--disp`): Windows 11'in başlık kesimi.
    "display": (
        '"Segoe UI Variable Display", "Segoe UI", '
        '"SF Pro Display", "Helvetica Neue", "Inter", "Ubuntu", sans-serif'
    ),
    # Ligatürsüz yazı tipleri önde.
    #
    # "Cascadia Code" programcı ligatürleri taşıyor: `>=` ekranda tek bir `≥`
    # işareti olarak çiziliyor, `!=` `≠` oluyor. Deneyimli birine hoş
    # görünüyor ama burada Python'u yeni öğrenen biri var ve o işareti
    # klavyesinde bulamıyor. "Cascadia Mono" aynı yazı tipinin ligatürsüz
    # hâli; görünüm birebir aynı kalıyor, yalnızca işaretler yazıldığı gibi
    # görünüyor.
    "mono": (
        '"Cascadia Mono", "Consolas", '                   # Windows
        '"SF Mono", "Menlo", '                            # macOS
        '"DejaVu Sans Mono", "Liberation Mono", '         # Linux
        "monospace"
    ),
}


def _windows_font_installed(file_name: str) -> bool:
    """Yazı tipi dosyası sistemde ya da kullanıcının yazı tiplerinde var mı."""
    folders = (
        Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts",
    )
    return any((folder / file_name).exists() for folder in folders)


# Windows'ta her liste tek ad (27 Ekim). Qt 6.11'in yazı tipi veritabanı
# birden fazla adlı bir listeyi ya da sistemde olmayan bir adı ilk gördüğünde
# Windows'taki bütün yazı tiplerini açıp tarıyor (342 dosya, 409 MB; ölçüldü).
# Sıcakta 0,3 sn, bilgisayar yeni açılmışken 3,4 sn: soğuk açılıştaki
# gecikmenin kaynağı buydu. Segoe UI Variable Windows 11'de var, 10'da yok.
if sys.platform == "win32":
    _VARIABLE = _windows_font_installed("SegUIVar.ttf")
    FONTS = {
        "ui": '"Segoe UI Variable Text"' if _VARIABLE else '"Segoe UI"',
        "display": '"Segoe UI Variable Display"' if _VARIABLE else '"Segoe UI"',
        "mono": '"Cascadia Mono"' if _windows_font_installed("CascadiaMono.ttf") else '"Consolas"',
    }
# macOS'ta da tek ad, aynı sebeple (Qt orada CoreText kullanıyor; taramanın
# orada da olup olmadığı ölçülmedi, Mac'te denenmedi). Adlar hem Qt'nin hem
# Chromium'un (ders sayfaları) tanıdığı adlar olmalı: sistem yazı tipinin
# gizli adı `.AppleSystemUIFont` CSS'te çalışmıyor. "Helvetica Neue" ve
# "Menlo" macOS'un uzun süredir hazır gelen yazı tipleri (tahmin: her
# sürümde var; Mac'te doğrulanmalı).
elif sys.platform == "darwin":
    FONTS = {
        "ui": '"Helvetica Neue"',
        "display": '"Helvetica Neue"',
        "mono": '"Menlo"',
    }

FONT_SIZES = {
    "xs": 12,
    "sm": 13,
    "md": 15,     # gövde metni
    "lg": 17,
    "xl": 20,
    "xxl": 24,
    "display": 31,  # ders başlığı
}

# Ders metninin en fazla kaç piksel genişleyebileceği. Yaklaşık 70 karaktere
# denk gelir; tipografi araştırmalarında rahat okuma aralığı 45-75 karakter.
READING_WIDTH = 760

# Sağdaki sayfa içi başlık listesinin genişliği.
TOC_WIDTH = 308

# Öğrenme yolu ve modül kartlarının kapladığı sütun genişliği. Maketteki
# ölçü; içerik ekranın ortasında toplanıyor, uçlara yayılmıyor.
CONTENT_WIDTH = 820

# Sol ikon şeridinin genişliği.
RAIL_WIDTH = 84

# Yeni tasarımın geniş sayfa düzeni (taslak §15): içerik kabı 1600 px'e kadar
# açılıyor; sol kenar 88 px (sol alttaki sadağın üstüne yazı binmesin), sağ
# kenar 56 px, üst boşluk 28 px. Yan listeler sola yaslanır, içerik sağa
# genişler. Derste makale 760 px'te kalır, "Bu sayfada" sağ kenara gider.
PAGE = {
    "left": 88,
    "right": 56,
    "top": 28,
    "max": 1600,
}

# --- Renk paletleri --------------------------------------------------------

# Kimlik "İsabet" (yeni tasarım taslağı §2.2; prototip `stil.css`): okçuluk
# hedefinin ortasındaki altın tek vurgu, sıcak grafit nötrler, gradyan yok.
# Altın yalnız "isabet" demek (bitti, doğru, devam et), mavi yalnız "şu an",
# kırmızı yalnız "hata". Kontrastlar `Plan/araclar/kontrast_testi.py` ile
# ölçülüyor (WCAG 2.2: gövde metni ≥4,5:1, durum işaretleri ≥3:1).
#
# Açık temada soluk metin prototipteki #6E6B63'ten iki basamak koyu: zeminde
# 4,42:1 kalıyordu (Alican 10 Aralık: koyulaştır).
#
# `gold_mark` açık temada dolgudan koyu: altın dolgu açık yüzeyden ancak
# 1,8:1 ayrılıyor, işaretin kenarı bu tonla çiziliyor. Altın metin de açıkta
# yalnızca koyu tonuyla (`gold_text`) yazılıyor.
ISABET = {
    "dark": {
        "ground": "#101010",
        "surface": "#1A1A18", "surface2": "#25241F", "surface3": "#302F29",
        "line": "#34332D", "line2": "#4B4943",
        "text": "#F3F1EB", "text2": "#C2BEB3", "faint": "#949086",
        "gold": "#F6C22B", "on_gold": "#1A1405", "gold_mark": "#F6C22B",
        "gold_text": "#FFD24A", "gold_ground": "#3A2E0E",
        "now": "#7AABFF", "now_ground": "#17264A",
        "error": "#FF7A5E", "error_ground": "#3D1D16",
        "code_ground": "#0B0B0B", "code_text": "#EAE7DE",
        "centaur": "#F3F1EB", "centaur_far": "#A9A59B", "centaur_line": "#101010",
        # Yüzen katman gölgesi: rgba(0, 0, 0, .5).
        "shadow": (0, 0, 0, 128),
    },
    "light": {
        "ground": "#EBEAE6",
        "surface": "#F6F5F2", "surface2": "#E2E1DC", "surface3": "#D8D6D0",
        "line": "#CFCDC6", "line2": "#B8B5AD",
        "text": "#1A1916", "text2": "#514F48", "faint": "#6C6961",
        "gold": "#E5B020", "on_gold": "#1A1405", "gold_mark": "#9A6E00",
        "gold_text": "#7E5A00", "gold_ground": "#F3E6BC",
        "now": "#2A5CC0", "now_ground": "#DCE5F6",
        "error": "#B8361F", "error_ground": "#F5DED8",
        "code_ground": "#1A1916", "code_text": "#E2DFD6",
        "centaur": "#1A1916", "centaur_far": "#6E6B63", "centaur_line": "#EBEAE6",
        # Yüzen katman gölgesi: rgba(30, 28, 20, .16).
        "shadow": (30, 28, 20, 41),
    },
}


def brightness(color: str, factor: float) -> str:
    """CSS `filter: brightness()` karşılığı: her kanal `factor` ile çarpılır."""
    kanallar = (min(255, round(int(color[i:i + 2], 16) * factor)) for i in (1, 3, 5))
    return "#%02X%02X%02X" % tuple(kanallar)


def _roles(c: dict, dark: bool) -> dict:
    """Kimliğin renklerini arayüzün kullandığı rollere dağıtır."""
    # Dolu kırmızının ve koyu altının üstündeki yazı: koyuda mürekkep,
    # açıkta yüzey rengi (koyu dolgunun üstünde açık yazı).
    on_dark_fill = c["on_gold"] if dark else c["surface"]
    shadow = c["shadow"]
    return {
        "bg": c["ground"],
        "surface": c["surface"],
        "surface_alt": c["surface2"],
        "surface_3": c["surface3"],
        # Giriş alanı: koyuda yüzeyden bir basamak yukarıda, açıkta yüzeyle
        # aynı (açık temada en aydınlık basamak yüzey); kenarı ayırıyor.
        "field": c["surface2"] if dark else c["surface"],
        "rail_bg": c["ground"],
        "surface_hover": c["surface2"],
        "border": c["line"],
        "border_strong": c["line2"],

        "text": c["text"],
        "text_muted": c["text2"],
        "text_subtle": c["faint"],
        "text_inverse": c["ground"] if dark else c["surface"],

        # Altın: dolgu, işaret ve metin ayrı tonlar. Gradyan olmadığı için
        # ikinci vurgu birincisiyle aynı (eski degradeler düz dolguya iner).
        "accent": c["gold"],
        # Prototip: `.dg-ana:hover { filter: brightness(1.06) }`.
        "accent_hover": brightness(c["gold"], 1.06),
        "accent_soft": c["gold_ground"],
        "accent_second": c["gold"],
        "accent_mark": c["gold_mark"],
        "accent_text": c["gold_text"],

        # Şu an: mavi.
        "now": c["now"],
        "now_soft": c["now_ground"],

        # "Bitti" ve "doğru" ayrı bir yeşil değil, isabet: altın.
        "success": c["gold"],
        "success_soft": c["gold_ground"],
        "danger": c["error"],
        "danger_soft": c["error_ground"],
        "danger_hover": brightness(c["error"], 1.06),
        # Çözüm sonucu parlaması (problem kutusu): yeşil / kırmızı. Altın ve
        # mercan "doğru"yu "yanlış"tan ayırmıyordu (Alican, 13 Aralık 2026).
        "result_pass": "#4ADE80" if dark else "#15803D",
        "result_fail": "#F87171" if dark else "#B91C1C",
        # Uyarı için ayrı bir renk yok; altının metin tonu.
        "warning": c["gold_text"],
        "warning_soft": c["gold_ground"],

        # Satır içi kod yüzey basamağında (prototip `.ders code`); editör ve
        # kod bloğu iki temada da koyu zeminde (`code_panel`).
        "code_bg": c["surface2"],
        "code_panel": c["code_ground"],
        "code_text": c["code_text"],

        "on_accent": c["on_gold"],
        "on_success": c["on_gold"],
        "on_danger": on_dark_fill,
        "on_warning": on_dark_fill,
        "knob": c["surface"],

        "centaur": c["centaur"],
        "centaur_far": c["centaur_far"],
        "centaur_line": c["centaur_line"],

        # Qt'nin stil dosyaları gölgeyi desteklemiyor; gölgeler
        # QGraphicsDropShadowEffect ile veriliyor, renkleri burada. Gölge
        # yalnız yüzen katmanlarda ve tek ışıktan; güçlüsü aynı rengin
        # biraz koyusu.
        "shadow": shadow,
        "shadow_strong": shadow[:3] + (min(255, round(shadow[3] * 1.25)),),
    }


LIGHT = _roles(ISABET["light"], dark=False)
DARK = _roles(ISABET["dark"], dark=True)

PALETTES = {
    "light": LIGHT,
    "dark": DARK,
}

# --- Temadan bağımsız renkler ----------------------------------------------
# Aşağıdakiler iki temada da aynı kalıyor: kendi zeminini çizen sahneler
# (açılış, çıkış, paylaşım kartı), her zaman koyu olan terminal ve renkli
# çizimler. Arayüzde başka hiçbir yerde elle renk yazılmıyor.

# Saf beyaz: parlama, ışık geçişi ve renk karıştırmada açık uç.
WHITE = "#FFFFFF"

# Patikanın rengi bilinmiyorsa (katalogda `color` yoksa, rota adımında
# patika bulunamazsa).
TRACK_FALLBACK = "#4F46E5"
TRACK_UNKNOWN = "#6B7280"

# Simge çizicisinin varsayılan rengi.
ICON_DEFAULT = "#666F7D"

# Yeni patika noktası (prototip `#FB7185`, "YENİ" etiketiyle aynı).
NEW_DOT = "#FB7185"
NEW_DOT_TEXT = "#2A0A12"

# Efsanevi rozet konfetisinin vurgu dışındaki renkleri.
CONFETTI = ("#FBBF24", "#4ADE80", "#F472B6", "#38BDF8")

# Açılış sahnesi: siyah figür, mor zemin. Zemin vurgu morundan: ortası açık,
# kenarlar koyu. Figür mora çalan bir siyah; kazıma çizgileri zeminin açık
# tonu. Ana ekrandaki hedef ve sentor de bu renklerle çiziliyor.
INTRO = {
    "ground_in": "#9C95FF",
    "ground_mid": "#7466EE",
    "ground_out": "#4A3AC4",
    "ink": "#0E0B1A",
    "ink_far": "#2A2150",
    "incise": "#A9A2FF",
    "ring_light": "#B5AFFF",
    "hill": "#5646CF",
    "prop": "#2B2168",
    "spark": "#E4E1FF",
    "flash": WHITE,
}

# Ana ekrandaki karşılama kartı (mor degrade).
HERO = {
    "gradient": ("#4F46E5", "#7C3AED"),
    "text": WHITE,
    "figure_incise": "#B3ACFF",
    "ring_tint": "#B7A8FF",
    "glow": (99, 70, 229, 150),
}

# Paylaşım kartı (PNG): tema ne olursa olsun koyu temanın düz zemini, altın
# vurgu (taslak §2.2: gradyan yok; üst ve alt aynı renk).
_KART = ISABET["dark"]
SHARE_CARD = {
    "bg_top": _KART["ground"],
    "bg_bottom": _KART["ground"],
    "accent": _KART["gold"],
    "text": _KART["text"],
    "muted": _KART["text2"],
    "activity_top": _KART["gold"],
    "medal_slot": _KART["surface2"],
    "label": _KART["text2"],
    "bar_start": _KART["gold"],
    "bar_end": _KART["gold"],
}

# Çözüm kartı (PNG).
SOLUTION_CARD = {
    "solved": "#4ADE80",
}

# Yedek açılış ekranı.
SPLASH = {
    "bar_end": "#A855F7",
    "glow": "#7C3AED",
}

# Video oynatıcı: altyazı ve oynatıcı zemini.
VIDEO = {
    "subtitle": "#fff",
    "frame": "#000",
}

# Başvuru kartının dışa aktarılan belgesi (PDF / HTML): beyaz kâğıtta açık
# temanın koyu altını ve yüzeyi.
CARD_EXPORT = {
    "heading": ISABET["light"]["gold_text"],
    "code_bg": ISABET["light"]["surface"],
}

# Terminal ve Git / kabuk benzeticisi: iki temada da koyu.
TERMINAL = {
    "bg": "#0B0D12",
    "bar": "#0B0D12",
    "border": "#1C2029",
    "button_border": "#2A2F3A",
    "button_hover": "#1A1E27",
    "title": "#AEB6C2",
    "text": "#C9D1D9",
    "dim": "#6B7380",
    "prompt": "#8B84FF",
    "ok": "#4ADE80",
    "fail": "#F87171",
    "warn": "#FBBF24",
    "accent": "#A5A0FF",
    "cyan": "#67E8F9",
    "bold": "#E6EDF3",
    "goals_bg": "#11141B",
    "selection": "#34405A",
    "input_selection": "#2A2F3A",
}

# Seri alevi: (uç, dip, çekirdek) her kademe için. Boylar ve renkler mor
# zeminde ayırt edilecek kadar farklı.
FLAME = {
    "spark": ("#FEF9C3", "#FACC15", WHITE),
    "flame": ("#FDBA74", "#EA580C", "#FEF08A"),
    "fire": ("#FCA5A5", "#B91C1C", "#FDE047"),
    "blue": ("#BAE6FD", "#1D4ED8", WHITE),
    "white": (WHITE, "#06B6D4", WHITE),
    "gold": ("#FEF08A", "#B45309", WHITE),
    "empty": WHITE,
    "hero": ("#F97316", "#FDE047"),
}

# Sol şerit.
RAIL = {
    "slate": "#1E2430",
    "dock_top_light": WHITE,
}

# --- Kod renklendirme ------------------------------------------------------

SYNTAX_LIGHT = {
    "keyword": "#8B31C7",
    "constant": "#B45309",
    "builtin": "#1D4ED8",
    "string": "#15803D",
    "number": "#B45309",
    "comment": "#8A9099",
    "definition": "#B8860B",
    "decorator": "#0E7490",
    # Değer atanan değişken adı. Makette turuncu; kodun neresinde tanım
    # yapıldığı tek bakışta görünüyor.
    "variable": "#C2410C",
}

SYNTAX_DARK = {
    "keyword": "#C792EA",
    "constant": "#F78C6C",
    "builtin": "#82AAFF",
    "string": "#C3E88D",
    "number": "#F78C6C",
    "comment": "#5F6773",
    "definition": "#FFCB6B",
    "decorator": "#89DDFF",
    "variable": "#F78C6C",
}

SYNTAX = {
    "light": SYNTAX_LIGHT,
    "dark": SYNTAX_DARK,
}

# --- Durum belirteci (tek kaynak) -----------------------------------------
# Sekme, yol düğümü, alıştırma noktası, sınav haritası ve ilerleme listesi
# bir adımın durumunu hep buradan okuyor (taslak §2.4). Renk tek başına
# anlatmıyor, şekil de değişiyor (renk körü kullanıcı için):
#   done     dolu altın daire + koyu tik
#   current  2 px mavi halka
#   locked   kesik çizgili daire (içinde sıra numarası, soluk yazıyla)
# Değerler palet anahtarları.
STATUS = {
    "done": {"fill": "accent", "mark": "accent_mark", "on": "on_accent", "symbol": "✓"},
    "current": {"ring": "now", "ring_width": 2.0, "symbol": ""},
    "locked": {"line": "border_strong", "dashed": True, "text": "text_subtle", "symbol": ""},
}


def status_colors(state: str, mode: str) -> dict[str, str]:
    """Durumun renkleri, seçili temada: `{"fill": "#...", ...}`."""
    palette = PALETTES.get(mode, LIGHT)
    tanim = STATUS[state]
    return {ad: palette[deger] for ad, deger in tanim.items() if isinstance(deger, str) and deger in palette}


# --- Bölüm durumları -------------------------------------------------------
# Yol ekranındaki düğümlerin görünümü; durum belirtecine bağlı. Yarım kalan
# bölüm de "şu an" (mavi), başlanmamış bölüm de kilitli gibi kesik çerçeveli
# ve sıra numaralı.
NODE_STATES = {
    "completed": {"status": "done", "symbol": STATUS["done"]["symbol"], "color": STATUS["done"]["fill"]},
    "current": {"status": "current", "symbol": "▶", "color": STATUS["current"]["ring"]},
    "in_progress": {"status": "current", "symbol": "◐", "color": STATUS["current"]["ring"]},
    "not_started": {"status": "locked", "symbol": "", "color": STATUS["locked"]["line"]},
    "locked": {"status": "locked", "symbol": "", "color": STATUS["locked"]["line"]},
}


def build_variables(mode: str) -> dict[str, str]:
    """Seçilen temanın tüm belirteçlerini tek bir sözlükte toplar.

    QSS şablonundaki yer tutucular bu sözlükle doldurulur. Gölge renkleri
    demet olarak saklandığı için dışarıda bırakılıyor.
    """
    palette = PALETTES.get(mode, LIGHT)

    variables: dict[str, str] = {
        key: value for key, value in palette.items() if isinstance(value, str)
    }
    variables.update({f"space_{k}": str(v) for k, v in SPACING.items()})
    variables.update({f"radius_{k}": str(v) for k, v in RADIUS.items()})
    variables.update({f"font_{k}": str(v) for k, v in FONT_SIZES.items()})
    variables["font_ui"] = FONTS["ui"]
    variables["font_mono"] = FONTS["mono"]
    variables["font_display"] = FONTS["display"]
    variables["new_dot"] = NEW_DOT
    variables["new_dot_text"] = NEW_DOT_TEXT
    # Prototipte kullanılan ara tonlar.
    variables["surface_dim"] = mix(palette["surface"], palette["bg"], 0.4)
    variables["text_faint"] = palette["text_subtle"]
    # Etkisiz birincil düğme: prototipte `.btn:disabled { opacity: .5 }`.
    variables["primary_dim"] = mix(palette["accent"], palette["surface"], 0.5)
    variables["primary_dim_2"] = mix(palette["accent_second"], palette["surface"], 0.5)
    variables["primary_dim_text"] = mix(palette["on_accent"], palette["surface"], 0.5)
    return variables


def shadow_color(mode: str, strong: bool = False) -> tuple[int, int, int, int]:
    """Gölge rengini (r, g, b, alfa) olarak döndürür."""
    palette = PALETTES.get(mode, LIGHT)
    return palette["shadow_strong"] if strong else palette["shadow"]
