"""Belge alanlarının stili.

Konu anlatımı, ders notları ve alıştırma yönergesi `QWebEngineView` ile
çiziliyor. O motor Chromium olduğu için maketteki CSS burada birebir
çalışıyor — Qt'nin kendi metin motorunda desteklenmeyen yuvarlak köşe,
gölge, kod renklendirmesi ve yazı tipi ağırlıkları dahil.

Kurallar `Plan/tasarim/maket.html` dosyasındaki `.content` bloğuyla aynı
tutuluyor. Renkler ve ölçüler `tokens.py`'den geliyor, elle yazılmıyor.
"""

from __future__ import annotations

from .motion import css_variables
from .tokens import FONTS, PAGE, PALETTES, READING_WIDTH, SYNTAX, TOC_WIDTH, mix

# Bölüm sayfasının sağ kenarındaki "Bu sayfada" sütunu (prototip
# `.icindekiler`, `grid-template-columns: minmax(0, 760px) 236px`).
# `TOC_WIDTH` (308) eski ortalı düzenin; ortak dosya olduğu için burada.
SECTION_TOC_WIDTH = 236
# Makale ile yan liste arasındaki en küçük boşluk (prototip `gap: 56px`).
SECTION_GAP = 56
# Sayfanın altındaki boşluk (prototip `.ders` `padding-bottom: 96px`).
SECTION_BOTTOM = 96
# Makale ile yan listenin birlikte durduğu bloğun en geniş hâli: 1280 px
# pencerede bugünkü yerleşimin kendisi (88 + 760 + 128 + 236 + 56). Daha
# geniş pencerede blok ortalanıyor; önce 1600 px'e kadar açılıyor, makale
# solda kalıp yan listeyle arası 460 px'e çıkıyordu (Alican 12 Aralık:
# "bu kadar sola git demedim").
SECTION_MAX = PAGE["left"] + READING_WIDTH + 128 + SECTION_TOC_WIDTH + PAGE["right"]


def build_css(mode: str) -> str:
    """Belge stilini seçili temaya göre üretir."""
    p = PALETTES.get(mode, PALETTES["light"])
    # Kod bloğu iki temada da koyu zeminde (`code_panel`, prototip
    # `--kod-zemin`); renkleri de koyu zeminin sözdizimi.
    s = SYNTAX["dark"]

    return f"""
/* Kod renkleri sınıfla veriliyor, satır içi renkle değil. Böylece tema
 * değişince belgeyi baştan yüklemek gerekmiyor; yalnızca bu stil bloğu
 * değiştiriliyor. */
.hl-keyword  {{ color: {s['keyword']}; font-weight: 600; }}
.hl-constant {{ color: {s['constant']}; font-weight: 600; }}
.hl-builtin  {{ color: {s['builtin']}; }}
.hl-string   {{ color: {s['string']}; }}
.hl-number   {{ color: {s['number']}; }}
.hl-comment  {{ color: {s['comment']}; font-style: italic; }}
.hl-variable {{ color: {s['variable']}; }}
.hl-definition {{ color: {s['definition']}; }}
.hl-decorator {{ color: {s['decorator']}; }}

* {{ box-sizing: border-box; margin: 0; padding: 0; }}

html {{ scroll-behavior: smooth; }}

body {{
    background: {p['bg']};
    color: {p['text']};
    font-family: {FONTS['ui']};
    font-size: 15px;
    line-height: 1.6;
    -webkit-font-smoothing: antialiased;
}}

::-webkit-scrollbar {{ width: 12px; }}
::-webkit-scrollbar-track {{ background: transparent; }}
::-webkit-scrollbar-thumb {{
    background: {p['border_strong']};
    border-radius: 6px;
    border: 3px solid {p['bg']};
}}
::-webkit-scrollbar-thumb:hover {{ background: {p['text_muted']}; }}

/* --- sayfa düzeni: metin ortada, başlık listesi sağda --------------- */

.page {{
    display: grid;
    grid-template-columns: 1fr minmax(0, {READING_WIDTH}px) {TOC_WIDTH}px 1fr;
    padding: 40px 36px 90px;
    gap: 0;
}}

.page.narrow {{
    grid-template-columns: 1fr minmax(0, {READING_WIDTH}px) 1fr;
    padding: 40px 44px 80px;
}}

.page.compact {{
    display: block;
    padding: 18px 24px 40px;  /* prototip `.yonerge`: kenar 24 px */
}}

.content {{ grid-column: 2; min-width: 0; }}
.page.narrow .content {{ grid-column: 2; }}
.page.compact .content {{ grid-column: auto; }}

aside.toc {{ grid-column: 3; padding-left: 48px; }}

/* Bölüm ekranı, geniş düzen (taslak §15; prototip `.ders`): makale 760 px
 * ile sol kenarda, "Bu sayfada" sağ kenarda; kap en çok 1600 px. */
.page.section {{
    grid-template-columns: minmax(0, {READING_WIDTH}px) {SECTION_TOC_WIDTH}px;
    justify-content: space-between; column-gap: {SECTION_GAP}px;
    max-width: {SECTION_MAX}px; margin: 0 auto; box-sizing: border-box;
    padding: {PAGE['top']}px {PAGE['right']}px {SECTION_BOTTOM}px {PAGE['left']}px;
}}
.page.section .content {{ grid-column: 1; }}
.page.section aside.toc {{ grid-column: 2; padding-left: 0; }}

/* Sayfa kayarken başlık listesi yerinde kalsın; asıl derdi bu çözüyor. */
.toc-inner {{ position: sticky; top: {PAGE['top']}px; }}
/* Uzun başlık listesi pencereden taşınca (CS50 haftası, 15 başlık) liste
   kendi içinde kayıyor. */
.toc-inner {{ display: flex; flex-direction: column; max-height: calc(100vh - {2 * PAGE['top']}px); }}
.toc-inner .h {{ flex: none; }}
.toc-links {{ flex: 0 1 auto; min-height: 60px; overflow-y: auto; }}
/* `scrollbar-width` yazılmaz: Chromium onu görünce ::-webkit-scrollbar
   stilini bırakıp koyu temada da beyaz, oklu çubuk çiziyordu. */
.toc-links::-webkit-scrollbar {{ width: 8px; }}
.toc-links::-webkit-scrollbar-button {{ display: none; height: 0; }}
.toc-links::-webkit-scrollbar-thumb {{ border: 2px solid {p['bg']}; border-radius: 4px; }}

/* Prototip `.icindekiler`: cümle düzeninde başlık, seçili satır metin
 * renginde (altın değil; altın yalnız isabet). */
.toc-inner .h {{ font-size: 13px; font-weight: 600; color: {p['text']}; margin-bottom: 8px; }}
.toc-inner a {{
    display: block; font-size: 13px; color: {p['text_muted']};
    text-decoration: none; padding: 5px 0 5px 12px;
    border-left: 2px solid {p['border']}; line-height: 1.45;
}}
.toc-inner a.on {{ color: {p['text']}; border-left-color: {p['text']}; }}
.toc-inner a .state-mark {{ margin-left: 8px; vertical-align: -3px; width: 15px; height: 15px; }}
.toc-links {{ position: relative; }}
.toc-links a {{ transition: color var(--t-micro) var(--out); }}
/* Seçili başlığın işareti: kenar çizgisinin üstünde yayla kayar (C5). */
.toc-mark {{
    position: absolute; left: 0; top: 0; width: 2px; height: 0; border-radius: 2px;
    background: {p['text']};
    transition: transform var(--t-long) var(--spring), height var(--t-long) var(--spring);
}}
.content pre {{ position: relative; }}
/* Kopyala düğmesi koyu kod panelinin üstünde: renkleri panelin metninden. */
.content pre .cp {{
    position: absolute; right: 10px; top: 10px; width: 30px; height: 30px; border: 0;
    border-radius: 8px; background: transparent; color: {mix(p['code_text'], p['code_panel'], 0.35)};
    cursor: pointer; display: grid; place-items: center; opacity: 0;
    transition: opacity var(--t-short) var(--out), background var(--t-micro);
}}
.content pre:hover .cp {{ opacity: 1; }}
.content pre .cp:hover {{ background: {mix(p['code_panel'], p['code_text'], 0.12)}; color: {p['code_text']}; }}
.content pre .cp.done {{ opacity: 1; color: {PALETTES['dark']['accent_text']}; }}
.toc-inner a:hover {{ color: {p['text']}; }}

/* Durum belirteci `done` (tokens.STATUS; prototip `.isaret.done`): altın
 * dolu daire, koyu tik. Açık temada altın yüzeyden az ayrılıyor; kenarı
 * koyu altınla (WCAG 1.4.11). */
.state-mark {{ width: 18px; height: 18px; border-radius: 50%; display: inline-grid; place-items: center; flex: none; }}
.state-mark.done {{ background: {p['accent']}; color: {p['on_accent']};
    {f"box-shadow: inset 0 0 0 1px {p['accent_mark']};" if mode == 'light' else ''} }}
.state-mark.done::after {{
    content: ""; width: 8px; height: 4px; border: 2px solid currentColor; border-top: 0; border-right: 0;
    transform: translateY(-1px) rotate(-45deg);
}}
.toc-inner a .state-mark.done::after {{ width: 6px; height: 3px; }}
.bar {{ height: 7px; background: {p['border']}; border-radius: 4px; overflow: hidden; }}
.bar i {{ display: block; height: 100%; background: {p['accent']}; border-radius: 4px; }}

/* --- metin ---------------------------------------------------------- */

.content h1 {{
    font-family: {FONTS['display']};
    font-size: 34px; font-weight: 700; letter-spacing: -.3px;
    margin-bottom: 10px; color: {p['text']};
}}
.content h2 {{
    font-family: {FONTS['display']};
    font-size: 21px; font-weight: 700; margin: 36px 0 12px;
    letter-spacing: -.2px; color: {p['text']};
}}
.content h3 {{
    font-size: 17px; font-weight: 650; margin: 26px 0 10px; color: {p['text']};
}}
.content p {{ margin: 14px 0; color: {p['text']}; }}
.content ul, .content ol {{ margin: 12px 0 12px 22px; }}
.content li {{ margin: 7px 0; }}
.content a {{ color: {p['accent_text']}; }}
.content strong {{ font-weight: 650; }}
/* Bölüm sayfasının yazısı (prototip `.ders`): gövde 15,5 px, satır 1,65;
 * başlıklarda iki ağırlık basamağı (650). */
.page.section .content h1 {{ font-weight: 650; letter-spacing: -.01em; margin: 0 0 6px; line-height: 1.2; }}
.page.section .content h2 {{ font-weight: 650; letter-spacing: -.01em; margin: 34px 0 10px; }}
.page.section .content p {{ font-size: 15.5px; line-height: 1.65; margin: 0 0 14px; }}

/* Terimler sözlüğü (core/glossary.py): terimin ilk geçtiği yer noktalı
 * altı çizgili (prototip `.terim`); üzerine gelince (ya da odaklanınca)
 * açıklama kartı. */
.term {{
    position: relative; cursor: help; outline: none;
    border-bottom: 1px dotted {p['text_muted']};
}}
.term-card {{
    display: none; position: absolute; z-index: 30; left: -6px; top: calc(100% + 8px);
    width: max-content; max-width: 300px; padding: 10px 13px 11px;
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 12px;
    box-shadow: 0 10px 28px rgba(0, 0, 0, {'.45' if mode == 'dark' else '.14'});
    color: {p['text_muted']}; font-size: 13.5px; font-weight: 400; line-height: 1.5;
    font-style: normal; text-align: left; white-space: normal; cursor: default;
}}
.term-card b {{ display: block; color: {p['text']}; font-size: 14px; font-weight: 650; margin-bottom: 3px; }}
.term-card code {{ font-size: 12.5px; padding: 1px 5px; }}
.term:hover .term-card, .term:focus .term-card {{ display: block; animation: sIn 140ms var(--out); }}
.term.flip .term-card {{ left: auto; right: -6px; }}
.term.up .term-card {{ top: auto; bottom: calc(100% + 8px); }}
/* Terim ile kart arasındaki 8 px: fare karta inerken kart kapanmasın
 * (karttaki tekrar kutusu bağlantısına ulaşılsın). */
.term-card::before {{ content: ""; position: absolute; left: 0; right: 0; top: -10px; height: 10px; }}
.term.up .term-card::before {{ top: auto; bottom: -10px; }}
.content .term-card a.term-add {{
    display: inline-block; margin-top: 8px; font-size: 12.5px; font-weight: 600;
    color: {p['text_muted']}; text-decoration: none; border: 1px solid {p['border']};
    border-radius: 999px; padding: 2px 10px;
}}
.content .term-card a.term-add:hover {{ color: {p['accent_text']}; border-color: {p['accent']}; }}
.content .term-card a.term-add.on {{ color: {p['accent_text']}; border-color: {p['success']}; }}
/* Hakkında › Sözlük */
.gl-list {{ display: grid; gap: 10px; margin: 14px 0 30px; }}
.gl {{
    background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px;
    padding: 13px 16px 12px; scroll-margin: 24px;
}}
.gl b {{ display: block; color: {p['text']}; font-size: 15px; font-weight: 650; margin-bottom: 4px; }}
.content .gl p {{ margin: 0; color: {p['text_muted']}; font-size: 14px; line-height: 1.55; }}
.gl.hit {{ border-color: {p['accent']}; animation: glowOnce 1.2s var(--out); }}
.gl .gl-head {{ display: flex; align-items: baseline; gap: 12px; }}
.gl .gl-head b {{ flex: 1; }}
.content .gl a.gl-review {{
    flex: none; font-size: 12.5px; font-weight: 600; color: {p['text_muted']};
    text-decoration: none; border: 1px solid {p['border']}; border-radius: 999px; padding: 2px 10px;
}}
.content .gl a.gl-review:hover {{ color: {p['accent_text']}; border-color: {p['accent']}; }}
.content .gl a.gl-review.on {{ color: {p['accent_text']}; border-color: {p['success']}; }}
.content hr {{ border: none; border-top: 1px solid {p['border']}; margin: 32px 0; }}

/* Başlığın altındaki 📖 ✏️ 📝 satırı ve "Bu bölümü bitirdin" tek satırı
 * (prototip `.ders .meta`, `.ders .bitti`). */
.meta {{
    color: {p['text_muted']}; font-size: 13px;
    margin-bottom: 22px; display: flex; gap: 16px; flex-wrap: wrap;
}}
.meta:has(+ .done-line) {{ margin-bottom: 4px; }}
.done-line {{
    display: flex; align-items: center; gap: 8px;
    color: {p['text_muted']}; font-size: 13px; margin: 8px 0 22px;
}}

/* --- kod ------------------------------------------------------------ */

/* Satır içi kod yüzey basamağında, metin renginde (prototip `.ders code`). */
.content code {{
    font-family: {FONTS['mono']}; font-size: 13.5px;
    background: {p['code_bg']}; padding: 1px 5px;
    border-radius: 4px; color: inherit;
    /* Boşluksuz uzun satır içi kod (`Let's...implement...hello`) dar yönerge
       panelinde satırı taşırıyordu; sığmayınca kırılsın. */
    overflow-wrap: anywhere;
}}
/* Kod bloğu iki temada da koyu (prototip `pre.kod`, terminal alışkanlığı). */
.content pre {{
    font-family: {FONTS['mono']}; font-size: 13.5px;
    background: {p['code_panel']}; color: {p['code_text']};
    padding: 16px 18px; border-radius: 8px; margin: 0 0 16px;
    overflow-x: auto; line-height: 1.7;
}}
.content pre code {{
    background: none; padding: 0; color: {p['code_text']};
    border-radius: 0; font-size: 13.5px;
}}

/* Alıştırmanın "Çıktı" sekmesi: beklenen ile gelen çıktı alt alta, eş
 * aralıklı; tutmayan satır kırmızı zeminle. Tablolar hizalı kalsın diye
 * satırlar kaydırılmıyor, kutu yatay kayıyor. */
.cmp {{
    font-family: {FONTS['mono']}; font-size: 13px; line-height: 1.55;
    background: {p['code_bg']}; border: 1px solid {p['border']};
    border-radius: 12px; padding: 12px 14px; margin: 8px 0 18px;
    overflow-x: auto; white-space: pre;
}}
.cmp .ln {{ display: block; min-height: 1.55em; padding: 0 4px; border-radius: 4px; }}
.cmp .ln.diff {{ background: {p['danger_soft']}; }}
.cmp .ln.miss {{ background: {p['danger_soft']}; color: {p['text_muted']}; font-style: italic; }}
.out-label {{
    font-size: 12.5px; font-weight: 700; letter-spacing: .4px;
    color: {p['text_muted']}; margin-top: 6px;
}}
figure.fig img.out {{ display: block; max-width: 100%; height: auto; margin: 0 auto; border-radius: 8px; }}

/* --- tablo ---------------------------------------------------------- */

.content table {{
    width: 100%; border-collapse: collapse; margin: 20px 0; font-size: 14px;
    background: {p['surface']}; border-radius: 12px; overflow: hidden;
    /* Gölge yalnız yüzen katmanlarda (taslak §2.2); tablo 1 px çizgiyle ayrılır.
       `border-collapse` köşeyi yuvarlatmadığı için çizgi halka olarak. */
    box-shadow: 0 0 0 1px {p['border']};
}}
.content th {{
    background: {p['surface_alt']}; text-align: left;
    padding: 12px 16px; font-weight: 640; font-size: 13px;
}}
.content td {{ padding: 12px 16px; border-top: 1px solid {p['border']}; }}

/* --- formüller (KaTeX) ---------------------------------------------- */

/* Renk metinden geliyor (KaTeX `currentColor` kullanıyor), tema kendiliğinden
 * işliyor. Uzun bir formül dar pencerede sayfayı yana taşırmasın diye kendi
 * içinde kayıyor. */
.katex {{ font-size: 1.1em; }}
.math.display {{
    margin: 20px 0; padding: 4px 0; overflow-x: auto; overflow-y: hidden;
    text-align: center;
}}
.fig .math.display {{ margin: 8px 0; }}

/* --- ipucu kutusu ve şeritler --------------------------------------- */

.content blockquote {{
    position: relative;
    background: {p['accent_soft']};
    border-left: 3px solid {p['accent']};
    border-radius: 0 12px 12px 0;
    padding: 16px 20px 16px 52px; margin: 22px 0; font-size: 14.5px;
}}
/* Ampul: ipucu kutusunun göze çarpması için. Konumlandırma ile veriliyor,
 * flex ile değil — flex olsaydı kutudaki her paragraf yan yana dizilirdi. */
.content blockquote::before {{
    content: "💡";
    position: absolute;
    left: 18px;
    top: 15px;
    font-size: 17px;
    line-height: 1.35;
}}
.content blockquote > :first-child {{ margin-top: 0; }}
.content blockquote > :last-child {{ margin-bottom: 0; }}
.content blockquote p {{ margin: 0 0 8px; }}
.content blockquote pre {{ margin: 10px 0; }}

/* Notlarım: kullanıcının alıntısı bir ipucu değil, ampul çizilmiyor. */
.notebook .content blockquote {{ padding-left: 20px; }}
.notebook .content blockquote::before {{ content: none; }}

/* Notlarım okuyucusu (prototip `.okuyucu`): yer ve tarih, başlık, düğmeler,
 * gövde. Sayfanın kenar boşlukları Qt tarafında; belge kenara yapışık. */
.reader {{ padding: 4px 4px 80px 0; }}
.reader .where {{ font-size: 12.5px; line-height: 1.45; color: {p['text_subtle']}; }}
.reader h1.title {{
    font-family: {FONTS['display']}; font-size: 28px; font-weight: 700; line-height: 1.45;
    letter-spacing: -.01em; margin: 4px 0 6px; color: {p['text']};
}}
.reader .tools {{ display: flex; gap: 6px; margin: 0 0 18px; }}
/* Prototip `.dg`: 36 px; `.ghost` çerçeveli (`.dg-hayalet`), diğerleri düz (`.dg-duz`). */
.reader .tools a {{
    display: inline-flex; align-items: center; gap: 8px; height: 36px; padding: 0 10px;
    border: 1px solid transparent; border-radius: 8px; text-decoration: none;
    font-size: 14px; font-weight: 600; color: {p['text_muted']};
    transition: background var(--t-micro) var(--out), color var(--t-micro) var(--out);
}}
.reader .tools a:hover {{ background: {p['surface_alt']}; color: {p['text']}; }}
.reader .tools a.ghost {{ padding: 0 16px; border-color: {p['border_strong']}; color: {p['text']}; }}
.reader .tools a svg {{ width: 16px; height: 16px; }}
.reader .content p, .reader .content li {{ font-size: 15px; line-height: 1.65; }}
.reader .content > :first-child {{ margin-top: 0; }}

.banner {{
    border-radius: 12px; padding: 13px 18px; margin-bottom: 26px;
    font-size: 14px; display: flex; gap: 11px; align-items: flex-start;
}}
.banner.warn {{
    background: {p['warning_soft']}; border: 1px solid {p['warning']};
    color: {p['warning']};
}}

/* --- ders görselleri -------------------------------------------------
 *
 * Şemalar sayfanın kendi HTML'i olarak çiziliyor, dışarıdan resim
 * yüklenmiyor. Üç sebep:
 *
 * 1. **Tema.** Sayfaya gömülü şemaya buradaki renkler işliyor; açık/koyu
 *    için ayrı dosya tutmak gerekmiyor. Bir `<img>` ayrı bir belge olduğu
 *    için sayfanın stilini alamazdı.
 * 2. **Çeviri.** Etiketler doğrudan `lesson.tr.md` / `lesson.en.md`
 *    içinde duruyor; çevirmek için görsel düzenlemek gerekmiyor.
 * 3. **Ölçek.** Metinle aynı yazı tipinde büyüyüp küçülüyor, bulanmıyor.
 *
 * Markdown tarafında iki tuzak var, ikisi de ölçüldü:
 *
 * - Blok HTML'in **içi markdown olarak işlenmiyor.** `<figure>` içinde
 *   `` `str` `` yazılırsa ekranda ters tırnaklarla görünür; oraya
 *   `<code>str</code>` yazılmalı.
 * - Çıplak `<svg>` `<p>` içine sarılıyor, çünkü markdown `svg`'yi blok
 *   etiketi saymıyor. Her görsel `<figure class="fig">` ile sarılıyor.
 */

figure.fig {{
    margin: 26px 0;
    padding: 20px 20px 14px;
    background: {p['surface']};
    border: 1px solid {p['border']};
    border-radius: 14px;
}}
.page.compact figure.fig {{ padding: 14px 14px 10px; margin: 18px 0; }}

figure.fig figcaption {{
    margin-top: 14px;
    font-size: 13.2px;
    line-height: 1.55;
    color: {p['text_muted']};
    text-align: center;
}}

/* Elle çizilmiş şemalar için. Renkleri sayfadan alsın diye sınıfla
 * boyanıyor; `fill="#..."` yazılmıyor. */
figure.fig svg {{ display: block; max-width: 100%; height: auto; margin: 0 auto; }}
/* Yukarıdaki kural şeklin içindeki formüllere de uyuyordu: KaTeX kök
 * işaretini kendi küçük SVG'siyle çiziyor, `height: auto` onu sıfır
 * yüksekliğe indirip √ işaretini siliyordu (şekil açıklamasında görüldü). */
figure.fig .katex svg {{ max-width: none; height: inherit; margin: 0; }}
figure.fig svg .ink {{ fill: {p['text']}; }}
figure.fig svg .dim {{ fill: {p['text_muted']}; }}
figure.fig svg .box {{ fill: {p['surface_alt']}; stroke: {p['border_strong']}; }}
figure.fig svg .line {{ fill: none; stroke: {p['border_strong']}; stroke-width: 1.5; }}
/* Matematik grafikleri: ızgara, eğriler ve üstlerindeki noktalar. Eğri
 * renkleri aşağıdaki işaret renkleriyle aynı sırada. */
figure.fig svg .grid {{ stroke: {p['border']}; stroke-width: 1; }}
figure.fig svg .curve {{ fill: none; stroke: {p['accent']}; stroke-width: 2.6; stroke-linecap: round; }}
figure.fig svg .curve2 {{ fill: none; stroke: {p['warning']}; stroke-width: 2.6; stroke-linecap: round; }}
figure.fig svg .curve3 {{ fill: none; stroke: {p['text_muted']}; stroke-width: 1.5; }}
figure.fig svg .dot {{ fill: {p['accent']}; }}
figure.fig svg .dot2 {{ fill: {p['warning']}; }}
/* Üçüncü eğri / vektör (toplam vektörü gibi). Yeşil: mor ve turuncudan
 * uzak, iki temada da okunuyor. */
figure.fig svg .curve4 {{ fill: none; stroke: {p['success']}; stroke-width: 2.6; stroke-linecap: round; }}
figure.fig svg .dot3 {{ fill: {p['success']}; }}

/* Dört işaret rengi. Şemada altı çizili parça ile alttaki açıklama aynı
 * rengi taşıyor; okuyan kişi hangi açıklamanın hangi parçaya ait olduğunu
 * okla değil renkle buluyor.
 *
 * Sıra rastgele değil: renklerin **birbirinden uzak** olması gerekiyor,
 * yoksa ayırt etme işi yapılmıyor. Önce `accent` ve `accent_second` yan yana
 * konmuştu; ölçüldü, açık temada aralarındaki fark ΔE 14 çıktı (25'in altı
 * "zor ayırt edilir" sayılıyor) ve koyu temada ikisi de mor görünüyordu.
 * Şimdiki sırada en yakın iki renk arasında ΔE 80 var.
 *
 * Renk tek ipucu değil: açıklama metni ve altı çizili parçanın konumu da
 * eşleştiriyor. */
.fig .m1 {{ --im: {p['accent']}; }}
.fig .m2 {{ --im: {p['warning']}; }}
.fig .m3 {{ --im: {p['success']}; }}
.fig .m4 {{ --im: {p['accent_second']}; }}

/* Kod anatomisi: bir satır kodun parçalarını adlandırır. */
.anat .sig {{
    font-family: {FONTS['mono']};
    font-size: 14.5px;
    line-height: 2.1;
    background: {p['code_bg']};
    border: 1px solid {p['border']};
    border-radius: 10px;
    padding: 14px 18px;
    overflow-x: auto;
    white-space: pre;
    color: {p['text']};
}}
.anat .sig u {{
    text-decoration: none;
    padding-bottom: 2px;
    border-bottom: 2.5px solid var(--im);
}}
.anat .legend {{ list-style: none; margin: 16px 0 0; padding: 0; }}
.anat .legend li {{
    position: relative;
    margin: 9px 0;
    padding-left: 22px;
    font-size: 13.8px;
    color: {p['text']};
    text-align: left;
}}
.anat .legend li::before {{
    content: "";
    position: absolute;
    left: 0;
    top: 7px;
    width: 10px;
    height: 10px;
    border-radius: 3px;
    background: var(--im);
}}

/* Terim tablosu: solda ad, sağda açıklaması.
 *
 * `.anat .sig` / `.anat .legend` bir **kod satırının** parçalarını
 * adlandırıyor; bu ise düz bir terim listesi ve içerikte 166 satırda
 * kullanılıyor. Uzun süre karşılığı yoktu: iki span yan yana akıyor,
 * ekranda "örnek (sample)tablodaki bir satır" gibi yapışık çıkıyordu.
 *
 * Sütunlar sınıf adına değil **sıraya** göre seçiliyor; içerikte iki ad
 * birden kullanılmış (`anat-label` ve `anat-key`) ve ikinci sütun kimi
 * yerde sınıfsız. */
.anat-row {{
    display: grid;
    grid-template-columns: minmax(110px, 27%) 1fr;
    gap: 2px 18px;
    padding: 9px 0;
    border-top: 1px solid {p['border']};
    text-align: left;
}}
.anat-row:first-child {{ border-top: none; padding-top: 2px; }}
.anat-row:last-child {{ padding-bottom: 2px; }}
.anat-row > span {{
    font-size: 13.8px;
    line-height: 1.6;
    color: {p['text_muted']};
}}
.anat-row > span:first-child {{
    font-weight: 660;
    color: {p['text']};
}}
.anat-row code {{ font-size: 12.8px; }}

/* Akış: kutular ve aralarında oklar. */
.fig .flow {{
    display: flex;
    align-items: stretch;
    justify-content: center;
    flex-wrap: wrap;
    gap: 10px;
}}
.fig .flow .node {{
    flex: 0 1 auto;
    min-width: 96px;
    background: {p['surface_alt']};
    border: 1px solid {p['border']};
    border-radius: 10px;
    padding: 12px 14px;
    font-size: 13.5px;
    line-height: 1.45;
    text-align: center;
    /* Kutu **blok** olmali, flex degil. Flex'ken icindeki `<br>` ayri bir
     * flex ogesine donusuyor ve satiri kirmiyordu: "Belirtime" ile
     * "hic bakmaz" ekranda bitisik yaziliyordu. `align-self` ile de dikey
     * ortalama korunuyor. */
    display: block;
    align-self: center;
}}
.fig .flow .node b {{ font-weight: 640; }}
.fig .flow .node code {{ font-size: 12.8px; }}
.fig .flow .node.ok {{
    background: {p['success_soft']};
    border-color: {p['success']};
    color: {p['accent_text']};
}}
.fig .flow .node.no {{
    background: {p['danger_soft']};
    border-color: {p['danger']};
    color: {p['danger']};
}}
.fig .flow .node.acc {{
    background: {p['accent_soft']};
    border-color: {p['accent']};
    color: {p['accent_text']};
}}
.fig .flow .arrow {{
    display: flex;
    align-items: center;
    color: {p['text_muted']};
    font-size: 17px;
}}
/* Tek satıra sığmayan şema alt alta (`lesson_view.FLOW_FIT` sınıfı koyuyor). */
.fig .flow.stack {{
    flex-direction: column;
    flex-wrap: nowrap;
    align-items: center;
    gap: 4px;
}}
.fig .flow.stack .node {{
    align-self: center;
    width: min(100%, 420px);
    box-sizing: border-box;
}}
/* Ok metni `→` ya da `->` olabiliyor; döndürmek yerine aşağı ok çiziliyor. */
.fig .flow.stack .arrow {{
    justify-content: center;
    font-size: 0;
    line-height: 1;
}}
.fig .flow.stack .arrow::after {{
    content: "↓";
    font-size: 17px;
}}

/* Yan yana karşılaştırma: solda "böyle değil", sağda "böyle".
 * İki yazım var: `<figure class="fig"><div class="versus">` ve
 * `<figure class="fig versus">` (16 derste; ikincisinde alt yazı da
 * esnek kutunun içinde kalıyor, kendi satırına iniyor). */
:is(.fig .versus, .fig.versus) {{ display: flex; gap: 14px; flex-wrap: wrap; }}
:is(.fig .versus, .fig.versus) > div {{ flex: 1 1 210px; min-width: 0; }}
/* Başlık iki etiketle de yazılmış (`h4` 104, `h5` 36 yerde); ikisi de
 * aynı görünüyor. */
:is(.fig .versus, .fig.versus) h4,
:is(.fig .versus, .fig.versus) h5 {{
    font-size: 12.5px;
    font-weight: 660;
    letter-spacing: .02em;
    margin-bottom: 8px;
    text-align: left;
}}
:is(.fig .versus, .fig.versus) .no h4,
:is(.fig .versus, .fig.versus) .no h5 {{ color: {p['danger']}; }}
:is(.fig .versus, .fig.versus) .ok h4,
:is(.fig .versus, .fig.versus) .ok h5 {{ color: {p['accent_text']}; }}
/* Yanlis degil, yalnizca daha az bilgi veren taraf. Kirmizi kullanilirsa
 * ogrenci onu hata sanip duzeltmeye calisiyor. */
:is(.fig .versus, .fig.versus) .dim h4,
:is(.fig .versus, .fig.versus) .dim h5 {{ color: {p['text_muted']}; }}
:is(.fig .versus, .fig.versus) pre {{ margin: 0; }}
.fig.versus > figcaption {{ flex-basis: 100%; }}

/* --- alıştırma yönergesi -------------------------------------------- */

/* Zorluk (prototip `.zorluk`): üç nokta ve adı, ikincil renkte. */
.diff {{ display: inline-flex; gap: 6px; align-items: center; margin: 0 0 14px;
    font-size: 12.5px; color: {p['text_muted']}; }}
.diff i {{ width: 7px; height: 7px; border-radius: 50%; box-sizing: border-box;
    border: 1.5px solid {p['text_muted']}; display: inline-block; }}
.diff i.d {{ background: {p['text_muted']}; }}
/* Yönerge başlığı 22 px (prototip `.yonerge h2`). */
.page.compact .content h1:first-child {{ font-size: 22px; font-weight: 700; line-height: 1.35; margin: 0 0 6px; }}
.page.compact .content p {{ font-size: 14.5px; line-height: 1.6; }}
.chips {{ display: flex; gap: 8px; margin: 10px 0 22px; flex-wrap: wrap; }}
.chip {{
    font-size: 12px; font-weight: 650; padding: 5px 11px;
    border-radius: 999px; background: {p['surface_alt']}; color: {p['text_muted']};
}}
.chip.easy {{ background: {p['success_soft']}; color: {p['accent_text']}; }}
.chip.mid  {{ background: {p['warning_soft']}; color: {p['warning']}; }}
.chip.hard {{ background: {p['danger_soft']};  color: {p['danger']}; }}

/* "Takıldın mı?" (core/stuck.py): üç başarısız denemeden sonra yönergede. */
.stuck {{
    margin-top: 26px; padding: 15px 18px 16px; border-radius: 18px;
    background: {p['accent_soft']}; border: 1px solid {p['accent']};
}}
.stuck .hd {{ font-size: 14px; font-weight: 700; color: {p['text']}; margin-bottom: 6px; }}
.content .stuck p {{ margin: 0 0 12px; color: {p['text']}; font-size: 14px; line-height: 1.55; }}
/* Düğmeler yer varsa yan yana; dar panelde alt alta, aynı genişlikte. */
.stuck .acts {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.stuck a.go {{
    flex: 1 1 auto; text-align: center;
    display: inline-block; padding: 7px 14px; border-radius: 10px; text-decoration: none;
    background: {p['accent']}; color: {p['on_accent']}; font-size: 13.5px; font-weight: 650;
}}
.stuck a.go:hover {{ filter: brightness(1.08); }}
.stuck a.go.alt {{
    background: transparent; color: {p['accent_text']};
    border: 1px solid {p['accent']}; padding: 6px 13px;
}}
/* Sınav dökümünde yanlış sorunun ders başlığı (core/quiz_spots.py). */
a.spot {{
    display: inline-block; padding: 5px 12px; border-radius: 10px; text-decoration: none;
    border: 1px solid {p['accent']}; color: {p['accent_text']}; font-size: 13.5px; font-weight: 650;
}}
a.spot:hover {{ background: {p['accent_soft']}; }}
/* Canlı şema: kodu satır satır oynatan kutu (`core/live_diagram.py`,
 * prototip `.canli`). Solda kod, sağda değişkenler ve ekran; altta o
 * adımın açıklaması. Alanların en küçük boyu sabit; kutu adımdan adıma
 * pek oynamıyor, yalnızca tahmin sorusu açılınca uzuyor. */
.canli {{
    border: 1px solid {p['border']}; border-radius: 14px; background: {p['surface']};
    margin: 8px 0 24px; overflow: hidden; outline: none;
}}
.canli:focus-visible {{ border-color: {p['accent']}; box-shadow: 0 0 0 3px {p['accent_soft']}; }}
.canli-ic {{ display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); }}
.canli-kod {{
    background: {p['code_panel']}; color: {p['code_text']};
    font-family: {FONTS['mono']}; font-size: 13.5px; line-height: 1.9; padding: 12px 0;
    overflow-x: auto;
}}
.canli-kod .ln {{ position: relative; padding: 0 14px 0 8px; white-space: pre; transition: background .18s; }}
.canli-kod .ln .no {{ display: inline-block; width: 22px; margin-right: 8px; text-align: right; opacity: .38; user-select: none; }}
/* Deneme satırları: dersin kodunda yok, fonksiyonu çağırmak için eklendi. */
.canli-kod .ek-bas {{
    margin: 6px 14px 2px 38px; padding-top: 4px; border-top: 1px dashed {mix(p['code_panel'], p['code_text'], 0.3)};
    font-family: {FONTS['ui']}; font-size: 11px; letter-spacing: .3px; opacity: .6;
}}
.canli-kod .ln.ek .tx {{ opacity: .72; font-style: italic; }}
.canli-kod .ln.su-an {{ background: {mix(p['code_panel'], p['accent'], 0.18)}; }}
.canli-kod .ln.su-an::before {{
    content: ""; position: absolute; left: 0; top: 4px; bottom: 4px; width: 3px;
    border-radius: 2px; background: {p['accent']};
}}
.canli-kod .ln.su-an .no {{ opacity: 1; color: {p['accent']}; }}
.canli-durum {{ padding: 12px 16px; min-height: 100%; }}
.canli-etiket {{
    font-size: 11.5px; font-weight: 700; letter-spacing: .5px; text-transform: uppercase;
    color: {p['text_subtle']}; margin: 2px 0 6px;
}}
.canli-degiskenler {{ min-height: 96px; margin-bottom: 10px; }}
.canli .satir {{
    display: flex; align-items: center; flex-wrap: wrap; gap: 6px;
    font-family: {FONTS['mono']}; font-size: 13px; padding: 3px 6px; margin: 0 -6px 2px;
    border-radius: 8px;
}}
.canli .satir .ad {{ font-weight: 650; color: {p['text']}; }}
.canli .satir .esit, .canli .satir .ok, .canli .liste .ayrac {{ color: {p['text_subtle']}; }}
.canli .satir .eski {{ color: {p['text_subtle']}; text-decoration: line-through; }}
.canli .kutu {{
    padding: 1px 9px; border-radius: 6px; background: {p['surface_alt']};
    border: 1px solid {p['border']}; color: {p['text']};
}}
.canli .kutu.fn {{ font-style: italic; color: {p['text_muted']}; }}
.canli .liste {{ display: inline-flex; align-items: center; gap: 3px; flex-wrap: wrap; }}
.canli .hucre {{
    min-width: 26px; padding: 1px 6px; text-align: center; border-radius: 6px;
    background: {p['surface_alt']}; border: 1px solid {p['border']}; color: {p['text']};
}}
.canli .hucre {{ display: inline-flex; flex-direction: column; align-items: center; line-height: 1.35; padding-top: 2px; }}
.canli .hucre i {{ order: 2; font-style: normal; font-size: 10px; color: {p['text_subtle']}; line-height: 1.2; }}
.canli .tablo-ad {{ font-family: {FONTS['ui']}; font-size: 11.5px; color: {p['text_subtle']}; }}
.canli table.tablo {{ border-collapse: collapse; font-size: 12px; margin: 2px 0; width: auto;
    display: block; max-width: 100%; overflow-x: auto; }}
.canli table.tablo th, .canli table.tablo td {{
    border: 1px solid {p['border']}; padding: 1px 5px; text-align: right; background: {p['surface_alt']};
    white-space: nowrap;
}}
.canli table.tablo th {{ color: {p['text_muted']}; font-weight: 600; background: {p['surface']};
    white-space: normal; word-break: break-all; font-size: 11px; }}
.canli table.tablo td.fazla {{ color: {p['text_subtle']}; text-align: center; }}
.canli .tur {{ font-family: {FONTS['ui']}; font-size: 11.5px; color: {p['text_subtle']}; }}
.canli table.tablo tr.odak td {{ background: {p['accent_soft']}; font-weight: 700; }}
.canli .hucre.odak {{ border-color: {p['accent']}; background: {p['accent_soft']}; font-weight: 700; }}
.canli .satir.degisti {{ background: {p['accent_soft']}; }}
.canli .satir.parla, .canli-cikti .yeni.parla {{ animation: canli-parla .9s ease-out; }}
@keyframes canli-parla {{ from {{ box-shadow: 0 0 0 2px {p['accent']}; }} to {{ box-shadow: 0 0 0 2px transparent; }} }}
.canli .ayni {{
    font-family: {FONTS['ui']}; font-size: 11.5px; color: {p['accent_text']};
    border: 1px solid {p['accent']}; border-radius: 999px; padding: 0 8px;
}}
.canli .cerceve {{ border-left: 2px solid {p['border_strong']}; padding: 2px 0 2px 10px; margin: 6px 0; }}
.canli .cerceve-ad {{ font-size: 12px; color: {p['text_muted']}; margin-bottom: 2px; }}
.canli-cikti {{
    font-family: {FONTS['mono']}; font-size: 13px; line-height: 1.6; min-height: 44px;
    background: {p['code_bg']}; border-radius: 8px; padding: 6px 10px; white-space: pre-wrap;
}}
.canli-cikti .yeni {{ color: {p['text']}; font-weight: 650; }}
.canli .bos {{ color: {p['text_subtle']}; font-size: 12.5px; font-family: {FONTS['ui']}; }}
.canli-anlatim {{
    border-top: 1px solid {p['border']}; padding: 12px 16px; min-height: 92px;
    font-size: 14.5px; line-height: 1.6;
}}
.canli-anlatim .ne {{ font-weight: 650; color: {p['text']}; }}
.canli-anlatim .neden {{ color: {p['text_muted']}; margin-top: 3px; }}
.canli-anlatim .soru {{
    margin-top: 10px; padding: 10px 12px; border-radius: 10px;
    background: {p['surface_alt']}; border: 1px solid {p['border']};
}}
/* Otomatik oynatma cevabı bekliyor: soru kutusu belirginleşir. */
.canli-anlatim .soru.bekliyor {{ border-color: {p['accent']}; box-shadow: 0 0 0 3px {p['accent_soft']}; }}
.canli-anlatim .soru .q {{ font-weight: 650; margin-bottom: 8px; }}
.canli-anlatim .secenek {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.canli button {{
    font: inherit; font-size: 13.5px; cursor: pointer; color: {p['text']};
    background: {p['surface']}; border: 1px solid {p['border_strong']};
    border-radius: 8px; padding: 4px 14px; min-height: 32px;
}}
.canli button:hover:not(:disabled) {{ background: {p['surface_hover']}; }}
.canli button:disabled {{ cursor: default; opacity: .75; }}
/* Seçenek bir çıktı satırı olabilir (tablo satırı): boşluklar korunur. */
.canli-anlatim .secenek button {{ white-space: pre; }}
.canli .secenek button.goster {{ border-style: dashed; color: {p['text_muted']}; }}
.canli .secenek button.dogru {{ border-color: {p['result_pass']}; color: {p['result_pass']}; font-weight: 700; opacity: 1; }}
.canli .secenek button.yanlis {{ border-color: {p['result_fail']}; color: {p['result_fail']}; opacity: 1; }}
.canli-anlatim .sonuc {{ margin-top: 8px; color: {p['text_muted']}; }}
.canli-anlatim .sonuc b {{ color: {p['text']}; }}
.canli-denetim {{
    display: flex; align-items: center; gap: 6px; padding: 8px 12px;
    border-top: 1px solid {p['border']}; background: {p['surface_alt']};
}}
.canli-denetim button {{ padding: 2px 10px; min-width: 38px; }}
.canli-denetim .oynat {{ background: {p['accent']}; color: {p['on_accent']}; border-color: {p['accent']}; }}
.canli-denetim .oynat:hover {{ background: {p['accent_hover']}; }}
.canli-denetim .sayac {{ margin-left: auto; font-size: 12.5px; color: {p['text_subtle']}; font-variant-numeric: tabular-nums; }}
@media (max-width: 640px) {{
    .canli-ic {{ grid-template-columns: minmax(0, 1fr); }}
}}

.hintbox {{
    margin-top: 26px; border: 1px solid {p['border']};
    border-radius: 18px; overflow: hidden;
}}
.hintbox .hd {{
    padding: 14px 18px; background: {p['surface_alt']};
    font-size: 13.5px; font-weight: 650; color: {p['text']};
}}
.hint {{
    border-top: 1px solid {p['border']}; padding: 14px 18px;
    display: flex; gap: 13px; align-items: flex-start;
}}
.hint .lv {{
    flex: 0 0 26px; height: 26px; border-radius: 50%;
    background: {p['accent_soft']}; color: {p['accent_text']};
    display: grid; place-items: center; font-size: 12.5px; font-weight: 750;
}}
.hint .tx {{ flex: 1; font-size: 13.8px; color: {p['text_muted']}; }}
.hint .tx.open {{ color: {p['text']}; }}
.hint .tx.open p {{ margin: 0 0 8px; }}
.hint .tx.open pre {{ margin: 10px 0 0; }}
.hint a.show {{
    font-size: 12.5px; font-weight: 650; text-decoration: none;
    border: 1px solid {p['border_strong']}; background: {p['surface']};
    color: {p['text']}; border-radius: 8px; padding: 6px 13px; white-space: nowrap;
}}
.hint a.show:hover {{ background: {p['surface_hover']}; }}
.hint a.show.hide {{
    border-color: transparent; background: transparent; color: {p['text_muted']};
}}
.hint a.show.hide:hover {{ background: {p['surface_hover']}; color: {p['text']}; }}

/* --- sürüm notları -------------------------------------------------- */

/* Prototip `.surum`: bütün sürümler sayfada, görünen `.on`; seçim değişince
 * `.anim` (Hakkında'daki bölümler gibi). Grup başlıkları altın yazı. */
.relcard {{ display: none; }}
.relcard.on {{ display: block; }}
.relcard.anim {{ animation: pgIn var(--t-short) var(--out); }}
.releases .relcard h2 {{
    margin: 4px 0 2px; font-family: {FONTS['display']}; font-size: 24px; font-weight: 650; line-height: 1.25;
    letter-spacing: -.01em; color: {p['text']};
}}
.relcard .dt {{ font-size: 12.5px; color: {p['text_subtle']}; }}
.releases .relcard h3 {{ margin: 22px 0 8px; font-size: 15px; font-weight: 650; color: {p['accent_text']}; }}
.releases .relcard ul {{ margin: 0; padding-left: 20px; }}
.releases .relcard li {{ margin: 0 0 8px; font-size: 14px; line-height: 1.6; color: {p['text']}; }}
.releases .relcard li strong {{ font-weight: 600; }}

/* --- bağlantı ve proje kartları ------------------------------------- */

/* Kartlar ikişerli dizilir; alt alta uzayan tek sütun hem yer israfı hem
 * dördünü bir arada görmeyi engelliyordu. Dar pencerede tek sütuna düşer. */
.cardgrid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: 12px;
    align-items: stretch;
}}

/* Düz yüzey + 1 px çizgi; gölge yok (taslak §2.2), köşe 12. */
.linkcard {{
    display: flex; flex-direction: column; text-decoration: none;
    background: {p['surface']}; border: 1px solid {p['border']};
    border-radius: 12px; padding: 16px 20px;
}}
.linkcard:hover {{ border-color: {p['border_strong']}; background: {p['surface_alt']}; }}
.linkcard .row {{ display: flex; align-items: center; gap: 12px; }}
.linkcard b {{ font-size: 15px; font-weight: 650; color: {p['text']}; }}
.linkcard .go {{
    margin-left: auto; color: {p['text_muted']}; font-size: 13px; font-weight: 600;
    white-space: nowrap;
}}
.linkcard:hover .go {{ color: {p['text']}; }}
.linkcard p {{ margin: 6px 0 0; font-size: 13.5px; line-height: 1.55; color: {p['text_muted']}; flex: 1; }}
.linkcard .url {{
    margin-top: 8px; font-family: {FONTS['mono']}; font-size: 12px;
    color: {p['text_subtle']};
    /* Tek satır: bölünen adres her kart sırasını bir satır uzatıyordu (1280×800'de
       Ekstra İçerikler kayıyordu). Tamamı `title`'da. */
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}}

/* Hakkında (prototip `#s-hakkinda` `.okuyucu`): başlık 28 px, gövde 15 px. */
.about .content > .absec > h1:first-child {{ font-size: 28px; margin: 4px 0 6px; }}
.about .content p {{ font-size: 15px; line-height: 1.65; }}
.about .content p.meta {{ display: block; margin: 0 0 20px; font-size: 14px; }}
/* Bilgi'deki dört sayı (prototip `.olgu`): üstü ve altı çizgili tek satır. */
.about .facts {{
    display: grid; grid-template-columns: repeat(4, 1fr); margin: 20px 0;
    border-top: 1px solid {p['border']}; border-bottom: 1px solid {p['border']};
}}
.about .facts > div {{ padding: 14px 0; font-size: 13px; color: {p['text_muted']}; }}
.about .facts > div + div {{ padding-left: 18px; border-left: 1px solid {p['border']}; }}
.about .facts b {{
    display: block; font-family: {FONTS['display']}; font-size: 22px; font-weight: 650;
    color: {p['text']}; font-variant-numeric: tabular-nums;
}}
/* Bilgi'nin en altı: sürüm, telif, GitHub yıldızı (prototip `.hk-alt`). */
.about .aboutmeta {{
    display: flex; flex-wrap: wrap; gap: 22px; align-items: center;
    margin-top: 28px; padding-top: 16px; border-top: 1px solid {p['border']};
    color: {p['text_muted']}; font-size: 13px;
}}
.about .aboutmeta a {{ color: {p['text_muted']}; text-decoration: none; }}
.about .aboutmeta a:hover {{ color: {p['text']}; }}
.about .aboutmeta a.star {{ display: inline-flex; align-items: center; gap: 5px; }}
.about .aboutmeta a.star svg {{ width: 15px; height: 15px; color: {p['accent_text']}; }}
.about .aboutmeta a[href="app:update"] {{ color: {p['accent_text']}; }}

/* Sözlük: kart değil, çizgiyle ayrılan satırlar; "Tekrar kutusu" sakin
 * çerçeveli küçük düğme (hap değil). Aramadan gelen terim mavi "şu an"
 * çizgisiyle bir an işaretlenir. */
.about .gl-list {{ gap: 0; border-top: 1px solid {p['border']}; }}
.about .gl {{
    background: transparent; border: 0; border-bottom: 1px solid {p['border']};
    border-radius: 0; padding: 12px 0;
}}
.about .gl.hit {{ box-shadow: inset 2px 0 0 {p['now']}; padding-left: 12px; animation: none; }}
.about .content .gl a.gl-review {{ border-radius: 6px; border-color: {p['border_strong']}; color: {p['text_muted']}; }}
.about .content .gl a.gl-review:hover {{ background: {p['surface_alt']}; color: {p['text']}; border-color: {p['border_strong']}; }}
.about .content .gl a.gl-review.on {{ color: {p['accent_text']}; border-color: {p['accent_mark']}; }}

/* Bağlantılar'ın başındaki yazar satırı: düz yüzey, gradyan yok. */
.who {{
    display: flex; align-items: center; gap: 16px; margin-bottom: 20px;
    padding: 16px 20px; border-radius: 12px;
    background: {p['surface']}; border: 1px solid {p['border']};
}}
.who .av {{
    flex: 0 0 auto; width: 48px; height: 48px; border-radius: 50%;
    background: {p['surface_alt']}; border: 1px solid {p['border_strong']}; color: {p['text']};
    display: grid; place-items: center; font-family: {FONTS['display']}; font-size: 18px; font-weight: 650;
}}
.who b {{ display: block; font-size: 17px; font-weight: 650; color: {p['text']}; }}
.who span {{ font-size: 13.5px; color: {p['text_muted']}; }}

.licensebox {{
    background: {p['code_bg']}; border: 1px solid {p['border']};
    border-radius: 12px; padding: 20px 22px; margin: 18px 0;
    font-family: {FONTS['mono']}; font-size: 12.5px;
    line-height: 1.75; white-space: pre-wrap; color: {p['text_muted']};
}}

/* --- hareket: değişkenler theme/motion.py'den üretiliyor ------------------ */
:root {{
    {css_variables()}
}}
@keyframes sIn {{ from {{ opacity: 0; transform: translateY(8px); }} }}
@keyframes pgIn {{ from {{ opacity: 0; transform: translateY(16px); }} }}
.pgin {{ animation: pgIn var(--t-short) var(--out); }}
/* Hakkında: bütün bölümler sayfada, görünen `.on`; sekme değişince `.anim`. */
.absec {{ display: none; }}
.absec.on {{ display: block; }}
.absec.anim {{ animation: pgIn var(--t-short) var(--out); }}
@keyframes pop {{ from {{ transform: scale(0); opacity: 0; }} }}
@keyframes grow {{ from {{ width: 0; }} }}
@keyframes glowOnce {{ 40% {{ box-shadow: 0 0 0 6px {p['accent_soft']}; }} }}
/* Sıralı giriş: `.enter` kabının içindeki `.stg` öğeleri 40 ms arayla,
 * en fazla 8 öğe gecikir (B8). */
.enter .stg {{ animation: sIn var(--t-spring) var(--spring) both; animation-delay: calc(min(var(--n, 0), 7) * var(--stagger)); }}

/* --- sürüm notları, Hakkında (C15) ---------------------------------------- */
.enter .relcard, .enter .linkcard, .enter .faq {{ animation: sIn var(--t-spring) var(--spring) both; }}
.enter .relcard:nth-child(2), .enter .linkcard:nth-child(2), .enter .faq:nth-of-type(2) {{ animation-delay: var(--stagger); }}
.enter .relcard:nth-child(3), .enter .linkcard:nth-child(3), .enter .faq:nth-of-type(3) {{ animation-delay: calc(2 * var(--stagger)); }}
.enter .relcard:nth-child(4), .enter .linkcard:nth-child(4), .enter .faq:nth-of-type(4) {{ animation-delay: calc(3 * var(--stagger)); }}
.enter .relcard:nth-child(n+5), .enter .linkcard:nth-child(n+5), .enter .faq:nth-of-type(n+5) {{ animation-delay: calc(4 * var(--stagger)); }}
.linkcard {{ transition: background var(--t-micro) var(--out), border-color var(--t-micro) var(--out); }}
.linkcard .go {{ transition: transform var(--t-spring) var(--spring), color var(--t-micro); display: inline-block; }}
.linkcard:hover .go {{ transform: translateX(3px); }}
.faq > .q .mark::after {{ transition: transform var(--t-spring) var(--spring), opacity var(--t-short); }}
.faq.open > .q .mark::after {{ transform: rotate(90deg); }}

/* --- yan listeli sayfalar: Rotalar, Hakkında, Sürüm notları ------------ */

/* Geniş düzen (taslak §15, `tokens.PAGE`): kap 1600 px'e kadar, sol kenar
 * sol alttaki menü düğmesini aşar; solda 300 px liste, sağda içerik açılır.
 * `.lede` sayfanın alt başlığı (prototip `.sayfa-bas` yanındaki yazı); boşsa
 * yalnız aralığı kalır. */
.split {{
    display: grid; grid-template-columns: 300px minmax(0, 1fr); column-gap: 48px;
    align-items: start; max-width: {PAGE['max']}px; margin: 0 auto;
    padding: {PAGE['top']}px {PAGE['right']}px 88px {PAGE['left']}px;
}}
.split > .lede {{
    grid-column: 1 / -1; margin: 0 0 16px; font-size: 14px; line-height: 1.45;
    color: {p['text_muted']};
}}
.side {{ display: flex; flex-direction: column; }}
.side a {{
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 12px; border-radius: 8px; text-decoration: none;
    font-size: 14px; line-height: 1.45; color: {p['text_muted']};
    transition: background var(--t-micro) var(--out), color var(--t-micro) var(--out);
}}
.side a:hover {{ background: {p['surface']}; color: {p['text']}; }}
.side a.on {{ background: {p['surface_alt']}; color: {p['text']}; font-weight: 600; }}
.side a .n {{ font-size: 12.5px; font-weight: 400; color: {p['text_subtle']}; font-variant-numeric: tabular-nums; }}
/* Ekranın ilk gösteriminde liste, ardından içerik sıralı gelir (C15). */
.enter.split > .side, .enter.split > .content {{ animation: sIn var(--t-spring) var(--spring) both; }}
.enter.split > .content {{ animation-delay: var(--stagger); }}
.side h4 {{ margin: 14px 12px 4px; font-size: 12px; font-weight: 600; color: {p['text_subtle']}; }}

/* --- rotalar --------------------------------------------------------- */

/* Adım satırı (prototip `.rota-adim`): işaret, logo, metin, süre; satırlar
 * çizgiyle ayrılıyor, kart yok. */
.rstep {{
    display: grid; grid-template-columns: 44px 36px minmax(0, 1fr) 110px; gap: 14px;
    align-items: start; padding: 16px 0; border-bottom: 1px solid {p['border']};
}}
/* Durum işareti `tokens.STATUS`: bitti altın dolu + tik, şu an 2 px mavi
 * halka, diğerleri soluk sıra numarası; isteğe bağlı adımda kesik çizgi. */
.rnum {{
    width: 32px; height: 32px; margin-top: 2px; border-radius: 50%; box-sizing: border-box;
    display: grid; place-items: center; font-size: 13px; font-weight: 650;
    font-variant-numeric: tabular-nums;
    border: 1.5px solid {p['border_strong']}; color: {p['text_subtle']};
}}
.rstep.done .rnum {{ background: {p['accent']}; border-color: {p['accent_mark']}; color: {p['on_accent']}; }}
.rstep.current .rnum {{ border: 2px solid {p['now']}; color: {p['now']}; }}
.rstep.optional:not(.done):not(.current) .rnum,
.rstep.soon .rnum {{ border-style: dashed; }}
.rlogo {{ display: block; width: 34px; height: 34px; }}
.rlogo svg {{ width: 34px; height: 34px; display: block; }}
.rbody {{ min-width: 0; }}
.rhead {{ font-size: 15px; font-weight: 650; line-height: 1.45; color: {p['text']}; }}
.rhead a, .rhead b {{ color: {p['text']}; text-decoration: none; font-weight: 650; }}
.rhead a:hover {{ text-decoration: underline; text-underline-offset: 3px; }}
.rhead .rnote {{ margin-left: 6px; font-size: 12.5px; font-weight: 500; color: {p['text_subtle']}; }}
.rstep.soon .rhead b {{ color: {p['text_muted']}; }}
.rbody p {{ margin: 4px 0 6px; font-size: 13.5px; line-height: 1.55; color: {p['text_muted']}; }}
.rfocus {{ font-size: 12.5px; color: {p['text_subtle']}; }}
.rsec {{
    color: {p['text_muted']}; margin-right: 6px; text-decoration: underline 1px {p['border_strong']};
    text-underline-offset: 3px; white-space: nowrap;
}}
a.rsec:hover {{ color: {p['text']}; }}
.rsec.locked {{ text-decoration: none; color: {p['text_subtle']}; }}
.rfoot {{ text-align: right; font-size: 12.5px; color: {p['text_muted']}; font-variant-numeric: tabular-nums; }}
.rfoot .bar {{ height: 3px; margin-top: 6px; border-radius: 2px; overflow: hidden; background: {p['surface_3']}; }}
.rfoot .bar i {{ display: block; height: 100%; background: {p['accent']}; }}
.enter .rfoot .bar i {{ animation: grow var(--t-count) var(--out) both; animation-delay: 250ms; }}

/* --- sık sorulanlar -------------------------------------------------- */

/* Akordeon: başlığa basınca sayfa içinde `.open` değişiyor, cevap
 * yüksekliği yayla açılıyor (prototip `.faq .kids`). Uygulamaya haber
 * gerekmiyor; iş sayfanın içinde bitiyor. Kart değil, çizgiyle ayrılan
 * liste satırları (taslak §1 iz 5). */
.faqlist {{ display: flex; flex-direction: column; border-top: 1px solid {p['border']}; }}

.faq {{ border-bottom: 1px solid {p['border']}; }}

.faq > .q {{
    cursor: pointer; user-select: none;
    padding: 14px 40px 14px 0;
    position: relative;
    font-weight: 600;
    font-size: 15px;
    color: {p['text']};
}}
.faq > .q:hover {{ color: {p['text']}; background: transparent; }}

/* Sağdaki artı işareti açıkken eksiye dönüyor. İki ayrı çizgi olarak
 * çiziliyor; dikey olan açılınca kayboluyor. */
.faq > .q .mark {{
    position: absolute; right: 8px; top: 50%;
    width: 12px; height: 12px; margin-top: -6px;
}}
.faq > .q .mark::before,
.faq > .q .mark::after {{
    content: ""; position: absolute; background: {p['text_subtle']};
    border-radius: 1px;
}}
.faq > .q .mark::before {{ left: 0; top: 5px; width: 12px; height: 1.75px; }}
.faq > .q .mark::after {{ left: 5px; top: 0; width: 1.75px; height: 12px; }}
.faq.open > .q .mark::after {{ opacity: 0; }}

.faq .kids {{ display: grid; grid-template-rows: 0fr; transition: grid-template-rows var(--t-spring) var(--spring); }}
.faq.open .kids {{ grid-template-rows: 1fr; }}
.faq .kids > div {{ overflow: hidden; }}
.faq .answer {{ padding: 0 40px 8px 0; }}
.faq .answer p {{ margin: 0 0 10px; font-size: 14.5px; color: {p['text_muted']}; }}
.faq .answer code {{ font-size: 13px; }}


/* --- alt gezinme ---------------------------------------------------- */

.foot {{
    display: flex; gap: 12px; margin-top: 48px;
    padding-top: 28px; border-top: 1px solid {p['border']};
}}
.foot a {{
    font-size: 14.5px; font-weight: 600; border-radius: 11px;
    padding: 12px 22px; cursor: pointer; text-decoration: none;
    border: 1px solid {p['border_strong']};
    background: {p['surface']}; color: {p['text']};
}}
.foot a:hover {{ background: {p['surface_hover']}; }}
.foot a.pri {{
    background: {p['accent']}; border-color: {p['accent']}; color: {p['on_accent']};
}}
.foot a.pri:hover {{ background: {p['accent_hover']}; }}
.foot a.sp {{ margin-left: auto; }}
.foot a.off {{ opacity: .4; pointer-events: none; }}
"""
