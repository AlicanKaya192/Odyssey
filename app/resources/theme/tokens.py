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

# --- Renk paletleri --------------------------------------------------------

# Açık tema, koyu temaya göre yorucu buluyordu ve ölçüm bunu doğruladı:
# sayfa parlaklığı 0.938, kartlar saf beyaz (1.000). Göz saatlerce en
# yüksek parlaklığa bakıyordu. Daha ağırı, soluk metin koyuda 7.2:1
# okunurken açıkta 4.8:1'de kalıyordu — süre, "Başlanmadı", sayfa içi
# başlık listesi hep o renkle yazılıyor.
#
# Değerler koyu temanın rakamlarına göre seçildi, göz kararıyla değil:
#
#                  önce      şimdi     koyu tema
#   sayfa L        0.938     0.836       0.006
#   gövde metni    17.2:1    15.4:1     15.9:1
#   soluk / yüzey   5.1:1     6.8:1      6.7:1
#
# Gövde metninin kontrastı biraz düştü ama 15:1 zaten fazlasıyla yeterli
# (AA eşiği 4.5:1); kazanç, parlaklığın gözü yormayan bir yere inmesi.
LIGHT = {
    "bg": "#E8ECF2",
    "surface": "#F8F9FC",
    "surface_alt": "#DDE3EC",
    "field": "#FFFFFF",
    # Sol şerit sayfadan bir ton daha derin duruyor; böylece
    # zeminden ayrılıyor ama ayrı bir yama gibi görünmüyor.
    "rail_bg": "#DFE4EC",
    "danger_hover": "#B91C1C",
    "surface_hover": "#DCE2EA",
    "border": "#CFD5E0",
    "border_strong": "#B7BFCD",

    "text": "#12151A",
    "text_muted": "#4E5867",
    "text_inverse": "#FFFFFF",

    "accent": "#4F46E5",
    "accent_hover": "#4338CA",
    "accent_soft": "#E4E7FC",
    "accent_second": "#7C3AED",   # karşılama kartındaki geçiş rengi

    "success": "#15803D",
    "success_soft": "#DFF5E8",
    "danger": "#B91C1C",
    "danger_soft": "#FBE4E4",
    "warning": "#B45309",
    "warning_soft": "#FBF1D9",

    "code_bg": "#E9EDF3",

    # Dolgunun üstündeki yazı ve simge (birincil düğme, tik, rozet harfi).
    "on_accent": "#FFFFFF",
    "on_success": "#FFFFFF",
    "on_danger": "#FFFFFF",
    "on_warning": "#FFFFFF",
    # Açma-kapama anahtarının topu.
    "knob": "#FFFFFF",
    # Qt'nin stil dosyaları gölgeyi desteklemiyor; gölgeler
    # QGraphicsDropShadowEffect ile veriliyor, renkleri burada.
    "shadow": (16, 24, 40, 26),
    "shadow_strong": (16, 24, 40, 42),
}

DARK = {
    "bg": "#0F1116",
    "surface": "#171A21",
    "surface_alt": "#1D212A",
    "field": "#242A36",
    "rail_bg": "#0A0C11",
    "danger_hover": "#F87171",
    "surface_hover": "#262B36",
    "border": "#272C36",
    "border_strong": "#39404E",

    "text": "#E9ECF1",
    "text_muted": "#98A1AF",
    "text_inverse": "#0F1116",

    "accent": "#8B84FF",
    "accent_hover": "#9E98FF",
    "accent_soft": "#221F3D",
    "accent_second": "#6D5BF5",

    "success": "#4ADE80",
    "success_soft": "#12251A",
    "danger": "#F87171",
    "danger_soft": "#2A1618",
    "warning": "#FBBF24",
    "warning_soft": "#2A2212",

    "code_bg": "#12151B",

    "on_accent": "#FFFFFF",
    "on_success": "#FFFFFF",
    "on_danger": "#FFFFFF",
    "on_warning": "#FFFFFF",
    "knob": "#171A21",
    "shadow": (0, 0, 0, 90),
    "shadow_strong": (0, 0, 0, 140),
}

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

# Çıkış sahnesi: tepede gece, ufukta vurgu morunun son ışığı.
FAREWELL = {
    "sky_top": "#150F3A",
    "sky_mid": "#33278F",
    "sky_low": "#6A5BE6",
    "moon": "#F1EEFF",
}

# Paylaşım kartı (PNG): mor gece zemini, tema ne olursa olsun.
SHARE_CARD = {
    "bg_top": "#2A2160",
    "bg_bottom": "#121026",
    "accent": "#8B84FF",
    "text": "#F4F3FF",
    "muted": "#B9B4E6",
    "activity_top": "#C9C2FF",
    "medal_slot": "#3B3180",
    "label": "#D9D6FF",
    "bar_start": "#6D63F5",
    "bar_end": "#B6A8FF",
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

# Tanıtım turundaki maskot dairesinin açık ucu.
TOUR_MASCOT = "#B9B3FF"

# Video oynatıcı: altyazı ve oynatıcı zemini.
VIDEO = {
    "subtitle": "#fff",
    "frame": "#000",
}

# Başvuru kartının dışa aktarılan belgesi (PDF / HTML).
CARD_EXPORT = {
    "heading": "#5b3cc4",
    "code_bg": "#f3f1f8",
}

# Kutlama kartı: bölüm bitince köşedeki tik.
CELEBRATION = {
    "check": "#22C55E",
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

# --- Şerit simgelerinin renkleri -------------------------------------------
# Makette her bölümün simgesi kendi renginde. Tek renk şeridi cansız
# bırakıyor; renkler ayrıca "hangi bölümdeyim" sorusunu simgeye bakmadan
# cevaplıyor. Koyu ve açık tema için ayrı tonlar, ikisinde de okunaklı olsun.
RAIL_COLORS = {
    "light": {
        "journey": "#4F46E5",
        "roadmap": "#2563EB",
        "interview": "#C2410C",
        "notes": "#047857",
        "search": "#7C3AED",
        "profile": "#0E7490",
        "about": "#B45309",
        "releases": "#BE185D",
        "settings": "#6B7280",
    },
    "dark": {
        "journey": "#8B84FF",
        "roadmap": "#60A5FA",
        "interview": "#FB923C",
        "notes": "#34D399",
        "search": "#C4B5FD",
        "profile": "#22D3EE",
        "about": "#FBBF24",
        "releases": "#F472B6",
        "settings": "#98A1AF",
    },
}


# --- Bölüm durumları -------------------------------------------------------
# Yol ekranındaki düğümlerin görünümü. Renge ek olarak simge de var, çünkü
# durumu yalnızca renkle anlatmak renk körü kullanıcıyı dışarıda bırakır.
#
# `not_started` için simge yok: kilit kaldırıldığı için asma kilit yanıltıcı
# olurdu, boş yuvarlak da bomboş duruyordu. Onun yerine bölümün sıra numarası
# yazılıyor — hem doluluk veriyor hem "kaçıncı bölümdeyim" sorusunu cevaplıyor.
NODE_STATES = {
    "completed": {"symbol": "✓", "color": "success"},
    "current": {"symbol": "▶", "color": "accent"},
    "in_progress": {"symbol": "◐", "color": "warning"},
    "not_started": {"symbol": "", "color": "border_strong"},
    # Önündeki bölüm bitmeden açılmıyor. Simge yerine sıra numarası
    # duruyor; kilidi kesik çerçeve ve soluk renk anlatıyor, altındaki
    # açıklama da hangi bölümün beklendiğini yazıyor.
    "locked": {"symbol": "", "color": "border_strong"},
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
    variables["text_faint"] = mix(palette["text_muted"], palette["bg"], 0.3)
    # Etkisiz birincil düğme: prototipte `.btn:disabled { opacity: .5 }`.
    variables["primary_dim"] = mix(palette["accent"], palette["surface"], 0.5)
    variables["primary_dim_2"] = mix(palette["accent_second"], palette["surface"], 0.5)
    variables["primary_dim_text"] = mix("#FFFFFF", palette["surface"], 0.5)
    return variables


def shadow_color(mode: str, strong: bool = False) -> tuple[int, int, int, int]:
    """Gölge rengini (r, g, b, alfa) olarak döndürür."""
    palette = PALETTES.get(mode, LIGHT)
    return palette["shadow_strong"] if strong else palette["shadow"]
