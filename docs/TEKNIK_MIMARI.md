# Arar — Teknik Mimari

Bu belge Arar'ın yazılım mimarisini, tanıma yöntemlerini, eşzamanlılık modelini ve veri
bütünlüğü güvencelerini teknik değerlendirme ve bakım amacıyla açıklar.

**Geliştiren:** ZORKAS A.Ş.

---

## 1. Tasarım ilkeleri

| İlke | Uygulama |
| --- | --- |
| **Tam çevrimdışı çalışma** | Uygulamanın ağ bağlantısı açması girişte engellenir; tüm bağımlılıklar ve OCR modeli yereldir. Ağ paylaşımlarındaki klasörlere yalnızca işletim sisteminin dosya sistemi üzerinden erişilir. |
| **İnsan onayı** | Kesin olmayan her karar kullanıcıya sunulur; düşük güven hiçbir zaman otomatik kapak üretmez. |
| **Veri kaybı olmaması** | Sayfalar sessizce atılmaz, kaynak dosyalar değiştirilmez, mevcut çıktıların üzerine yazılmaz. |
| **Şablondan bağımsızlık** | Barkod numarası, mühür tasarımı veya sayfa düzeni için önceden tanımlı şablon gerekmez. |
| **Kayıpsız çıktı** | Belgeler orijinal PDF sayfaları kopyalanarak üretilir; yeniden sıkıştırma veya rasterleştirme yapılmaz. |
| **Dayanıklılık** | Kuyruk ve kararlar kalıcıdır; kesintiden sonra işlemler kaldığı yerden sürdürülür. |

## 2. Modül yapısı

```text
main.py
 ├─ local_dependencies.py      libs/ yalıtımı ve platform doğrulaması
 ├─ arar/offline.py            ağ engeli, dosya yolu doğrulaması
 └─ arar/app.py                Tkinter arayüzü, olay döngüsü, iş parçacığı koordinasyonu
     ├─ arar/scanning.py       klasör izleme, SQLite kuyruk, arka plan analizi, arşivleme
     │   └─ arar/exporter.py   kayıpsız PDF yazımı, işlem raporu
     ├─ arar/parallel.py       birden fazla sayfanın aynı anda analizi (yardımcı işlemler)
     ├─ arar/detection.py      sayfa görüntüleme ve sayfa kararı
     │   ├─ arar/separators.py renkli ayraç sayfası tespiti
     │   ├─ arar/barcodes.py   barkod bölgesi bulma, Code 39 / Code 128 çözme
     │   ├─ arar/report_ocr.py başlık OCR'ı (Tesseract)
     │   └─ arar/stamps.py     mühür tespiti ve renk sınıflandırması
     └─ arar/models.py         ayarlar, sayfa sonucu, gruplama kuralları
```

| Modül | Sorumluluk |
| --- | --- |
| `app.py` | Ana pencere, ayarlar penceresi, önizleme, kullanıcı kararları; arka plan işlerinden gelen olayları kuyruk üzerinden işler. |
| `detection.py` | PDF sayfasını analiz çözünürlüğünde görüntüler, barkod/başlık/mühür bulgularını birleştirir ve sayfa durumunu belirler. |
| `parallel.py` | `PageReader`: sayfaları yardımcı işlemlerde önceden okur, sonuçları sayfa sırasıyla verir. |
| `separators.py` | Yazı içermeyen renkli ayraç sayfalarını kâğıt rengi ve mürekkep dağılımından tanır. |
| `barcodes.py` | Dikey çubuk yoğunluğuna dayalı bölge bulma; çalışma uzunluğu (run-length) analiziyle Code 39 ve Code 128 çözme, Code 128 sağlama toplamı doğrulaması. |
| `report_ocr.py` | Barkodun yanındaki dar metin şeridini Tesseract LSTM ile okur ve "RECEIVING REPORT NO" başlığına benzerliğini ölçer. |
| `stamps.py` | Yuvarlak halka adaylarını bulur, halka geometrisini kutupsal koordinatlarda ölçer, mürekkep rengini sınıflandırır. |
| `models.py` | `Settings`, `PageResult`, `DocumentGroup` veri modelleri; mühür karar kuralı ve belge gruplama algoritması. |
| `scanning.py` | `FolderWatcher`, `ScanStore` (SQLite), `ScanWorker`; arşiv klasörü rezervasyonu ve onay kaydı. |
| `exporter.py` | Belgelerin çakışmasız adlandırılması, atomik yazım, sayfa sayısı doğrulaması ve geri alma. |
| `offline.py` | Soket ve DNS işlevlerinin engellenmesi; dosya yollarının çözümlenmesi, URL ve aygıt yollarının reddi. |

## 3. Sayfa analizi

### 3.1 Görüntüleme

Her sayfa tek bir görüntü olarak incelenir. Sayfanın büyük kısmını (genişliğin %75'i,
yüksekliğin %65'inden fazlası) kaplayan tek bir görsel varsa sayfa **taranmış** kabul edilir
ve görselin kendi çözünürlüğünde (100–300 dpi aralığına sınırlanarak) görüntülenir; aksi hâlde
**dijital** sayfa 200 dpi'de görüntülenir. Görüntü büyütülmez; bu, hem işlem süresini hem de
sonuç kalitesini belirler. Tek dosyada en fazla 5000 sayfa desteklenir.

### 3.2 Receiving Report barkodu

1. **Bölge bulma:** Uzun ve sık dikey çizgilerden oluşan bölgeler barkod adayıdır; metin
   satırları ve tablo çizgileri elenir.
2. **Çözme:** Her bölge kendi içinde büyütülerek birden çok satırda Code 39 ve Code 128
   olarak okunur. Değerin en az iki satırda aynı okunması gerekir; Code 128'de sağlama
   toplamı zorunludur. Düşük çözünürlükte dar çubukları birbirine karışmış, başlıklı bir
   Code 39 barkodu normal yolla okunamazsa her karakter, o bulanıklıkta görüneceği hâliyle
   karşılaştırılır (`decode_blurred_code39`). Değer yalnızca sembolün tamamı açıklanabiliyorsa,
   her karakter ikinci adayından belirgin biçimde iyiyse ve barkodun üst ve alt yarısı aynı
   sonucu veriyorsa kabul edilir.
3. **Başlık doğrulama:** Yalnızca barkodun hemen üzerindeki dar şerit (ters basılmış
   barkodlarda altındaki) OCR ile okunur. Eğik taramada şeride giren barkod çizgilerinin
   uçları okumadan önce silinir (`without_bar_tips`). Metin, "RECEIVING REPORT NO" ifadesine en fazla
   üç düzenleme mesafesindeyse ve "REPORT NO" bölümü en fazla bir düzenleme farklıysa barkod
   Receiving Report numarası sayılır. Böylece yalnızca "RECEIVING REPORT" yazan sayfa başlığı
   veya "PART NO" gibi etiketler kabul edilmez.
4. **Yön:** Sayfa ayrıca 90° döndürülerek incelenir; ters okunan barkodlar 180° ve 270°
   yönleri kapsar.
5. **Yığılmış etiketler:** Başlıklı bir barkodun hemen altına bitişik basılmış ikinci bir
   barkod aynı etikete ait sayılır; iki farklı numara kullanıcı incelemesine düşer.

Başlık bulunduğu hâlde barkod okunamazsa başka bir barkod otomatik atanmaz; sayfa incelemeye
alınır. Başlıksız barkodlar "diğer barkodlar" olarak raporlanır.

### 3.3 Mühür tespiti

Mühürler önce şekilden, sonra renkten bulunur:

1. **Mürekkep düzlemleri:** Yerel kâğıt rengi tahmin edilerek mürekkep koyuluğu, nötr
   koyuluk ve mavi fazlalığı haritaları çıkarılır.
2. **Aday çemberler:** Hough çember dönüşümü ve mavi mürekkep lekeleri çevresindeki
   çemberler aday olarak alınır (yaklaşık 8–30 mm çap). Barkod bölgeleri dışlanır.
3. **Halka ölçümü:** Her aday kutupsal koordinatlara dönüştürülür; halka kapsaması,
   çevreden belirginlik, yay sürekliliği, sektör dağılımı, iç doluluk ve kalınlık ölçülür.
   Tablo ve ızgara çizgileri halkayı yalnızca kısa yaylarla kestiği için elenir.
4. **Renk sınıflandırması:** Halka içindeki en koyu mürekkep tam çözünürlükte incelenir ve
   *mavi*, *soluk mavi*, *siyah* veya *soluk/renksiz* olarak sınıflandırılır.
5. **Nötr mürekkep için ek koşullar:** Siyah mürekkep baskıda her yerde bulunduğundan siyah
   ve soluk halkaların neredeyse tam, ince ve içinde birden çok yazı parçası bulunan halkalar
   olması gerekir. Böylece kalın logo harfleri, numaralı çizim işaretleri ve basılı rozetler
   mühür sayılmaz.
   Mor mürekkep mavi sayılır; kırmızı sayılmaz.
6. **Yarım basılmış mühürler:** Mavi mürekkebin kendisinden çember geçirilir; en az 140°
   kesintisiz, ince, dışı temiz ve içinde yazı olan bir yay (yarıçap 6,5–12 mm) mühürdür.
   Yayın kenarı çembere 0,2 mm içinde uyuyorsa mühür mavi, 0,2–0,5 mm sapıyorsa *soluk*
   sayılır ve sayfa kullanıcı incelemesine düşer.
7. **Tekilleştirme:** Örtüşen adaylardan en güçlüsü tutulur.

Her mühür için hesaplanan **güç** değeri, mühürün hâlâ kabul edildiği en yüksek duyarlılıktır.
Kullanıcı ayarındaki eşik (varsayılan 85 / 74) varsayılan değere oranlanarak duyarlılığa
çevrilir; önizlemede gösterilen yüzde doğrudan bu eşikle karşılaştırılabilir.

### 3.4 Ayraç sayfaları

`separator_barcode` ayarı doluysa ayraç yalnızca barkoddan tanınır: sayfadaki herhangi bir
barkodun değeri ayardaki yazılardan birini içeriyorsa (`models.separator_match`) sayfa ayraçtır.
En fazla iki okunamayan barkodu olan sayfalarda bunlar bulanık Code 39 okuyucusuyla da denenir.
Eşleşme yoksa sayfa, barkod bölgesi aranmadan 3 mm aralıklarla boydan boya ve üç ölçekte satır satır
okunur (`barcodes.find_value_on_lines`). Böylece çok büyük, çok uzun çubuklu veya küçük ayraç
barkodları da bulunur; değerin en az iki satırda okunması gerekir.
Aşağıdaki renk kuralı bu durumda uygulanmaz; yalnızca ayar boşken geçerlidir.

Barkod, OCR ve mühür aşamalarından önce sayfanın bir ayraç olup olmadığına bakılır
(`separators.is_separator`):

1. **Kâğıt rengi:** Kenarlardan %8 dışarıda bırakılarak (tarayıcı kenarları, gölge, delgeç
   delikleri) düşük çözünürlükte kâğıdın ortanca rengi ölçülür. Kâğıt renkli değilse
   (RGB kanalları arası fark < 30 ve gri ton 70–200 aralığı dışında) sayfa ayraç değildir;
   beyaz sayfalar için ek maliyet yoktur. Sayfanın en az %70'i bu renkte olmalıdır.
2. **Mürekkep:** Sayfa 200 dpi'ye indirilir; kapama (closing) işlemiyle yerel kâğıt
   rengi tahmin edilir ve bundan en az 45 düzey koyu pikseller mürekkep sayılır. Kâğıt
   renginden 50 düzeyden fazla sapan geniş alanlar (resim, etiket) da içerik sayılır.
3. **Barkod bölgeleri:** En az 4 mm yüksekliğindeki dikey çizgiler birleştirilir;
   sütunları düzenli olarak dolu/boş olan ve en az 10 mm genişliğindeki bölgeler barkod
   kabul edilir. Bu bölgeler ve hemen altındaki/üstündeki rakam şeridi dışarıda bırakılır.
4. **Karar:** Geriye en fazla 3 küçük leke (toplam ≤ 3 mm²) kalıyorsa sayfa ayraçtır;
   tek bir basılı harf bile bu sınırı aşar.

Ayraç sayfası `separator` durumunu alır; barkod, mühür ve ilk sayfa kontrolü uygulanmaz.
İlk sayfa kontrolü, PDF'in başındaki ayraçlardan sonraki ilk sayfaya uygulanır
(`models.opens_pdf`). Kullanıcı bir sayfayı elle ayraç yapabilir veya algılanan bir ayracı
kapak/devam sayfası kararıyla belgeye alabilir.

### 3.5 Sayfa kararı

`detection.analyze_page` bulguları birleştirip sayfa durumunu (`cover`, `attachment`,
`review`, `separator`) ve gerekçesini üretir; `models.apply_stamp_rule` ise mavi olmayan mühürler için
kullanıcı ayarlarını uygular. Ardından `models.apply_cover_continuation_rule`, kapağın (veya
kapağın önceki devam sayfasının) hemen arkasında aynı barkodla ve mavi mühür olmadan gelen sayfayı
`cover_continued` yapar. Son olarak `models.apply_duplicate_rule` aynı Receiving Report
numarasına ikinci kez kapak olamayacağı kuralını uygular: listede daha önce aynı numaralı bir
kapak varsa sayfa `duplicate_cover` olarak işaretlenir ve `duplicate_cover` ayarına göre
`review` (sor), `cancelled` (kaldır) veya `attachment` (tut) olur. Bu iki kural önceki sayfalara
baktığı için `analyze_page` içinde değil, analiz döngüsünde (`app._run_analysis`,
`scanning.ScanWorker.analyze`) yapılır. *Sor* seçeneğinde masaüstü analizi o sayfada durur,
uyarı penceresi kapanınca (karar ertelense de) kaldığı yerden devam eder. Karar tablosu [Kullanım Kılavuzu](KULLANIM_KILAVUZU.md#5-sayfa-kararları)
belgesindedir. Kullanıcının manuel kararı (`decision`) her zaman otomatik durumun önüne geçer
ve sonradan gelen analiz sonuçları bu kararı değiştirmez.

### 3.6 Belge gruplama

`models.build_groups` sayfaları kaynak sırasıyla dolaşır:

- Kaynak dosya değiştiğinde açık gruplar kapanır; farklı PDF'ler birleştirilmez.
- `cover_continued` sayfası hemen önündeki kapağın grubuna eklenir ve kapağın parçası sayılır;
  art arda kapak ilişkisini bozmaz. Önünde aynı numaralı kapak yoksa (ör. kullanıcı kapağı
  değiştirdiyse) atanmamış kalır ve kayıt engellenir. Kullanıcı kararıyla (`decision`) verilen
  kapak devamında numara eşleşmesi aranmaz.
- Ayraç ve iptal sayfaları (`SKIPPED_STATES`) yokmuş gibi atlanır; hiçbir gruba girmez ve
  sınır oluşturmaz. `exporter.export_groups` ayrıca bunları içeren bir grubu reddeder.
- İnceleme veya analiz bekleyen bir sayfa olası bir belge sınırı olduğundan, sonraki devam
  sayfaları güvenle atanamaz ve atanmamış olarak işaretlenir.
- `sequential` kuralında her kapak yeni ve tek açık grup olur; `shared` kuralında art arda
  gelen kapaklar aynı devam sayfalarını paylaşır.
- Atanmamış sayfa varken kayıt yapılamaz.

`split_by_separator` ayarı açıkken `models._separator_groups` kullanılır: iki ayraç arasındaki
tüm sayfalar, kaynak PDF'den bağımsız olarak, sırasıyla tek grup olur. Analiz sırasında ayraç
yazısı sayfanın `split` alanına yazılır ve gruplama ayara değil bu alana bakar; böylece kuyrukta
bekleyen bir tarama, ayar sonradan değişse de analiz edildiği kurallarla gruplanır.

## 4. Eşzamanlılık modeli

| İş parçacığı | Görev |
| --- | --- |
| Arayüz (ana) | Tkinter olay döngüsü; arka plan olaylarını 80 ms aralıkla bir kuyruktan alır. Kullanıcı kararları yalnızca burada değiştirilir. |
| Çalışma alanı analizi | Açık çalışma alanının sayfalarını sırayla analiz eder; sonuçları kopya nesneler üzerinden arayüze iletir. |
| Önizleme | Seçili sayfayı görüntüler; analiz hesaplamalarını beklemez. Son dört önizleme önbellekte tutulur. |
| Kayıt | Onaylanan belgeleri arşive yazar; kararlar kayıttan önce dondurulur. |
| `ScanWorker` | Giriş klasörlerini saniyede bir yoklar ve kuyruktaki taramaları sırayla analiz eder. |

PDFium eşzamanlı çağrılar için güvenli olmadığından tüm PDFium erişimi tek bir kilit
(`PDF_LOCK`) altındadır. Sayfa görüntüsü kilit içinde kopyalanır; OCR, barkod ve mühür
hesaplamaları kilit dışında, bağımsız görüntü kopyalarında yürütülür. Tesseract motoru her
iş parçacığı için bir kez yüklenir. İptal işlemleri `threading.Event` ile her aşamada
denetlenir.

Dört veya daha fazla sayfalık analizlerde sayfalar **yardımcı işlemlerde** (process) aynı anda
okunur (`parallel.PageReader`). İşlem sayısı mantıksal çekirdeklerin yarısıdır, en fazla 4'tür;
tek işlem düşen bilgisayarlarda analiz uygulamanın içinde yapılır.

- Yalnızca sayfanın okunması paraleldir. Mühür, kapak devamı, ikinci kapak ve durma kuralları
  sonuçlar üzerinde sayfa sırasıyla uygulanır; sonuç tek tek analizle aynıdır.
- İlk sayfa kontrolü önceki ayraçlara bağlıdır. Tahmin tutmazsa yalnızca o sayfa yeniden okunur.
- Tarama durursa önceden okunmuş sayfalar bırakılır, devam edildiğinde yeniden okunur.
- Yardımcı işlemler başlatılamaz veya çökerse kalan sayfalar uygulamanın içinde okunur.
- İlk analizde başlar, uygulama kapanınca veya çökünce sona ererler; düşük öncelikle çalışır ve
  her biri yaklaşık 100 MB bellek kullanır.

## 5. Kalıcılık

| Veri | Konum | Biçim |
| --- | --- | --- |
| Ayarlar | `.arar/settings.json` | JSON; geçici dosyaya yazılıp atomik olarak değiştirilir |
| Tarama kuyruğu ve kararlar | `.arar/scans/queue.sqlite3` | SQLite |
| Tarama çalışma kopyaları | `.arar/scans/` | Kaynak PDF'in yerel kopyası |
| Arşiv | Kullanıcının seçtiği ana arşiv klasörü | PDF + JSON |

Tarama işlerinin durumları:

| Durum | Anlamı |
| --- | --- |
| `queued` | Kuyruğa alındı, analiz bekliyor |
| `analyzing` | Arka planda analiz ediliyor |
| `review` | Analiz tamamlandı, kullanıcı incelemesi ve onayı bekliyor |
| `error` | Analiz hatayla sonuçlandı; nedeni listede gösterilir |
| `exporting` | Arşive yazılıyor |
| `done` | Arşivlendi; çalışma kopyası temizlendi |
| `dismissed` | Kullanıcı tarafından listeden kaldırıldı; yeniden kuyruğa alınmaz |

Uygulama açılışında `analyzing` durumundaki işler yeniden kuyruğa alınır; `exporting`
durumundaki işler arşivdeki onay kaydına göre ya tamamlanmış sayılır ya da incelemeye döner.
Her tarama, kaynak yolu, boyutu ve değişiklik zamanından türetilen SHA-256 parmak izine
sahiptir; aynı parmak izi ikinci kez kuyruğa alınmaz.

## 6. Veri bütünlüğü

- **Kaynak imzası:** Her sayfa, kaynak dosyanın boyut ve değişiklik zamanını taşır.
  Analizden sonra değişen kaynaklar hem analizde hem kayıtta reddedilir.
- **Çakışmasız adlandırma:** Hedef dosya adı özel (exclusive) oluşturma ile rezerve edilir;
  çakışmada `_02`, `_03` eklenir. Windows'a ayrılmış adlar (`CON`, `PRN`, `COM1` vb.) ve
  geçersiz karakterler güvenli hâle getirilir.
- **Atomik yazım:** PDF önce geçici dosyaya yazılır, sayfa sayısı yeniden okunarak
  doğrulanır ve ardından rezerve edilen dosyanın yerine taşınır.
- **Geri alma:** Bir kayıt grubunda hata olursa yalnızca o grubun oluşturduğu dosyalar
  silinir; önceden var olan dosyalara dokunulmaz.
- **Kategori:** Manuel çalışma alanında `app.manual_category`, kuyruktaki işlerde `jobs.category`
  sütunudur (eski kuyruklara açılışta eklenir; değer `Settings.input_categories`, yoksa ana ekrandaki seçimi
  taşıyan `ScanWorker.category` içinden alınır). `ScanStore.set_category` kaydedilmekte olan işleri
  değiştirmez; kategorisiz iş ne otomatik ne de onayla kaydedilir (`CATEGORY_MISSING`).
  `reserve_archive` kategori klasörünü, `exporter.document_name` dosya adını, `write_archive` ve
  `export_groups` JSON alanlarını yazar. Adlar `models.check_categories` ile denetlenir.
- **Onay kaydı:** `Arar_onay.json` kaydın son adımıdır ve tamamlanmış bir kaydın kesinti
  sonrasında ikinci kez onaya düşmesini engeller.
- **Şifreli PDF:** Şifreli kaynaklar dışa aktarılmaz.

## 7. Güvenlik

- `install_network_guard` Python `socket` sınıfını ve `create_connection`, `create_server`,
  `getaddrinfo`, `gethostbyname`, `gethostbyname_ex`, `gethostbyaddr`, `getnameinfo`
  işlevlerini, uygulama kodu yüklenmeden önce engelleyen sürümlerle değiştirir.
- `local_path` tüm kullanıcı yollarını doğrulayıp mutlak yola çözümler. Yerel diskler,
  eşlenmiş ağ sürücüleri ve UNC paylaşımları (`\\sunucu\paylaşım`) kabul edilir; URL'ler
  (`https://`, `smb://`, `file:` …) ve Windows aygıt yolları (`\\.\…`,
  `\\?\GLOBALROOT…`) reddedilir. Ağ paylaşımlarına SMB/NFS gibi işletim sistemi bileşenleri
  üzerinden erişilir; Python soket engeli bu erişimi etkilemez ve Arar'ın kendisi ağ
  bağlantısı açamaz.
- `Yardım` düğmesi yalnızca `https://zorkas.com` adresini varsayılan tarayıcıya iletir; hiçbir
  belge veya kullanım bilgisi gönderilmez. Bağlantıyı Arar değil, tarayıcı açar.
- `local_dependencies` paketlerin yalnızca `libs/` içinden yüklenmesini zorunlu kılar.
- Uygulama dış komut veya başka program çalıştırmaz. Sayfa analizi için yalnızca kendi Python
  yorumlayıcısını yardımcı işlem olarak başlatır; ağ engeli bu işlemlerde de geçerlidir. Kullanıcı verisini uygulama
  klasörü ile kullanıcının seçtiği arşiv klasörü dışına yazmaz.

## 8. Test kapsamı

| Test dosyası | Kapsam |
| --- | --- |
| `test_core.py` | Ayarlar, gruplama, mühür kuralı, barkod çözme, PDF dışa aktarma, ağ engeli |
| `test_separators.py` | Ayraç sayfası tespiti, gruplamada atlanması, kayıttan dışlanması, ilk sayfa kontrolü |
| `test_categories.py` | Kategori adları ve ayarları, giriş klasöründen veya ana ekrandan kategori, kategorisiz taramanın bekletilmesi, klasör/dosya adı/JSON kaydı, eski kuyruğun yükseltilmesi |
| `test_separator_split.py` | Ayraç barkodu ile tanıma, ayraca göre ayırma, PDF'ler arası birleşme, otomatik kayıt |
| `test_cover_continuation.py` | Kapak devamı kuralı: koşulları, art arda kapaklar, gruplama, tarama kuyruğunda otomatik kayıt |
| `test_duplicate_covers.py` | Aynı barkodlu ikinci kapak kuralı: sor/kaldır/tut, gruplama, kayıttan dışlama, tarama kuyruğu |
| `test_report_ocr.py` | Başlık OCR'ı ve benzer başlıkların reddi |
| `test_stamps.py` | Mühür tespiti ve renk sınıflandırması |
| `test_parallel.py` | Paralel analizin tek tek analizle aynı sonucu vermesi, hata, çökme, iptal ve ağ engeli |
| `test_scanning.py` | Klasör izleme, kuyruk durumları, kurtarma ve arşivleme |
| `test_preview_concurrency.py` | Önizlemenin analizden bağımsız çalışması |
| `test_dependencies.py` | `libs/` yalıtımı ve hazırlık betiği |
| `test_ui.py` | Uçtan uca arayüz akışları (`ARAR_UI_TESTS=1` ile) |

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
