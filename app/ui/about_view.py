"""Hakkında ekranı.

Altı bölüm tek bir ekranda toplandı: Bilgi, Sık sorulanlar, Sözlük, Lisans,
Bağlantılar ve Ekstra içerikler. Bölümler arasında soldaki listeyle
geçiliyor (yeni tasarım prototipi `#s-hakkinda`).

Önce her biri şeritte ayrı bir simgeydi. Bilgi ve SSS eklenince şeritte
dokuz simge olacaktı; hangisinin ne olduğunu öğrenmek için hepsinin üstüne
gelmek gerekiyordu. Beşi bir araya alınca şerit yediden beşe indi ve
bölümlerin adı simge yerine yazıyla görünür oldu.

Bağlantılar uygulamanın içinde açılmıyor; tıklanınca sistemin tarayıcısına
gidiyor. Uygulama kendi başına ağa çıkmıyor, yalnızca kullanıcının açık
isteğiyle bir adres açılıyor.

Sürüm, telif ve GitHub yıldızı Bilgi'nin en altında (alt şerit kalktı).
"""

from __future__ import annotations

import html
import json
import threading
from pathlib import Path

import markdown

from PySide6.QtCore import QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core.catalog import Catalog
from ..core.glossary import REVIEW_TERM
from ..core.language import LanguageManager
from ..paths import content_dir, install_root

# Sekmelerin sırası. Önce uygulamanın kendisi — ne olduğu, sık sorulanlar,
# hangi lisansla dağıtıldığı — sonra benimle ilgili olanlar: bağlantılarım
# ve diğer projelerim.
# Sözlük (0.9.2) SSS'nin yanında: ikisi de "takıldım, bakayım" sayfası.
SECTIONS = ("info", "faq", "glossary", "license", "links", "extras")
# Bilgi sayfasının `{{...}}` sayıları (`Catalog.content_stats`); patika sayısı adlardan.
COUNT_KEYS = ("sections", "questions", "exercises", "problems")
# Bilgi'deki dört sayı satırı (prototip `.olgu`): patika, bölüm, soru, alıştırma.
FACT_KEYS = ("tracks", "sections", "questions", "exercises")
# Soldaki listeden bölüm seçimi (`app:about:faq`).
SECTION_ACTION = "about:"

# Lisansın özgün dili. Bu dilde ayrıca çeviri gösterilmiyor.
FALLBACK_LICENSE_LANGUAGE = "en"

MARKDOWN_EXTENSIONS = ["fenced_code", "tables", "sane_lists"]


def load_about() -> dict:
    """`content/about.json` dosyasını okur."""
    return _load_json("about.json")


def load_faq() -> dict:
    """`content/faq.json` dosyasını okur."""
    return _load_json("faq.json")


def _load_json(name: str) -> dict:
    path = content_dir() / name
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


class AboutView(QWidget):
    """Bilgi, SSS, bağlantılar, projeler ve lisans — seçili olan gösterilir."""

    # Sekme değişince yayılıyor; başlığın rengi ve alt yazısı buna bakıyor.
    section_changed = Signal(str)

    # Sözlükte bir terim tekrar kutusuna eklendi ya da çıkarıldı (karşılama
    # kartındaki sayı tazelensin).
    review_changed = Signal()
    # Bilgi sayfasının sayıları arka planda sayıldı (kaynaktan çalışınca).
    _counts_ready = Signal()
    # Sürüm satırındaki "Yeni sürüm" bağlantısı.
    update_requested = Signal()

    def __init__(self, language: LanguageManager, parent: QWidget | None = None,
                 store=None, catalog: Catalog | None = None) -> None:
        super().__init__(parent)
        self._language = language
        self._store = store
        self._catalog = catalog
        self._counting = False
        self._counts_ready.connect(self._on_counts_ready)
        self._data = load_about()
        self._faq = load_faq()
        self._section = SECTIONS[0]
        # Alt şeritten gelen satır: yıldız sayısı ve bulunan yeni sürüm.
        self._meta: dict = {"stars": None, "update": ""}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Tarayıcı bileşeni burada yükleniyor, modülün başında değil: ana
        # pencere bu ekranı ilk gerektiğinde kuruyor (açılış, 15 Ekim).
        from ..widgets.document_view import DocumentView

        self._document = DocumentView(self)
        self._document.action.connect(self._on_action)
        layout.addWidget(self._document)

        self.refresh()

    # --- gezinme ----------------------------------------------------------

    @property
    def section(self) -> str:
        """Hangi bölüm gösteriliyor."""
        return self._section

    @property
    def section_index(self) -> int:
        return SECTIONS.index(self._section)

    def show_section(self, name: str) -> None:
        if name not in SECTIONS:
            return
        değişti = name != self._section
        self._section = name
        if değişti:
            # Sayfa yeniden yüklenmiyor: bütün bölümler sayfada, yalnızca
            # görünen değişiyor ve yeni bölüm 16 px aşağıdan beliriyor
            # (prototip `pgIn`). Önce her sekmede sayfa baştan yükleniyor,
            # bir an boşalıyordu.
            if self._document._loaded:  # noqa: SLF001
                self._document.page().runJavaScript(
                    "document.querySelectorAll('.side a').forEach(function(e){"
                    f"e.classList.toggle('on',e.dataset.s=={name!r});}});"
                    "document.querySelectorAll('.absec').forEach(function(e){"
                    f"var on=e.dataset.s=={name!r};e.classList.toggle('on',on);"
                    "e.classList.remove('anim');if(on){void e.offsetWidth;e.classList.add('anim');}});"
                    "(document.scrollingElement||document.documentElement).scrollTop=0;"
                )
            else:
                self.refresh(force=True)
            self.section_changed.emit(name)

    def show_index(self, index: int) -> None:
        """Sekme seçicisinden gelen sıra numarası."""
        if 0 <= index < len(SECTIONS):
            self.show_section(SECTIONS[index])

    def _on_action(self, action: str) -> None:
        """Sayfa içindeki bağlantılar sistem tarayıcısında açılır; sözlükteki
        "Tekrar kutusuna ekle" terimi kutuya koyar ya da çıkarır."""
        if action.startswith(SECTION_ACTION):
            self.show_section(action[len(SECTION_ACTION):])
        elif action.startswith("open:"):
            QDesktopServices.openUrl(QUrl(action[len("open:"):]))
        elif action == "update":
            self.update_requested.emit()
        elif action.startswith(REVIEW_TERM) and self._store is not None:
            self.toggle_review_term(action[len(REVIEW_TERM):])

    def toggle_review_term(self, term_id: str) -> bool:
        """Terimi tekrar kutusuna koyar (yoksa) ya da çıkarır; yeni durum.
        Sayfa yeniden yüklenmiyor, yalnızca bağlantının yazısı değişiyor."""
        from ..core import glossary, review_box

        if not any(term["id"] == term_id for term in glossary.load()):
            return False
        yeni = review_box.toggle_term(self._store, term_id)
        kimlik = json.dumps(glossary.anchor(term_id))
        yazi = json.dumps(self._review_label(yeni))
        ipucu = json.dumps(self._language.t("glossary.review_remove_tip" if yeni
                                            else "glossary.review_add_tip"))
        if self._document._loaded:  # noqa: SLF001
            self._document.page().runJavaScript(
                f"(function(){{var e=document.getElementById({kimlik});if(!e)return;"
                "var a=e.querySelector('a.gl-review');if(!a)return;"
                f"a.textContent={yazi};a.title={ipucu};a.classList.toggle('on',{str(yeni).lower()});}})();"
            )
        self.review_changed.emit()
        return yeni

    def _review_label(self, in_box: bool) -> str:
        return self._language.t("glossary.review_in" if in_box else "glossary.review_add")

    # --- çizim ------------------------------------------------------------

    def refresh(self, force: bool = False) -> None:
        # Dil değişmediyse yeniden yüklenmiyor (her girişte boşalıp doluyordu).
        if not force and getattr(self, "_rendered_lang", None) == self._language.language:
            return
        self._rendered_lang = self._language.language
        self._document.set_lang(self._language.language)
        builders = {
            "info": self._info_html,
            "faq": self._faq_html,
            "glossary": self._glossary_html,
            "links": self._links_html,
            "extras": self._extras_html,
            "license": self._license_html,
        }
        body = "".join(
            f'<section class="absec{" on" if ad == self._section else ""}" data-s="{ad}">{builders[ad]()}</section>'
            for ad in SECTIONS
        )

        giris = " pre-enter" if not getattr(self, "_entered", False) and self.window().isVisible() else ""
        if giris:
            self._entered = True
        # Prototip `#s-hakkinda`: solda bölümler, sağda seçili bölüm.
        self._document.set_body(
            f'<div class="split about{giris}"><p class="lede"></p>'
            f'<nav class="side">{self._side_html()}</nav>'
            f'<div class="content">{body}</div></div>'
        )

    def _side_html(self) -> str:
        """Soldaki bölüm listesi; seçili olan `.on`."""
        return "".join(
            f'<a{" class=on" if ad == self._section else ""} data-s="{ad}" href="app:{SECTION_ACTION}{ad}">'
            f"{html.escape(self._language.t(f'nav.{ad}'))}</a>"
            for ad in SECTIONS
        )

    def set_meta(self, meta: dict) -> None:
        """Sürüm satırının verisi: `{"stars": int | None, "update": "1.11.0"}`."""
        if meta == self._meta:
            return
        self._meta = dict(meta)
        self.refresh(force=True)

    def _meta_html(self) -> str:
        """Bilgi'nin en altı: sürüm, telif ve GitHub yıldızı (alt şerit kalktı).

        Yeni sürüm bulunduysa bağlantısı sürüm numarasının yanında.
        """
        from datetime import date

        from ..core.github_stars import REPO_PAGE
        from ..version import APP_VERSION

        from ..resources.icons import svg_markup

        t = self._language.t
        parcalar = [html.escape(f"{t('app.title')} {APP_VERSION}")]
        if self._meta.get("update"):
            metin = t("update.available", version=self._meta["update"])
            parcalar.append(f'<a href="app:update">{html.escape(metin)}</a>')
        sahip = f"© {date.today().year} {self._data.get('author', {}).get('name', '')}".strip()
        parcalar.append(html.escape(f"{sahip} · {t('about.mit_short')}"))
        sayi = self._meta.get("stars")
        sayili = isinstance(sayi, int) and sayi >= 0
        ipucu = t("footer.star_tooltip_count", count=sayi) if sayili else t("footer.star_tooltip")
        yildiz = svg_markup("star", "currentColor", stroke=1.75, fill_opacity=0)
        yazi = f"{sayi} GitHub" if sayili else "GitHub"
        parcalar.append(f'<a class="star" href="app:open:{REPO_PAGE}" title="{html.escape(ipucu)}">'
                        f"{yildiz}{yazi}</a>")
        # Prototip `.hk-alt`: üç parça yan yana, aralarında boşluk.
        return f'<div class="aboutmeta">{"".join(f"<span>{parca}</span>" for parca in parcalar)}</div>'

    def _author_html(self) -> str:
        author = self._data.get("author", {})
        name = author.get("name", "")
        if not name:
            return ""

        initials = "".join(part[0] for part in name.split()[:2]).upper()
        tagline = self._language.pick(author.get("tagline"))
        return (
            f'<div class="who"><div class="av">{html.escape(initials)}</div>'
            f"<div><b>{html.escape(name)}</b>"
            f"<span>{html.escape(tagline)}</span></div></div>"
        )

    def _card(self, title: str, url: str, description: str,
              display: str = "") -> str:
        go = self._language.t("about.open")
        shown = display or url
        return (
            f'<a class="linkcard" href="app:open:{html.escape(url)}">'
            f'<div class="row"><b>{html.escape(title)}</b>'
            f'<span class="go">{html.escape(go)} →</span></div>'
            f"<p>{html.escape(description)}</p>"
            f'<div class="url" title="{html.escape(shown)}">{html.escape(shown)}</div></a>'
        )

    def _grid(self, cards: list[str]) -> str:
        return f'<div class="cardgrid">{"".join(cards)}</div>'

    # --- bölümler ---------------------------------------------------------

    def _info_html(self) -> str:
        """Uygulamanın ne olduğunu anlatan metin.

        Markdown olarak `content/` altında duruyor; ders metinleriyle aynı
        yerde yazılıp aynı biçimde çiziliyor. İngilizcesi yoksa Türkçesine
        düşüyor. Sayılar ve patika adları elle yazılmıyor (1.6.0'da eski
        kalmıştı): `{{sections}}` gibi yer tutucuları katalog dolduruyor.
        """
        values = self._count_values()
        for code in (self._language.language, "tr"):
            path = content_dir() / f"info.{code}.md"
            if path.exists():
                metin = markdown.markdown(
                    self._fill_counts(path.read_text(encoding="utf-8"), values),
                    extensions=MARKDOWN_EXTENSIONS,
                )
                # Sayı satırı girişin hemen altında, ilk ara başlıktan önce.
                giris, ayrac, kalan = metin.partition("<h2")
                return giris + self._facts_html(values) + ayrac + kalan + self._meta_html()
        return self._facts_html(values) + self._meta_html()

    def _facts_html(self, values: dict) -> str:
        """Dört sayı satırı (prototip `.olgu`): sayı üstte, adı altında."""
        hucreler = "".join(
            f"<div><b>{html.escape(self._format_count(values[key]))}</b>"
            f"<span>{html.escape(self._language.t(f'about.fact_{key}'))}</span></div>"
            for key in FACT_KEYS
        )
        return f'<div class="facts">{hucreler}</div>'

    def _format_count(self, value: str) -> str:
        """Beş basamaktan büyük sayılar binlik ayraçlı: Türkçede boşluk, İngilizcede virgül."""
        if not value.isdigit() or len(value) < 5:
            return value
        ayrili = f"{int(value):,}"
        return ayrili.replace(",", " ") if self._language.language == "tr" else ayrili

    def _fill_counts(self, text: str, values: dict) -> str:
        for key, value in values.items():
            text = text.replace("{{" + key + "}}", value)
        return text

    def _count_values(self) -> dict:
        """Bilgi metnindeki `{{...}}` yer tutucularının değerleri."""
        if self._catalog is None:
            self._catalog = Catalog.load(content_dir())
        stats = self._catalog.stats
        if stats is None:
            # Kaynaktan çalışınca sayılar pakette yok; saymak ~4000 dosya okumak
            # (soğuk diskte bir dakikayı bulabiliyor, açılışta pencere donuyordu,
            # Alican 3 Kasım). Arka planda sayılıyor, gelene kadar "…".
            self._count_in_background()
            stats = {}
        names = [f"**{self._language.pick(track.title)}**"
                 for group in self._catalog.groups for track in group.tracks if track.chapters]
        values = {key: str(stats.get(key, "…")) for key in COUNT_KEYS}
        values["tracks"] = str(len(names))
        values["track_names"] = (", ".join(names[:-1]) + self._language.t("about.list_and") + names[-1]
                                 if len(names) > 1 else "".join(names))
        return values

    def _count_in_background(self) -> None:
        if self._counting:
            return
        self._counting = True
        catalog = self._catalog

        def say() -> None:
            catalog.content_stats()
            try:
                self._counts_ready.emit()
            except RuntimeError:
                pass   # görünüm bu arada silindi

        threading.Thread(target=say, name="about-counts", daemon=True).start()

    def _on_counts_ready(self) -> None:
        if self._section == "info":
            self.refresh(force=True)
        else:
            self._rendered_lang = None   # sonraki girişte yeni sayılarla çizilsin

    def _faq_html(self) -> str:
        """Sık sorulanlar, açılıp kapanan başlıklar hâlinde.

        Başlığa basınca cevap yayla açılıyor (sayfa içi, uygulamaya haber yok).
        """
        intro = f'<p class="meta">{html.escape(self._language.t("about.faq_intro"))}</p>'

        parts = []
        for item in self._faq.get("questions", []):
            soru = self._language.pick(item.get("question"))
            cevap = markdown.markdown(
                self._language.pick(item.get("answer")),
                extensions=MARKDOWN_EXTENSIONS,
            )
            # Prototip `.faq`: cevap yüksekliği yayla açılıp kapanıyor
            # (yerleşik `<details>` anında açılıyordu).
            parts.append(
                "<div class='faq'>"
                "<div class='q' onclick='this.parentElement.classList.toggle(&quot;open&quot;)'>"
                f"{html.escape(soru)}<span class='mark'></span></div>"
                f"<div class='kids'><div><div class='answer'>{cevap}</div></div></div>"
                "</div>"
            )

        return f"{intro}<div class='faqlist'>{''.join(parts)}</div>"

    def _glossary_html(self) -> str:
        """Terimler sözlüğü: patikalara göre gruplu, gruplar içinde abece sırası.
        Her terimde tekrar kutusu bağlantısı (`core.review_box.add_term`)."""
        from ..core import glossary, review_box

        dil = self._language.language
        t = self._language.t
        parts = [f'<p class="meta">{html.escape(t("about.glossary_intro"))}</p>']
        terimler = glossary.load()
        kutuda = review_box.term_ids(self._store) if self._store is not None else set()
        for grup in glossary.GROUPS:
            grubun = sorted(
                (term for term in terimler if term.get("group") == grup),
                key=lambda term: glossary.sort_key(term["title"].get(dil, "")),
            )
            if not grubun:
                continue
            parts.append(f"<h2>{html.escape(t(f'glossary.group_{grup}'))}</h2><div class='gl-list'>")
            for term in grubun:
                bag = ""
                if self._store is not None:
                    on = term["id"] in kutuda
                    ipucu = t("glossary.review_remove_tip" if on else "glossary.review_add_tip")
                    bag = (f"<a class='gl-review{' on' if on else ''}' "
                           f"href='app:{REVIEW_TERM}{html.escape(term['id'])}' "
                           f"title='{html.escape(ipucu)}'>{html.escape(self._review_label(on))}</a>")
                parts.append(
                    f"<div class='gl' id='{glossary.anchor(term['id'])}'>"
                    f"<div class='gl-head'><b>{html.escape(term['title'].get(dil, ''))}</b>{bag}</div>"
                    f"<p>{glossary.text_html(term['text'].get(dil, ''))}</p></div>"
                )
            parts.append("</div>")
        return "".join(parts)

    def show_term(self, term_id: str) -> None:
        """Sözlük sekmesini açıp terime kaydırır ve kısa süre vurgular (arama)."""
        from ..core import glossary

        self.show_section("glossary")
        kimlik = json.dumps(glossary.anchor(term_id))
        betik = (
            f"(function(){{var e=document.getElementById({kimlik});if(!e)return;"
            "e.scrollIntoView({block:'center'});e.classList.remove('hit');void e.offsetWidth;"
            "e.classList.add('hit');})();"
        )
        from PySide6.QtCore import QTimer

        view = self._document
        if view._loaded:  # noqa: SLF001
            # Sekme değişiminin kaydırmayı başa alması bitsin diye bir tur sonra.
            QTimer.singleShot(60, lambda: view.page().runJavaScript(betik))
            return

        # Sayfa daha yükleniyor: yükleme bitince aynı betik (kaydır + vurgula).
        # Önce yalnızca bekleyen çapa veriliyordu; terim kaydırılıyor ama
        # vurgulanmıyordu, sözlük büyüdükçe arama çoğu zaman bu yola düşüyordu.
        def _once(ok: bool) -> None:
            view.loadFinished.disconnect(_once)
            if ok:
                QTimer.singleShot(60, lambda: view.page().runJavaScript(betik))

        view.loadFinished.connect(_once)

    def _links_html(self) -> str:
        cards = [
            self._card(
                item.get("label", ""),
                item.get("url", ""),
                self._language.pick(item.get("description")),
                display=item.get("display", ""),
            )
            for item in self._data.get("links", [])
        ]
        return f"{self._author_html()}{self._grid(cards)}"

    def _extras_html(self) -> str:
        intro = f'<p class="meta">{html.escape(self._language.t("about.extras_intro"))}</p>'
        cards = [
            self._card(
                self._language.pick(item.get("title")),
                item.get("url", ""),
                self._language.pick(item.get("description")),
            )
            for item in self._data.get("projects", [])
        ]
        return f"{intro}{self._grid(cards)}"

    def _license_html(self) -> str:
        """Lisans ekranı.

        Lisans metni seçili dilde gösteriliyor — ekranın geri kalanı gibi.
        Türkçede çeviri, İngilizcede özgün metin. İki dilde de ekranın yapısı
        aynı: tek bir lisans kutusu, altında ders içeriğinin lisansı.

        Çevirinin yanına özgün İngilizce metni de koymayı denedik; ekranı
        gereksiz yere ikiye bölüyordu. Bağlayıcı metin uygulamayla birlikte
        gelen `LICENSE` dosyasında ve depoda zaten duruyor.
        """
        translation = self._license_translation()
        if not translation:
            original = install_root() / "LICENSE"
            translation = original.read_text(encoding="utf-8") if original.exists() else ""

        return (
            f"<p>{html.escape(self._language.t('about.license_summary'))}</p>"
            f'<div class="licensebox">{html.escape(translation)}</div>'
            f"<h2>{html.escape(self._language.t('about.content_license'))}</h2>"
            f"<p>{html.escape(self._language.t('about.content_license_text'))}</p>"
            f"{self._sky_license_html()}"
        )

    def _sky_license_html(self) -> str:
        """Yol ekranındaki takımyıldızların verisi (d3-celestial, BSD-3-Clause).

        Lisans ikili dağıtımda telif satırının, şartların ve sorumluluk
        reddinin belgede yer almasını istiyor; metin özgün dilinde.
        """
        metin = Path(__file__).resolve().parent.parent / "resources" / "constellations.LICENSE.txt"
        if not metin.exists():
            return ""
        t = self._language.t
        return (
            f"<h2>{html.escape(t('about.sky_license'))}</h2>"
            f"<p>{html.escape(t('about.sky_license_text'))}</p>"
            f'<div class="licensebox">{html.escape(metin.read_text(encoding="utf-8"))}</div>'
        )

    def _license_translation(self) -> str:
        """Seçili dil için lisans çevirisi; İngilizcede çeviri yok."""
        if self._language.language == FALLBACK_LICENSE_LANGUAGE:
            return ""
        path = install_root() / "app" / "resources" / f"LICENSE.{self._language.language}.txt"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    # --- tema ve dil ------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._document.set_mode(mode)

    def retranslate(self) -> None:
        self.refresh()
