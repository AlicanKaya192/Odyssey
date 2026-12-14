"""Derslerdeki canlı şemaların adımlarını üretir ve denetler.

Canlı şema, ders metninde kodu satır satır oynatan kutudur
(`app/core/live_diagram.py` çizer). Her şema bölümün klasöründe
`canli/<ad>.json` dosyasıdır. Yazar dosyaya kodu (`code`) ve her adımın
açıklamasını (`notes`) yazar; adımların kendisini (`steps`: hangi satır,
değişkenler, çıktı) bu araç kodu **gerçekten çalıştırarak** çıkarır. Değerler
elle yazılmadığı için yanlış olamaz ve her seferinde aynı çıkar.

    python tools/live_diagrams.py              # adımları yeniden yaz
    python tools/live_diagrams.py --check      # yalnızca denetle (değiştirmez)
    python tools/live_diagrams.py --show <yol> # adımları listele (not yazarken)
    python tools/live_diagrams.py --only content/06-zaman-serileri   # yalnız bir klasör

Kod yazarın kendi örneğidir, içerik deposundan gelir; dışarıdan kod
çalıştırılmaz.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import re
import socket
import sys
import tempfile
import threading
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"
SOURCE_NAME = "<canli>"
LANGUAGES = ("tr", "en")
# Uzun bir şema okuyanı yorar; bu sınırı aşan örnek kısaltılmalı.
MAX_STEPS = 80
# Hazırlık (önceki bloklardaki tanımlar) kısa kalmalı.
MAX_SETUP_LINES = 50
# Deneme satırları (dersin kodundan sonra, fonksiyonu çağırmak için) kısa kalmalı.
MAX_EXTRA_LINES = 6
REPR_CHARS = 60


# Kutu kutu gösterilecek en çok eleman; fazlası "…" ile kısalır.
MAX_ITEMS = 12
MAX_LONG_ITEMS = 3     # elemanı uzun olan listede gösterilen kutu
LONG_ITEM = 30         # bundan uzun eleman metni "uzun" sayılır
# Tabloda (DataFrame) gösterilecek en çok satır ve sütun.
MAX_ROWS, MAX_COLS = 6, 6
MAX_TEXT_COLS = 5      # metinli tablo (kayıt, DataFrame) panele sığsın


_ADDRESS = re.compile(r" (?:at|@) 0x[0-9a-fA-F]+")


def _short(metin: str) -> str:
    # Bellek adresi her çalıştırmada değişir (`<sqlite3.Connection object at 0x...>`,
    # `functools.partial(<function f at 0x...>)`); şema aynı kalsın diye atılır.
    metin = _ADDRESS.sub("", " ".join(metin.split()))
    return metin if len(metin) <= REPR_CHARS else metin[: REPR_CHARS - 1] + "…"


def _safe_repr(value) -> str:
    """`repr`; hata verirse sınıf adı. Yarım kurulmuş bir nesnenin `repr`'i
    (`__init__` bitmeden henüz olmayan bir alana bakan) aracı düşürüyordu."""
    try:
        return repr(value)
    except Exception:  # noqa: BLE001 - yazarın sınıfının repr'i her şeyi yapabilir
        return f"{type(value).__name__}(…)"


def _ref(value, refs: dict) -> int:
    """Değişebilir bir kabın numarası; iki ad aynı nesneyi gösteriyorsa aynı numara.

    Numaralar her adımda (her anlık görüntüde) baştan verilir: aynı anda canlı
    nesnelerin kimliği (`id`) karışamaz. Bütün çalıştırma boyunca tek sayaç
    tutulunca silinen bir listenin kimliği yeni bir listeye verilebiliyor ve
    numaralar çalıştırmadan çalıştırmaya değişiyordu. Nesneleri canlı tutmak
    da çözüm değil: referans sayısını ve `del`'i anlatan dersleri bozuyor.
    """
    return refs.setdefault(id(value), len(refs) + 1)


def _installed(tur: type) -> bool:
    """Tür kurulu bir kütüphaneden mi (dersin kendi ya da yerel modülü değil)."""
    dosya = getattr(sys.modules.get(tur.__module__), "__file__", None) or ""
    return "site-packages" in dosya or "dist-packages" in dosya


def _plain_object(value) -> bool:
    """Kendi sınıfımızın nesnesi mi: `repr`'i bellek adresi taşıyor (`<... at 0x...>`).

    Adres her çalıştırmada değişir; şema hem tutarsız olur hem de bir şey
    anlatmaz. Böyle nesneler sınıf adı ve alanlarıyla gösterilir.
    """
    return " object at 0x" in object.__repr__(value) and type(value).__repr__ is object.__repr__


def _set_text(value) -> str:
    """Küme sıralı yazılır: Python metin kümelerini her çalıştırmada başka
    sırayla gösteriyor (hash tohumu); şema her seferinde aynı çıkmalı."""
    ac, kapa = ("frozenset({", "})") if isinstance(value, frozenset) else ("{", "}")
    if not value:
        return "set()" if isinstance(value, set) else "frozenset()"
    return ac + ", ".join(sorted(_text(v) for v in value)) + kapa


def _dict_items(value: dict) -> list[str]:
    """Sözlüğün çiftleri. Anahtarlar kümeyse (`frozenset`) sıra her çalıştırmada
    değişebiliyor (genelde bir kümeyi gezerek doluyor); o zaman sıralı."""
    ciftler = [f"{_text(k)}: {_text(v)}" for k, v in value.items()]
    if any(isinstance(k, (set, frozenset)) for k in value):
        ciftler.sort()
    return ciftler


def _text(value) -> str:
    """Bir elemanın kısa metni; kendi sınıfımızın nesnesi yalnızca sınıf adıyla."""
    if _plain_object(value):
        return type(value).__name__
    if type(value).__module__.split(".")[0] == "numpy" and getattr(value, "ndim", None) == 0:
        return _short(str(value))   # liste içindeki numpy sayısı: `np.float64(0.8)` yerine `0.8`
    if isinstance(value, io.IOBase):
        # Açık dosya: kodlama adı işletim sistemine göre değişiyor (cp1252 / UTF-8).
        return f"{type(value).__name__}('{pathlib.PurePath(str(getattr(value, 'name', ''))).as_posix()}')"
    if isinstance(value, pathlib.PurePath):
        # `WindowsPath('a\\b')` / `PosixPath('a/b')` yerine her yerde aynı.
        return _short(f"Path('{value.as_posix()}')")
    if isinstance(value, (set, frozenset)):
        return _short(_set_text(value))
    # Yalnızca düz kaplar; `Counter`, `namedtuple` gibi türetilmişler kendi
    # gösterimini korur.
    if type(value) is dict:
        return _short("{" + ", ".join(_dict_items(value)) + "}")
    if type(value) in (list, tuple):
        ic = ", ".join(_text(v) for v in value)
        return _short(f"[{ic}]" if isinstance(value, list) else f"({ic}{',' if len(value) == 1 else ''})")
    return _short(_safe_repr(value))


def _items(values) -> list[str]:
    """Liste ve demet kutuları. Kesilen (MAX_ITEMS'tan uzun) bir listenin
    elemanları da uzunsa daha az kutu; kısa listede odak her elemana gidebilmeli."""
    hepsi = list(values)
    elemanlar = [_text(item) for item in hepsi[:MAX_ITEMS]]
    uzun = len(hepsi) > MAX_ITEMS and any(len(e) > LONG_ITEM for e in elemanlar)
    sinir = MAX_LONG_ITEMS if uzun else MAX_ITEMS
    return elemanlar[:sinir] + (["…"] if len(hepsi) > sinir else [])


def _cell(value) -> str:
    return _short(repr(value) if isinstance(value, str) else _text(value))


def _records_table(value) -> dict | None:
    """Kayıt yığını küçük bir tablo olur: aynı anahtarlı sözlüklerden oluşan
    liste (`rows[0]['tenure']`), sözlük sözlüğü ya da eşit uzunlukta satırlardan
    oluşan uzun liste. Kutu kutu gösterilince her kayıt iki satırlık kesik bir
    metne dönüşüyor ve değişken panelini dolduruyordu."""
    if isinstance(value, (list, tuple)):
        satirlar, index = list(value), [str(i) for i in range(min(len(value), MAX_ROWS))]
    elif isinstance(value, dict):
        satirlar, index = list(value.values()), [_short(str(k)) for k in list(value)[:MAX_ROWS]]
    else:
        return None
    if len(satirlar) < 2:
        return None
    # Kısa kayıt listesi bütünüyle görünür (odak her satıra gidebilmeli);
    # uzun olanın ilk MAX_ROWS satırı.
    sinir = len(satirlar) if len(satirlar) <= MAX_ITEMS else MAX_ROWS
    index = index if sinir == MAX_ROWS else [str(i) for i in range(sinir)] if isinstance(value, (list, tuple)) \
        else [_short(str(k)) for k in list(value)[:sinir]]
    if all(isinstance(s, dict) for s in satirlar):
        anahtarlar = list(satirlar[0])
        if not anahtarlar or any(list(s) != anahtarlar for s in satirlar):
            return None
        sutunlar = anahtarlar[:MAX_TEXT_COLS]
        rows = [[_cell(s[a]) for a in sutunlar] for s in satirlar[:sinir]]
        cols, genislik = [_short(str(a)) for a in sutunlar], len(anahtarlar)
    elif isinstance(value, (list, tuple)) and all(isinstance(s, (list, tuple)) for s in satirlar):
        genislik = len(satirlar[0])
        uzun = len(satirlar) > MAX_ITEMS or any(len(_text(s)) > LONG_ITEM for s in satirlar[:MAX_ITEMS])
        if genislik < 2 or not uzun or any(len(s) != genislik for s in satirlar):
            return None
        rows = [[_cell(v) for v in s[:MAX_COLS]] for s in satirlar[:sinir]]
        cols = []
    else:
        return None
    return {"name": f"{type(value).__name__} {len(satirlar)}×{genislik}", "cols": cols, "index": index,
            "rows": rows, "more": len(satirlar) > sinir,
            "wide": genislik > (MAX_TEXT_COLS if cols else MAX_COLS)}


def _tensor_value(value, ad: str) -> dict:
    """torch tensörü: sayı, kutular ya da tablo; adında şekli. `repr`'i
    `tensor([[ 0.2660, ...` diye kesiliyor ve şekli göstermiyordu."""
    t = value.detach().cpu()
    sayi = (lambda v: f"{v:.4g}") if t.is_floating_point() else str
    sekil = "×".join(str(n) for n in t.shape)
    if t.dim() == 0:
        return {"r": sayi(t.item()), "t": ad}
    if t.dim() == 1:
        degerler = t[:MAX_ITEMS].tolist()
        return {"r": _short(repr(value)), "t": ad, "items": [sayi(v) for v in degerler]
                + (["…"] if t.shape[0] > MAX_ITEMS else [])}
    duz = t.reshape(-1, t.shape[-1])
    parca = duz[:MAX_ROWS, :MAX_COLS].tolist()
    return {"r": _short(repr(value)), "t": ad, "table": {
        "name": f"tensor {sekil}", "cols": [], "index": [],
        "rows": [[sayi(v) for v in satir] for satir in parca],
        "more": duz.shape[0] > MAX_ROWS, "wide": duz.shape[1] > MAX_COLS}}


def _library_value(value) -> dict | None:
    """pandas ve numpy değerleri: tek satırlık metin yerine tablo ya da kutular.

    Bunların `repr`'i çok satırlı; tek satıra sığdırılınca okunmuyordu.
    Kütüphane içe aktarılmıyor, türün adına bakılıyor.
    """
    modul, ad = type(value).__module__.split(".")[0], type(value).__name__
    if modul == "pandas" and ad == "DataFrame":
        satir, sutun = value.shape
        parca = value.iloc[:MAX_ROWS, :MAX_TEXT_COLS]
        return {"r": f"DataFrame {satir}×{sutun}", "t": ad, "table": {
            "cols": [_short(str(c)) for c in parca.columns],
            "index": [_short(str(i)) for i in parca.index],
            "rows": [[_short(repr(v) if isinstance(v, str) else str(v)) for v in row] for row in parca.itertuples(index=False)],
            "more": satir > MAX_ROWS, "wide": sutun > MAX_TEXT_COLS}}
    if modul == "pandas" and ad == "Series":
        etiketler = [f"{_short(str(i))}: {_short(str(v))}" for i, v in list(value.items())[:MAX_ITEMS]]
        return {"r": f"Series ({len(value)})", "t": ad,
                "items": etiketler + (["…"] if len(value) > MAX_ITEMS else [])}
    if modul == "torch" and ad in ("Tensor", "Parameter"):
        try:
            return _tensor_value(value, ad)
        except Exception:  # noqa: BLE001 - `torch.export`'un sahte (sembolik) tensörü sayıya çevrilemiyor
            return {"r": _safe_repr(value), "t": ad}
    if modul == "numpy" and getattr(value, "ndim", None) == 0:
        # numpy sayısı: `np.float64(5.0)` yerine `5.0`.
        return {"r": _short(str(value)), "t": ad}
    if modul == "numpy" and ad == "ndarray":
        if value.ndim == 1:
            return {"r": _short(repr(value)), "t": ad, "items": [_short(str(v)) for v in value[:MAX_ITEMS]]
                    + (["…"] if value.size > MAX_ITEMS else [])}
        if value.ndim == 2:
            parca = value[:MAX_ROWS, :MAX_COLS]
            return {"r": f"array {value.shape[0]}×{value.shape[1]}", "t": ad, "table": {
                "cols": [], "index": [],
                "rows": [[_short(str(v)) for v in row] for row in parca],
                "more": value.shape[0] > MAX_ROWS, "wide": value.shape[1] > MAX_COLS}}
    return None


def _value(value, refs: dict[int, int]) -> dict:
    """Bir değerin şemada gösterilecek hâli: metin, tür, elemanlar, kimlik."""
    if isinstance(value, type):
        return {"r": value.__name__, "t": "class"}
    if callable(value) and hasattr(value, "__name__") and not hasattr(value, "shape"):
        return {"r": value.__name__, "t": "function"}
    kutuphane = _library_value(value)
    if kutuphane is not None:
        return kutuphane
    if _plain_object(value):
        # Kurulu kütüphane nesnesinin alanları (torch kancasının sayaç `id`'si
        # gibi) çalıştırmadan çalıştırmaya değişebiliyor; açılmaz.
        alanlar = {} if _installed(type(value)) else getattr(value, "__dict__", {})
        sonuc = {"r": type(value).__name__, "t": type(value).__name__,
                 "items": [f"{ad}: {_text(v)}" for ad, v in list(alanlar.items())[:MAX_ITEMS]]}
        sonuc["ref"] = _ref(value, refs)
        return sonuc
    sonuc = {"r": _text(value), "t": type(value).__name__}
    tablo = _records_table(value)
    if tablo is not None:
        sonuc["table"] = tablo
    elif isinstance(value, (list, tuple)):
        sonuc["items"] = _items(value)
    elif isinstance(value, (set, frozenset)):
        sonuc["items"] = sorted(_text(v) for v in value)[:MAX_ITEMS] + (["…"] if len(value) > MAX_ITEMS else [])
    elif isinstance(value, dict) and type(value) is not dict and _installed(type(value)):
        # `load_digits()` gibi kütüphane sözlükleri: değerler dev diziler, yalnız anahtarlar.
        sonuc["r"] = type(value).__name__
        sonuc["items"] = [_short(str(k)) for k in list(value)[:MAX_ITEMS]]
    elif isinstance(value, dict):
        sonuc["items"] = _dict_items(value)[:MAX_ITEMS]
        if len(value) > MAX_ITEMS:
            sonuc["items"].append("…")
    # Değişebilir kaplar kimlik alır: iki ad aynı listeyi gösteriyorsa
    # şema bunu aynı numarayla belli eder.
    if isinstance(value, (list, dict, set)):
        sonuc["ref"] = _ref(value, refs)
    return sonuc


def _frame_vars(names: dict, refs: dict[int, int]) -> dict:
    return {
        ad: _value(deger, refs)
        for ad, deger in names.items()
        if not ad.startswith(("__", ".")) and type(deger).__name__ != "module"
    }


# İzlenmeyen iç çerçeveler: üreteç ifadesi ve `lambda` satırın bir parçası;
# içlerine girmek aynı satır için onlarca adım ve bellek adresi taşıyan
# (`.0=<list_iterator at 0x...>`) değişken üretiyordu.
# Python 3.14'te anotasyonlar `__annotate__` adlı gizli bir fonksiyonla
# hesaplanıyor; o da şemanın parçası değil.
INNER_FRAMES = {"<genexpr>", "<lambda>", "<listcomp>", "<dictcomp>", "<setcomp>", "__annotate__"}


def _skipped(code) -> bool:
    """Ayrı adım sayılmayan çerçeve: iç ifadeler ve sınıf gövdesi.

    Sınıf gövdesi satır satır izlenince alanlar (`title = FieldInfo(...)`)
    yanıltıcı değişkenler gibi görünüyor ve sonunda anlamsız bir "return None"
    adımı çıkıyordu; sınıf tanımı tek adımdır. Sınıf gövdesinin kodu
    fonksiyon değildir (CO_OPTIMIZED bayrağı yok) ve modül de değildir.
    """
    if code.co_filename != SOURCE_NAME or code.co_name in INNER_FRAMES:
        return True
    return code.co_name != "<module>" and not code.co_flags & 0x1


def statement_lines(code: str) -> dict[int, int]:
    """Her satırın ait olduğu komutun ilk satırı.

    Birden çok satıra yazılmış bir çağrı ya da sözlük (`Pipeline([...])`)
    Python'da satır satır olay üretiyor; şemada bir komut bir adımdır ve
    işaret komutun ilk satırında durur. Bileşik komutta (`for`, `if`, `def`)
    yalnızca başlık satırları başlığa bağlanır, gövde kendi komutlarıdır.
    """
    import ast

    harita: dict[int, tuple[int, int]] = {}   # satır -> (komutun boyu, ilk satır)
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, ast.stmt):
            continue
        govde = getattr(node, "body", None)
        if isinstance(govde, list) and govde and isinstance(govde[0], ast.stmt):
            son = govde[0].lineno - 1
        else:
            son = node.end_lineno or node.lineno
        son = max(son, node.lineno)
        # Dekoratör (`@dataclass`) tanımın parçası: tanımla aynı adım.
        bas = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
        for satir in range(bas, son + 1):
            boy = son - bas
            if satir not in harita or boy < harita[satir][0]:
                harita[satir] = (boy, bas)
    return {satir: ilk for satir, (_, ilk) in harita.items()}


def trace(code: str, setup: str = "", paths: list[Path] | None = None,
          fold: int | None = None) -> tuple[list[dict], list[dict]]:
    """Kodu çalıştırıp (başlangıç çerçeveleri, adımlar) döndürür.

    Python bir satırı çalıştırmadan **önce** haber veriyor. Şemada ise bir
    adım "bu satır çalıştı, sonuç bu" demeli. Bu yüzden her olayın durumu bir
    sonraki olaydan (son adımda programın bitişinden) alınıyor.

    `setup` (hazırlık): dersin önceki bloklarında tanımlanan adlar. Ders kodu
    çoğu zaman parça parça yazılıyor (`df`, `X_train` önceki blokta); hazırlık
    izlenmeden ve çıktısı gösterilmeden önce çalışır, oynatılan yalnızca
    dersin bloğudur. Başlangıç çerçevesi hazırlığın bıraktığı adlardır.
    """
    # `dont_inherit`: bu dosyadaki `from __future__ import annotations` oynatılan
    # koda bulaşmasın; yoksa anotasyonlar metin kalıyordu (`'float'`).
    derlenmis = compile(code, SOURCE_NAME, "exec", dont_inherit=True)
    # Kod gerçek bir `__main__` modülünde çalışır: `pickle` ve
    # `patch("__main__.x")` sınıfları ve adları orada arıyor.
    modul = types.ModuleType("__main__")
    namespace: dict = modul.__dict__
    # Her çalıştırma boş bir geçici klasörde: dosya okuyan/yazan dersler
    # (`open`, csv, parquet, sqlite) hazırlıkta küçük bir dosya kurabilir,
    # gerçek dosyalara dokunulmaz ve sonuç her seferinde aynı çıkar.
    # Dersin yerel modülleri (`llm_client`, `retrieval`): alıştırma klasöründe
    # duruyor; yalnızca bu çalıştırma boyunca içe aktarılabilir.
    yollar = [str(y) for y in (paths or [])]
    sys.path[:0] = yollar
    onceki_moduller = set(sys.modules)
    asil_main, asil_klasor = sys.modules.get("__main__"), os.getcwd()
    # `os.environ` değişikliği bir sonraki çalıştırmaya (EN, denetim) sızmasın.
    asil_ortam = dict(os.environ)
    # Çizim kodu (`plt.show()`) hiçbir zaman pencere açmasın.
    os.environ["MPLBACKEND"] = "Agg"
    asil_ag = socket.getaddrinfo, socket.socket.connect, socket.create_connection
    sys.modules["__main__"] = modul
    # Dışarıya ağ kapalı: şemalar CI'da da çalıştırılıyor; hiçbiri dışarıya
    # istek atamaz. Bilgisayarın kendi içi (127.0.0.1) açık: asyncio olay
    # döngüsü Windows'ta kendi kendine böyle bir bağlantı kuruyor.
    socket.getaddrinfo = _guard(asil_ag[0], lambda a: a[0] if a else None)
    socket.create_connection = _guard(asil_ag[2], lambda a: a[0][0] if a else None)
    socket.socket.connect = _guard(asil_ag[1], lambda a: a[1][0] if len(a) > 1 and isinstance(a[1], tuple) else "?")
    # Bloğun açık bıraktığı bir dosya (`pq.ParquetFile`) Windows'ta klasörün
    # silinmesini engelliyor; silinemeyen geçici klasör hata sayılmaz.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as klasor:
        os.chdir(klasor)
        try:
            return _trace_in(derlenmis, code, setup, namespace, fold)
        finally:
            os.chdir(asil_klasor)
            os.environ.clear()
            os.environ.update(asil_ortam)
            sys.modules["__main__"] = asil_main
            for yol in yollar:
                sys.path.remove(yol)
            # Yerel modüller bir sonraki şemaya taşınmasın.
            for ad in set(sys.modules) - onceki_moduller:
                dosya = getattr(sys.modules[ad], "__file__", None) or ""
                if any(dosya.startswith(y) for y in yollar):
                    del sys.modules[ad]
            socket.getaddrinfo, socket.socket.connect, socket.create_connection = asil_ag


_LOOPBACK = {None, "localhost", "127.0.0.1", "::1", ""}


def _guard(asil, host_of):
    """Yalnızca bilgisayarın kendi içine izin veren sarmalayıcı."""
    def kapi(*args, **kwargs):
        if host_of(args) not in _LOOPBACK:
            raise OSError("canlı şema ağa çıkamaz")
        return asil(*args, **kwargs)
    return kapi


def _trace_in(derlenmis, code: str, setup: str, namespace: dict,
              fold: int | None = None) -> tuple[list[dict], list[dict]]:
    out = io.StringIO()
    olaylar: list[dict] = []
    sonralar: list[dict] = []          # her adımın sonundaki durum
    # Katlama (`fold`): aynı satır N kez gösterildikten sonra kalan turlar
    # atlanır; 2000 turluk döngü ya da 2000 kez çağrılan fonksiyon şemaya
    # sığar. Atlanan adım sayısı bir sonraki gösterilen adıma yazılır.
    gorulen: dict = {}
    atla = {"n": 0, "acik": False, "cagri": None}   # cagri: dönüşü gösterilen program satırı
    if setup:
        with contextlib.redirect_stdout(io.StringIO()):
            exec(compile(setup, "<hazirlik>", "exec", dont_inherit=True), namespace)
    baslangic = [{"func": "", "vars": _frame_vars(namespace, {})}] if setup else []
    komut = statement_lines(code)

    def anlik(frame) -> dict:
        ilk = frame
        numaralar: dict[int, int] = {}   # bu görüntünün kap numaraları
        cerceveler = []
        while frame is not None:
            if not _skipped(frame.f_code):
                ad = frame.f_code.co_name
                # Program düzeyinde `f_globals`: liste kavraması Python 3.12'den
                # beri satır içinde çalışıyor ve o sırada `f_locals` yalnızca
                # kavramanın değişkenini gösteriyordu, öteki adlar kayboluyordu.
                adlar = frame.f_globals if ad == "<module>" else frame.f_locals
                cerceveler.append({
                    "func": "" if ad == "<module>" else ad,
                    "vars": _frame_vars(adlar, numaralar),
                })
            frame = frame.f_back
        cerceveler.reverse()
        # Başka iş parçacığında çalışan fonksiyonun (TestClient isteği) altında
        # programın kendisi yok; programın adları yine en dışta görünsün.
        if (not cerceveler or cerceveler[0]["func"]) and ilk.f_globals is namespace:
            cerceveler.insert(0, {"func": "", "vars": _frame_vars(namespace, numaralar)})
        return {"stack": cerceveler, "out": out.getvalue()}

    def yerel(frame, olay, arg):
        if olay == "line" and frame.f_lineno >= 1:
            # Aynı çerçevede aynı satır arka arkaya: liste kavraması
            # (`[a for a in areas]`) Python 3.12'den beri satır içinde
            # çalışıyor ve her tur yeni bir olay üretiyordu. Tek adım sayılır;
            # adımın sonucu kavrama bitince alınır.
            # Çok satırlı bir komutun ara satırları da aynı adım: satır,
            # komutun ilk satırına çevrilir.
            satir = komut.get(frame.f_lineno, frame.f_lineno)
            # Dönüşü gösterilen çağrıdan sonra aynı satıra geri gelmek (liste
            # kavrama sürüyor) yeni bir adım değil.
            if atla["cagri"] is not None and atla["cagri"][1] == id(frame):
                if atla["cagri"][0] == satir:
                    if atla["n"]:          # atlama sürüyorsa bu da atlanan bir adım
                        atla["n"] += 1
                    return yerel
                atla["cagri"] = None
            onceki = olaylar[-1] if olaylar else None
            if (onceki is not None and "kind" not in onceki
                    and onceki["line"] == satir and onceki["_f"] == id(frame)):
                # Katlanmış bir satırın tekrarı da atlanan adım sayılır;
                # yoksa "önceki N adım geçildi" eksik çıkıyordu.
                if fold and gorulen.get((frame.f_code, satir), 0) >= fold:
                    atla["n"] += 1
                return yerel
            kaydet(frame, {"line": satir, "_f": id(frame)}, (frame.f_code, satir))
        elif olay == "return" and frame.f_code.co_name != "<module>":
            # Çağıran satır gösterildiyse dönüş de gösterilir (özyinelemenin
            # en dıştaki dönüşü, sonuç ve sondaki çıktı kaybolmasın); çağıran
            # satır katlandıysa dönüş de katlanır.
            cagiran = frame.f_back
            cagri = (komut.get(cagiran.f_lineno, cagiran.f_lineno), id(cagiran)) if cagiran is not None else None
            goster = (cagri is not None and cagiran.f_code.co_name == "<module>" and fold
                      and atla["cagri"] != cagri
                      and gorulen.get((cagiran.f_code, cagri[0]), 0) <= fold)
            if goster:
                atla["cagri"] = cagri
            kaydet(frame, {"line": komut.get(frame.f_lineno, frame.f_lineno), "kind": "return",
                           "value": _value(arg, {})["r"]}, (frame.f_code, "return"), zorla=bool(goster))
        return yerel

    def kaydet(frame, olay: dict, anahtar, zorla: bool = False) -> None:
        # Bir önceki adım sonucunu bu olaydan alır (Python satırı çalıştırmadan
        # önce haber veriyor); atlanan ilk olay da öncekinin sonucunu kapatır.
        if atla["acik"]:
            sonralar.append(anlik(frame))
            atla["acik"] = False
        if fold and anahtar is not None:
            gorulen[anahtar] = gorulen.get(anahtar, 0) + 1
            if gorulen[anahtar] > fold and not zorla:
                atla["n"] += 1
                return
        if atla["n"]:
            olay["skipped"], atla["n"] = atla["n"], 0
        olaylar.append(olay)
        atla["acik"] = True

    def genel(frame, olay, arg):
        return None if _skipped(frame.f_code) else yerel

    # Bütün iş parçacıkları izlenir: FastAPI'nin `TestClient`'ı istek
    # fonksiyonunu başka bir iş parçacığında çalıştırıyor, içi görünmüyordu.
    with contextlib.redirect_stdout(out):
        threading.settrace_all_threads(genel)
        try:
            exec(derlenmis, namespace)
        finally:
            threading.settrace_all_threads(None)

    bitis = {"stack": [{"func": "", "vars": _frame_vars(namespace, {})}],
             "out": out.getvalue()}
    if atla["acik"]:
        sonralar.append(bitis)
    adimlar = [{**{k: v for k, v in olay.items() if k != "_f"}, **durum}
               for olay, durum in zip(olaylar, sonralar)]
    return baslangic, adimlar


def _localized(value) -> set[str]:
    if not isinstance(value, dict):
        return set()
    return {lang for lang in LANGUAGES if str(value.get(lang) or "").strip()}


def _vars_after(step: dict) -> dict:
    """Adımdan sonra görünen değişkenler: en içteki çerçeve önce."""
    gorunen: dict = {}
    for cerceve in step["stack"]:
        gorunen.update(cerceve["vars"])
    return gorunen


def answer(ask: dict, step: dict):
    """Tahmin sorusunun doğru cevabı.

    `value`: adımdan sonra değişkenin değeri (`repr` metni).
    `line`: bu adımda çalışan satırın numarası ("şimdi hangi satır?").
    `out`: bu adımda ekrana yazılan son satır ("ekrana ne yazar?").
    """
    if ask.get("type") == "line":
        return step["line"]
    if ask.get("type") == "out":
        satirlar = step["out"].rstrip("\n").split("\n")
        return satirlar[-1] if step["out"] else None
    deger = _vars_after(step).get(ask.get("var", ""))
    return None if deger is None else deger["r"]


def code_for(data: dict, language: str) -> list[str]:
    """Şemanın kodu: tek liste ya da dile göre (yorumları dile göre değişen kod)."""
    kod = data["code"]
    return (kod.get(language) or kod["tr"]) if isinstance(kod, dict) else kod


def lesson_problems(path: Path, data: dict) -> list[str]:
    """Şemanın kodu dersin kendi kod bloklarından biri mi (iki dilde de).

    Okuyan az önce okuduğu kodu oynatabilmeli; ders değişip şema eski
    kalırsa bu denetim yakalıyor.
    """
    sorunlar = []
    for lang in LANGUAGES:
        blok = "```python\n" + "\n".join(code_for(data, lang)) + "\n```"
        ders = path.parent.parent / f"lesson.{lang}.md"
        if not ders.exists() or blok not in ders.read_text(encoding="utf-8"):
            sorunlar.append(f"kod lesson.{lang}.md içindeki bir kod bloğuyla aynı değil")
        elif f"<!-- canli: {path.stem} -->" not in ders.read_text(encoding="utf-8"):
            sorunlar.append(f"lesson.{lang}.md içinde `<!-- canli: {path.stem} -->` işareti yok")
    return sorunlar


def setup_for(data: dict) -> str:
    return "\n".join(data.get("setup", []))


def played_code(data: dict, language: str) -> list[str]:
    """Oynatılan kod: dersin bloğu ve altında deneme satırları (`extra`).

    Ders bloğu çoğu zaman yalnızca bir fonksiyon tanımlıyor ve çağırmıyor
    (`def merge_sort(...)`, `@app.get(...)`); izlenecek bir şey kalmıyordu.
    Deneme satırları fonksiyonu çağırır; şemada soluk ve "denemek için
    eklendi" diye ayrı görünür, ders metninde yoktur.
    """
    return code_for(data, language) + data.get("extra", [])


def module_paths(data: dict) -> list[Path]:
    """Şemanın içe aktarabileceği yerel modül klasörleri (`paths`, içerik altında)."""
    return [(CONTENT / yol).resolve() for yol in data.get("paths", [])]


def run(data: dict, language: str) -> tuple[list[dict], list[dict]]:
    return trace("\n".join(played_code(data, language)), setup_for(data), module_paths(data),
                 data.get("fold"))


def problems(data: dict, steps: list[dict], language: str = "tr") -> list[str]:
    """Notların adımlarla tuttuğunu denetler; sorun listesi."""
    sorunlar = []
    if len(data.get("setup", [])) > MAX_SETUP_LINES:
        sorunlar.append(f"hazırlık {len(data['setup'])} satır; en çok {MAX_SETUP_LINES}")
    for yol in module_paths(data):
        if not yol.is_dir() or CONTENT.resolve() not in yol.parents:
            sorunlar.append(f"modül klasörü içerikte yok: {yol}")
    if len(data.get("extra", [])) > MAX_EXTRA_LINES:
        sorunlar.append(f"deneme satırı {len(data['extra'])}; en çok {MAX_EXTRA_LINES}")
    notes = data.get("notes", [])
    katla = data.get("fold")
    if katla is not None and not (isinstance(katla, int) and 1 <= katla <= 10):
        sorunlar.append("`fold` 1 ile 10 arasında bir tam sayı olmalı")
    if len(steps) > MAX_STEPS:
        sorunlar.append(f"{len(steps)} adım; en çok {MAX_STEPS} olmalı, örneği kısalt")
    if len(notes) != len(steps):
        sorunlar.append(f"{len(notes)} not var, {len(steps)} adım var; her adıma bir not")
    for index, (note, step) in enumerate(zip(notes, steps), start=1):
        yer = f"{index}. adım"
        if note.get("line") != step["line"]:
            sorunlar.append(f"{yer}: not {note.get('line')}. satır diyor, kod {step['line']}. satırda")
        if note.get("kind", "line") != step.get("kind", "line"):
            sorunlar.append(f"{yer}: not '{note.get('kind', 'line')}', adım '{step.get('kind', 'line')}'")
        for alan in ("what", "why"):
            eksik = set(LANGUAGES) - _localized(note.get(alan))
            if alan == "what" and eksik:
                sorunlar.append(f"{yer}: '{alan}' {', '.join(sorted(eksik))} dilinde yok")
            elif alan == "why" and note.get(alan) is not None and eksik:
                sorunlar.append(f"{yer}: '{alan}' {', '.join(sorted(eksik))} dilinde yok")
        soru = note.get("ask")
        if soru is not None:
            eksik = set(LANGUAGES) - _localized(soru.get("q"))
            if eksik:
                sorunlar.append(f"{yer}: sorunun metni {', '.join(sorted(eksik))} dilinde yok")
            if set(LANGUAGES) - _localized(soru.get("explain")):
                sorunlar.append(f"{yer}: sorunun açıklaması iki dilde olmalı")
            secenekler = soru.get("choices", [])
            if isinstance(secenekler, dict):     # dile göre farklı seçenekler
                secenekler = secenekler.get(language, [])
            dogru = answer(soru, step)
            if dogru is None:
                sorunlar.append(f"{yer}: soru '{soru.get('var')}' değişkenini soruyor, adımdan sonra yok")
            elif dogru not in secenekler:
                sorunlar.append(f"{yer}: doğru cevap {dogru} seçeneklerde yok")
            if len(set(secenekler)) != len(secenekler) or not 2 <= len(secenekler) <= 4:
                sorunlar.append(f"{yer}: 2-4 farklı seçenek olmalı")
        odak = note.get("focus")
        if odak is not None:
            liste = _vars_after(step).get(odak.get("var", ""))
            if liste is not None and "table" in liste:
                liste = {"items": liste["table"]["rows"]}   # odak tablonun satırı
            if liste is None or "items" not in liste:
                sorunlar.append(f"{yer}: odak '{odak.get('var')}' bir liste değil")
            elif "index" in odak and not 0 <= odak["index"] < len(liste["items"]):
                sorunlar.append(f"{yer}: odak sırası {odak.get('index')} listenin dışında")
            elif "index" not in odak and not 0 <= odak.get("from", -1) < odak.get("to", -1) <= len(liste["items"]):
                sorunlar.append(f"{yer}: odak aralığı listenin dışında")
    return sorunlar


def diagram_files(only: Path | None = None) -> list[Path]:
    kok = (ROOT / only).resolve() if only is not None else CONTENT
    return sorted(kok.glob("**/canli/*.json"))


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def check_all(only: Path | None = None) -> list[str]:
    """Bütün şemalar: kayıtlı adımlar yeniden üretilenle aynı mı, notlar tutuyor mu.

    Örneğin kütüphanesi bu ortamda kurulu değilse (`ModuleNotFoundError`)
    kod yeniden çalıştırılamaz; o zaman kayıtlı adımlarla notlar denetlenir.
    """
    sorunlar = []
    for path in diagram_files(only):
        yer = path.relative_to(CONTENT).as_posix()
        try:
            data = _load(path)
            if os.environ.get("CI"):
                # Yayın hattı (Mac, başka işlemci) kodu yeniden çalıştırmaz:
                # eğitilmiş ağın son basamağı orada farklı çıkabiliyor. Adımlar
                # yazarın bilgisayarında üretilip denetleniyor.
                raise ModuleNotFoundError
            base, steps = run(data, "tr")
            diger = run(data, "en")[1]
        except ModuleNotFoundError:
            data = _load(path)
            base, steps = data.get("base", []), data.get("steps", [])
            diger = data.get("steps_en", steps)
        except Exception as exc:  # noqa: BLE001 - yazarın örneği her türlü bozulabilir
            sorunlar.append(f"{yer}: çalıştırılamadı ({type(exc).__name__}: {exc})")
            continue
        # İki dilde satırlar ve adım türleri aynı olmalı (notlar ortak);
        # yalnızca değerler (metin) farklı olabilir.
        if [(a["line"], a.get("kind")) for a in diger] != [(a["line"], a.get("kind")) for a in steps]:
            sorunlar.append(f"{yer}: İngilizce kod başka satırlarda adım üretiyor; iki dilde kod aynı yoldan gitmeli")
        if (data.get("steps") != steps or data.get("base", []) != base
                or data.get("steps_en", steps) != diger):
            sorunlar.append(f"{yer}: kayıtlı adımlar eski; `python tools/live_diagrams.py` çalıştır")
        sorunlar.extend(f"{yer}: {sorun}" for sorun in problems(data, steps))
        if diger != steps:
            sorunlar.extend(f"{yer} (en): {sorun}" for sorun in problems(data, diger, "en")
                            if "doğru cevap" in sorun or "değişkenini soruyor" in sorun or "odak" in sorun)
        sorunlar.extend(f"{yer}: {sorun}" for sorun in lesson_problems(path, data))
    return sorunlar


def _write(path: Path) -> None:
    data = _load(path)
    base, data["steps"] = run(data, "tr")
    if base:
        data["base"] = base
    else:
        data.pop("base", None)
    # İngilizce kod yalnızca metinde ayrılıyorsa (`print("Merhaba")` /
    # `print("Hello")`) adımları ayrı saklanır; satırlar aynı kalmalı.
    adimlar_en = run(data, "en")[1]
    if adimlar_en != data["steps"]:
        data["steps_en"] = adimlar_en
    else:
        data.pop("steps_en", None)
    metin = json.dumps(data, ensure_ascii=False, indent=1) + "\n"
    path.write_bytes(metin.encode("utf-8"))


def _show(path: Path) -> None:
    data = _load(path)
    kod = played_code(data, "tr")
    base, steps = run(data, "tr")
    if base:
        print("hazırlıktan: " + ", ".join(f"{ad}={d['r']}" for ad, d in base[0]["vars"].items()))
    for index, step in enumerate(steps, start=1):
        tur = " (return " + step["value"] + ")" if step.get("kind") == "return" else ""
        if step.get("skipped"):
            print(f"      … {step['skipped']} adım atlandı (fold)")
        degiskenler = ", ".join(f"{ad}={deger['r']}" for ad, deger in _vars_after(step).items())
        print(f"{index:>2}. satır {step['line']}: {kod[step['line'] - 1].strip()}{tur}")
        print(f"      sonra: {degiskenler}")
        if step["out"]:
            print(f"      çıktı: {step['out']!r}")


def main() -> int:
    # Bayraksız yol verilince (`live_diagrams.py yol.json`) bütün içerik
    # yeniden yazılıyordu; tanınmayan argümanda dur.
    bayraklar = {"--show", "--only", "--check"}
    argumanlar = sys.argv[1:]
    for i, arg in enumerate(argumanlar):
        onceki = argumanlar[i - 1] if i else ""
        if arg not in bayraklar and onceki not in ("--show", "--only"):
            print(f"tanınmayan argüman: {arg}\n" + (__doc__ or ""))
            return 2
    if "--show" in sys.argv:
        _show(Path(sys.argv[sys.argv.index("--show") + 1]))
        return 0
    only = Path(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else None
    if "--check" not in sys.argv:
        for path in diagram_files(only):
            _write(path)
    sorunlar = check_all(only)
    for sorun in sorunlar:
        print(f"  - {sorun}")
    print(f"{len(diagram_files(only))} canlı şema, {len(sorunlar)} sorun")
    return 1 if sorunlar else 0


if __name__ == "__main__":
    raise SystemExit(main())
