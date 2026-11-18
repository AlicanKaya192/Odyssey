"""Uygulamayı tek klasörlük bir `.exe` (macOS'ta `.app`) olarak paketler.

Çıktı: Windows'ta `dist/Odyssey/Odyssey.exe`, macOS'ta `dist/Odyssey.app`.

Neden tek dosya değil de klasör: uygulama Chromium (QtWebEngine) taşıyor.
Tek dosyaya sıkıştırılırsa her açılışta yüzlerce megabayt geçici klasöre
açılıyor ve başlangıç saniyeler sürüyor. Klasör hâlinde dağıtım hem hızlı
açılıyor hem de güncelleme sırasında yalnızca değişen dosyalar
değiştirilebiliyor.

PyInstaller **çapraz derleme yapmıyor**: Windows'ta çalıştırıldığında
yalnızca Windows paketi çıkıyor. macOS için `.app` üretmek isteyen bir
Mac'te aynı komutu çalıştırmalı; script gerekli farkları (simge biçimi,
çalıştırılabilir dosya adı, veri ayıracı) kendisi hallediyor.

macOS'ta paket imzasız dağıtılıyor (Apple geliştirici hesabı yok); yalnızca
geçici imza (`codesign -s -`) atılıyor. Apple Silicon'da imzasız kod hiç
çalışmıyor, katalog paketi `.app`'e yazıldıktan sonra da imza bozuluyor; bu
yüzden imza en son adım. `.dmg` için: `python tools/build_dmg.py`.

Kullanım:
    .venv\\Scripts\\python tools/build_exe.py
    .venv\\Scripts\\python tools/build_exe.py --temiz   # önce eskiyi sil
    .venv\\Scripts\\python tools/build_exe.py --deneme  # yayın dışı deneme
"""

from __future__ import annotations

import importlib.util
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.core.catalog import BUNDLE_NAME, write_bundle  # noqa: E402
from app.version import APP_VERSION  # noqa: E402

APP_NAME = "Odyssey"
ENTRY = PROJECT_ROOT / "app" / "main.py"

# Simge biçimi platforma göre değişiyor: Windows `.ico`, macOS `.icns`,
# Linux `.png`. Yanlış biçim verilirse PyInstaller simgeyi sessizce
# atlıyor ve uygulama genel bir simgeyle çıkıyor.
ICON_BY_PLATFORM = {
    "win32": "icon.ico",
}

# macOS paketinin kimliği (Info.plist `CFBundleIdentifier`); imza ve
# sistemin uygulamayı tanıması buna bakıyor, sonradan değiştirilmez.
BUNDLE_IDENTIFIER = "io.github.alicankaya192.odyssey"

RESOURCES = PROJECT_ROOT / "app" / "resources"


# macOS simgesi `app/resources` dışında: o klasör pakete bütün olarak
# giriyor, `.icns` orada dursa Windows paketine de (ve fark kaydına) girerdi.
MAC_ICON = PROJECT_ROOT / "installer" / "macos" / "icon.icns"


def icon_path() -> Path:
    if sys.platform == "darwin":
        return MAC_ICON
    return RESOURCES / ICON_BY_PLATFORM.get(sys.platform, "icon.png")


class PackageLayout(NamedTuple):
    """Paketin diskteki yeri: dağıtılan kök, çalıştırılabilir, içerik klasörü."""

    root: Path
    executable: Path
    content: Path


def package_layout(dist: Path | None = None) -> PackageLayout:
    """Bu platformda PyInstaller'ın ürettiği paketin yerleşimi.

    macOS'ta `--windowed` klasörün yanında bir `.app` de kuruyor ve dağıtılan
    o. İçinde veri dosyaları `Contents/Resources`'ta; yalnızca veri taşıyan
    `content` klasörü oraya konup `Contents/Frameworks/content` bağlantısıyla
    gösteriliyor (PyInstaller 6.22 `building/osx.py`, `BUNDLE._process_bundle_toc`).
    """
    dist = dist or PROJECT_ROOT / "dist"
    if sys.platform == "darwin":
        root = dist / f"{APP_NAME}.app"
        return PackageLayout(
            root,
            root / "Contents" / "MacOS" / APP_NAME,
            root / "Contents" / "Resources" / "content",
        )
    root = dist / APP_NAME
    executable = root / (f"{APP_NAME}.exe" if sys.platform == "win32" else APP_NAME)
    return PackageLayout(root, executable, root / "_internal" / "content")


# Uygulamayla birlikte gidecek klasörler: (kaynak, paket içindeki yer)
DATA = [
    ("content", "content"),
    ("sandbox", "sandbox"),
    ("rust-vendor", "rust-vendor"),
    ("app/i18n", "app/i18n"),
    ("app/resources", "app/resources"),
    ("LICENSE", "."),
    ("CHANGELOG.md", "."),
    ("CHANGELOG.en.md", "."),
]

# QtWebEngine'in yardımcı süreci ve kaynakları elle toplanmalı; PyInstaller
# bunları kendiliğinden bulamıyor.
#
# NumPy, pandas, matplotlib ve scikit-learn de elle toplanıyor. **Uygulama onları hiç
# import etmiyor** — kullanan taraf, alıştırma kodunu çalıştıran
# denetleyici. PyInstaller import zincirini takip ettiği için onları
# kendiliğinden bulmuyor; `--collect-all` ile açıkça isteniyor.
#
# Neden pakete gömülüyor: Veri Bilimi ve Makine Öğrenmesi bölümlerinin
# alıştırmaları bu kütüphaneleri istiyor. Alternatif, kullanıcıya ilk açılışta bir sanal ortam
# kurdurmaktı; o da internet bağlantısı ve yüz megabaytlık bir indirme
# demek. Uygulamanın sözü "indir ve çalıştır" olduğu için gömme seçildi.
COLLECT = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    # Belge sayfalarının uygulamaya haber verdiği kanal; `qwebchannel.js`
    # bu modülün kaynaklarında duruyor (`document_view.py`).
    "PySide6.QtWebChannel",
    "numpy",
    "pandas",
    "matplotlib",
    "sklearn",
    # Zaman Serileri: durağanlık testi, ayrıştırma, ARIMA, üstel düzleştirme.
    # Yalnızca kullanıcı kodu import ediyor, o yüzden elle toplanıyor.
    "statsmodels",
    "patsy",
    "formulaic",   # statsmodels 0.15 formül arayüzü bununla çalışıyor
    # Temel Kütüphaneler: seaborn bölümü. Saf Python; yalnızca kullanıcı
    # kodu import ediyor.
    "seaborn",
    # Temel Kütüphaneler: gradyan boosting bölümü (lib_lightgbm.dll paketin içinde).
    "lightgbm",
    # SQL alıştırmalarının sunucuya bağlanan katmanı. `sandbox/sql_runner.py`
    # pakete düz veri olarak giriyor ve PyInstaller içindeki `import
    # pyodbc`'yi görmüyor; toplanmazsa paketlenmiş sürüm SQL Server kurulu
    # olsa bile "sürücü yok" diyordu.
    "pyodbc",
    # API alıştırmaları: kullanıcı kodu `requests` ile alıştırma sunucusuna
    # istek atıyor; uygulama import etmediği için elle toplanıyor.
    "requests",
    "urllib3",
    "idna",
    "certifi",
    "charset_normalizer",
    # Docker alıştırmaları: compose.yaml denetleyicide okunuyor
    # (`sandbox/docker_runner.py`); Docker kurulu olmasa da.
    "yaml",
    # API 2 alıştırmaları: kişinin FastAPI uygulaması, denetleyicide
    # TestClient ile (`sandbox/fastapi_sandbox.py`); test bölümünde pytest.
    # Hepsini yalnızca kişinin kodu ve denetleyici import ediyor.
    "fastapi",
    "starlette",
    "pydantic",
    "pydantic_core",
    "annotated_types",
    "annotated_doc",
    "typing_inspection",
    "anyio",
    "httpx2",
    "httpcore2",
    "httpx",
    "httpcore",
    "h11",
    "uvicorn",
    "click",
    "pytest",
    "_pytest",
    "pluggy",
    "iniconfig",
    "pygments",
    "opentelemetry",
    # Büyük Veri alıştırmaları: Parquet (pyarrow), dosyada SQL (duckdb),
    # paralel tablolar (dask ve bağımlılıkları). Yalnızca kişinin kodu
    # import ediyor; pandas'ın `str` sütunları da pyarrow ile çalışıyor.
    "pyarrow",
    "duckdb",
    "dask",
    "fsspec",
    "toolz",
    "partd",
    "locket",
    "cloudpickle",
    "packaging",
    # CS50 Python, hafta 4: dersin ve problem setinin üçüncü taraf paketleri
    # (pyfiglet yazı tiplerini paket verisi olarak taşıyor). Yalnızca kişinin
    # kodu import ediyor.
    "cowsay",
    "emoji",
    "pyfiglet",
    "inflect",
    "more_itertools",
    "typeguard",
    "jaraco",
    # CS50 Python, hafta 6: Pizza Py'nin tablosu ve P-Shirt'ün resimleri.
    "tabulate",
    "PIL",
    # Hafta 7 ve 8: Response Validation ve Shirtificate.
    "validators",
    "fpdf",
    "fontTools",
    "defusedxml",
]

# Derin Öğrenme patikası: PyTorch (yalnızca işlemci sürümü). `import torch`
# sympy ve mpmath'i hemen yüklüyor; networkx, jinja2 ve filelock torch'un
# derleme ve dışa aktarma yollarında. Intel Mac için torch tekerleği yok
# (torch 2.15.0, ölçüldü); orada paket bunlarsız derleniyor ve patika
# kapalı görünüyor.
OPTIONAL_COLLECT = ["torch", "torchvision", "sympy", "mpmath", "networkx", "jinja2", "markupsafe", "filelock"]

# Paketlenmiş programda gereksiz, torch'un C++ geliştirici dosyaları.
TORCH_DEV_FILES = ("torch/include", "torch/lib/*.lib", "torch/share/cmake")

# Tarayıcının geliştirici araçları (DevTools) için; program açmıyor (83 MB).
QT_DEV_FILES = (
    "resources/qtwebengine_devtools_resources.pak",
    "resources/qtwebengine_devtools_resources.debug.pak",
)

# Yalnızca denetleyicinin kullandığı standart kütüphane modülleri.
# Denetleyici pakete düz dosya olarak giriyor; PyInstaller içindeki
# import'ları görmüyor. Alıştırma sunucusu (`sandbox/api_sandbox.py`)
# bunlarla kuruluyor; Docker denetleyicisi (`sandbox/docker_runner.py`)
# komutları `shlex` ile ayrıştırıyor, konteynere `urllib.request` ile
# istek atıyor.
HIDDEN = ["http.server", "socketserver", "shlex", "urllib.request"]

# Gereksiz yere paketi büyüten, kullanılmayan Qt modülleri.
#
# `unittest` burada değil: matplotlib pyparsing'i, pyparsing da kendi
# `testing` modülünü paket açılışında import ediyor ve o da `unittest`
# istiyor. Dışarıda bırakılınca paketlenmiş sürümde `import matplotlib`
# `ModuleNotFoundError: No module named 'unittest'` veriyor — ölçüldü.
EXCLUDE = [
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.Qt3DAnimation",
    "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtQuick3D",
    "PySide6.QtMultimedia", "PySide6.QtBluetooth", "PySide6.QtNfc",
    "PySide6.QtSensors", "PySide6.QtSerialPort", "PySide6.QtTest",
    "tkinter", "pydoc_data",
]


def ensure_pyinstaller() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("PyInstaller kurulu değil, kuruluyor...")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "pyinstaller>=6.0"],
            check=True,
        )


AUTHOR = "Alican Kaya"


def version_file() -> Path:
    """`Odyssey.exe`'nin Windows sürüm bilgisi (Özellikler › Ayrıntılar).

    Kod imzası (SignPath) imzalanan dosyada ürün adı ve sürüm istiyor;
    önce bu bilgi hiç yoktu. Sürüm dört parçalı sayıya tamamlanıyor
    (`0.9.2` → `0.9.2.0`).
    """
    parcalar = [int(p) for p in APP_VERSION.split(".") if p.isdigit()][:4]
    parcalar += [0] * (4 - len(parcalar))
    sayi = tuple(parcalar)
    metin = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={sayi}, prodvers={sayi}, mask=0x3f, flags=0x0,
                    OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', '{AUTHOR}'),
      StringStruct('FileDescription', '{APP_NAME}'),
      StringStruct('FileVersion', '{APP_VERSION}'),
      StringStruct('InternalName', '{APP_NAME}'),
      StringStruct('LegalCopyright', 'Copyright (c) 2026 {AUTHOR}. MIT License.'),
      StringStruct('OriginalFilename', '{APP_NAME}.exe'),
      StringStruct('ProductName', '{APP_NAME}'),
      StringStruct('ProductVersion', '{APP_VERSION}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    yol = PROJECT_ROOT / "build" / "version_info.txt"
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(metin, encoding="utf-8")
    return yol


def build_command() -> list[str]:
    command = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed",              # arkada konsol penceresi açılmasın
        "--name", APP_NAME,
        "--icon", str(icon_path()),
        "--distpath", str(PROJECT_ROOT / "dist"),
        "--workpath", str(PROJECT_ROOT / "build"),
        "--specpath", str(PROJECT_ROOT / "build"),
    ]
    if sys.platform == "win32":
        command += ["--version-file", str(version_file())]
    elif sys.platform == "darwin":
        command += ["--osx-bundle-identifier", BUNDLE_IDENTIFIER]

    for source, target in DATA:
        command += ["--add-data", f"{PROJECT_ROOT / source}{';' if sys.platform == 'win32' else ':'}{target}"]

    for module in COLLECT + [m for m in OPTIONAL_COLLECT if importlib.util.find_spec(m)]:
        command += ["--collect-all", module]

    for module in HIDDEN:
        command += ["--hidden-import", module]

    for module in EXCLUDE:
        command += ["--exclude-module", module]

    command.append(str(ENTRY))
    return command


UNRELEASED_MARKS = ("yayınlanmadı", "unreleased")


def changelog_dated() -> str:
    """Bu sürümün değişiklik günlüğü tarihlendi mi?

    Boş metin döndürürse sorun yok; değilse eksik dosyanın adı.

    **Neden derlemeden önce bakılıyor:** günlük dosyaları pakete olduğu
    gibi giriyor ve uygulamanın Sürüm Notları ekranı onları gösteriyor.
    0.7.1 tarihlenmeden derlendi ve yayınlanan pakette sürüm
    "yayınlanmadı" yazıyordu — kullanıcı indirdiği sürümün yayınlanmadığını
    okuyordu.
    """
    eksik = []
    for ad in ("CHANGELOG.md", "CHANGELOG.en.md"):
        yol = PROJECT_ROOT / ad
        if not yol.exists():
            continue
        for satir in yol.read_text(encoding="utf-8").splitlines():
            if not satir.startswith(f"## [{APP_VERSION}]"):
                continue
            if any(mark in satir.lower() for mark in UNRELEASED_MARKS):
                eksik.append(ad)
            break
    return ", ".join(eksik)


def folder_size(path: Path) -> str:
    # `.app` içindeki bağlantılar (Frameworks → Resources) iki kez sayılmasın.
    total = sum(
        f.stat().st_size for f in path.rglob("*")
        if f.is_file() and not f.is_symlink()
    )
    return f"{total / 1024 / 1024:.0f} MB"


def set_bundle_version(app: Path) -> None:
    """Info.plist'e uygulamanın sürümünü yazar.

    PyInstaller'ın `.app` şablonu sürüm almıyor, `CFBundleShortVersionString`
    `0.0.0` kalıyor (Finder › Bilgi Al bunu gösterir).
    """
    plist = app / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info["CFBundleShortVersionString"] = APP_VERSION
    info["CFBundleVersion"] = APP_VERSION
    plist.write_bytes(plistlib.dumps(info))


def sign_bundle(app: Path) -> int:
    """`.app`'i geçici imzayla baştan imzalar ve imzayı doğrular."""
    for command in (
        ["codesign", "--force", "--deep", "-s", "-", str(app)],
        ["codesign", "--verify", "--deep", "--strict", str(app)],
    ):
        result = subprocess.run(command)
        if result.returncode != 0:
            print("İmza adımı başarısız:", " ".join(command))
            return result.returncode
    print("Geçici imza atıldı ve doğrulandı (codesign -s -).")
    return 0


def drop_torch_dev_files(output: Path) -> None:
    """torch'un başlık ve bağlama dosyalarını paketten çıkarır (~110 MB).

    Yalnızca az önce PyInstaller'ın ürettiği paketin içinde çalışıyor;
    kaynak ortama dokunmuyor. `.app`'te imzadan önce çağrılıyor.
    """
    for root in {p.parent for p in output.rglob("torch/__init__.py")}:
        base = root.parent
        for pattern in TORCH_DEV_FILES:
            for path in base.glob(pattern):
                _remove_packaged(path, output)


def unused_qt_dlls(pyside: Path) -> list[Path]:
    """Paketteki PySide6 klasöründe hiçbir şeyin yüklemediği `Qt6*.dll`'ler.

    PyInstaller, `EXCLUDE`'daki modüllerin Python tarafını dışarıda bıraksa da
    Qt'nin DLL'lerini topluca kopyalıyor (3D, Quick3D, Charts, Multimedia...).
    Paketteki her `.pyd`, `.exe` ve eklentiden (`plugins/**.dll`) başlayıp
    içe aktarma tablolarını (gecikmeli olanlar dahil) izleyerek ulaşılan
    DLL'ler bulunuyor; ulaşılmayan `Qt6*.dll` gereksiz. Liste elle
    yazılmadığı için PySide6 güncellenince de doğru kalıyor.
    """
    import pefile

    dlls = {p.name.lower(): p for p in pyside.glob("*.dll")}
    starts = [*pyside.glob("*.pyd"), *pyside.glob("*.exe"), *pyside.glob("plugins/**/*.dll")]
    seen: set[Path] = set()
    stack = list(starts)
    directories = [pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                   pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"]]
    while stack:
        path = stack.pop()
        if path in seen:
            continue
        seen.add(path)
        image = pefile.PE(str(path), fast_load=True)
        image.parse_data_directories(directories=directories)
        entries = [*getattr(image, "DIRECTORY_ENTRY_IMPORT", []),
                   *getattr(image, "DIRECTORY_ENTRY_DELAY_IMPORT", [])]
        image.close()
        for entry in entries:
            target = dlls.get(entry.dll.decode(errors="replace").lower())
            if target is not None and target not in seen:
                stack.append(target)
    return sorted(p for p in dlls.values() if p not in seen and p.name.lower().startswith("qt6"))


def drop_unused_qt(output: Path) -> None:
    """Windows paketinden kullanılmayan Qt DLL'lerini ve DevTools dosyalarını çıkarır."""
    pyside = output / "_internal" / "PySide6"
    if sys.platform != "win32" or not pyside.is_dir():
        return
    removed = [*unused_qt_dlls(pyside), *(pyside / name for name in QT_DEV_FILES)]
    size = sum(p.stat().st_size for p in removed if p.is_file())
    for path in removed:
        _remove_packaged(path, output)
    print(f"Kullanılmayan Qt dosyaları çıkarıldı: {len(removed)} dosya, {size / 2**20:.0f} MB")


def _remove_packaged(path: Path, output: Path) -> None:
    """Paketteki bir dosyayı ya da klasörü siler; sembolik bağlantıyı da.

    `.app`'te PyInstaller `Contents/Frameworks` ile `Contents/Resources`
    arasında sembolik bağlantı kuruyor (`torch/include` gibi); `rmtree`
    bağlantıda duruyor. Bağlantı kaldırılır, hedefi paketin içindeyse o da
    silinir: biri kalırsa imza kırık bağlantıda düşer.
    """
    if path.is_symlink():
        target = path.resolve()
        path.unlink()
        if target.is_relative_to(output.resolve()) and target.exists():
            _remove_packaged(target, output)
    elif path.is_dir():
        shutil.rmtree(path)
    elif path.exists():
        path.unlink()


def main() -> int:
    icon = icon_path()
    if not icon.exists():
        print(f"Simge bulunamadı: {icon.name}")
        print("Önce: python tools/build_icon.py")
        return 1

    eksik = changelog_dated()
    # `--deneme`: yayın olmayan derleme (fark kurulumunu sınamak gibi);
    # tarih denetimi atlanıyor. Bu paket yayınlanmaz.
    if eksik and "--deneme" not in sys.argv:
        print(f"{eksik}: {APP_VERSION} başlığı hâlâ 'yayınlanmadı' diyor.")
        print("Önce tarihi yazın; paket günlüğü olduğu gibi taşıyor ve")
        print("uygulamanın Sürüm Notları ekranı bunu gösteriyor.")
        return 1

    if "--temiz" in sys.argv:
        for folder in ("dist", "build"):
            shutil.rmtree(PROJECT_ROOT / folder, ignore_errors=True)
        print("Eski çıktılar silindi.")

    ensure_pyinstaller()

    print(f"{APP_NAME} {APP_VERSION} paketleniyor — bu birkaç dakika sürer...")
    result = subprocess.run(build_command())
    if result.returncode != 0:
        print("Paketleme başarısız.")
        return result.returncode

    output, exe, packaged_content = package_layout()
    drop_torch_dev_files(output)
    drop_unused_qt(output)

    # Katalog tek dosyadan okunsun: soğuk açılışta ~490 JSON'u tek tek
    # açmak 9,9 sn sürüyordu (`app/core/catalog.py` → `BUNDLE_NAME`).
    if packaged_content.is_dir():
        write_bundle(packaged_content, packaged_content / BUNDLE_NAME)
        print(f"Katalog paketi yazıldı: {BUNDLE_NAME}")
    else:
        print("Paketin içerik klasörü bulunamadı:", packaged_content)
        return 1

    # Açılıştaki yarım kurulum denetimi bu dosyalara bakıyor; biri pakette
    # yoksa (PySide6 dosya adlarını değiştirirse) sağlam kurulum da açılmazdı.
    if sys.platform == "win32":
        from app.install_guard import missing_files

        eksik_dosyalar = missing_files(output / "_internal")
        if eksik_dosyalar:
            print("install_guard.REQUIRED_FILES pakette yok:", ", ".join(eksik_dosyalar))
            return 1

    # macOS: sürüm ve imza katalog paketinden sonra; `.app`'e sonradan giren
    # her dosya imzayı bozuyor.
    if sys.platform == "darwin":
        set_bundle_version(output)
        status = sign_bundle(output)
        if status != 0:
            return status

    print()
    if exe.exists():
        print(f"Hazır: {exe}")
        print(f"Klasör boyutu: {folder_size(output)}")
        print()
        if sys.platform == "darwin":
            print("Disk görüntüsü: python tools/build_dmg.py")
        else:
            print("Dağıtım kurulum programıyla: python tools/build_installer.py")
    else:
        print("Beklenen çıktı oluşmadı:", exe)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
