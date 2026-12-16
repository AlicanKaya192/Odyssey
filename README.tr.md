<div align="right">
  <b>Türkçe</b> · <a href="./README.md">English</a>
</div>

<p align="center">
  <img src="docs/media/banner_tr.png" alt="Odyssey: koyu gökte yayını germiş bir sentor, üzerinde altınla çizilmiş Yay takımyıldızı; altında Odyssey yazısı ve “Sıfırdan yapay zekâya, adım adım”" width="100%">
</p>

<p align="center">
  <a href="https://github.com/AlicanKaya192/Odyssey/releases"><img alt="Sürüm 2.1.0" src="https://img.shields.io/badge/S%C3%9CR%C3%9CM-2.1.0-F6C22B?style=for-the-badge&labelColor=1A1A18"></a>
  <img alt="Windows 10 ve 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-F6C22B?style=for-the-badge&labelColor=1A1A18">
  <img alt="Python 3.10 ile 3.14 arası" src="https://img.shields.io/badge/Python-3.10%E2%80%933.14-F6C22B?style=for-the-badge&logo=python&logoColor=white&labelColor=1A1A18">
  <img alt="Qt 6 ve PySide6 ile yapıldı" src="https://img.shields.io/badge/Qt%206-PySide6-F6C22B?style=for-the-badge&logo=qt&logoColor=white&labelColor=1A1A18">
  <br>
  <a href="LICENSE"><img alt="MIT lisansı" src="https://img.shields.io/github/license/AlicanKaya192/Odyssey?style=for-the-badge&label=L%C4%B0SANS&color=F6C22B&labelColor=1A1A18"></a>
  <img alt="Türkçe ve İngilizce" src="https://img.shields.io/badge/D%C4%B0L-TR%20%7C%20EN-F6C22B?style=for-the-badge&labelColor=1A1A18">
  <img alt="Çevrimdışı çalışır" src="https://img.shields.io/badge/%C3%87ALI%C5%9EIR-%C3%87EVR%C4%B0MDI%C5%9EI-F6C22B?style=for-the-badge&labelColor=1A1A18">
  <a href="https://github.com/AlicanKaya192/Odyssey/stargazers"><img alt="GitHub yıldızları" src="https://img.shields.io/github/stars/AlicanKaya192/Odyssey?style=for-the-badge&logo=github&color=F6C22B&labelColor=1A1A18"></a>
  <a href="https://hub.xerj.org/contributors/AlicanKaya192"><img alt="XERJ Corpus Hub katkıcısı" src="https://hub.xerj.org/contributors/AlicanKaya192/badge.svg"></a>
</p>

Python, Git, algoritmalar, Python ekosisteminin temel kütüphaneleri, veri bilimi, makine öğrenmesi, SQL, zaman serileri, API, Docker, büyük veri ve bunların arkasındaki matematiği bölüm bölüm öğreten, çevrimdışı çalışan bir masaüstü uygulaması.

Her bölümde konu anlatımı, ders notları, sınav ve kod alıştırmaları var; matematik bölümlerinde alıştırma yerine çizim kâğıdında çözülen problemler var. Bir bölümü tamamlamak için sınavı geçmek ve alıştırmaları çözmek gerekiyor. Kod uygulamanın içinde yazılıyor; program onu çalıştırıyor, ardından çıktısını, oluşturduğu değişkenleri ve tanımladığı fonksiyonları kontrol ediyor. Yapay zeka kullanılmıyor — her kontrol önceden tanımlıdır ve deterministik olarak değerlendirilir, yani aynı kod her zaman aynı sonucu verir.

## İçeriden bir bakış

**Açılış.** Uygulama yüklenirken Odyssey'in maskotu, okçu bir sentor, dörtnala gelip yayını geriyor; yıldızlar yanıp Yay takımyıldızını çiziyor, ok bırakılıyor ve Odyssey yazısı beliriyor. Yaklaşık üç saniye sürüyor; `Esc`'ye basarak ya da tıklayarak geçebilirsiniz.

<p align="center">
  <img src="docs/media/startup_tr.gif" alt="Açılış animasyonu: sentor dörtnala gelip yayını geriyor, üzerinde Yay takımyıldızının yıldızları yanıyor, ok uçuyor, Odyssey yazısı çıkıyor ve Öğrenme Yolu açılıyor" width="880">
</p>

**Konu anlatımları** formüller, şekiller ve sayfanın başlık listesiyle geliyor; nereye kadar okuduğunuzu hatırlıyor.

<p align="center">
  <img src="docs/media/lesson_tr.gif" alt="Lojistik Regresyon dersini formülleri ve şekilleriyle aşağı kaydırmak" width="880">
</p>

**Alıştırmalar** kodunuzu uygulamanın içinde çalıştırıyor. Sonuç editörün altındaki terminalde görünüyor; kod bir grafik çizdiyse solda açılıyor.

<p align="center">
  <img src="docs/media/exercise_tr.gif" alt="Bir alıştırmada kodu yazıp çalıştırmak: terminalde sonuç, solda kodun çizdiği grafik" width="880">
</p>

**Git, API ve Docker alıştırmaları** da aynı yerde. Git komutları, Git kurulu olmadan Git gibi davranan yerleşik bir terminale yazılıyor ve hedefler tuttukça işaretleniyor; API alıştırmaları programın içindeki bir alıştırma sunucusuna istek atıyor, internet gerekmiyor; Docker Desktop açıksa Docker alıştırmaları imajınızı gerçekten derleyip çalıştırıyor; Rust alıştırmaları kurduğunuz gerçek Rust derleyicisiyle derleniyor, serde, clap ve tokio programla geliyor. Bir alıştırma birden fazla dosyadan oluşabiliyor, her dosya kendi sekmesinde.

**Adım adım** kodunuzu satır satır oynatıyor: editörde sıradaki satır işaretleniyor, altta bütün değişkenler — yeni gelen yeşil, değişen sarı — ve o ana kadarki çıktı görünüyor. Kodunuz boşsa ya da nereden başlayacağınızı bilmiyorsanız **örnek çözüme** geçip doğrusunun nasıl ilerlediğini izleyebiliyorsunuz; kendi kodunuz yerinde kalıyor.

<p align="center">
  <img src="docs/media/trace_tr.gif" alt="Bir döngü yazıp Adım adım'a basmak ve değişkenler ile çıktı değişirken satır satır ilerlemek, sonra örnek çözüme geçmek" width="880">
</p>

**Terimler** derste ilk geçtikleri yerde noktalı altı çizgiyle işaretli; üzerine gelince sayfadan çıkmadan kısa açıklaması görünüyor. Bütün terimler **Hakkında › Sözlük**'te; `Ctrl+K` ile de bulunuyor.

<p align="center">
  <img src="docs/media/glossary_tr.gif" alt="Fonksiyonlar dersinde altı çizili terimlerin üzerine gelip açıklamalarını görmek, sonra Ctrl+K ile parametre arayıp Sözlük'te ona gitmek" width="880">
</p>

**Sınavlar** her bölümü kapatıyor. Fareyle ya da klavyeyle (`1–4` veya `A–D`, sonra `Enter`) cevaplıyorsunuz; her cevaptan sonra doğrusu ve açıklaması çıkıyor. Başlangıç kartında önceki denemelerinizin özeti, sonuçta kaç doğru, yanlış ve boş bıraktığınız var. Bir alıştırmada üç kez üst üste takılırsanız **Takıldın mı?** kartı sizi dersin ilgili kısmına yönlendiriyor.

<p align="center">
  <img src="docs/media/quiz_tr.gif" alt="En iyi ve son puanı gösteren sınav başlangıç kartı, klavyeyle cevaplanan dört soru, sonra doğru, yanlış, boş ve süreyi gösteren sonuç kartı" width="880">
</p>

**Bir kısmını zaten biliyor musunuz?** Patikanın başındaki isteğe bağlı seviye tespit sınavı her bölümden dört soru soruyor ve bildiğiniz bölümleri açıyor; gerçekten olduğunuz yerden başlıyorsunuz. Açılan bölümler tamamlanmış sayılmıyor.

<p align="center">
  <img src="docs/media/placement_tr.gif" alt="Python yolundan seviye tespit sınavını açmak, soruları cevaplamak, bilinen bölümleri listeleyen sonuç ve açılan bölümleriyle yol" width="880">
</p>

**Matematik problemleri** çizim kâğıdında elle çözülüyor. Yalnızca cevap denetleniyor; çözünce ya da iki yanlıştan sonra çözüm yolları solda açılıyor, kendi adımlarınızla karşılaştırabiliyorsunuz.

<p align="center">
  <img src="docs/media/problem_tr.gif" alt="Bir logaritma denklemini çizim kâğıdında çözmek, cevabı denetlemek ve çözüm yollarını açmak" width="880">
</p>

**Notlar** dersin yanında alınıyor: sayfadan bir cümle alıntılayın, kendi sözlerinizi ekleyin; yazdıkça kaydediliyor. **Notlar** ekranı hepsini patikalara göre ve kendi klasörlerinizde topluyor; genel arama (`Ctrl+K`) onları da buluyor, notlarınızı indirip yükleyebiliyorsunuz.

<p align="center">
  <img src="docs/media/notes_tr.gif" alt="Paketler ve Ortamlar dersinde not panelini açmak, bir cümle alıntılamak, not yazmak ve notu Notlar ekranında açmak" width="880">
</p>

**Rotalar** hedefinize göre bir sıra öneriyor — sıfırdan başlamak, veri bilimine geçmek, veri mühendisi ya da ML mühendisi olmak. Her adım neleri kapsadığını, sonunda neler yapabileceğinizi ve yaklaşık süresini söylüyor; odaklanılacak bölümler tek tıkla açılıyor.

<p align="center">
  <img src="docs/media/roadmap_tr.gif" alt="Sıfırdan başlıyorum rotasını kaydırmak, ardından Veri Bilimci rotasına ve odaklanılacak bölümlerine geçmek" width="880">
</p>

**Bir bölümü bitirmek ya da rozet kazanmak** üst çubuğun hemen altında bir kartla kutlanıyor.

<p align="center">
  <img src="docs/media/celebration_tr.gif" alt="Üst çubuğun altında art arda beliren bir bölüm kartı ve iki rozet kartı" width="460">
</p>

**Güncellemeler** siz çalışmaya devam ederken kendi penceresinde iniyor: sentor koşarken boyut, hız ve kalan süre görünüyor; bitince okunu atıyor ve yeni sürüm kuruluyor.

<p align="center">
  <img src="docs/media/update_tr.gif" alt="Yeni sürüm bildirimi, ardından koşan sentor ve yüzde, megabayt ve hızla ilerleyen indirme penceresi" width="880">
</p>

**Kapatırken** onay istiyor; ilerlemenizin kaydedildiğini ve serinizin bugün güvende olup olmadığını söylüyor.

<p align="center">
  <img src="docs/media/exit_tr.gif" alt="Hilalin altında el sallayan sentorlu çıkış penceresi, Vazgeç ve Çık düğmeleri" width="880">
</p>

## Başlarken

**1. Kurulum dosyasını indirin.** [Releases](https://github.com/AlicanKaya192/Odyssey/releases) sayfasından `Odyssey-<sürüm>-setup.exe` dosyasını alın. Windows 10 veya 11, 64-bit. Yönetici yetkisi gerekmiyor.

**2. Çalıştırın.** Odyssey kendi kullanıcı hesabınıza, `%LOCALAPPDATA%\Programs\Odyssey` altına kuruluyor; Başlat menüsüne ve — kutuyu kaldırmazsanız — masaüstüne kısayol koyuyor. Bundan sonra kısayoldan açıyorsunuz.

**3. Windows ilk seferde uyarı verebilir.** "Windows kişisel bilgisayarınızı korudu" yazan mavi bir kutu çıkıyor. Bu SmartScreen ve sebebi kurulum dosyasının **imzalı olmaması**: Windows yayıncının kim olduğunu göremiyor, o yüzden daha önce görmediği her programa aynı uyarıyı veriyor. **Ek bilgi**'ye, ardından **Yine de çalıştır**'a tıklayın. Akıllı Uygulama Denetimi açıksa Windows kurulum dosyasını tamamen engelleyebilir; imzalı sürümler yolda, ayrıntı için [kod imzalama politikasına](CODE_SIGNING.tr.md) bakın.

**Çıkardığınız bir klasörden mi geliyorsunuz?** 0.8.2.1'e kadarki sürümler sizin çıkardığınız bir zip'ti. Üstüne elle kurmayın, uygulamanın içinden güncelleyin: yeni sürümü kuruyor, eski klasördeki program dosyalarını kaldırıyor ve ilerlemenizi koruyor. 0.8.2.1'den eski bir sürüm önce 0.8.2.1'i, ardından kurulumu öneriyor.

### İlerlemeniz uygulamanın dışında duruyor

Yaptığınız her şey — ilerlemeniz, sınav notlarınız, yazdığınız kodlar, notlarınız, profiliniz ve seçtiğiniz fotoğraf — uygulama klasöründe değil, `%APPDATA%\Odyssey\` içinde saklanıyor.

Bu ayrım bilinçli: yeni sürüm kurmak, kaldırmak ya da yeniden kurmak ilerlemenize dokunmuyor. Güncellediğinizde kaldığınız yerden devam ediyorsunuz.

### Güncelleme

Odyssey her açılışta yeni bir sürüm çıkıp çıkmadığına bakıyor; açık bırakırsanız üç saatte bir yeniden bakıyor. Yeni sürüm varsa haber veriyor ve kurmayı öneriyor.

**Güncelle**'ye bastığınızda uygulama yeni kurulum dosyasını indiriyor, sağlam geldiğini denetliyor ve kapanıyor; kurulum kendiliğinden tamamlanıyor ve Odyssey yeniden açılıyor. İlerlemenize dokunulmuyor. 0.9.1'den itibaren güncelleme kurulum dosyasının tamamını değil, yalnızca değişen dosyaları indiriyor.

Güncelleme başlatılamıyorsa — örneğin diskte yer yoksa — uygulama sebebini söylüyor ve sürüm sayfasını veriyor. Elle yapmak her zaman aynı şey: yeni kurulum dosyasını indirip çalıştırmak.

Denetimi **Ayarlar › Güncelleme** bölümünden kapatabilirsiniz. Kapalıyken uygulama ağa hiç çıkmıyor.

### Kaldırma

**Ayarlar › Uygulamalar › Yüklü uygulamalar › Odyssey › Kaldır** uygulamayı kaldırıyor. `%APPDATA%\Odyssey\` içindeki ilerlemeniz yerinde kalıyor, sonradan kurarsanız kaldığınız yerden devam ediyorsunuz; her şeyi silmek istiyorsanız o klasörü de silin.

## Durum

Sürüm `2.1.0`; `2.0.0` yeni tasarımla gelen ilk sürüm, `1.0.0` ise açık betadan (0.7.1 – 0.9.3) sonraki ilk tam sürümdü. Motor — öğrenme yolları, konu anlatımı, sınavlar, alıştırma çalıştırıcısı, ilerleme takibi, güncellemeler — tamam; yeni patikalar `2.x` sürümleriyle gelmeye devam ediyor.

**Bugünkü içerik:** yirmi bir patika **tamamlandı** — Python Temelleri (on dokuz bölüm; paketler ve ortamlardan JSON'a ve veritabanına), CS50 Python (Harvard'ın CS50 Python ile Programlamaya Giriş dersinden uyarlanmış on bir bölüm; her haftanın ders videosu İngilizce ve Türkçe altyazılı, iki dilde ders ve haftanın problem seti), Git (on yedi; ilk commit'ten dallara, GitHub'a ve kaybolanı kurtarmaya), üç modüllü Algoritmalar (Temel Algoritmalar ve Veri Yapıları, on yedi bölüm; Algoritma Teknikleri ve Graflar, on yedi; Veri Bilimi ve Makine Öğrenmesi Algoritmaları, yirmi üç; her model NumPy ile sıfırdan yazılıp scikit-learn ile karşılaştırılıyor), dört modüllü Temel Kütüphaneler (Python Kütüphaneleri: Başlangıç, standart kütüphaneyle on yedi bölüm; Python Kütüphaneleri: İleri, on sekiz; Veri Bilimi Kütüphaneleri, on yedi, NumPy, pandas, Matplotlib, seaborn ve SciPy; Makine Öğrenmesi Kütüphaneleri, on yedi, scikit-learn, statsmodels ve LightGBM), Veri Bilimi (on), Makine Öğrenmesi (on üç), SQL (on altı; SQL Server'ı kurmaktan pencere fonksiyonlarına, dizinlere, görünümlere ve saklı yordamlara), Zaman Serileri (yirmi üç; tarihlerle çalışmaktan tahmine, tahmin aralıklarına ve anomali tespitine), iki modüllü Matematik (Temel Matematik, yirmi sekiz bölüm; Yapay Zekanın Matematiği, otuz iki), iki modüllü API (REST API Kullanmak, on yedi; FastAPI ile REST API Yazmak, on sekiz), Docker (on yedi; imajlardan Compose'a ve bir Python API'sini paketlemeye), Büyük Veri (on yedi; belleği ölçmekten Parquet'e, DuckDB'ye, dask'a, Spark'a ve akan veriye) ve iki modüllü Doğal Dil İşleme (NLP Temelleri, on yedi bölüm; metni temizlemekten sınıflandırmaya, konulara ve bilgi çıkarmaya; Gömmeler ve Dil Modelleri, on yedi; kelime vektörlerinden transformer bloğuna, NumPy ile sıfırdan) ve iki modüllü GenAI ve Prompt Mühendisliği (Üretken Yapay Zekâ Temelleri, on yedi bölüm; otomatik kodlayıcı, GAN ve difüzyondan RAG'e, ince ayara ve LoRA'ya; Prompt Mühendisliği ve LLM Uygulamaları, on yedi; net talimat ve yapılı çıktıdan araç çağırmaya, ajanlara, prompt injection savunmasına ve bir destek asistanına; arkasında hiçbir yapay zekâ servisi olmadan) ve iki modüllü Sistem Tasarımı (CI/CD ve DevOps, on yedi bölüm; otomatik testlerden baştan sona bir GitHub Actions hattına; MLOps ve ML Sistem Tasarımı, on yedi; tekrarlanabilir eğitimden ve model kaydından kaymaya, kanarya yayınına ve modeli her ay yeniden eğiten bir hatta) ve üç modülde Rust (Rust Temelleri, on dokuz bölüm; kurulumdan sahipliğe, hata yönetimine ve bir komut satırı aracına; Rust'ta Derinleşmek, on yedi; generic ve trait'lerden iş parçacıklarına, serde ve clap'e; İleri Rust, yirmi; unsafe ve atomiklerden kendi async çalıştırıcına, tokio'ya, makrolara ve FFI'a) ve Komut Satırı (on yedi bölüm; dosya sisteminden borulara, grep ve find'a, izinlere, betiklere ve çıkış kodlarına, programın içindeki bir Linux terminalinde) ve iki modüllü İstatistik ve A/B Testi (İstatistiksel Çıkarım, on yedi bölüm; örneklem ve dağılımlardan güven aralığına, hipotez testlerine ve güce; Deney Tasarımı ve A/B Testi, on yedi; deneyi kurmaktan sıralı bakmaya, çoklu karşılaştırmaya, CUPED'e, ağ etkisine ve son karara) ve dört modüllü Python ile Siber Güvenlik (Güvenlik Temelleri, on yedi bölüm; Kriptografi, on dokuz; özet ve HMAC'ten RSA'ya, Diffie-Hellman'a, imzaya ve TLS'e; Ağ ve Web Güvenliği, on yedi; güvenlik duvarı ve DNS'ten OWASP Top 10'a, SQL enjeksiyonuna, XSS'e, CSRF'e ve SSRF'e; Sistem Güvenliği ve Operasyon, on dokuz; bellek güvenliği ve sırlardan saldırı tespitine, olay müdahalesine, adli bilişime ve sorumlu açıklamaya; savunma tarafından, ağa hiç çıkmadan) ve üç modüllü Derin Öğrenme (Derin Öğrenmenin Temelleri, on yedi bölüm; tensörlerden otomatik türeve, eğitim döngüsüne ve kaydetmeye; Bilgisayarlı Görü, on yedi; evrişimli ağlardan transfer öğrenmeye, nesne algılamaya ve bölütlemeye; Diziler, Üretken Modeller ve Dağıtım, on yedi; dizilerden dikkat ve Transformer'a, üretici modellere, LoRA'ya, dışa aktarmaya ve nicemlemeye; gerçek PyTorch ile, işlemcide). 696 bölüm, 17893 sınav sorusu, 3291 alıştırma (85'i Git, 85'i Linux terminalinde), 300 matematik problemi, 1397 ders notu, 668 terimlik bir sözlük ve 153 rozet; tamamı Türkçe ve İngilizce.

**Yirmi bir öğrenme patikası** tanımlı ve hepsi tamamlandı.

**Çalışanlar:** sentor maskotlu açılış animasyonu, öğrenme patikaları, bölüm içi başlık listesi ve okuma takibiyle konu anlatımı, ders notları, süreli sınavlar, Python, SQL, Git, Linux komut satırı, FastAPI, Docker ve GitHub Actions için otomatik kontrollü alıştırmalar (SQL kendi SQL Server'ınızda çalışıyor ve her deneme geri alınıyor, Git yerleşik bir terminalde, Docker derlemeleri için Docker Desktop gerekiyor), birden fazla dosyadan oluşan alıştırmalar, alıştırma API sunucusu ve tarayıcıda denenebilen canlı FastAPI sunucusu, kademeli ipuçları, hatalı satırı editörde işaretleyen hata açıklamaları, kodunuzu ve örnek çözümü adım adım izleme, derslerin içinde açıklaması görünen terimler sözlüğü, takılınca dersin ilgili kısmına yönlendirme, bildiğiniz bölümleri açan seviye tespit sınavı, çizim kâğıdında çözülen ve adım adım çözüm yolları olan matematik problemleri, önerilen çalışma rotaları, Windows bildirimi olarak gelen seri hatırlatmaları, sırayla açılan bölümler, kalıcı ilerleme kaydı, kendi notlarınız ve genel arama (`Ctrl+K`), kazanınca bir kartla kutlanan 153 rozet, XP, seviyeler ve profilde gösterilebilen unvanlar, Pomodoro ve başka düzenlerle çalışma zamanlayıcısı, alıştırma ve sınavlarda geçmiş denemeler, klavyeyle cevaplanabilen sınavlar, tam ekran okuma odağı, seviyeniz, rozetleriniz ve çalışma takviminizle paylaşım kartı, ilerlemeyi başka bir bilgisayara taşıma ve günlük yedek, alıştırmaların bıraktığı veritabanlarını ve imajları silen Ayarlar › Depolama sayfası, teknik, kod, vaka, davranışsal, İngilizce ifade ve sesli provalarıyla, neye çalışmanız gerektiğini söyleyen Mülakat Provası (teknik ve kod soruları bitirdiğiniz patikalardan; kod provasında kod izleme ve hatalı satırı bulma, vaka provasında adım adım makine öğrenmesi kararları), yeni gelenler için tanıtım turu, etkinlik takvimi, kendi fotoğrafınızı seçebildiğiniz profil, Türkçe/İngilizce arayüz ve içerik, açık/koyu tema, ayarlanabilir yazı boyu, uygulama içinden güncelleme, kilidi ve sınav süresini kaldırma seçenekleri.

**Henüz yok:** kalan patikaların içeriği ve macOS'ta bazı özellikler (aşağıda).

Yol haritası [CHANGELOG.md](CHANGELOG.md) dosyasında ilerliyor.

## Kaynak koddan çalıştırma

- Windows 10 / 11
- Python 3.10 – 3.14 (temiz bir CPython kurulumu)

Anaconda'nın Python'unu kullanmayın. Anaconda kendi MSVC çalışma zamanı kütüphanelerini taşıyor; Qt'nin DLL'leri onları yüklediğinde uygulama açılmıyor.

```bash
py -3.14 tools/setup_env.py
```

Bu komut hem uygulamanın çalıştığı ortamı hem de alıştırmaların çalıştığı ayrı ortamı kuruyor. Ardından:

```bash
.venv\Scripts\python app\main.py
```

## macOS'ta kurulum

macOS sürümü deneysel. Odyssey Apple Silicon'lu (M1 ve sonrası) ve Intel işlemcili Mac'lerde çalışıyor. [Sürümler sayfasından](https://github.com/AlicanKaya192/Odyssey/releases) Apple Silicon için `Odyssey-<sürüm>-macos-arm64.dmg`, Intel için `Odyssey-<sürüm>-macos-x86_64.dmg` dosyasını indirin (Apple menüsü › Bu Mac Hakkında'da “Çip Apple M…” ya da “İşlemci … Intel” yazar), açın ve Odyssey'i Uygulamalar klasörüne sürükleyin.

Odyssey Apple tarafından imzalanmadı (bunun için ücretli bir Apple geliştirici hesabı gerekiyor). Bu yüzden ilk açılışta macOS uygulamayı doğrulayamadığını söyleyip açmıyor. Bir kez izin vermeniz yeterli:

1. Uygulamalar klasöründe Odyssey'e çift tıklayın ve uyarıyı **Bitti** ile kapatın.
2. **Sistem Ayarları › Gizlilik ve Güvenlik**'i açıp Güvenlik bölümüne kadar aşağı kaydırın.
3. Odyssey'in engellendiğini söyleyen satırın yanındaki **Yine de Aç**'a basın ve parolanızla ya da Touch ID ile onaylayın.

Bu ekranların yazısı macOS sürümüne göre biraz değişebilir. Bundan sonra Odyssey her uygulama gibi açılıyor. macOS bunun yerine uygulamanın "hasarlı" olduğunu söylerse Terminal'de bir kez `xattr -dr com.apple.quarantine /Applications/Odyssey.app` çalıştırıp yeniden açın.

macOS'ta ilerlemeniz `~/Library/Application Support/Odyssey` klasöründe tutuluyor. SQL alıştırmaları şimdilik yalnızca Windows'ta çalışıyor (Windows oturum açmasıyla SQL Server istiyor). Seri hatırlatmaları macOS bildirimi olarak “Script Editor” adıyla geliyor; açtıysanız Odyssey'i silmeden önce Ayarlar'dan kapatın, küçük zamanlanmış görev de silinsin. Yeni sürüm çıkınca **Güncelle**'ye basmanız yeterli: Odyssey yeni `.dmg`'yi indirip açıyor ve kapanıyor, siz de Odyssey'i Uygulamalar'a sürükleyip eskisinin yerine koyuyorsunuz (1.8.0'den sonra; 1.8.0'in kendisi için `.dmg`'yi sürümler sayfasından indirin). Docker ve Rust alıştırmaları, Windows'taki gibi Mac'te kurulu Docker Desktop ve Rust istiyor. SQL ve Docker dışındaki bütün alıştırmalar (Git, API ve Rust dahil) Mac'te otomatik denetimden geçiyor: başlangıç kodu düşüyor, çözüm ve son ipucu iki dilde geçiyor. Docker alıştırmaları, adım adım izleme ve sınav çözme Mac'te henüz denenmedi.

### macOS'ta kaynak koddan çalıştırma

Kaynak koddan çalıştırmak için [python.org](https://www.python.org/downloads/macos/)'dan Python 3.14 (Anaconda değil) ve Git gerekiyor:

```bash
git clone https://github.com/AlicanKaya192/Odyssey.git
cd Odyssey
python3.14 tools/setup_env.py
.venv/bin/python app/main.py
```

Kaynak koddan çalıştırırken yeni sürümleri `git pull` ile alın.

## Diller

Arayüz ve içerik Türkçe ve İngilizce. Ayarlardan istediğiniz an değiştirebilirsiniz, uygulamayı yeniden başlatmaya gerek yok. Kendiniz seçene kadar uygulama, Türkçe bir bilgisayarda Türkçe, diğerlerinde İngilizce açılıyor. Bir bölümün İngilizce çevirisi henüz yoksa Türkçesi gösterilir ve üstte bunu belirten bir uyarı çıkar.

## Alıştırmalar nasıl kontrol ediliyor?

Kodunuz ayrı bir işlemde, izole bir çalışma klasöründe çalıştırılır. Ardından çıktısı, oluşturduğu değişkenler ve tanımladığı fonksiyonlar beklenen değerlerle karşılaştırılır. Kontrollerin tamamı önceden tanımlıdır; kod değerlendirmesinde herhangi bir dış servis kullanılmaz.

**Not:** Bu bir güvenlik sandbox'ı değildir. Kendi yazdığınız kodu kendi bilgisayarınızda çalıştırıyorsunuz. Sistemin sağladığı şey izole bir çalışma klasörü, zaman aşımı sınırı, çıktı sınırı ve kodun hata vermesi durumunda uygulamanın çökmemesidir.

## İnternet

Öğrenmeyle ilgili her şey çevrimdışı çalışır: dersler, ders notları, sınavlar, alıştırmalar ve ilerlemeniz. Hiçbiri bizim bir sunucumuza uğramaz, ilerlemeniz bilgisayarınızdan çıkmaz; API alıştırmaları programın içinde çalışan bir alıştırma sunucusuyla konuşur. Üç istisna başka programlardan gelir: Docker Desktop, Docker patikasının iki taban imajını Docker Hub'dan indirir; `rustup`, kurarken Rust derleyicisini indirir; API Yazmak alıştırmasında başlattığınız FastAPI sunucusunun `/docs` sayfası arayüzünü tarayıcınızda `cdn.jsdelivr.net`'ten yükler. CS50 Python ders videoları programın içinde YouTube'dan oynatılır; altyazıları programla birlikte gelir.

Uygulama yalnızca güncelleme denetimini açık bırakırsanız ağa çıkar: yukarıda anlatılan sürüm denetimi için ve onunla birlikte, Hakkında sayfasında görünen, Odyssey'in GitHub'daki yıldız sayısını okumak için. İki istekte de hiçbir bilgi gönderilmez — kimlik, ilerleme, kullanım verisi yok — ve dosya yalnızca siz Güncelle'ye bastığınızda iniyor. Denetim kapalıyken uygulama ağa hiç çıkmaz.

"Bağlantılarım" ve "Ekstra İçerikler" sekmelerindeki adresler uygulamanın içinde açılmaz; tıklandığında sistemin tarayıcısına devredilir.

## Katkıda bulunma

Sorun bildirimleri ve pull request'ler açığa açık. Önce [CONTRIBUTING.md](CONTRIBUTING.md) ve [Davranış Kuralları](CODE_OF_CONDUCT.md) dosyalarını okuyun. Güvenlik bildirimlerinin ayrı bir yolu var: [SECURITY.md](SECURITY.md). Sürümlerin nasıl derlenip imzalandığı: [CODE_SIGNING.tr.md](CODE_SIGNING.tr.md).

## Lisans

MIT Lisansı — Telif hakkı (c) 2026 Alican Kaya. Ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

Ders içeriği [Data Science Roadmap](https://github.com/AlicanKaya192/Data-Science-RoadMap) projesinden geliyor ve aynı lisansa tabi.
