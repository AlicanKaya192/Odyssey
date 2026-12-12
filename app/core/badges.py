"""Rozetler.

Tanımlar `content/badges.json` içinde (ad ve açıklama iki dilde), koşullar
burada. Ayrım bilinçli: bir rozetin adını değiştirmek içerik işi, ne zaman
kazanıldığını değiştirmek kod işi.

Kazanım **hesaplanıyor, saklanmıyor** — bir rozetin koşulu sağlanıyorsa
kazanılmış sayılıyor. Kazanıldığı tarih ise `badges` tablosunda saklanıyor:
koşul sonradan tekrar sağlansa bile "ilk ne zaman aldın" bilgisi korunuyor.

Böylece rozet listesi büyüdüğünde eski kullanıcılar hak ettikleri rozetleri
kendiliğinden alıyor; geriye dönük bir göç yazmak gerekmiyor.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import content_cache


@dataclass(frozen=True)
class Badge:
    """Bir rozetin tanımı ve kullanıcının durumu."""

    id: str
    icon: str
    title: dict
    description: dict
    earned: bool = False
    earned_at: str = ""
    # Madalyanın şekli ve kademesi (badges.json → medal), ör. ("hex", "gold").
    medal: tuple = ("circle", "bronze")


def load_definitions(path) -> list[dict]:
    """`content/badges.json` dosyasını okur (bir kez, `content_cache`)."""
    return content_cache.read_list(path, "badges")


# Modül kimlikleri (`content/` altındaki klasör adları).
PY_CHAPTER = "00-python-temelleri"
DATA_CHAPTER = "01-veri-bilimi"
ML_CHAPTER = "02-makine-ogrenmesi"
SQL_CHAPTER = "03-sql"
TS_CHAPTER = "06-zaman-serileri"
API_CHAPTER = "07-api-kullanmak"
API2_CHAPTER = "08-api-yazmak"
DOCKER_CHAPTER = "09-docker"
GIT_CHAPTER = "10-git"
BIGDATA_CHAPTER = "11-buyuk-veri"
ALG1_CHAPTER = "12-temel-algoritmalar"
ALG2_CHAPTER = "13-algoritma-teknikleri"
ALG3_CHAPTER = "14-ml-algoritmalari"
PYLIB1_CHAPTER = "15-python-baslangic-kutuphaneleri"
PYLIB2_CHAPTER = "16-python-ileri-kutuphaneleri"
DSLIB_CHAPTER = "17-veri-bilimi-kutuphaneleri"
MLLIB_CHAPTER = "18-ml-kutuphaneleri"
NLP1_CHAPTER = "19-nlp-temelleri"
NLP2_CHAPTER = "20-gommeler-ve-dil-modelleri"
GENAI1_CHAPTER = "21-uretken-yz-temelleri"
GENAI2_CHAPTER = "22-prompt-muhendisligi"
CICD_CHAPTER = "23-ci-cd"
MLOPS_CHAPTER = "24-mlops"
CS50_CHAPTER = "25-cs50-python"
RUST1_CHAPTER = "26-rust-temelleri"
RUST2_CHAPTER = "27-rust-derinlesmek"
RUST3_CHAPTER = "28-ileri-rust"
SHELL_CHAPTER = "29-komut-satiri"
STATS1_CHAPTER = "30-istatistiksel-cikarim"
STATS2_CHAPTER = "31-deney-tasarimi-ve-ab-testi"
SEC1_CHAPTER = "32-guvenlik-temelleri"
SEC2_CHAPTER = "33-kriptografi"
SEC3_CHAPTER = "34-ag-ve-web-guvenligi"
SEC4_CHAPTER = "35-sistem-guvenligi-ve-operasyon"
DL1_CHAPTER = "36-derin-ogrenme-temelleri"
CV_CHAPTER = "37-bilgisayarli-goru"
DL3_CHAPTER = "38-ileri-derin-ogrenme"

# Şaka rozeti (Alican 23 Ekim): CS50'de bir bölümü açmak yetiyor. Açmak
# ilerleme kaydı bırakmadığı için ilk açılış bu ayara yazılıyor.
CS50_STARTED_SETTING = "cs50_started"

# Tek bir bölüme bağlı rozetler için: (modül kimliği, bölüm kimliği).
#
# Her bölümün rozeti yok. Rozet, o bölümü bitirince **yapabildiğin şeyin
# değiştiği** yerlere konuyor: döngü, fonksiyon, nesne, ilk model, JOIN...
# Bölüm başına rozet verildiğinde duvar elli rozeti geçiyor ve hiçbiri bir
# şey ifade etmiyordu; Alican 16 Eylül'de seyrekleştirmeyi istedi.
PY_LOOP_SECTION = (PY_CHAPTER, "04-donguler")
PY_FUNCTION_SECTION = (PY_CHAPTER, "05-fonksiyonlar")
PY_OOP_SECTION = (PY_CHAPTER, "12-oop")
DATAFRAME_SECTION = (DATA_CHAPTER, "03-dataframe")
CHART_SECTION = (DATA_CHAPTER, "07-gorsellestirme")
FIRST_MODEL_SECTION = (ML_CHAPTER, "01-ilk-model")
VALIDATION_SECTION = (ML_CHAPTER, "05-dogrulama")
PIPELINE_SECTION = (ML_CHAPTER, "11-pipeline-ve-model-kaydetme")
SQL_SELECT_SECTION = (SQL_CHAPTER, "01-select-ve-where")
SQL_JOIN_SECTION = (SQL_CHAPTER, "06-tablolari-birlestirmek")
SQL_WINDOW_SECTION = (SQL_CHAPTER, "11-pencere-fonksiyonlari")
TS_DECOMPOSE_SECTION = (TS_CHAPTER, "10-bilesenler-ve-ayristirma")
TS_FORECAST_SECTION = (TS_CHAPTER, "14-temel-tahminler")
API_REQUEST_SECTION = (API_CHAPTER, "06-requests-ile-ilk-istek")
API_PIPELINE_SECTION = (API_CHAPTER, "15-apiden-veri-setine")
API2_ENDPOINT_SECTION = (API2_CHAPTER, "00-api-yazmaya-giris")
API2_CRUD_SECTION = (API2_CHAPTER, "07-crud")
API2_MODEL_SECTION = (API2_CHAPTER, "16-model-sunmak")
DOCKER_IMAGE_SECTION = (DOCKER_CHAPTER, "04-ilk-dockerfile")
DOCKER_COMPOSE_SECTION = (DOCKER_CHAPTER, "10-compose")
GIT_COMMIT_SECTION = (GIT_CHAPTER, "02-ilk-commit")
GIT_MERGE_SECTION = (GIT_CHAPTER, "07-birlestirmek")
GIT_PUSH_SECTION = (GIT_CHAPTER, "09-uzak-depolar")
BIGDATA_PARQUET_SECTION = (BIGDATA_CHAPTER, "05-parquet")
BIGDATA_DUCKDB_SECTION = (BIGDATA_CHAPTER, "07-duckdb")
BIGDATA_SPARK_SECTION = (BIGDATA_CHAPTER, "13-spark")
ALG1_BIG_O_SECTION = (ALG1_CHAPTER, "01-karmasiklik")
ALG1_SORT_SECTION = (ALG1_CHAPTER, "06-verimli-siralamalar")
ALG1_TREE_SECTION = (ALG1_CHAPTER, "13-agaclar")
ALG2_DP_SECTION = (ALG2_CHAPTER, "03-dinamik-programlama-1")
ALG2_PATH_SECTION = (ALG2_CHAPTER, "07-en-kisa-yol")
ALG2_SKETCH_SECTION = (ALG2_CHAPTER, "13-olasiliksal-veri-yapilari")
ALG3_DESCENT_SECTION = (ALG3_CHAPTER, "04-gradyan-inisi")
ALG3_KMEANS_SECTION = (ALG3_CHAPTER, "14-k-means")
ALG3_NETWORK_SECTION = (ALG3_CHAPTER, "20-sinir-agi")
PYLIB1_PATH_SECTION = (PYLIB1_CHAPTER, "06-pathlib")
PYLIB1_REGEX_SECTION = (PYLIB1_CHAPTER, "10-duzenli-ifadeler-2")
PYLIB2_THREADS_SECTION = (PYLIB2_CHAPTER, "12-threading-ve-concurrent-futures")
PYLIB2_TESTS_SECTION = (PYLIB2_CHAPTER, "14-unittest-ve-doctest")
PYLIB2_LEAK_SECTION = (PYLIB2_CHAPTER, "16-bellek-sizintisi")
DSLIB_BROADCAST_SECTION = (DSLIB_CHAPTER, "02-numpy-yayinlama-ve-ufunc")
DSLIB_RESHAPE_SECTION = (DSLIB_CHAPTER, "06-pandas-yeniden-sekillendirme")
DSLIB_STATS_SECTION = (DSLIB_CHAPTER, "14-scipy-stats")
MLLIB_PIPELINE_SECTION = (MLLIB_CHAPTER, "03-pipeline-ileri")
MLLIB_VALIDATION_SECTION = (MLLIB_CHAPTER, "06-dogrulama-araclari")
MLLIB_EXPLAIN_SECTION = (MLLIB_CHAPTER, "15-model-aciklama")
NLP1_BAG_SECTION = (NLP1_CHAPTER, "05-kelime-torbasi")
NLP1_CLASSIFIER_SECTION = (NLP1_CHAPTER, "08-naive-bayes")
NLP1_DUPLICATE_SECTION = (NLP1_CHAPTER, "13-kumeleme-ve-yakin-kopya")
NLP2_WORD2VEC_SECTION = (NLP2_CHAPTER, "02-word2vec")
NLP2_ATTENTION_SECTION = (NLP2_CHAPTER, "10-dikkat-mekanizmasi")
NLP2_SEARCH_SECTION = (NLP2_CHAPTER, "15-anlamsal-arama-motoru")
GENAI1_DIFFUSION_SECTION = (GENAI1_CHAPTER, "05-difuzyon")
GENAI1_RAG_SECTION = (GENAI1_CHAPTER, "10-rag")
GENAI1_LORA_SECTION = (GENAI1_CHAPTER, "13-lora")
GENAI2_STRUCTURED_SECTION = (GENAI2_CHAPTER, "04-yapili-cikti")
GENAI2_TOOLS_SECTION = (GENAI2_CHAPTER, "08-arac-cagirma")
GENAI2_INJECTION_SECTION = (GENAI2_CHAPTER, "12-prompt-injection")
CICD_WORKFLOW_SECTION = (CICD_CHAPTER, "03-is-akisi-anatomisi")
CICD_SECRETS_SECTION = (CICD_CHAPTER, "09-gizli-degerler")
CICD_DEPLOY_SECTION = (CICD_CHAPTER, "11-dagitim-stratejileri")
MLOPS_REGISTRY_SECTION = (MLOPS_CHAPTER, "05-model-kaydi")
MLOPS_DRIFT_SECTION = (MLOPS_CHAPTER, "10-veri-kaymasi")
MLOPS_CANARY_SECTION = (MLOPS_CHAPTER, "12-ab-golge-kanarya")
CS50_LIBRARY_SECTION = (CS50_CHAPTER, "04-kutuphaneler")
CS50_FILES_SECTION = (CS50_CHAPTER, "06-dosya-islemleri")
CS50_OOP_SECTION = (CS50_CHAPTER, "08-nesne-yonelimli-programlama")
RUST_FIRST_SECTION = (RUST1_CHAPTER, "00-rust-ve-kurulum")
RUST_OWNERSHIP_SECTION = (RUST1_CHAPTER, "06-sahiplik")
RUST_TOOL_SECTION = (RUST1_CHAPTER, "15-komut-satiri-projesi")
RUST_LIFETIME_SECTION = (RUST2_CHAPTER, "03-yasam-sureleri")
RUST_ITERATOR_SECTION = (RUST2_CHAPTER, "06-iterator-yazmak")
RUST_THREADS_SECTION = (RUST2_CHAPTER, "11-arc-mutex")
RUST_OWN_VEC_SECTION = (RUST3_CHAPTER, "04-kendi-vec")
RUST_EXECUTOR_SECTION = (RUST3_CHAPTER, "10-calistirici")
RUST_PROC_MACRO_SECTION = (RUST3_CHAPTER, "14-procedural-makro")
SHELL_PIPE_SECTION = (SHELL_CHAPTER, "08-borular")
SHELL_PERMISSION_SECTION = (SHELL_CHAPTER, "12-izinler")
SHELL_SCRIPT_SECTION = (SHELL_CHAPTER, "14-betik-yazmak")
STATS_INTERVAL_SECTION = (STATS1_CHAPTER, "05-guven-araligi")
STATS_AB_SECTION = (STATS2_CHAPTER, "04-ilk-ab-testi")
STATS_CUPED_SECTION = (STATS2_CHAPTER, "08-varyans-azaltma")
SEC_PASSWORD_SECTION = (SEC1_CHAPTER, "06-parola-saklama")
SEC_THREAT_SECTION = (SEC1_CHAPTER, "10-tehdit-modelleme")
SEC_CAESAR_SECTION = (SEC2_CHAPTER, "02-klasik-sifreleri-kirmak")
SEC_AEAD_SECTION = (SEC2_CHAPTER, "09-dogrulanmis-sifreleme")
SEC_DH_SECTION = (SEC2_CHAPTER, "13-anahtar-degisimi")
SEC_FIREWALL_SECTION = (SEC3_CHAPTER, "02-guvenlik-duvari")
SEC_SQLI_SECTION = (SEC3_CHAPTER, "08-sql-enjeksiyonu")
SEC_SCAN_SECTION = (SEC4_CHAPTER, "06-kod-inceleme")
SEC_LOG_SECTION = (SEC4_CHAPTER, "09-kayit-ve-izleme")
SEC_FORENSICS_SECTION = (SEC4_CHAPTER, "12-adli-bilisim")
DL_LINEAR_SECTION = (DL1_CHAPTER, "04-dogrusal-model-egitmek")
DL_LOOP_SECTION = (DL1_CHAPTER, "09-egitim-dongusu")
DL_DIGITS_SECTION = (DL1_CHAPTER, "15-bitirme-projesi")
CV_FIRST_CNN_SECTION = (CV_CHAPTER, "03-ilk-cnn")
CV_TRANSFER_SECTION = (CV_CHAPTER, "08-transfer-ogrenme")
CV_DETECTOR_SECTION = (CV_CHAPTER, "15-bitirme-projesi")
DL_ATTENTION_SECTION = (DL3_CHAPTER, "06-dikkat-ve-transformer")
DL_GAN_SECTION = (DL3_CHAPTER, "08-gan")
DL_FAULT_SECTION = (DL3_CHAPTER, "15-bitirme-projesi")

# Patikanın tamamına bağlı rozetler için: modüldeki bölüm sayısı.
PY_SECTION_COUNT = 19
DATA_SECTION_COUNT = 10
ML_SECTION_COUNT = 13
SQL_SECTION_COUNT = 16
TS_SECTION_COUNT = 23
API_SECTION_COUNT = 17
API2_SECTION_COUNT = 18
DOCKER_SECTION_COUNT = 17
GIT_SECTION_COUNT = 17
BIGDATA_SECTION_COUNT = 17
ALG1_SECTION_COUNT = 17
ALG2_SECTION_COUNT = 17
ALG3_SECTION_COUNT = 23
PYLIB1_SECTION_COUNT = 17
PYLIB2_SECTION_COUNT = 18
DSLIB_SECTION_COUNT = 17
MLLIB_SECTION_COUNT = 17
NLP1_SECTION_COUNT = 17
NLP2_SECTION_COUNT = 17
GENAI1_SECTION_COUNT = 17
GENAI2_SECTION_COUNT = 17
CICD_SECTION_COUNT = 17
MLOPS_SECTION_COUNT = 17
CS50_SECTION_COUNT = 11
RUST1_SECTION_COUNT = 19
RUST2_SECTION_COUNT = 17
RUST3_SECTION_COUNT = 20
SHELL_SECTION_COUNT = 17
STATS1_SECTION_COUNT = 17
STATS2_SECTION_COUNT = 17
SEC1_SECTION_COUNT = 17
SEC2_SECTION_COUNT = 19
SEC3_SECTION_COUNT = 17
SEC4_SECTION_COUNT = 19
DL1_SECTION_COUNT = 17
CV_SECTION_COUNT = 17
DL3_SECTION_COUNT = 17


def note_section_opened(store, chapter_id: str) -> bool:
    """Bölüm açıldı. CS50'nin ilk açılışıysa kaydeder ve `True` döndürür."""
    if chapter_id != CS50_CHAPTER or store.setting(CS50_STARTED_SETTING):
        return False
    store.set_setting(CS50_STARTED_SETTING, "1")
    return True


def _completed_sections(
    catalog, store
) -> tuple[int, int, dict[str, int], set[tuple[str, str]]]:
    """(bölüm, modül, modül başına bölüm, biten bölümlerin kimlikleri).

    Üçüncü değer modül kimliğinden sayıya: hangi modülde kaç bölüm bitmiş.
    Dördüncüsü `(modül, bölüm)` çiftlerinden bir küme — tek bir bölüme
    bağlı rozetler bunu kullanıyor.
    """
    bolum = 0
    modul = 0
    modul_basina: dict[str, int] = {}
    bitenler: set[tuple[str, str]] = set()
    # Etkinliği olmayan bölüm tamamlanmış olamaz; onların alıştırma
    # dosyaları okunmuyor ve ayrı ayrı sorulmuyor (açılışta yedi kez).
    active = store.active_sections()
    for chapter in catalog.chapters:
        hepsi = True
        for section in chapter.sections:
            if (chapter.id, section.id) not in active:
                hepsi = False
                continue
            state = store.section_state(
                chapter.id, section.id, section.exercise_ids
            )
            if state.status(section.requires_quiz, section.requires_exercises) == "completed":
                bolum += 1
                modul_basina[chapter.id] = modul_basina.get(chapter.id, 0) + 1
                bitenler.add((chapter.id, section.id))
            else:
                hepsi = False
        if hepsi and chapter.sections:
            modul += 1
    return bolum, modul, modul_basina, bitenler


def completed_sections(catalog, store) -> set[tuple[str, str]]:
    """Biten bölümlerin `(modül, bölüm)` kimlikleri.

    Ana pencere ilerleme her değiştiğinde bunu bir önceki kümeyle
    karşılaştırıp yeni bitenleri sağ alttaki kartla kutluyor.
    """
    return _completed_sections(catalog, store)[3]


# Bir patikanın bütün bölümlerini bitirince kazanılan rozetler: (patika, bölüm
# sayısı). Hem koşul (`evaluate`) hem ilerleme (`progress`) buradan.
CHAPTER_BADGES = {
    "python-complete": (PY_CHAPTER, PY_SECTION_COUNT),
    "data-explorer": (DATA_CHAPTER, DATA_SECTION_COUNT),
    "ml-complete": (ML_CHAPTER, ML_SECTION_COUNT),
    "sql-complete": (SQL_CHAPTER, SQL_SECTION_COUNT),
    "ts-complete": (TS_CHAPTER, TS_SECTION_COUNT),
    "api-complete": (API_CHAPTER, API_SECTION_COUNT),
    "api2-complete": (API2_CHAPTER, API2_SECTION_COUNT),
    "docker-complete": (DOCKER_CHAPTER, DOCKER_SECTION_COUNT),
    "git-complete": (GIT_CHAPTER, GIT_SECTION_COUNT),
    "bigdata-complete": (BIGDATA_CHAPTER, BIGDATA_SECTION_COUNT),
    "alg1-complete": (ALG1_CHAPTER, ALG1_SECTION_COUNT),
    "alg2-complete": (ALG2_CHAPTER, ALG2_SECTION_COUNT),
    "alg3-complete": (ALG3_CHAPTER, ALG3_SECTION_COUNT),
    "pylib1-complete": (PYLIB1_CHAPTER, PYLIB1_SECTION_COUNT),
    "pylib2-complete": (PYLIB2_CHAPTER, PYLIB2_SECTION_COUNT),
    "dslib-complete": (DSLIB_CHAPTER, DSLIB_SECTION_COUNT),
    "mllib-complete": (MLLIB_CHAPTER, MLLIB_SECTION_COUNT),
    "nlp1-complete": (NLP1_CHAPTER, NLP1_SECTION_COUNT),
    "nlp2-complete": (NLP2_CHAPTER, NLP2_SECTION_COUNT),
    "genai1-complete": (GENAI1_CHAPTER, GENAI1_SECTION_COUNT),
    "genai2-complete": (GENAI2_CHAPTER, GENAI2_SECTION_COUNT),
    "cicd-complete": (CICD_CHAPTER, CICD_SECTION_COUNT),
    "mlops-complete": (MLOPS_CHAPTER, MLOPS_SECTION_COUNT),
    "cs50-complete": (CS50_CHAPTER, CS50_SECTION_COUNT),
    "rust1-complete": (RUST1_CHAPTER, RUST1_SECTION_COUNT),
    "rust2-complete": (RUST2_CHAPTER, RUST2_SECTION_COUNT),
    "rust3-complete": (RUST3_CHAPTER, RUST3_SECTION_COUNT),
    "shell-complete": (SHELL_CHAPTER, SHELL_SECTION_COUNT),
    "stats1-complete": (STATS1_CHAPTER, STATS1_SECTION_COUNT),
    "abtest-complete": (STATS2_CHAPTER, STATS2_SECTION_COUNT),
    "secfund-complete": (SEC1_CHAPTER, SEC1_SECTION_COUNT),
    "crypto-complete": (SEC2_CHAPTER, SEC2_SECTION_COUNT),
    "netweb-complete": (SEC3_CHAPTER, SEC3_SECTION_COUNT),
    "sysops-complete": (SEC4_CHAPTER, SEC4_SECTION_COUNT),
    "dl1-complete": (DL1_CHAPTER, DL1_SECTION_COUNT),
    "cv-complete": (CV_CHAPTER, CV_SECTION_COUNT),
    "dl3-complete": (DL3_CHAPTER, DL3_SECTION_COUNT),
}


def evaluate(catalog, store) -> dict[str, bool]:
    """Her rozet için koşulun sağlanıp sağlanmadığını döndürür.

    Sorgular bir kez yapılıp paylaşılıyor: her rozet kendi sorgusunu
    çalıştırsaydı profil ekranı her açılışta onlarca kez veritabanına
    giderdi.
    """
    alistirma = store.solved_exercise_count()
    seri = store.streak()
    bolum, modul, modul_basina, bitenler = _completed_sections(catalog, store)
    turler = store.activity_totals()
    en_yogun = store.busiest_day_count()
    en_iyi = store.best_quiz_score()
    gecilen = store.passed_quiz_count()

    sonuc = {
        "first-exercise": alistirma >= 1,
        "ten-exercises": alistirma >= 10,
        "fifty-exercises": alistirma >= 50,
        "first-quiz": gecilen >= 1,
        "perfect-quiz": en_iyi is not None and en_iyi >= 100,
        "first-section": bolum >= 1,
        "five-sections": bolum >= 5,
        "module-complete": modul >= 1,
        "streak-3": seri >= 3,
        "streak-7": seri >= 7,
        "busy-day": en_yogun >= 5,
        "reader": turler.get("lesson", 0) >= 10,
        # Notlarım: içinde bir şey yazılı ilk not (boş not sayılmıyor).
        "first-note": store.written_note_count() >= 1,
        # Patikaya bağlı rozetler modül kimliğine bakıyor. Kimlik
        # `content/` altındaki klasör adı; modül yeniden adlandırılırsa
        # burası da değişmeli.
        "python-loops": PY_LOOP_SECTION in bitenler,
        "python-functions": PY_FUNCTION_SECTION in bitenler,
        "python-oop": PY_OOP_SECTION in bitenler,
        "two-chapters": len(modul_basina) >= 2,
        "first-table": DATAFRAME_SECTION in bitenler,
        "first-chart": CHART_SECTION in bitenler,
        "first-model": FIRST_MODEL_SECTION in bitenler,
        "honest-measure": VALIDATION_SECTION in bitenler,
        "one-object": PIPELINE_SECTION in bitenler,
        "first-filter": SQL_SELECT_SECTION in bitenler,
        "joiner": SQL_JOIN_SECTION in bitenler,
        "window-frame": SQL_WINDOW_SECTION in bitenler,
        "season-reader": TS_DECOMPOSE_SECTION in bitenler,
        "first-forecast": TS_FORECAST_SECTION in bitenler,
        "first-request": API_REQUEST_SECTION in bitenler,
        "data-pipeline": API_PIPELINE_SECTION in bitenler,
        "first-endpoint": API2_ENDPOINT_SECTION in bitenler,
        "full-resource": API2_CRUD_SECTION in bitenler,
        "model-server": API2_MODEL_SECTION in bitenler,
        "first-image": DOCKER_IMAGE_SECTION in bitenler,
        "conductor": DOCKER_COMPOSE_SECTION in bitenler,
        "first-commit": GIT_COMMIT_SECTION in bitenler,
        "branch-weaver": GIT_MERGE_SECTION in bitenler,
        "first-push": GIT_PUSH_SECTION in bitenler,
        "columnar": BIGDATA_PARQUET_SECTION in bitenler,
        "file-query": BIGDATA_DUCKDB_SECTION in bitenler,
        "first-spark": BIGDATA_SPARK_SECTION in bitenler,
        "big-o": ALG1_BIG_O_SECTION in bitenler,
        "divide-conquer": ALG1_SORT_SECTION in bitenler,
        "root-to-leaf": ALG1_TREE_SECTION in bitenler,
        "memo-table": ALG2_DP_SECTION in bitenler,
        "pathfinder": ALG2_PATH_SECTION in bitenler,
        "small-memory": ALG2_SKETCH_SECTION in bitenler,
        "downhill": ALG3_DESCENT_SECTION in bitenler,
        "centroid-finder": ALG3_KMEANS_SECTION in bitenler,
        "first-network": ALG3_NETWORK_SECTION in bitenler,
        "file-explorer": PYLIB1_PATH_SECTION in bitenler,
        "pattern-hunter": PYLIB1_REGEX_SECTION in bitenler,
        "all-at-once": PYLIB2_THREADS_SECTION in bitenler,
        "test-guard": PYLIB2_TESTS_SECTION in bitenler,
        "leak-hunter": PYLIB2_LEAK_SECTION in bitenler,
        "no-loops": DSLIB_BROADCAST_SECTION in bitenler,
        "shape-shifter": DSLIB_RESHAPE_SECTION in bitenler,
        "evidence-seeker": DSLIB_STATS_SECTION in bitenler,
        "leak-proof": MLLIB_PIPELINE_SECTION in bitenler,
        "fair-judge": MLLIB_VALIDATION_SECTION in bitenler,
        "box-opener": MLLIB_EXPLAIN_SECTION in bitenler,
        "text-to-numbers": NLP1_BAG_SECTION in bitenler,
        "first-text-classifier": NLP1_CLASSIFIER_SECTION in bitenler,
        "twin-hunter": NLP1_DUPLICATE_SECTION in bitenler,
        "meaning-coordinates": NLP2_WORD2VEC_SECTION in bitenler,
        "first-attention": NLP2_ATTENTION_SECTION in bitenler,
        "search-builder": NLP2_SEARCH_SECTION in bitenler,
        "from-noise": GENAI1_DIFFUSION_SECTION in bitenler,
        "cited-answer": GENAI1_RAG_SECTION in bitenler,
        "light-touch": GENAI1_LORA_SECTION in bitenler,
        "schema-fit": GENAI2_STRUCTURED_SECTION in bitenler,
        "first-tool-call": GENAI2_TOOLS_SECTION in bitenler,
        "layered-defence": GENAI2_INJECTION_SECTION in bitenler,
        "first-workflow": CICD_WORKFLOW_SECTION in bitenler,
        "secret-keeper": CICD_SECRETS_SECTION in bitenler,
        "first-deploy": CICD_DEPLOY_SECTION in bitenler,
        "model-archivist": MLOPS_REGISTRY_SECTION in bitenler,
        "drift-detector": MLOPS_DRIFT_SECTION in bitenler,
        "canary-watcher": MLOPS_CANARY_SECTION in bitenler,
        "harvard-mom": bool(store.setting(CS50_STARTED_SETTING)),
        "cow-says": CS50_LIBRARY_SECTION in bitenler,
        "shirt-workshop": CS50_FILES_SECTION in bitenler,
        "certified": CS50_OOP_SECTION in bitenler,
        "rust-first-compile": RUST_FIRST_SECTION in bitenler,
        "rust-owner": RUST_OWNERSHIP_SECTION in bitenler,
        "rust-first-tool": RUST_TOOL_SECTION in bitenler,
        "rust-lifetime": RUST_LIFETIME_SECTION in bitenler,
        "rust-own-iterator": RUST_ITERATOR_SECTION in bitenler,
        "rust-fearless": RUST_THREADS_SECTION in bitenler,
        "rust-own-vec": RUST_OWN_VEC_SECTION in bitenler,
        "rust-own-executor": RUST_EXECUTOR_SECTION in bitenler,
        "rust-token-smith": RUST_PROC_MACRO_SECTION in bitenler,
        "first-pipe": SHELL_PIPE_SECTION in bitenler,
        "permission-granted": SHELL_PERMISSION_SECTION in bitenler,
        "first-shell-script": SHELL_SCRIPT_SECTION in bitenler,
        "first-interval": STATS_INTERVAL_SECTION in bitenler,
        "first-ab-test": STATS_AB_SECTION in bitenler,
        "noise-hunter": STATS_CUPED_SECTION in bitenler,
        "salted-password": SEC_PASSWORD_SECTION in bitenler,
        "threat-mapper": SEC_THREAT_SECTION in bitenler,
        "caesar-broken": SEC_CAESAR_SECTION in bitenler,
        "sealed-packet": SEC_AEAD_SECTION in bitenler,
        "shared-secret": SEC_DH_SECTION in bitenler,
        "wall-builder": SEC_FIREWALL_SECTION in bitenler,
        "query-sealer": SEC_SQLI_SECTION in bitenler,
        "first-scan": SEC_SCAN_SECTION in bitenler,
        "log-keeper": SEC_LOG_SECTION in bitenler,
        "trail-follower": SEC_FORENSICS_SECTION in bitenler,
        "trained-by-hand": DL_LINEAR_SECTION in bitenler,
        "loop-master": DL_LOOP_SECTION in bitenler,
        "digit-reader": DL_DIGITS_SECTION in bitenler,
        "first-convnet": CV_FIRST_CNN_SECTION in bitenler,
        "borrowed-knowledge": CV_TRANSFER_SECTION in bitenler,
        "first-detector": CV_DETECTOR_SECTION in bitenler,
        "all-attention": DL_ATTENTION_SECTION in bitenler,
        "forger-and-detective": DL_GAN_SECTION in bitenler,
        "fault-hunter": DL_FAULT_SECTION in bitenler,
    }
    for rozet, (patika, sayi) in CHAPTER_BADGES.items():
        sonuc[rozet] = modul_basina.get(patika, 0) >= sayi
    return sonuc


def progress(catalog, store) -> dict[str, tuple[int, int]]:
    """Sayıyla ölçülen rozetlerin ilerlemesi: (şimdiki, hedef).

    Profildeki "Sıradaki" satırı bunu kullanıyor ("9 / 19"). Tek bir
    bölüme ya da olaya bağlı rozetlerin ara durumu yok, listede değiller.
    """
    alistirma = store.solved_exercise_count()
    seri = store.streak()
    bolum, _modul, modul_basina, _bitenler = _completed_sections(catalog, store)
    sonuc = {
        "ten-exercises": (alistirma, 10),
        "fifty-exercises": (alistirma, 50),
        "five-sections": (bolum, 5),
        "streak-3": (seri, 3),
        "streak-7": (seri, 7),
    }
    for rozet, (patika, sayi) in CHAPTER_BADGES.items():
        sonuc[rozet] = (min(modul_basina.get(patika, 0), sayi), sayi)
    return sonuc


def award_new(catalog, store, path) -> list[dict]:
    """Koşulu sağlanmış ama henüz kaydedilmemiş rozetleri kaydeder.

    Döndürdüğü liste yeni kazanılan rozetlerin tanımları. Kazanım önce
    yalnızca profil ekranı açılınca (`collect`) kaydediliyordu; bildirim de
    bu yüzden ancak profile bakınca düşüyordu — o sırada rozet zaten
    ekrandaydı. Ana pencere bunu ilerleme her değiştiğinde çağırıyor.
    """
    durumlar = evaluate(catalog, store)
    kayitlar = store.earned_badges()
    yeni = []
    for tanim in load_definitions(path):
        rozet_id = tanim.get("id", "")
        if durumlar.get(rozet_id, False) and rozet_id not in kayitlar:
            store.award_badge(rozet_id)
            yeni.append(tanim)
    return yeni


def collect(catalog, store, path) -> list[Badge]:
    """Tanımları durumla birleştirip listeler.

    Yeni kazanılan rozetlerin tarihi bu çağrıda kaydediliyor; profil ekranı
    her açıldığında kontrol edilmiş oluyor.
    """
    durumlar = evaluate(catalog, store)
    kayitlar = store.earned_badges()

    sonuc = []
    for tanim in load_definitions(path):
        rozet_id = tanim.get("id", "")
        kazanildi = durumlar.get(rozet_id, False)
        if kazanildi and rozet_id not in kayitlar:
            store.award_badge(rozet_id)
            kayitlar = store.earned_badges()
        sonuc.append(
            Badge(
                id=rozet_id,
                icon=tanim.get("icon", "●"),
                title=tanim.get("title", {}),
                description=tanim.get("description", {}),
                # Kazanılmış rozet geri alınmaz: patikaya bölüm eklenince
                # koşul yeniden sağlanana kadar kaybolurdu.
                earned=kazanildi or rozet_id in kayitlar,
                earned_at=kayitlar.get(rozet_id, ""),
                medal=tuple((tanim.get("medal") or ["circle", "bronze"])[:2]),
            )
        )
    return sonuc
