"""Rotalar ekranı: hangi patikanın hangi sırayla çalışılacağı.

Öğrenme Yolu "ne var" sorusuna cevap veriyor; bu ekran "nereden
başlamalıyım" sorusuna. Kişinin durumuna göre üç rota var — hiç kod
yazmamış biri, Python bilip veri bilimine geçmek isteyen biri ve ML
mühendisi olmak isteyen biri — ve rota başlıktaki seçiciyle değişiyor.

Rotalar `content/roadmaps.json` içinde; sıra ve gerekçeler içerik işi, kod
değil. **Henüz yazılmamış patikalar da rotada duruyor** ve "Yakında"
diye işaretleniyor: rota bugün uygulamada olanı değil, önerilen sırayı
anlatıyor.

Adımların ilerlemesi hesaplanıyor, saklanmıyor. Adımda `sections`
listesi varsa (örneğin Python'u bilen biri için yalnızca dört bölüm)
ilerleme o bölümler üzerinden, yoksa patikanın tamamı üzerinden.

Her adım kendini anlatıyor (Alican 29 Eylül: "daha açıklayıcı"): satırda
neden bu sırada (`text`), odak bölümleri ve toplam süre (yeni tasarım
prototipi `.rota-adim`); bu adımda neler var (`learn`), sonunda ne
yapabileceksin (`gain`) ve odak bölümünün nedeni (`sections[].why`)
ipuçlarında. Odak bölümü açıksa tıklanınca doğrudan açılıyor.
"""

from __future__ import annotations

import html
import json

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core import for_you
from ..core.catalog import Catalog
from ..core.completion import is_completed
from ..core.language import LanguageManager
from ..core.progress import ProgressStore
from ..core.unlock import is_unlocked
from ..paths import content_dir
from ..resources.logos import logo_key, logo_svg
from ..resources.theme.tokens import TRACK_UNKNOWN

# Seçilen rota hatırlanıyor; ekrana her dönüşte baştan seçtirmek gereksiz.
ROUTE_SETTING = "roadmap_route"

ROUTE_ACTION = "route:"
TRACK_ACTION = "track:"
SECTION_ACTION = "section:"


def section_ref(entry) -> str:
    """Odak bölümü girdisinin "modül/bölüm" adresi (düz metin ya da `ref`'li sözlük)."""
    return entry.get("ref", "") if isinstance(entry, dict) else str(entry)


def load_routes() -> list[dict]:
    """`content/roadmaps.json` dosyasındaki rotalar."""
    path = content_dir() / "roadmaps.json"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        return json.load(handle).get("routes", [])


class RoadmapView(QWidget):
    """Seçili rotanın adımlarını gösterir."""

    # Adımdaki "Patikaya git" bağlantısı.
    track_opened = Signal(str)
    # Odak bölümüne tıklanınca: (modül, bölüm).
    section_opened = Signal(str, str)

    def __init__(
        self,
        catalog: Catalog,
        language: LanguageManager,
        store: ProgressStore,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._catalog = catalog
        self._language = language
        self._store = store
        self._routes = load_routes()
        # Sıralı giriş her rotanın oturumdaki ilk gösteriminde (B8); ekrana
        # her dönüşte baştan oynamasın.
        self._shown_routes: set[int] = set()

        ids = [route.get("id") for route in self._routes]
        saved = store.setting(ROUTE_SETTING, "")
        self._index = ids.index(saved) if saved in ids else 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Tarayıcı bileşeni burada yükleniyor, modülün başında değil: ana
        # pencere bu ekranı ilk gerektiğinde kuruyor (açılış, 15 Ekim).
        from ..widgets.document_view import DocumentView

        self._document = DocumentView(self)
        self._document.action.connect(self._on_action)
        layout.addWidget(self._document)

        self.refresh()

    # --- seçim ------------------------------------------------------------

    @property
    def route_index(self) -> int:
        return self._index

    def route_labels(self) -> list[str]:
        return [self._language.pick(route.get("label")) for route in self._routes]

    def show_index(self, index: int) -> None:
        """Seçilen rotanın sıra numarası (soldaki liste ya da başlıktaki seçici)."""
        if not 0 <= index < len(self._routes) or index == self._index:
            return
        self._index = index
        self._store.set_setting(ROUTE_SETTING, self._routes[index].get("id", ""))
        self.refresh(animate=True)

    def _on_action(self, action: str) -> None:
        if action.startswith(ROUTE_ACTION):
            self.show_index(int(action[len(ROUTE_ACTION):]))
        elif action.startswith(TRACK_ACTION):
            self.track_opened.emit(action[len(TRACK_ACTION):])
        elif action.startswith(SECTION_ACTION):
            chapter_id, _, section_id = action[len(SECTION_ACTION):].partition("/")
            if section_id:
                self.section_opened.emit(chapter_id, section_id)

    # --- çizim ------------------------------------------------------------

    def refresh(self, keep_scroll: bool = False, animate: bool = False) -> None:
        """Rotayı yeniden çizer.

        İlerleme bölümlerde değiştiği için ekrana her gelişte çağrılıyor;
        o durumda kaydırma korunuyor, rota değişince sayfa başa dönüyor.
        """
        self._document.set_lang(self._language.language)
        if not self._routes:
            self._document.set_body("")
            return

        route = self._routes[self._index]
        states = [self._step_state(step) for step in route.get("steps", [])]
        # Öğrenme Yolu'nun "Senin için" şeridi de aynı hesabı kullanıyor.
        next_index = for_you.next_step_index(route["steps"], states)

        steps = "".join(
            self._step_html(number, step, state, number - 1 == next_index)
            for number, (step, state) in enumerate(zip(route["steps"], states), start=1)
        )

        giris = " pre-enter" if animate and self._index not in self._shown_routes else ""
        if giris:
            self._shown_routes.add(self._index)
        # Prototip `#s-rotalar`: solda rotalar (adım sayılarıyla), sağda adımlar.
        self._document.set_body(
            f'<div class="split{giris}">'
            f'<p class="lede">{html.escape(self._language.t("roadmap.intro"))}</p>'
            f'<nav class="side">{self._routes_html()}</nav>'
            f'<div class="route">{steps}</div></div>',
            keep_scroll=keep_scroll,
        )

    def _routes_html(self) -> str:
        """Soldaki rota listesi; rotanın kendi başlığı ve girişi ipucunda."""
        pick = self._language.pick
        satirlar = []
        for index, route in enumerate(self._routes):
            ipucu = f"{pick(route.get('title'))}\n{pick(route.get('intro'))}".strip()
            secili = ' class="on"' if index == self._index else ""
            satirlar.append(
                f'<a{secili} href="app:{ROUTE_ACTION}{index}" title="{html.escape(ipucu)}">'
                f"<span>{html.escape(pick(route.get('label')))}</span>"
                f'<span class="n">{len(route.get("steps", []))}</span></a>'
            )
        return "".join(satirlar)

    def _step_state(self, step: dict) -> dict:
        """Adımın durumu: yazılmış mı, kaç bölümün kaçı bitti."""
        return for_you.step_state(self._catalog, self._store, step, self._store.active_sections())

    def _completed(self, section) -> bool:
        return is_completed(self._store, section, self._store.active_sections())

    def _step_html(self, number: int, step: dict, state: dict, is_next: bool) -> str:
        """Adım satırı (prototip `.rota-adim`): durum işareti, logo, ad, neden
        bu sırada, odak bölümleri; sağda süre, şu anki adımda ilerleme çizgisi."""
        t = self._language.t
        pick = self._language.pick
        track = self._catalog.track(step.get("track", ""))
        title = pick(track.title) if track else step.get("track", "")
        color = track.color if track else TRACK_UNKNOWN
        # Patikanın renkli logosu; yazılmamış patikada gri.
        icon_svg = logo_svg(logo_key(track.icon if track else "", track.id if track else ""), color,
                            locked=bool(state["soon"]))

        if state["done"]:
            durum, isaret, ipucu = "done", "✓", t("roadmap.done")
        elif is_next:
            durum, isaret, ipucu = "current", str(number), t("roadmap.next")
        else:
            durum, isaret, ipucu = "", str(number), ""
        classes = ["rstep", "stg"]
        if durum:
            classes.append(durum)
        ekler = []
        if state["soon"]:
            classes.append("soon")
            ekler.append(t("roadmap.soon"))
        if step.get("optional"):
            classes.append("optional")
            ekler.append(t("roadmap.optional"))
        ek = "".join(f'<span class="rnote">· {html.escape(metin)}</span>' for metin in ekler)

        if track and not state["soon"]:
            git = f'href="app:{TRACK_ACTION}{html.escape(track.id)}" title="{html.escape(t("roadmap.open"))}"'
            logo = f'<a class="rlogo" {git}>{icon_svg}</a>'
            ad = f"<a {git}>{html.escape(title)}</a>"
        else:
            logo = f'<span class="rlogo">{icon_svg}</span>'
            ad = f"<b>{html.escape(title)}</b>"

        metin = pick(step.get("text"))
        aciklama = (f'<p title="{html.escape(self._details(step))}">{html.escape(metin)}</p>'
                    if metin else "")
        return (
            f'<div class="{" ".join(classes)}" style="--n:{number - 1}">'
            f'<div class="rnum" title="{html.escape(ipucu)}">{isaret}</div>{logo}'
            f'<div class="rbody"><div class="rhead">{ad}{ek}</div>'
            f"{aciklama}{self._focus_html(step)}</div>"
            f"{self._foot_html(state, durum == 'current')}</div>"
        )

    def _details(self, step: dict) -> str:
        """"Bu adımda" maddeleri ve "Sonunda" cümlesi; adımın açıklamasının
        ipucunda duruyor (prototipte satırda yalnız neden bu sırada)."""
        t = self._language.t
        satirlar = [f"• {madde}" for madde in (step.get("learn") or {}).get(self._language.language) or []]
        if satirlar:
            satirlar.insert(0, t("roadmap.learn"))
        if step.get("gain"):
            satirlar.append(f"{t('roadmap.gain')} {self._language.pick(step['gain'])}")
        return "\n".join(satirlar)

    def _focus_html(self, step: dict) -> str:
        """"Odak bölümleri:" ve bölüm bağlantıları; kilitli bölüm bağlantı değil."""
        if not step.get("sections"):
            return ""
        t = self._language.t
        pick = self._language.pick
        baglar = []
        for entry in step["sections"]:
            ref = section_ref(entry)
            section = self._catalog.section(*ref.split("/", 1))
            if section is None:
                continue
            why = pick(entry.get("why")) if isinstance(entry, dict) else ""
            ad = html.escape(pick(section.title))
            sinif = "rsec done" if self._completed(section) else "rsec"
            if is_unlocked(self._catalog, self._store, section.chapter_id, section.id):
                baglar.append(f'<a class="{sinif}" href="app:{SECTION_ACTION}{html.escape(ref)}"'
                              f' title="{html.escape(why)}">{ad}</a>')
            else:
                ipucu = f"{why}\n{t('roadmap.section_locked')}".strip()
                baglar.append(f'<span class="{sinif} locked" title="{html.escape(ipucu)}">{ad}</span>')
        if not baglar:
            return ""
        return f'<div class="rfocus">{html.escape(t("roadmap.focus"))} {" ".join(baglar)}</div>'

    def _foot_html(self, state: dict, current: bool) -> str:
        """Sağdaki süre; şu anki adımda altında ilerleme çizgisi."""
        if state["soon"]:
            return '<div class="rfoot"></div>'
        t = self._language.t
        sayac = t("roadmap.sections", done=state["completed"], total=state["total"])
        sure = (html.escape(t("roadmap.hours", hours=max(1, round(state["minutes"] / 60))))
                if state.get("minutes") else "")
        cubuk = ""
        if current:
            yuzde = round(state["completed"] * 100 / state["total"]) if state["total"] else 0
            cubuk = f'<div class="bar"><i style="width:{yuzde}%"></i></div>'
        return f'<div class="rfoot" title="{html.escape(sayac)}">{sure}{cubuk}</div>'

    # --- tema ve dil ------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._document.set_mode(mode)

    def retranslate(self) -> None:
        self.refresh(keep_scroll=True)
