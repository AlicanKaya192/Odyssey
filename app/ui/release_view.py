"""Sürüm notları ekranı.

Kök dizindeki `CHANGELOG.md` dosyasını okuyup gösterir. Böylece sürüm notları
tek yerde yazılıyor: GitHub'da yayınlanan sürüm açıklamasıyla uygulamanın
içinde görünen metin aynı kaynaktan geliyor.

Ekran diğer belge alanları gibi `DocumentView` ile çiziliyor. Yeni tasarım
prototipi (`#s-surum`): solda sürüm listesi tarihleriyle, sağda seçili sürüm
(Eklendi / Değişti / Düzeltildi). Önce kartlar alt alta, sayfa sayfaydı.

Dosya biçimi:

    ## [0.3] — 26 Ağustos 2026
    ### Eklendi
    - ...
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ..core.language import LanguageManager
from ..paths import install_root

# Sürüm başlığı iki şart taşıyor:
#   `(?!#)`  — `### Eklendi` gibi alt başlıklar sürüm sanılmasın.
#   `(\d...)` — numara rakamla başlar. Bu olmadan dosyadaki açıklama
#              başlıkları ("## Sürüm numaraları nasıl ilerliyor?") da sürüm
#              olarak listeleniyordu.
VERSION_PATTERN = re.compile(r"^##(?!#)\s*\[?(\d[^\]\n—-]*)\]?\s*(?:[—-]\s*(.+))?$")
GROUP_PATTERN = re.compile(r"^###\s+(.+)$")
ITEM_PATTERN = re.compile(r"^[-*]\s+(.+)$")

# Soldaki listeden sürüm seçimi (`app:release:3`).
SELECT_ACTION = "release:"
# Tarihin sonundaki yıl ("9 Aralık 2026" → "2026").
YEAR_PATTERN = re.compile(r"(\d{4})$")

# Madde metinlerinde satır içi markdown kullanılıyor. Metin ham basılırsa
# yıldızlar ve ters tırnaklar ekranda göründüğü için burada HTML'e çevriliyor.
INLINE_CODE_PATTERN = re.compile(r"`([^`]+)`")
INLINE_BOLD_PATTERN = re.compile(r"\*\*(.+?)\*\*")

# Açık betanın başladığı sürüm. Bundan öncesi sürüm notlarında alpha
# olarak kalıyor.
OPEN_BETA_FROM = (0, 7, 1)


def _stage(version: str) -> str:
    """Sürümün etiketi: `beta`, `alpha` ya da boş.

    Uygulama **0.7.1'den itibaren açık beta**; ondan öncesi alpha'ydı ve
    sürüm notlarında öyle kalması doğru — o sürümleri indiren kişi gerçekten
    alpha bir program kullandı. 1.0 ve sonrasında etiket yok (tam sürüm);
    eski sürümlerin etiketi geçmişte olduğu gibi kalıyor.
    """
    from ..core.updates import parse_version

    numara = parse_version(version)
    if not numara or numara[0] >= 1:
        return ""
    return "beta" if numara >= OPEN_BETA_FROM else "alpha"


def _year(date: str) -> str:
    """Tarihin yılı; yıl yoksa ("Yayınlanmadı") boş."""
    match = YEAR_PATTERN.search(date.strip())
    return match.group(1) if match else ""


def _inline(text: str) -> str:
    """`**kalın**` ve `` `kod` `` işaretlerini HTML'e çevirir.

    Önce kaçış uygulanıyor; böylece metindeki `<` işareti etiket sanılmıyor.
    Kod ile kalın sırası önemli: kod bloğunun içindeki yıldızlar kalın
    yazıya dönüşmesin diye kod önce işleniyor.
    """
    escaped = html.escape(text)
    escaped = INLINE_CODE_PATTERN.sub(r"<code>\1</code>", escaped)
    return INLINE_BOLD_PATTERN.sub(r"<strong>\1</strong>", escaped)


@dataclass
class Release:
    """Tek bir sürüm."""

    version: str
    date: str = ""
    groups: list[tuple[str, list[str]]] = field(default_factory=list)


def parse_changelog(path: Path) -> list[Release]:
    """`CHANGELOG.md` dosyasını sürümlere ayırır."""
    if not path.exists():
        return []

    releases: list[Release] = []
    current: Release | None = None

    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()

        version_match = VERSION_PATTERN.match(stripped)
        if version_match:
            current = Release(
                version=version_match.group(1).strip(),
                date=(version_match.group(2) or "").strip(),
            )
            releases.append(current)
            continue

        if current is None:
            continue

        group_match = GROUP_PATTERN.match(stripped)
        if group_match:
            current.groups.append((group_match.group(1).strip(), []))
            continue

        item_match = ITEM_PATTERN.match(stripped)
        if item_match:
            if not current.groups:
                current.groups.append(("", []))
            current.groups[-1][1].append(item_match.group(1).strip())
            continue

        # Devam satırı: dosyada maddeler seksen sütuna sığsın diye alt
        # satıra taşırılıyor ve devamı boşlukla girintileniyor. Bu satırlar
        # önce hiç okunmuyordu; uzun maddeler ekranda yarıda kesiliyordu
        # ("...ekranın adı bir kez de sayfanın" diye bitiyordu).
        if stripped and line[:1].isspace() and current.groups and current.groups[-1][1]:
            current.groups[-1][1][-1] += " " + stripped

    return releases


def changelog_path(language: LanguageManager) -> Path:
    """Seçili dilin sürüm notu dosyası.

    İngilizcesi yoksa Türkçesine düşer; sürüm notu boş kalmasın.
    """
    if language.language != "tr":
        wanted = install_root() / f"CHANGELOG.{language.language}.md"
        if wanted.exists():
            return wanted
    return install_root() / "CHANGELOG.md"


def latest_version(language: LanguageManager) -> str:
    """En yeni sürüm numarası; şeritteki bildirim noktası buna bakıyor.

    Ekran kurulmadan okunabiliyor: açılışta Sürüm Notları ekranı (tarayıcı
    bileşeni) kurulmuyor.
    """
    releases = parse_changelog(changelog_path(language))
    return releases[0].version if releases else ""


class ReleaseView(QWidget):
    """Sürüm notları: solda sürüm listesi, sağda seçili sürüm (prototip `#s-surum`)."""

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = language

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        # Seçili sürümün listedeki sırası; en yeni sürüm seçili açılır.
        self._selected = 0

        # Tarayıcı bileşeni burada yükleniyor, modülün başında değil: ana
        # pencere bu ekranı ilk gerektiğinde kuruyor (açılış, 15 Ekim).
        from ..widgets.document_view import DocumentView

        self._document = DocumentView(self)
        self._document.action.connect(self._on_action)
        layout.addWidget(self._document)

        self.refresh()

    def _changelog_path(self) -> Path:
        return changelog_path(self._language)

    def latest_version(self) -> str:
        return latest_version(self._language)

    def _on_action(self, action: str) -> None:
        """Soldaki listeden sürüm seçimi."""
        if action.startswith(SELECT_ACTION):
            try:
                self.select(int(action[len(SELECT_ACTION):]))
            except ValueError:
                return

    def select(self, index: int) -> None:
        """Sürümü seçer. Sayfa yeniden yüklenmiyor: bütün sürümler sayfada,
        yalnızca görünen değişiyor (Hakkında'daki bölümler gibi)."""
        if index == self._selected:
            return
        self._selected = index
        if not self._document._loaded:  # noqa: SLF001
            self._rendered_key = None
            self.refresh()
            return
        self._document.page().runJavaScript(
            "document.querySelectorAll('.side a, .relcard').forEach(function(e){"
            f"var on=e.dataset.i=='{index}';e.classList.toggle('on',on);"
            "if(on&&e.classList.contains('relcard')){e.classList.remove('anim');"
            "void e.offsetWidth;e.classList.add('anim');}});"
            "(document.scrollingElement||document.documentElement).scrollTop=0;"
        )

    def refresh(self) -> None:
        """Sürüm notlarını seçili dilde okur."""
        # İçerik değişmediyse sayfa yeniden yüklenmiyor: her girişte baştan
        # yüklenince ekran bir an boşalıp doluyordu ("flash").
        anahtar = (self._language.language, self._changelog_path().stat().st_mtime
                   if self._changelog_path().exists() else 0)
        if anahtar == getattr(self, "_rendered_key", None):
            return
        self._rendered_key = anahtar
        self._document.set_lang(self._language.language)
        releases = parse_changelog(self._changelog_path())

        if not releases:
            self._selected = 0
            side = ""
            body = f'<p class="meta">{html.escape(self._language.t("release.empty"))}</p>'
        else:
            # Dil değişince ya da sürüm silinince seçim taşabilir.
            self._selected = max(0, min(self._selected, len(releases) - 1))
            # Tarihli ilk sürüm tam tarihle, aynı yılın öbür tarihleri yılsız.
            first = next((i for i, release in enumerate(releases) if _year(release.date)), -1)
            year = _year(releases[first].date) if first >= 0 else ""
            side = "".join(
                self._side_item(index, release, year if index != first else "")
                for index, release in enumerate(releases)
            )
            body = "".join(self._card(index, release) for index, release in enumerate(releases))

        # Ekranın oturumdaki ilk gösteriminde sıralı giriş (C15).
        giris = " pre-enter" if not getattr(self, "_entered", False) and self.window().isVisible() else ""
        if giris:
            self._entered = True
        self._document.set_body(
            f'<div class="split releases{giris}"><p class="lede"></p>'
            f'<nav class="side">{side}</nav><div class="content">{body}</div></div>'
        )

    def _side_item(self, index: int, release: Release, year: str) -> str:
        """Listedeki satır: sürüm ve tarihi; `year` verilirse o yılın
        tarihleri yılsız yazılır (prototip "9 Aralık")."""
        date = release.date
        if year and date.endswith(f" {year}"):
            date = date[: -len(year) - 1]
        on = ' class="on"' if index == self._selected else ""
        return (
            f'<a{on} data-i="{index}" href="app:{SELECT_ACTION}{index}">'
            f"<span>{html.escape(release.version)}</span>"
            f'<span class="n">{html.escape(date)}</span></a>'
        )

    def _card(self, index: int, release: Release) -> str:
        """Seçili sürümün içeriği: numara, tarih (varsa yapım aşaması) ve gruplar."""
        alt = [release.date] if release.date else []
        asama = _stage(release.version)
        if asama:
            alt.append(self._language.t(f"release.{asama}"))
        parts = []
        for title, items in release.groups:
            if title:
                parts.append(f"<h3>{html.escape(title)}</h3>")
            if items:
                bullets = "".join(f"<li>{_inline(item)}</li>" for item in items)
                parts.append(f"<ul>{bullets}</ul>")
        on = " on" if index == self._selected else ""
        return (
            f'<section class="relcard{on}" data-i="{index}">'
            f"<h2>{html.escape(release.version)}</h2>"
            f'<div class="dt">{html.escape(" · ".join(alt))}</div>{"".join(parts)}</section>'
        )

    def set_mode(self, mode: str) -> None:
        self._document.set_mode(mode)

    def retranslate(self) -> None:
        self.refresh()
