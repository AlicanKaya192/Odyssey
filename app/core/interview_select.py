"""Mülakat provasında madde seçimi (plan §5).

Alican'ın şartı: kişi her seferinde **farklı** sorularla karşılaşsın. Seçim
geçmişe bakıyor (`interview_items`, ayrı bir "görüldü" tablosu yok):

1. Provada hiç sorulmamış kavramlar önce. Bölümler, sınavı en uzun süredir
   görülmemiş olandan başlayarak sırayla dolaşılıyor; böylece sorular
   bölümlere dağılıyor.
2. Provada yanlış yapılan kavram 3 prova sonra **bir kez** geri geliyor
   (tekrar kutusundan ayrı, prova içi pekiştirme).
3. Görülmemiş kavram bitince son 5 provada sorulmamış kavramlar, en eski
   sorulan önce; **biçim değişiyor** (ÇS sorulduysa D/Y, D/Y sorulduysa ÇS)
   ve ekranda "tekrar eden kavram" diye işaretleniyor.

D/Y yuvalarının yarısı doğru, yarısı yanlış önerme. Her doğru önermenin
yanına **aynı özellik hücresinden** (`interview_pool.cell`) bir yanlış
önerme konuyor; hücre dolmazsa o yuva ÇS'ye dönüyor. Tohum oturumun
kimliği: aynı oturum aynı geçmişle yeniden kurulursa aynı maddeler gelir.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from .interview_cases import numbered
from .interview_pool import Concept, Statement, Term
from .quiz_shuffle import prepare

# Prova türleri: madde sayıları ve yaklaşık süre (dakika). Aşama 2–3 türleri
# ekranda "yakında" diye duruyor (`SOON`).
KINDS: dict[str, dict] = {
    "technical": {"mc": 6, "tf": 6, "code": 0, "match": 1, "minutes": 15},
    # Kod turu: yalnızca kodu okutan sorular (bankanın kodlu soruları, kod
    # izleme ve "hatalı satırı bul"; `bug` kod yuvalarından en çok kaçının "bul"
    # olacağı). Karma: üçü bir arada.
    "code": {"mc": 0, "tf": 0, "code": 8, "bug": 2, "match": 0, "minutes": 20},
    "mixed": {"mc": 4, "tf": 4, "code": 3, "bug": 1, "match": 1, "minutes": 20},
    # Vaka: `case` vaka, her biri bütün adımlarıyla sırayla (`interview_cases`).
    # 24 vaka ÷ 3 = 8 prova; açılış eşiği davranışsal gibi 6 (küçük banka).
    "case": {"mc": 0, "tf": 0, "code": 0, "case": 3, "match": 0, "minutes": 20, "min_sessions": 6},
    # Davranışsal ve İngilizce ifade: patikadan bağımsız, herkese aynı banka.
    # Banka küçük ve bu sorular tekrarla pekişiyor; daha az provada açılıyor.
    "behavioral": {"mc": 6, "tf": 0, "code": 0, "match": 0, "minutes": 15, "min_sessions": 6},
    "english": {"mc": 10, "tf": 0, "code": 0, "match": 0, "minutes": 10, "min_sessions": 6},
    # Sesli prova: davranışsal sorular yüksek sesle cevaplanıyor, kişi
    # söylediklerini işaretliyor (öz değerlendirme, puana girmiyor).
    "voice": {"mc": 0, "tf": 0, "code": 0, "voice": 3, "match": 0, "minutes": 10, "min_sessions": 6},
}
SOON: tuple[str, ...] = ()
MATCH_TERMS = 4
MATCH_DEFINITIONS = 6
# Havuz bu kadar provaya yetmiyorsa prova açılmıyor (durdurma ölçütü 2).
MIN_SESSIONS = 10
# Görülmüş kavram en erken bu kadar prova sonra yeniden sorulabilir.
RECENT_SESSIONS = 5
# Yanlış yapılan kavram bu kadar prova sonra bir kez geri gelir.
COMEBACK_AFTER = 3
MAX_COMEBACK = 2
# D/Y çiftinde yanlış önermenin uzunluğu doğrununkinden en çok bu kadar
# farklı (oran ya da karakter, hangisi büyükse).
PAIR_SLACK = 0.15
PAIR_SLACK_CHARS = 4
# Kanıtı belirsiz bölümlere yönelme (`_focus_sections`).
FOCUS_SECTIONS = 3
FOCUS_PER_SESSION = 3
FOCUS_SETTLED = 0.1


def exercise_of(concept_key: str) -> str:
    """Kod izleme ve "bul" maddesinin alıştırması (`modül/bölüm/alıştırma`);
    öteki kavramlarda boş. Bir provada aynı alıştırmadan "bul" maddesiyle
    başka bir kod maddesi gelmiyor: biri ötekinin hatasını ve sonucunu
    gösterirdi. İki izleme maddesi 1.9.0'daki gibi gelebiliyor; onu da
    yasaklamak Karma'yı gerçek veride 10 provanın altına düşürdü (ölçüldü)."""
    onek, _, yol = concept_key.partition(":")
    if onek not in ("mut", "bug"):
        return ""
    return "/".join(yol.split("/")[:3])


def concepts_per_session(kind: str) -> int:
    """Provadaki kavram sayısı; vaka provasında vaka sayısı."""
    spec = KINDS[kind]
    return spec["mc"] + spec["tf"] + spec["code"] + spec.get("voice", 0) + spec.get("case", 0)


def usable(concepts: list[Concept], kind: str) -> list[Concept]:
    """Türün kullanabileceği kavramlar: teknikte kod izleme yok, kod turunda
    yalnızca kodlu sorular."""
    if kind in ("behavioral", "english", "case"):
        return [k for k in concepts if k.soft == kind]
    if kind == "voice":
        return [k for k in concepts if k.soft == "behavioral"]
    teknik = [k for k in concepts if not k.soft]
    if kind == "technical":
        return [k for k in teknik if not (k.trace or k.bug)]
    if kind == "code":
        return [k for k in teknik if k.code]
    return teknik


@dataclass
class Item:
    """Provanın bir maddesi; eşleştirme birden çok kavram taşıyor."""

    type: str                      # "mc", "tf", "match"
    keys: list[str]                # madde anahtarları (`item_key`), kavram başına bir
    concepts: list[str]            # kavram anahtarları
    places: list[dict]             # modül, bölüm, soru sırası (terimde boş)
    payload: dict
    # "new", "comeback" (yanlış yapılıp geri gelen, pekiştirme) ya da "repeat"
    # (havuz bitince yeniden sorulan; ekranda "tekrar eden soru").
    origin: str = "new"

    @property
    def repeat(self) -> bool:
        return self.origin == "repeat"


@dataclass
class History:
    """Önceki provalarda gösterilen maddeler, kavram kavram."""

    sessions: list[int] = field(default_factory=list)          # eskiden yeniye
    asked: dict[str, list[dict]] = field(default_factory=dict)  # kavram → kayıtlar

    @classmethod
    def from_rows(cls, rows: list[dict], sessions: list[int] | None = None) -> "History":
        import json

        gecmis = cls(sorted(set(sessions or []) | {row["session_id"] for row in rows}))
        for row in rows:
            try:
                sonuc = json.loads(row.get("result") or "{}")
            except ValueError:
                sonuc = {}
            gecmis.asked.setdefault(row["concept_key"], []).append({
                "session": row["session_id"], "type": row["item_type"],
                "key": row["item_key"], "correct": sonuc.get("correct")})
        return gecmis

    def since(self, session_id: int) -> int:
        """O oturumdan sonra kaç prova yapıldı."""
        return sum(1 for s in self.sessions if s > session_id)

    def recent(self) -> set[str]:
        son = set(self.sessions[-RECENT_SESSIONS:])
        return {k for k, kayitlar in self.asked.items() if any(x["session"] in son for x in kayitlar)}


@dataclass(frozen=True)
class PoolStats:
    total: int          # seçimdeki kavram sayısı
    unseen: int         # provada hiç sorulmamış olanlar
    per_session: int
    sessions_left: int  # tekrar gelmeden yapılabilecek prova (yaklaşık)
    capacity: int       # boş geçmişle yapılabilecek prova (açılış şartı)
    need: int = MIN_SESSIONS

    @property
    def can_start(self) -> bool:
        return self.capacity >= self.need


# Bundan büyük havuzda prova sayısı bölmeyle tahmin ediliyor (yeterince çok);
# küçükte seçici sanki provalar yapılmış gibi çalıştırılıyor (`_simulate`).
SIMULATE_UNDER = 40


def _simulate(concepts: list[Concept], history: History, kind: str, limit: int) -> int:
    """Geçmişin kopyasında, tekrar gelmeden kaç prova yapılabileceği.

    Bölme (görülmemiş ÷ 12) iyimser: ÇS'ye uygun soru ve D/Y eşi azsa (ML'de
    doğru şıklar uzun) yuvalar erken tekrara düşüyor. ML'de bölme 35
    diyordu, ilk tekrar 20. provada geldi (ölçüldü).
    """
    g = History(list(history.sessions), {k: list(v) for k, v in history.asked.items()})
    oturum = max(g.sessions, default=0)
    for n in range(limit):
        maddeler = build(concepts, [], g, kind, random.Random(f"estimate-{n}"))
        if any(m.repeat for m in maddeler if m.type != "match"):
            return n
        oturum += 1
        g.sessions.append(oturum)
        for m in maddeler:
            for kavram, anahtar in zip(m.concepts, m.keys):
                g.asked.setdefault(kavram, []).append(
                    {"session": oturum, "type": m.type, "key": anahtar, "correct": True})
    return limit


def pool_stats(concepts: list[Concept], history: History, kind: str) -> PoolStats:
    if kind == "case":
        return _case_stats(concepts, history)
    concepts = usable(concepts, kind)
    per = concepts_per_session(kind)
    gorulen = sum(1 for c in concepts if c.key in history.asked)
    gorulmemis = len(concepts) - gorulen
    kalan = gorulmemis // per
    if kalan < SIMULATE_UNDER:
        kalan = _simulate(concepts, history, kind, kalan + 1)
    kapasite = len(concepts) // per
    if kapasite < SIMULATE_UNDER:
        kapasite = kalan if not history.asked else _simulate(concepts, History(), kind, kapasite + 1)
    return PoolStats(len(concepts), gorulmemis, per, kalan, kapasite,
                     KINDS[kind].get("min_sessions", MIN_SESSIONS))


def _groups(concepts: list[Concept]) -> dict[str, list[Concept]]:
    """Vakalar: kimlik → adımlar (dosyadaki sırayla)."""
    gruplar: dict[str, list[Concept]] = {}
    for k in concepts:
        gruplar.setdefault(k.group, []).append(k)
    return gruplar


def _case_stats(concepts: list[Concept], history: History) -> PoolStats:
    """Vaka havuzu vaka sayısıyla: bir vaka adımlarından biri provada
    sorulduysa görülmüş sayılıyor."""
    gruplar = _groups(usable(concepts, "case"))
    per = KINDS["case"]["case"]
    gorulmemis = sum(1 for adimlar in gruplar.values()
                     if not any(k.key in history.asked for k in adimlar))
    return PoolStats(len(gruplar), gorulmemis, per, gorulmemis // per, len(gruplar) // per,
                     KINDS["case"]["min_sessions"])


def _cases(concepts: list[Concept], history: History, count: int,
           rng: random.Random) -> list[Item]:
    """Vaka provası: `count` vaka, her biri bütün adımlarıyla, sırayla.

    Önce hiç sorulmamış vakalar (rastgele), sonra en eski sorulan (ekranda
    "tekrar eden"). "Yanlışı 3 prova sonra geri getir" kuralı burada yok:
    adım düzeyinde bütün vakayı erken geri getiriyordu (kurul, 9 Aralık).
    """
    gruplar = _groups(usable(concepts, "case"))

    def son_sorulma(adimlar: list[Concept]) -> int:
        return max((x["session"] for k in adimlar for x in history.asked.get(k.key, ())), default=0)

    yeni = [g for g, a in gruplar.items() if not son_sorulma(a)]
    eski = [g for g, a in gruplar.items() if son_sorulma(a)]
    rng.shuffle(yeni)
    rng.shuffle(eski)
    eski.sort(key=lambda g: son_sorulma(gruplar[g]))
    maddeler = []
    secilen = (yeni + eski)[:count]
    for sira, g in enumerate(secilen, 1):
        kaynak = "new" if g in yeni else "repeat"
        for k in gruplar[g]:
            soru = numbered(prepare([k.question], rng)[0], sira, len(secilen))
            maddeler.append(Item("mc", [f"{k.key}#mc"], [k.key], [_place(k)], {"question": soru},
                                 kaynak))
    return maddeler


def _ordered(concepts: list[Concept], history: History, last_quiz: dict,
             rng: random.Random) -> list[tuple[Concept, str]]:
    """Kavramlar öncelik sırasıyla; ikinci öğe "geri gelen", "yeni" ya da
    "tekrar"."""
    yeniler: dict[tuple[str, str], list[Concept]] = {}
    geri, tekrar = [], []
    yakin = history.recent()
    for kavram in concepts:
        kayitlar = history.asked.get(kavram.key)
        if not kayitlar:
            yeniler.setdefault((kavram.chapter_id, kavram.section_id), []).append(kavram)
        elif (len(kayitlar) == 1 and kayitlar[0]["correct"] is False
              and history.since(kayitlar[0]["session"]) >= COMEBACK_AFTER):
            geri.append(kavram)
        elif kavram.key not in yakin:
            tekrar.append(kavram)
    # Bölümler: sınavı en uzun süredir görülmemiş olan önce, içinde rastgele.
    bolumler = sorted(yeniler, key=lambda b: (last_quiz.get(b, ""), rng.random()))
    for b in bolumler:
        rng.shuffle(yeniler[b])
    sira: list[tuple[Concept, str]] = []
    # Odak: yanlış yapılmış ama hükmü belirsiz bölümler. Tavsiye birikmiş
    # kanıta dayanıyor; sorular bütün bölümlere eşit dağılınca 5 provada
    # bölüm başına ~3 madde kalıyordu ve hüküm verilemiyordu (A2-2
    # simülasyonu). Bu bölümlerden önce `FOCUS_PER_SESSION` görülmemiş soru.
    for b in _focus_sections(concepts, history):
        if b in yeniler:
            alinan = yeniler[b][:FOCUS_PER_SESSION]
            yeniler[b] = yeniler[b][FOCUS_PER_SESSION:]
            sira += [(k, "new") for k in alinan]
    tur = 0
    while True:
        eklendi = False
        for b in bolumler:
            if tur < len(yeniler[b]):
                sira.append((yeniler[b][tur], "new"))
                eklendi = True
        if not eklendi:
            break
        tur += 1
    # Mülakat bankası önce (`interview_bank`): ÇS yuvaları mülakat düzeyindeki
    # sorulardan dolsun, ders sınavının soruları D/Y'ye ve bankası olmayan
    # patikalara kalsın. Sıralama kararlı: odak ve bölüm sırası korunuyor.
    sira.sort(key=lambda x: not x[0].bank)
    rng.shuffle(geri)
    tekrar.sort(key=lambda k: (max(x["session"] for x in history.asked[k.key]), rng.random()))
    return ([(k, "comeback") for k in geri[:MAX_COMEBACK]] + sira
            + [(k, "repeat") for k in tekrar])


def _focus_sections(concepts: list[Concept], history: History) -> list[tuple[str, str]]:
    """Kanıtı belirsiz bölümler (yanlış var, hüküm henüz yok), en olası zayıf önce."""
    from .interview_advice import MIN_ITEMS, WEAK_PROB, Evidence, weak_probability

    bolum_kanit: dict[tuple[str, str], list[Evidence]] = {}
    for kavram in concepts:
        for kayit in history.asked.get(kavram.key, ()):
            if kayit["correct"] is None:
                continue
            bolum_kanit.setdefault((kavram.chapter_id, kavram.section_id), []).append(Evidence(
                kavram.chapter_id, kavram.section_id, bool(kayit["correct"]),
                0.25 if kayit["type"] == "mc" else 0.5))
    odak = []
    for b, kanit in bolum_kanit.items():
        if all(e.correct for e in kanit):
            continue
        olasilik = weak_probability(kanit)
        if len(kanit) < MIN_ITEMS or FOCUS_SETTLED < olasilik <= WEAK_PROB:
            odak.append((-olasilik, b))
    odak.sort()
    return [b for _o, b in odak[:FOCUS_SECTIONS]]


def _last_type(history: History, key: str) -> str:
    kayitlar = history.asked.get(key) or []
    return kayitlar[-1]["type"] if kayitlar else ""


def _place(kavram: Concept) -> dict:
    return {"chapter": kavram.chapter_id, "section": kavram.section_id, "index": kavram.index}


def _tf_item(kavram: Concept, statement: Statement, origin: str) -> Item:
    return Item("tf", [f"{kavram.key}#tf{statement.option}"], [kavram.key], [_place(kavram)],
                {"question": kavram.question, "statement": statement.text,
                 "option": statement.option, "true": statement.true}, origin)


def build(concepts: list[Concept], terms: list[Term], history: History, kind: str,
          rng: random.Random, last_quiz: dict | None = None) -> list[Item]:
    """Bir provanın maddeleri (sırası karışık, eşleştirme sonda).

    İki geçiş: önce yalnızca yeni (ve geri gelen) kavramlar, sonra kalan
    yuvalara tekrar edenler. Yeni kavram varken tekrar gelmesin: ÇS'ye uygun
    yeni soru biterse yuva fazladan D/Y çiftiyle, D/Y eşi bulunmazsa fazladan
    ÇS ile doluyor (ML'de ÇS'ye uygun sorular 9. provada bitiyordu ve boş
    yuvaya tekrar geliyordu, ölçüldü).
    """
    spec = KINDS[kind]
    if kind == "case":
        return _cases(concepts, history, spec["case"], rng)
    concepts = usable(concepts, kind)
    sira = _ordered(concepts, history, last_quiz or {}, rng)
    secim = _Slots(history, rng)
    yeni = [(k, d) for k, d in sira if d != "repeat"]
    # Kod yuvaları önce (yalnızca kodlu sorular dolduruyor): önce "bul"
    # maddeleri (en çok `bug`), sonra öteki kodlu sorular; sonra ÇS ve D/Y.
    gecisler = ((yeni, False), (sira, False), (sira, True))
    for aday, gevsek in gecisler:
        secim.relaxed = gevsek
        secim.singles(aday, spec.get("bug", 0) - secim.bugs, lambda k: k.bug, secim.code)
    for aday, gevsek in gecisler:
        secim.relaxed = gevsek
        secim.singles(aday, spec["code"] - len(secim.code), lambda k: k.code and not k.bug,
                      secim.code)
    sesli: list[Item] = []
    for kavram, durum in (yeni + [x for x in sira if x[1] == "repeat"]):
        if len(sesli) >= spec.get("voice", 0):
            break
        sesli.append(Item("voice", [f"{kavram.key}#voice"], [kavram.key], [_place(kavram)],
                          {"question": kavram.question}, durum))
    if sesli:
        return sesli
    toplam = spec["mc"] + spec["tf"]
    for aday, gevsek in ((yeni, False), (sira, False), (sira, True)):
        if toplam == 0:
            break
        # Üçüncü geçiş: tekrar eden kavram en son hangi biçimde sorulduysa o
        # biçimde de gelebilir. Yoksa D/Y'nin kapalı olduğu yerde (`TF_OFF`)
        # havuz bitince prova boş kalıyordu (kapanış kurulu, ölçüldü).
        secim.relaxed = gevsek
        # D/Y çiftleri önce (hücre eşlemesi en zor dolan yuva), sonra ÇS.
        bos = toplam - len(secim.tf) - len(secim.mc)
        secim.pairs(aday, min(spec["tf"] // 2 - len(secim.tf) // 2, bos // 2))
        secim.singles(aday, toplam - len(secim.tf) - len(secim.mc))
        # ÇS dolmadıysa fazladan D/Y çifti; o da olmazsa ÇS denendi zaten.
        secim.pairs(aday, (toplam - len(secim.tf) - len(secim.mc)) // 2)
        if len(secim.tf) + len(secim.mc) >= toplam:
            break
    maddeler = secim.code + secim.mc + secim.tf
    rng.shuffle(maddeler)
    eslestirme = _match(terms, history, spec.get("match", 0), rng)
    return maddeler + eslestirme


class _Slots:
    """Bir provanın ÇS ve D/Y yuvalarını doldurur; kullanılan kavramı bir kez."""

    def __init__(self, history: History, rng: random.Random) -> None:
        self.history = history
        self.rng = rng
        self.used: set[str] = set()
        self.tf: list[Item] = []
        self.mc: list[Item] = []
        self.code: list[Item] = []
        self.exercises: set[str] = set()       # kod maddesi gelen alıştırmalar
        self.bug_exercises: set[str] = set()   # "bul" maddesi gelenler
        self.relaxed = False

    def _exercise_taken(self, kavram: Concept) -> bool:
        alistirma = exercise_of(kavram.key)
        if not alistirma:
            return False
        if kavram.bug:
            return alistirma in self.exercises
        return alistirma in self.bug_exercises

    @property
    def bugs(self) -> int:
        return sum(1 for m in self.code if m.concepts[0].startswith("bug:"))

    def _blocked(self, kavram: Concept, durum: str, tur: str) -> bool:
        """Kullanılmış kavram ya da alıştırma; tekrar eden kavram en son hangi
        biçimde sorulduysa o biçimde gelmez."""
        if kavram.key in self.used or self._exercise_taken(kavram):
            return True
        return (not self.relaxed and durum != "new"
                and _last_type(self.history, kavram.key) == tur)

    def pairs(self, sira: list[tuple[Concept, str]], count: int) -> None:
        """`count` D/Y çifti: doğru önerme + aynı hücreden yanlış önerme."""
        if count <= 0:
            return
        yanlislar: dict[tuple, list[tuple[Concept, Statement, str]]] = {}
        for kavram, durum in sira:
            if self._blocked(kavram, durum, "tf"):
                continue
            hucreler = set()
            for st in kavram.false_statements:
                if st.cell not in hucreler:
                    hucreler.add(st.cell)
                    yanlislar.setdefault(st.cell, []).append((kavram, st, durum))
        eklenen = 0
        for kavram, durum in sira:
            if eklenen >= count:
                break
            dogru = kavram.true_statement
            if dogru is None or self._blocked(kavram, durum, "tf"):
                continue
            # Hücre içinde de uzunluk farkı kalıyor (dilim ~%25 geniş): yanlış
            # önerme yakın uzunlukta ve çiftlerin birinde uzun, ötekinde kısa
            # seçiliyor ki "uzun olan doğrudur" kuralı tutmasın (Ö1-1 ölçümü).
            uzun = len(self.tf) // 2 % 2 == 0
            pay = max(PAIR_SLACK_CHARS, PAIR_SLACK * len(dogru.text))
            adaylar = [(d, y, d2) for d, y, d2 in yanlislar.get(dogru.cell, ())
                       if d.key != kavram.key and d.key not in self.used
                       and abs(len(y.text) - len(dogru.text)) <= pay]
            uygun = next((a for a in adaylar if (len(a[1].text) >= len(dogru.text)) == uzun), None)
            secilen = uygun or (adaylar[0] if adaylar else None)
            if secilen is None:
                continue
            diger, yanlis, durum2 = secilen
            self.tf.append(_tf_item(kavram, dogru, durum))
            self.tf.append(_tf_item(diger, yanlis, durum2))
            self.used.update((kavram.key, diger.key))
            eklenen += 1

    def singles(self, sira: list[tuple[Concept, str]], count: int, want=None,
                into: list[Item] | None = None) -> None:
        """`count` ÇS maddesi (doğru şıkkı belirgin uzun olmayan sorulardan).

        `want` verilirse yalnızca ona uyan kavramlar; maddeler `into`'ya
        (varsayılan ÇS yuvaları). ÇS yuvasına kod izleme gelmiyor: o kod turunun.
        """
        hedef = self.mc if into is None else into
        uygun = want or (lambda k: not (k.trace or k.bug))
        eklenen = 0
        for kavram, durum in sira:
            if eklenen >= count:
                break
            if not kavram.mc_ok or not uygun(kavram) or self._blocked(kavram, durum, "mc"):
                continue
            self.used.add(kavram.key)
            if exercise_of(kavram.key):
                self.exercises.add(exercise_of(kavram.key))
                if kavram.bug:
                    self.bug_exercises.add(exercise_of(kavram.key))
            soru = prepare([kavram.question], self.rng)[0]
            hedef.append(Item("mc", [f"{kavram.key}#mc"], [kavram.key], [_place(kavram)],
                              {"question": soru}, durum))
            eklenen += 1


def _match(terms: list[Term], history: History, count: int, rng: random.Random) -> list[Item]:
    """Terim eşleştirmesi: `MATCH_TERMS` terim, fazladan tanımlarla."""
    if not count or len(terms) < MATCH_TERMS + 1:
        return []
    yeni = [t for t in terms if t.key not in history.asked]
    eski = sorted((t for t in terms if t.key in history.asked),
                  key=lambda t: max(x["session"] for x in history.asked[t.key]))
    rng.shuffle(yeni)
    secilen = (yeni + eski)[:MATCH_TERMS]
    secilen_ids = {t.id for t in secilen}
    gruplar = {t.group for t in secilen}
    celdirici = [t for t in terms if t.id not in secilen_ids]
    rng.shuffle(celdirici)
    celdirici.sort(key=lambda t: t.group not in gruplar)  # önce aynı gruptan
    tanimlar = []
    for t in secilen + celdirici:
        if t.definition not in [d["text"] for d in tanimlar]:
            tanimlar.append({"term": t.id if t.id in secilen_ids else "", "text": t.definition})
        if len(tanimlar) >= MATCH_DEFINITIONS:
            break
    rng.shuffle(tanimlar)
    return [Item("match", [f"{t.key}#match" for t in secilen], [t.key for t in secilen],
                 [{} for _ in secilen],
                 {"terms": [{"id": t.id, "title": t.title} for t in secilen],
                  "definitions": tanimlar},
                 origin="repeat" if any(t.key in history.asked for t in secilen) else "new")]
