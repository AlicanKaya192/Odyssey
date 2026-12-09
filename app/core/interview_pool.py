"""Mülakat provasının madde havuzu (1.9.0, plan `Plan/mulakat-plan.md` §4).

Kaynak bugünkü içerik: bölüm sınavlarının soruları ve sözlük. Yeni metin
yazılmıyor; aynı soru iki biçimde soruluyor:

- **Çoktan seçmeli (ÇS):** sorunun kendisi. Doğru şıkkı **belirgin biçimde**
  en uzun olan soru ÇS olarak gelmiyor: uzun şık cevabı ele veriyor (ölçüldü,
  16 242 sorunun 8 401'inde doğru şık en uzunun 1,5 katı ve 10 karakterden
  uzun).
- **Doğru/yanlış (D/Y) önermesi:** soru kökü ve tek bir şık; kişi "bu cevap
  doğru mu" diye karar veriyor. Şık başka şıkka gönderme yapıyorsa ("hepsi",
  "hiçbiri") ya da kök olumsuzsa ("hangisi yanlıştır") önerme anlamsızlaştığı
  için kullanılmıyor.

D/Y'de de yüzey ipucu kalıyor (doğru şıklar uzun, virgüllü, rakamlı). Bu
yüzden her önermenin bir **özellik hücresi** var (`cell`); oturumdaki doğru
ve yanlış önermeler aynı hücrelerden eşit sayıda seçiliyor
(`interview_select`). Kurulun ölçümü: yalnızca uzunluk eşlenince noktalama
kuralı %59 tutuyordu, dört özellik birlikte eşlenince en iyi kural %52.

Kavram anahtarı `q:<modül>/<bölüm>/<parmak izi>`; parmak izi tekrar kutusuyla
aynı (`review_box.question_key`). Soru metni değişirse yeni kavram olur, eski
kayıt öksüz kalır (içerik kimliği kuralı).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from . import glossary, review_box
from .completion import is_completed
from .placement import sections_for

# Şık başka şıklara gönderme yapıyor: tek başına önerme olamaz.
REFERS = re.compile(
    r"\b(hepsi|hiçbiri|ikisi de|her ikisi|yukarıdakiler|both|all of|none of|neither|"
    r"all the above|above)\b", re.IGNORECASE)
# Kök olumsuz: "hangisi yanlıştır" sorusunda doğru şık yanlış bir önermedir.
NEGATIVE = re.compile(
    r"(değildir|yanlıştır|yanlış olan|hangisi yanlış|olmaz\?|olamaz\?|\bNOT\b|\bfalse\b|"
    r"incorrect|isn't true|is not true)", re.IGNORECASE)
# Mutlak kelimeler: "her zaman", "asla" gibi kelimeler yanlış şıklarda sık.
ABSOLUTE = re.compile(
    r"\b(her zaman|asla|hiçbir zaman|hiç|yalnızca|sadece|daima|tamamen|kesinlikle|mutlaka|"
    r"always|never|only|every|must|cannot|completely)\b", re.IGNORECASE)
PUNCT = re.compile(r"[,;:()\-–—]")
DIGIT = re.compile(r"\d")

# ÇS'den çıkarılan "belirgin en uzun" doğru şık: en uzun yanlışın bu kadar
# katı ve bu kadar karakter fazlası.
LONG_RATIO = 1.5
LONG_EXTRA = 10
# Uzunluk dilimi: her dilim bir öncekinden ~%25 geniş.
LENGTH_STEP = 1.25
# D/Y'nin kapalı olduğu (modül, dil) çiftleri. Ö1-1 ölçümünde (1 000 prova,
# kural önermelerin yarısında seçilip öteki yarısında ölçülüyor) bu patikada
# uzunluk kuralı %55'i aştı (Büyük Veri, İngilizce: %55,3). Durdurma ölçütü 1:
# orada sorular yalnızca çoktan seçmeli. Soru metinleri düzelince (B-369)
# yeniden ölçülür: `Plan/araclar/mulakat_dy_simulasyon.py`.
TF_OFF = {("11-buyuk-veri", "en")}


def cell(text: str) -> tuple[int, bool, bool, bool]:
    """Önermenin yüzey özellikleri: uzunluk dilimi, noktalama, rakam, mutlak kelime."""
    return (int(math.log(max(len(text), 1), LENGTH_STEP)), bool(PUNCT.search(text)),
            bool(DIGIT.search(text)), bool(ABSOLUTE.search(text)))


@dataclass(frozen=True)
class Statement:
    """D/Y önermesi: sorunun kökü ve bir şık."""

    option: int          # şıkkın dosyadaki sırası
    text: str            # şık (oturum dilinde)
    true: bool
    cell: tuple


@dataclass
class Concept:
    """Bir sınav sorusu ve ondan çıkan maddeler (tek dilde)."""

    key: str
    chapter_id: str
    section_id: str
    index: int
    question: dict
    language: str
    mc_ok: bool
    statements: list[Statement] = field(default_factory=list)
    # Mülakat soru bankasından (`interview_bank`) ya da kod izleme maddesi
    # (`interview_trace`): ÇS yuvalarına önce bunlar.
    bank: bool = False
    # Kodu okumayı isteyen soru (kod turunun yuvaları); kod izleme maddesi.
    code: bool = False
    trace: bool = False
    # "Hatalı satırı bul" maddesi (`interview_bugs`); kod yuvalarının bir kısmı.
    bug: bool = False
    # Davranışsal, İngilizce ifade (`interview_soft`) ya da vaka
    # (`interview_cases`) sorusu; boşsa teknik.
    soft: str = ""
    # Birlikte sorulan kavramların ortak kimliği (vakanın adımları).
    group: str = ""

    @property
    def true_statement(self) -> Statement | None:
        return next((s for s in self.statements if s.true), None)

    @property
    def false_statements(self) -> list[Statement]:
        return [s for s in self.statements if not s.true]


@dataclass(frozen=True)
class Term:
    """Eşleştirmede kullanılan sözlük terimi."""

    key: str
    id: str
    title: str
    definition: str
    group: str


def concept_key(chapter_id: str, section_id: str, question: dict) -> str:
    return f"q:{chapter_id}/{section_id}/{review_box.question_key(question)}"


def obvious_long(options: list[str], answer: int) -> bool:
    """Doğru şık belirgin biçimde en uzun mu (cevabı ele veriyor)."""
    if not 0 <= answer < len(options) or len(options) < 2:
        return False
    en_uzun = max(len(x) for i, x in enumerate(options) if i != answer)
    dogru = len(options[answer])
    return dogru >= LONG_RATIO * en_uzun and dogru - en_uzun >= LONG_EXTRA


def concept_from(chapter_id: str, section_id: str, index: int, question: dict,
                 language: str) -> Concept | None:
    """Sorudan kavram; şıkları ya da cevabı bozuksa `None`."""
    answer = question.get("answer")
    options = (question.get("options") or {}).get(language) or []
    text = (question.get("text") or {}).get(language) or ""
    if not isinstance(answer, int) or not 0 <= answer < len(options) or len(options) < 2 or not text:
        return None
    kavram = Concept(concept_key(chapter_id, section_id, question), chapter_id, section_id,
                     index, question, language, mc_ok=not obvious_long(options, answer))
    if (chapter_id, language) not in TF_OFF and not (REFERS.search(" ".join(options))
                                                      or NEGATIVE.search(text)):
        kavram.statements = [Statement(i, option, i == answer, cell(option))
                             for i, option in enumerate(options)]
    return kavram


# Mülakatta giriş seviyesi sorulmaz (Alican, 8 Aralık: "Python seçti diye
# ekrana yazdırma sorusu sormuşsun, mülakatta bu çıkmaz"). Ders sınavından
# yalnızca orta ve ileri bölümlerin soruları geliyor; seviyesi yazılmamış
# modüllerde mülakatta sorulan bölümler elle seçildi.
INTERVIEW_LEVELS = {"intermediate", "advanced", "calculus", "linear_algebra", "probability"}
INTERVIEW_SECTIONS = {
    "00-python-temelleri": {"05-fonksiyonlar", "06-listeler", "07-sozlukler", "09-hata-yakalama",
                            "10-tip-belirtimleri", "12-oop", "16-kavrama-ifadeleri"},
    "01-veri-bilimi": {"01-numpy", "02-pandas-serisi", "03-dataframe", "04-secim-filtreleme",
                       "05-gruplama", "06-veri-temizleme", "08-kesifci-analiz"},
    "02-makine-ogrenmesi": {"02-regresyon-metrikleri", "03-siniflandirma", "04-veri-hazirlama",
                            "05-dogrulama", "06-knn", "07-karar-agaclari", "08-topluluk-yontemleri",
                            "09-dengesiz-veri", "10-denetimsiz-ogrenme",
                            "11-pipeline-ve-model-kaydetme"},
}


def interview_level(section) -> bool:
    """Bölümün sınav soruları mülakat düzeyinde mi."""
    elle = INTERVIEW_SECTIONS.get(section.chapter_id)
    if elle is not None:
        return section.id in elle
    return section.level in INTERVIEW_LEVELS


def chosen_sections(catalog, store, track_ids, include_unfinished: bool,
                    language: str) -> list:
    """Seçilen patikalarda prova sorulacak bölümler (sınavı olan, genel tekrar
    hariç, mülakat düzeyinde).

    Varsayılan yalnızca bitirilenler (karar K4); anahtar açıksa hepsi.
    """
    active = store.active_sections()
    bolumler = []
    for track in catalog.tracks:
        if track.id not in track_ids:
            continue
        for chapter in track.chapters:
            for section in sections_for(chapter, language):
                if interview_level(section) and (include_unfinished
                                                 or is_completed(store, section, active)):
                    bolumler.append(section)
    return bolumler


def done_paths(catalog, store, track_ids) -> set[str]:
    """Seçilen patikalarda bitirilmiş bölümler, `modül/bölüm` (banka şartı)."""
    active = store.active_sections()
    bitti = set()
    for track in catalog.tracks:
        if track.id not in track_ids:
            continue
        for chapter in track.chapters:
            for section in chapter.sections:
                if is_completed(store, section, active):
                    bitti.add(f"{section.chapter_id}/{section.id}")
    return bitti


def concepts_for(sections, language: str) -> list[Concept]:
    kavramlar = []
    for section in sections:
        for index, soru in enumerate(review_box.load_questions(section, language)):
            kavram = concept_from(section.chapter_id, section.id, index, soru, language)
            if kavram is not None and (kavram.mc_ok or kavram.statements):
                kavramlar.append(kavram)
    return kavramlar


def terms_for(sections, language: str) -> list[Term]:
    """Bölümlerin modüllerini kapsayan sözlük terimleri; tanımda adı örtülü."""
    moduller = {section.chapter_id for section in sections}
    terimler = []
    for term in glossary.load():
        if not glossary.chapters_of(term) & moduller:
            continue
        ad = (term.get("title") or {}).get(language) or ""
        metin = (term.get("text") or {}).get(language) or ""
        if not ad or not metin:
            continue
        # Tanımda terimin adı geçiyorsa cevabı ele vermesin (tekrar kutusuyla aynı).
        metin = re.sub(r"(?<!\w)" + re.escape(ad), "___", metin, flags=re.IGNORECASE)
        terimler.append(Term(f"term:{term['id']}", term["id"], ad, metin, term.get("group", "")))
    return terimler
