"""Ders notları görünümü.

Notlar PDF olarak gömülmüyor, metin olarak gösteriliyor. Sebepleri:
uygulama içinde aranabiliyor, kopyalanabiliyor, yazı boyutu kullanıcının
ayarına uyuyor ve açık/koyu temayla uyumlu duruyor. Gömülü bir PDF bunların
hiçbirini yapamıyor.

**Notların listesi sağda, ders sayfasının "Bu sayfada" listesinin yerinde**
(yeni tasarım prototipi: "Bu bölümün notları"). Önce metnin üstünde ince bir
sekme sırasıydı; onun da önünde solda 270 px'lik dolu bir liste paneli.
Okunan notun yanında bitti işareti duruyor. Tek not varsa liste çizilmiyor.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from ..core.catalog import Block
from ..core.language import LanguageManager
from .lesson_view import LessonView

# Yan listedeki satırın eylemi: "note-<sıra>".
NOTE_ACTION = "note-"


class NotesView(QWidget):
    """Bir bölümün ders notları."""

    # Son notun sonundaki düğmeye basıldığında yayılır; bölümdeki bir sonraki
    # adıma (sınav ya da alıştırma) geçilmesi isteniyor demektir.
    advance = Signal()
    # Bir not sonuna kadar okundu (notun id'si). Sonuna kaydırmak ya da en
    # alttaki ileri düğmesine basmak okumak sayılıyor; notu açmak değil.
    note_read = Signal(str)

    def __init__(self, language: LanguageManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._language = language
        self._documents: list[dict] = []
        self._directory: Path | None = None
        self._current = 0
        # Son notun altında görünecek "devam et" düğmesinin etiketi. Bölümde
        # notlardan sonra ne geliyorsa (sınav, alıştırma) onun adı yazılıyor.
        self._advance_label: str | None = None
        # Sonuna kadar okunmuş notların id'leri (listedeki işaretler).
        self._read_ids: set[str] = set()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._reader = LessonView(self._language, show_toc=False, track_reading=True, glossary=True,
                                  section_page=True)
        self._reader.action.connect(self._on_action)
        layout.addWidget(self._reader, 1)

        self._empty = QLabel()
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setProperty("role", "muted")
        layout.addWidget(self._empty)
        self._empty.hide()

    def _on_action(self, action: str) -> None:
        if action == "lesson-read":
            self._report_read()
        elif action == "next":
            # Düğme notun en altında: oraya ulaşıp basmak notu okumak.
            self._report_read()
            self._step(1)
        elif action == "previous":
            self._step(-1)
        elif action == "advance":
            self._report_read()
            self.advance.emit()
        elif action.startswith(NOTE_ACTION) and action[len(NOTE_ACTION):].isdigit():
            self._select(int(action[len(NOTE_ACTION):]))

    def _report_read(self) -> None:
        if self._documents:
            kimlik = self._documents[self._current].get("id", "")
            if kimlik:
                self.note_read.emit(kimlik)

    def set_read(self, ids: set[str]) -> None:
        """Okunmuş notların listede işareti (birden çok not varken)."""
        self._read_ids = set(ids)
        self._apply_side_list()

    def set_advance_label(self, label: str | None) -> None:
        """Son notun sonunda görünecek "devam et" düğmesinin adını belirler.

        `None` verilirse düğme çizilmiyor; bölümde notlardan sonra bir adım
        yoksa kullanıcıyı boşluğa yollamanın anlamı yok.
        """
        self._advance_label = label
        if self._documents:
            self._apply_footer()

    def _apply_footer(self) -> None:
        """Not okuyucusunun altındaki gezinme düğmeleri.

        Notlar arasında ileri geri gezilir; **son notta** ileri düğmesi
        bölümün bir sonraki adımına (sınav ya da alıştırma) dönüşür. Böylece
        okuyan kişi ders notunu bitirdiğinde yukarı çıkmak zorunda kalmadan
        devam edebiliyor.
        """
        son_not = self._current >= len(self._documents) - 1

        if son_not and self._advance_label:
            ileri = ("advance", f"{self._advance_label}  →", True)
        elif son_not:
            ileri = ("", "", True)
        else:
            ileri = ("next", f"{self._language.t('notes.next')}  →", True)

        # Oklar gideceği yönü gösteriyor: geri sola, ileri sağa.
        self._reader.set_footer(
            [
                (
                    "previous" if self._current > 0 else "",
                    f"←  {self._language.t('notes.previous')}",
                    False,
                ),
                ileri,
            ]
        )

    def _apply_side_list(self) -> None:
        """Sağdaki "Bu bölümün notları" listesi; tek notta çizilmez."""
        satirlar = [
            (f"{NOTE_ACTION}{index}", self._language.pick(document.get("title")),
             index == self._current, document.get("id", "") in self._read_ids)
            for index, document in enumerate(self._documents)
        ] if len(self._documents) > 1 else []
        self._reader.set_side_list(self._language.t("notes.list_title"), satirlar)

    # --- içerik -----------------------------------------------------------

    def show_notes(self, block: Block) -> None:
        """Blok içindeki not listesini kurar."""
        self._documents = block.documents
        self._directory = block.directory
        self._current = 0
        self._read_ids = set()
        self._show_current()

    def select(self, index: int, anchor: str = "") -> None:
        """Verilen sıradaki notu açar (arama sonucundan, sınavın zayıf
        konusundan gelince); `anchor` verilirse o başlığa kaydırır."""
        if index != self._current or not anchor:
            self._select(index)
        if anchor:
            self._reader.scroll_to(anchor)

    def _select(self, index: int) -> None:
        self._current = max(0, min(index, len(self._documents) - 1))
        self._show_current()

    def _step(self, delta: int) -> None:
        self._select(self._current + delta)

    def _show_current(self) -> None:
        has_notes = bool(self._documents)
        self._reader.setVisible(has_notes)
        self._empty.setVisible(not has_notes)

        if not has_notes:
            self._empty.setText(self._language.t("notes.empty"))
            return

        document = self._documents[self._current]
        resolved = self._resolve(document)

        # Kaynak dosyalar yalnızca gövdeyi içeriyor; başlık buradan.
        title = self._language.pick(document.get("title"))

        if resolved is None or not resolved.exists():
            body = f"*{self._language.t('content.not_found', path=document.get('file', '-'))}*"
        else:
            body = resolved.read_text(encoding="utf-8")

        # Notun görselleri notun yanında duruyor; taban orası olmazsa
        # göreli adres içerik kökünden aranıyor ve resim çıkmıyor.
        self._reader.set_base_dir(
            resolved.parent if resolved is not None else None
        )
        # Her not ayrı okunuyor: takip yeni notta baştan başlıyor.
        self._reader.reset_reading()
        self._reader.show_text(f"# {title}\n\n{body}")
        self._apply_side_list()
        self._apply_footer()

    def _resolve(self, document: dict) -> Path | None:
        """Not dosyasının yolunu seçili dile göre çözer."""
        if self._directory is None:
            return None

        template = document.get("file", "")
        if not template:
            return None

        if "{lang}" in template:
            wanted = self._directory / template.replace("{lang}", self._language.language)
            if wanted.exists():
                document["_fallback"] = False
                return wanted
            document["_fallback"] = True
            return self._directory / template.replace("{lang}", "tr")

        return self._directory / template

    # --- tema ve dil ------------------------------------------------------

    def set_mode(self, mode: str) -> None:
        self._reader.set_mode(mode)

    def retranslate(self) -> None:
        if self._documents:
            self._show_current()
        self._reader.retranslate()
