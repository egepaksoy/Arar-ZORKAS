# Arar — Kullanım Kılavuzu

Bu kılavuz Arar'ın günlük kullanımını, sayfa karar kurallarını, ayarları ve arşiv yapısını
açıklar. Kurulum için [Kurulum ve Dağıtım](KURULUM_VE_DAGITIM.md) belgesine bakın.

**Geliştiren:** ZORKAS A.Ş.

---

## İçindekiler

1. [Temel kavramlar](#1-temel-kavramlar)
2. [Ana ekran](#2-ana-ekran)
3. [Elle PDF işleme](#3-elle-pdf-işleme)
4. [Otomatik klasör izleme](#4-otomatik-klasör-izleme)
5. [Sayfa kararları](#5-sayfa-kararları)
6. [Belge gruplama](#6-belge-gruplama)
7. [Taramayı durdurma ve kısmi kayıt](#7-taramayı-durdurma-ve-kısmi-kayıt)
8. [Arşiv yapısı](#8-arşiv-yapısı)
9. [Ayarlar](#9-ayarlar)
10. [Sık karşılaşılan durumlar](#10-sık-karşılaşılan-durumlar)

---

## 1. Temel kavramlar

| Kavram | Açıklama |
| --- | --- |
| **Kapak** | Yeni bir belgenin ilk sayfası. Receiving Report No barkodu ve yalnızca mavi mühür taşır. Belge bu sayfadaki numarayla adlandırılır. |
| **Kapak devamı** | Kapağın ilk sayfasına sığmayan kısmı: kapağın hemen arkasında aynı Receiving Report barkoduyla ve mavi mühür olmadan gelen sayfa. Kapağın parçası sayılır; yeni belge başlatmaz. |
| **Devam sayfası** | Bir kapağa bağlanan ve aynı belgeye eklenen sayfa. |
| **İnceleme** | Otomatik karar verilemeyen, kullanıcı kararı bekleyen sayfa. |
| **Ayraç sayfası** | Taramada belgelerin arasına konan sayfa: ayarlarda girilen ayraç barkodunu taşıyan her sayfa; barkod girilmemişse yazı içermeyen renkli sayfa. Hiçbir belgeye eklenmez ve kaydedilmez. |
| **İptal sayfası** | Daha önce kapağı gelmiş bir Receiving Report'un aynı barkod ve mavi mühürle ikinci kez gelen sayfası. Aynı barkoda sahip yalnızca bir kapak olabilir; kaldırılırsa kaydedilmez. |
| **Çalışma alanı** | O an açık olan PDF'lerin sayfaları ve verilen kararlar. |
| **Kategori** | Taramanın türü. Elle eklenen PDF'lerde taramadan önce seçilir; otomatik taramalarda giriş klasöründen veya ana ekrandaki seçimden gelir. Belgeyle birlikte kaydedilir. |
| **Tarama** | Otomatik izlenen bir giriş klasörüne gelen ve kuyruğa alınan PDF. |
| **Ana arşiv** | Onaylanan belgelerin kaydedildiği klasör (yerel disk veya ağ paylaşımı). |

## 2. Ana ekran

- **Üst çubuk:** `+ PDF ekle`, `Örnekleri aç`, `Analizi başlat`, `Taramayı durdur`,
  `Taramaya devam et`, `Ayarlar` ve `Yardım` düğmeleri. `Yardım`, varsayılan tarayıcıda
  [zorkas.com](https://zorkas.com) adresini açar (internet gerekir).
- **Alt çubuk:** İşlem durumu, ilerleme ve uygulamanın sürümü.
- **OTOMATİK TARAMALAR:** İzlenen klasörlerden alınan taramaların listesi. Başlığa
  tıklanarak bölüm daraltılabilir; daraltıldığında başlıkta bir özet kalır.
- **Gelen taramaların kategorisi:** OTOMATİK TARAMALAR başlığının sağındaki liste (bkz.
  [Otomatik taramalarda kategori](#otomatik-taramalarda-kategori)).
- **Elle eklenen PDF'lerin kategorisi:** Otomatik taramalar bölümünün altındaki liste (bkz.
  [Kategoriler](#kategoriler)). Bir tarama açıkken **Açık taramanın kategorisi** adını alır.
- **Kaynak dosyalar:** Çalışma alanındaki PDF'ler.
- **Sayfalar:** Her sayfanın ID'si, sayfa numarası, durumu ve barkodu. İşlenen sayfalar
  yeşil tik, kullanıcı kararı gerekenler kırmızı işaretle gösterilir. Ayraç sayfaları
  varsayılan olarak listede gösterilmez (bkz. [Ayraç sayfaları](#ayraç-sayfaları)).
- **Sayfa önizlemesi:** %25–%400 yakınlaştırma, `Ctrl` + fare tekerleği ve sürükleyerek
  gezinme. Bulunan barkod, başlık ve mühürler kutu içinde gösterilir.
- **Sağ panel:** Seçili sayfanın analiz sonucu, barkod numarası alanı ve karar düğmeleri.

### Sayfa tablosu

- **ID** sütunu sayfanın çalışma alanındaki sırasını (1…n) gösterir ve birden fazla PDF
  açıkken de tekildir. Kayıt ve onay mesajları sayfaları bu ID ile belirtir.
- **ID**, **Sayfa**, **Durum** ve **Barkod** başlıklarına tıklayarak sıralama yapılır;
  ilk tıklama artan, ikinci tıklama azalan sıralar. Sıralama yalnızca görünümü değiştirir;
  PDF sayfa sırası ve gruplama etkilenmez.

### Önizlemedeki mühür değeri

Her mühür kutusunun üzerinde (sayfanın üst kenarındaysa altında) `%72` gibi bir değer
görünür. Bu değer, mühürün hâlâ bulunduğu en yüksek eşleşme eşiğidir. Eşik bu değere eşit
veya daha düşükse mühür bulunur. Yanlış bulunan bir mühürün değerinin biraz üzerinde bir
eşik seçerek ayarı kalibre edebilirsiniz (bkz. [Mühür doğruluğu](#mühür-doğruluğu)).

## 3. Elle PDF işleme

1. **+ PDF ekle** ile bu bilgisayardan veya ağdaki paylaşılan bir klasörden bir ya da daha
   fazla PDF seçin.
2. **Elle eklenen PDF'lerin kategorisi** listesinden bir kategori seçin. Kategori seçilmeden analiz başlamaz.
3. **Analizi başlat** düğmesine basın. Analiz arka planda ilerler; bilgisayar
   uygunsa birden fazla sayfa aynı anda işlenir, sonuçlar yine sayfa sırasıyla görünür.
4. Tamamlanan sayfaları analiz sürerken seçip inceleyebilirsiniz. Henüz işlenmemiş
   sayfalarda karar düğmeleri kapalıdır.
5. Gerekirse barkod numarasını düzeltip **Kapak olarak onayla** veya
   **Devam sayfası olarak işaretle** seçeneğini kullanın. Algılanmamış bir ayraç sayfası
   için **Ayraç sayfası olarak işaretle** kullanılır. **Otomatik karara dön** manuel
   kararı geri alır.
6. Tüm sayfalar bir belgeye bağlandığında **Onayla ve kaydet** düğmesine basın.

Elle eklenen kaynaklar arşive `Manuel` etiketiyle kaydedilir.

### Kategoriler

- Seçilen kategori, siz değiştirene veya uygulama kapanana kadar sonraki taramalarda da kullanılır.
  Yeni bir belge türüne geçerken listeyi kontrol edin.
- Belgeler, **kaydetme anında** listede görünen kategoriyle kaydedilir; yanlış seçilmişse
  kaydetmeden önce düzeltebilirsiniz. Analizi yeniden başlatmak gerekmez.
- İncelemek için açılan bir otomatik taramada liste o taramanın kategorisini gösterir ve yalnızca
  onu değiştirir (bkz. [Otomatik taramalarda kategori](#otomatik-taramalarda-kategori)).
- Kategorinin yazıldığı yerler: [Arşiv yapısı](#8-arşiv-yapısı). Listeyi düzenleme:
  [Kategoriler ayarı](#kategoriler-ayarı).

**Diğer işlemler**

- **Seçilenleri kaldır:** Kaynak dosyalar listesinde `Ctrl` ile tek tek, `Shift` ile
  aralık seçerek dosyaları çalışma alanından kaldırır.
- **Dosyaları temizle:** Tüm dosyaları ve oturumdaki kararları çalışma alanından kaldırır.
- **Örnekleri aç:** Ayarlarda seçilen örnek klasörü ve alt klasörlerindeki PDF'leri açar.

Kaldırma ve temizleme işlemleri kaynak PDF'leri diskten silmez ve etkin işlem bittikten
sonra kullanılabilir.

**Analizi yeniden başlatmak** önceki otomatik sonuçları, önizleme önbelleğini ve
ilerlemeyi sıfırlar; manuel kararlar korunur. Arka plandaki sonuçlar manuel kararları
hiçbir zaman değiştirmez.

## 4. Otomatik klasör izleme

### Kurulum

1. **Ayarlar → Otomatik tarama → Giriş klasörleri** bölümünde **Klasör ekle** ile bir veya
   daha fazla klasör ekleyin. **Değiştir** seçili klasörün konumunu değiştirir,
   **Seçileni kaldır** klasörü listeden çıkarır (klasör diskten silinmez).
2. **Ana arşiv klasörünü** seçin. Varsayılan konum uygulama klasöründeki `Arşiv/` klasörüdür.
3. **Otomatik klasör izlemeyi aç** seçeneğini etkinleştirip **Ayarları kaydet**'e basın.

Kurallar:

- Giriş ve arşiv klasörleri birbirinden ayrı konumlar olmalıdır.
- Klasörler bu bilgisayarda veya ağdaki diğer bilgisayarların paylaşılan klasörlerinde
  olabilir: klasör seçme penceresinde **Ağ** bölümünden seçin ya da `\\sunucu\paylaşım`
  biçiminde bir yol veya eşlenmiş ağ sürücüsü (ör. `Z:\Taramalar`) kullanın. Paylaşıma,
  Arar'ı çalıştıran Windows kullanıcısının okuma (arşiv için yazma) izni olmalıdır.
- İnternet adresleri (URL) kabul edilmez.
- Aynı giriş klasörü iki kez eklenemez.
- Giriş klasörleri sırasına göre **Tarama_1**, **Tarama_2**, … etiketiyle izlenir ve
  arşivlenir. Bir klasör kaldırıldığında sonraki taramalar yeni sırayı kullanır; önceden
  alınan taramaların etiketi değişmez.

- Bir klasöre kategori vermek için klasörü listeden seçip **Kategori ata…** listesini kullanın.
  **Atamayı kaldır** seçeneği atamayı siler.

### Otomatik taramalarda kategori

Bir taramanın kategorisi, listeye alındığı anda şu sırayla belirlenir:

1. Giriş klasörüne **Ayarlar**'da atanmış kategori.
2. Klasöre atama yapılmamışsa ana ekranda **Gelen taramaların kategorisi** listesinden seçilen
   kategori.
3. İkisi de yoksa listede **Seçilmedi** yazar. Tarama yine analiz edilir, ancak kategori verilene
   kadar kaydedilmez; otomatik kayıt açıksa da listede bekler.

- Ana ekrandaki seçim siz değiştirene veya uygulama kapanana kadar geçerlidir; Arar yeniden
  açıldığında tekrar seçilir. **Seçim yok** seçeneği seçimi kaldırır. Seçim gerekli ama yapılmamışsa
  listenin adı turuncu görünür.
- Listedeki taramaların kategorisini değiştirmek için bir veya daha fazla tarama seçip
  **Kategori ver…** listesini kullanın. Kaydedilmekte olan taramalar değişmez.
- Seçimi veya klasör atamasını değiştirmek, önceden listeye alınmış taramaları etkilemez.
- Kategorisi sonradan verilen tarama kendiliğinden kaydedilmez; **Seçilenleri onayla ve kaydet** ile
  kaydedin.

### Tarayıcı yapılandırması

Tarayıcıyı kendi yazılımıyla kullanın ve tarama profilinde şunları ayarlayın:

- **Renkli**, **çok sayfalı PDF** çıktısı
- Her tarama için **benzersiz dosya adı**
- Kayıt konumu olarak Arar'daki giriş klasörlerinden biri

Arar tarayıcı cihazını doğrudan kontrol etmez; tarayıcı sürücüleri ve yazılımı ayrıca kurulmalıdır.

### Alım kuralları

- Yalnızca uygulama açıkken ve giriş klasörünün doğrudan içindeki `.pdf` dosyaları izlenir;
  alt klasörler aranmaz. İlk etkinleştirmede klasörde zaten bulunan PDF'ler de alınır.
- Dosyanın boyutu ve değişiklik zamanı en az üç saniye sabit kaldığında yerel bir çalışma
  kopyası oluşturulur ve PDF'in okunabilirliği kontrol edilir. Yazım sürüyorsa veya PDF
  açılamıyorsa tekrar beklenir; durum izleme satırında gösterilir.
- Aynı yol, boyut ve değişiklik zamanına sahip bir dosya ikinci kez alınmaz; değişen dosya
  yeni tarama sayılır.
- Arşivdeki çıktılar giriş klasörüne taşınmamalıdır.

### Tarama listesi

Her tarama için dosya adı, kategori, renkli durum, analiz ilerlemesi (sayfa ve yüzde), kayıt durumu
ve eklenme zamanı gösterilir. **Kayıt** sütunu:

| Gösterim | Anlamı |
| --- | --- |
| ✓ Kaydedilebilir | Karar bekleyen sayfa yok ve kategori belli; doğrudan onaylanabilir |
| ⚠ Önce inceleyin | En az bir sayfa kullanıcı kararı bekliyor |
| ⚠ Kategori seçin | Sayfalar hazır, ancak taramanın kategorisi belli değil |
| … Analiz bitince | Analiz sürüyor veya sırada |

Tablonun altındaki not, seçili taramanın neden kaydedilemediğini ayrıntılı yazar
(örneğin "2 sayfa karar bekliyor (ID 1, 2)").

- **Taramayı incele** veya satıra çift tıklama: Taramayı çalışma alanında açar. Çalışma alanı
  boşsa ilk uygun tarama otomatik açılır. Elle eklenmiş PDF'ler varsa önce o çalışma alanını
  kaydedin veya temizleyin.
- **Seçilenleri onayla ve kaydet:** `Ctrl`/`Shift` ile (veya `Ctrl + A`) seçilen taramaları
  tek tek açmadan arşive kaydeder. Yalnızca karar bekleyen sayfası olmayan ve kategorisi
  belli taramalar kaydedilir; diğerleri nedenleriyle listelenir ve beklemeye devam eder.
- **Listeden kaldır / Listeyi temizle:** Taramaları listeden çıkarır. Kaynak PDF'ler ve
  arşiv çıktıları silinmez. Kaydı başlamış bir tarama, kayıt bitene kadar kaldırılamaz.
  Kaldırılan bir dosya yeniden açılışta tekrar kuyruğa alınmaz; gerekirse **+ PDF ekle**
  ile elle açılabilir.

Otomatik analiz arka planda sırayla yapılır ve açık incelemedeki sayfaları veya kararları
değiştirmez. İzleme kapatıldığında yeni alım ve sıradaki analizler durur; başlamış analiz
tamamlanır.

### İnceleme gerektirmeyen taramaların otomatik kaydı

**Ayarlar → Otomatik tarama → İnceleme gerekmeyen otomatik taramaları kaydet** varsayılan
olarak kapalıdır. Açıldığında, yeni tamamlanan bir otomatik analizde tüm sayfalar işlenmiş
ve belgelere atanmışsa sonuç kullanıcı onayı beklenmeden arşivlenir. İnceleme, hata,
kapaksız veya işlenmemiş sayfa varsa tarama onay bekler. Bu seçenek önceden bekleyen
taramalara ve elle başlatılan analizlere geriye dönük uygulanmaz.

### Kalıcılık

Tarama kuyruğu, çalışma kopyaları ve bekleyen kararlar `.arar/scans/` altında saklanır.
Uygulama yeniden açıldığında bekleyen taramalar geri gelir; kesilen analizler yeniden
kuyruğa alınır. Başarılı kayıttan sonra çalışma kopyası temizlenir; kaynak PDF silinmez.
Bekleyen işler varken `.arar/` klasörünü silmeyin.

## 5. Sayfa kararları

### Otomatik kararlar

| Durum | Karar |
| --- | --- |
| Receiving Report barkodu ve **yalnızca mavi** mühür | Kapak |
| Receiving Report barkodu ve **mavi + siyah/soluk** mühür | İnceleme veya devam sayfası (*Mühür kararları* ayarı) |
| Receiving Report barkodu ve **yalnızca siyah/soluk** mühür | İnceleme veya devam sayfası (*Mühür kararları* ayarı) |
| Receiving Report barkodu var, **mühür yok** | İnceleme veya devam sayfası adayı (*Mühür doğruluğu* ayarı) |
| "RECEIVING REPORT NO" başlığı var, barkod okunamadı | İnceleme |
| Aynı sayfada birden fazla farklı Receiving Report numarası | İnceleme |
| Barkodunda ayarlardaki **ayraç yazısı** geçen sayfa | Ayraç sayfası; kaydedilmez |
| Ayraç yazısı girilmemişse: yazı içermeyen **renkli** sayfa (boş veya yalnızca barkodlu) | Ayraç sayfası; kaydedilmez |
| Kapağın **hemen arkasında** aynı Receiving Report barkodu, **mavi mühür yok** (mühürsüz, siyah veya soluk) | Kapak devamı; kapakla birlikte belgenin başında yer alır |
| Önceki bir kapakla **aynı** Receiving Report barkodu ve yalnızca mavi mühür | İptal sayfası: sorulur, kaldırılır veya tutulur (*Mühür kararları* ayarı) |
| Receiving Report barkodu yok | Devam sayfası |
| PDF'in **ilk sayfasında** ne barkod ne mühür var | Hata; o dosyanın analizi durur |

Receiving Report barkodu olmayan sayfalarda bulunan diğer barkodlar yalnızca raporlanır,
karara etki etmez. Mavi el yazısı, imzalar, tarih damgaları, tablolar ve küçük basılı
daireler mühür sayılmaz. Mor mühürler mavi sayılır. Yarım basılmış mavi mühürler de bulunur;
halkası net değilse sayfa otomatik kapak olmaz, incelemeye alınır.

### Kullanıcı kararı

İnceleme gerektiren sayfalar için açılır pencere gösterilmez; analiz sonraki sayfalarla
devam eder ve karar sağdaki panelden verilir. **İnceleme bekliyor** sayacı yalnızca kullanıcı
kararı gereken sayfaları sayar. Kapak kararı bekleyen bir sayfadan sonra gelen devam
sayfaları, kapak kararı verilene kadar bir belgeye bağlanmaz ve kayıt bekler.

Bir sayfa kapak olarak işaretlenirken Receiving Report numarası zorunludur. Ayarlardan
kapatılmadıkça işlem öncesinde onay sorulur.

### Ayraç sayfaları

Ayraçlar, tarama sırasında belgelerin arasına konan sayfalardır. **Ayarlar → Ayraç**
bölümündeki **Ayraç barkodu veya barkodun içindeki yazı** alanı nasıl tanınacaklarını belirler:

- **Alan doluysa** yalnızca barkodunun değerinde bu yazı geçen sayfalar ayraçtır. `AYRAC`
  yazıldığında `AYRAC-001` ve `AYRAC-002` de eşleşir; büyük/küçük harf ve Türkçe harf farkı
  önemsizdir. Sayfanın rengi, üzerindeki yazılar, sayfanın yönü ve barkodun
  boyutu önemli değildir; barkod Code 128 veya Code 39 türünde olmalıdır. En az 3
  karakter girilir; birden fazla değer virgülle ayrılır. Belge barkodlarınızda (ör. Receiving
  Report numaralarında) geçmeyen bir yazı seçin.
- **Alan boşsa** yazısız renkli sayfalar ayraç sayılır: kâğıt renkli olmalı, sayfa boş olmalı
  veya yalnızca barkod çubukları (ve hemen altındaki rakamlar) taşımalıdır.

- Ayraç sayfaları hiçbir belgeye eklenmez ve **hiçbir zaman kaydedilmez**. Gruplamada
  yokmuş gibi atlanırlar; belge sınırı oluşturmazlar. Belgeleri ayraçtan ayırmak için
  [Ayraca göre ayırma](#ayraca-göre-ayırma) seçeneğini açın.
- PDF ayraç sayfasıyla başlıyorsa ilk sayfa kontrolü ayraçtan sonraki ilk sayfaya uygulanır.
- Varsayılan olarak sayfa listesinde gösterilmezler; sağ paneldeki not kaç ayraç sayfasının
  atlandığını yazar. **Ayarlar → Ayraç → Görünürlük** seçeneği açılırsa
  listede **Ayraç** durumuyla görünür ve önizlenebilirler. Bu seçenek yalnızca görünürlüğü
  değiştirir; ayraçlar yine kaydedilmez.
- Yanlış algılanan bir sayfa, ayar açıkken seçilip **Kapak olarak onayla** veya
  **Devam sayfası olarak işaretle** ile belgeye alınabilir. Algılanmayan bir ayraç için
  **Ayraç sayfası olarak işaretle** kullanılır.
- Renkli kâğıdın tanınması için tarayıcının **renkli** tarama yapması önerilir. Gri tonlu
  taramada yalnızca beyazdan belirgin şekilde koyu kâğıtlar (ör. turuncu, yeşil) ayraç
  olarak tanınır; sarı gibi açık renkler tanınmayabilir.

### Kapak devamı (birden fazla sayfalık kapak)

Kapak bilgileri bazen tek sayfaya sığmaz. Kapağın **hemen arkasından** aynı Receiving
Report barkoduyla ve **mavi mühür olmadan** gelen sayfa kapağın devamı sayılır:

- Listede **Kapak devamı** durumuyla görünür; inceleme gerektirmez ve yeni belge başlatmaz.
- Kapakla birlikte belgenin başında yer alır: `K, K-devam, D` sırası tek PDF olur.
- Birden fazla olabilir: `K, K-devam, K-devam, D` de tek belgedir.
- Gruplamada kapağın parçası sayılır. *Art arda kapaklara ortak devam sayfalarını ekle*
  kuralında `K1, K1-devam, K2, D` sırası `K1+K1-devam+D` ve `K2+D` belgelerini oluşturur.
- Araya bir devam sayfası girerse kural uygulanmaz: `K, D, aynı barkodlu mühürsüz sayfa`
  sırasındaki son sayfa her zamanki gibi değerlendirilir (inceleme veya devam sayfası).
- Aynı barkod **mavi mühürle** tekrar gelirse sayfa kapak devamı değil,
  [iptal sayfasıdır](#iptal-sayfaları-aynı-barkodlu-ikinci-kapak).
- Barkodu okunamayan veya basılmamış bir kapak sayfası için sayfayı seçip sağdaki panelden
  **Kapağın devamı olarak işaretle** kullanılabilir. Bu karar yalnızca kapaktan (veya kapağın
  önceki devam sayfasından) hemen sonra gelen sayfaya verilebilir.

### İptal sayfaları (aynı barkodlu ikinci kapak)

Aynı Receiving Report numarasına sahip yalnızca bir kapak olabilir. Bir kapaktan sonra aynı
barkod ve mavi mühürle ikinci bir sayfa gelirse bu sayfa kapak olmaz; **iptal sayfası**
sayılır. Ne yapılacağı **Ayarlar → Mühür kararları → Aynı barkodlu ikinci kapak** ayarına
bağlıdır:

| Seçenek | Davranış |
| --- | --- |
| **Her seferinde uyar ve sor** *(varsayılan)* | Analiz o sayfada durur ve pencerenin ortasında bir uyarı açılır: **Sayfayı kaldır**, **Devam sayfası olarak tut** veya **Sonra karar ver**. Hangisi seçilirse seçilsin analiz kendiliğinden devam eder. *Sonra karar ver* seçilirse sayfa **İncele** durumunda kalır; karar verilene kadar kayıt yapılamaz ve karar daha sonra sağdaki panelden verilir. |
| **Otomatik kaldır** | Sayfa sorulmadan **İptal** durumunu alır; hiçbir belgeye eklenmez ve kaydedilmez. |
| **Otomatik tut** | Sayfa sorulmadan devam sayfası olur ve bulunduğu belgede kalır. |

- Kaldırılan sayfa listede **İptal** durumuyla görünmeye devam eder; sağ paneldeki not kaç
  iptal sayfasının kaldırıldığını yazar. Kaynak PDF değişmez; sayfa yalnızca kaydedilen
  PDF'lere eklenmez.
- Karar her zaman sağdaki panelden değiştirilebilir: **İptal sayfası olarak işaretle**,
  **Devam sayfası olarak işaretle** veya **Otomatik karara dön**. **İptal sayfası olarak
  işaretle** herhangi bir sayfayı kayıttan çıkarmak için de kullanılabilir.
- Kontrol, çalışma alanındaki tüm sayfalarda yapılır; aynı numara başka bir PDF'te daha önce
  kapak olarak geldiyse de sayfa iptal sayfası sayılır.
- Otomatik izlenen taramalarda *sor* seçeneğinde tarama **Onay bekliyor** durumunda kalır;
  tarama açıldığında aynı uyarı gösterilir.
- Bir sayfa elle kapak yapılırken aynı numarayla başka bir kapak varsa uyarı verilir;
  yine de onaylanırsa ikinci belge `_02` ekiyle ayrı kaydedilir.

## 6. Belge gruplama

**Ayarlar → İşlem ayarları → Belge gruplama** bölümünde iki kural vardır:

| Seçenek | Davranış |
| --- | --- |
| **Her yeni kapakta ayrı belge başlat** | Devam sayfaları bir sonraki kapağa kadar aynı belgeye eklenir; art arda gelen kapakların her biri ayrı belge olur. |
| **Art arda kapaklara ortak devam sayfalarını ekle** *(varsayılan)* | Art arda gelen kapakları izleyen devam sayfaları, bu kapakların her birinin belgesine eklenir. |

Örnek: `K1, K2, D, D, K3, D` sırasında ilk kuralla `K1`, `K2+D+D`, `K3+D`;
ikinci kuralla `K1+D+D`, `K2+D+D`, `K3+D` belgeleri oluşur.

Ayraç ve iptal sayfaları gruplamada atlanır: `K1, Ayraç, K2, D` sırası `K1, K2, D` gibi işlenir.

Kapağa göre ayırmada farklı kaynak PDF'ler birleştirilmez. Bir kapağa bağlanamayan veya karar
bekleyen sayfa varken kayıt yapılamaz; sayfalar sessizce atılmaz.

### Ayraca göre ayırma

**Ayarlar → Ayraç → PDF'leri kapağa göre değil, ayraç sayfasına göre ayır** seçeneği
(varsayılan: kapalı) açıkken belgeler kapakta değil ayraçta ayrılır. Ayraç barkodu girilmiş
olmalıdır.

- Ayraç gelinceye veya PDF'ler bitinceye kadar **tüm sayfalar** tarandıkları sırayla ve
  değiştirilmeden aynı dosyaya kaydedilir. Kapak, mühür, iptal sayfası, ilk sayfa ve yukarıdaki
  gruplama kuralları uygulanmaz.
- Çalışma alanındaki PDF'ler **Kaynak dosyalar** listesindeki sırayla tek bir akış sayılır:
  arada ayraç yoksa farklı PDF'lerin sayfaları aynı belgede birleşir. Otomatik klasör
  izlemede her tarama dosyası kendi içinde ayrılır; farklı taramalar birleşmez.
- Dosya adı belgedeki ilk Receiving Report numarasıdır; numara yoksa sıraya göre
  `Belge_001`, `Belge_002` verilir. Adı değiştirmek için bir sayfayı istediğiniz numarayla
  **Kapak olarak onayla** ile işaretleyin.
- Art arda gelen ayraçlar boş belge oluşturmaz.
- Ayracın barkodu okunamazsa iki belge birleşir. Kaydetmeden önce sağdaki belge listesinde
  sayfa sayılarını kontrol edin; kaçan ayracı **Ayraç sayfası olarak işaretle** ile düzeltin.
- Her tarama analiz edildiği ayarla kaydedilir. Ayarı değiştirdikten sonra açık PDF'lerde
  analizi yeniden başlatın.

Örnek: `A, B, Ayraç, C` ve `D, Ayraç, E` PDF'leri `A+B`, `C+D` ve `E` belgelerini oluşturur.

## 7. Taramayı durdurma ve kısmi kayıt

- **Taramayı durdur:** Analizi istenilen anda durdurur.
- **Taramaya devam et:** Kalan sayfalardan devam eder; önceki sonuçlar ve kararlar korunur.
- **Analizi başlat:** Tüm sayfaları baştan analiz eder.

**Ayarlar → İşlem ayarları → Belgeler arası bekleme → Kapak veya kapak olabilecek sayfa
bulununca taramayı durdur** seçeneği (varsayılan: kapalı) açıkken analiz, aynı PDF'de bir
devam sayfasından sonra kapak veya inceleme gerektiren bir sayfa geldiğinde durur ve bir
bildirim gösterir. Art arda gelen kapaklarda, farklı PDF'lere geçişte ve son sayfada durulmaz.

Ayraca göre ayırmada aynı seçenek, bir belgeyi tamamlayan her ayraçta durur.

Tarama durmuşken **Onayla ve kaydet**, o ana kadar tamamlanan belgeleri kaydeder. Henüz
devam sayfası alabilecek son kapak (ortak gruplamada art arda gelen son kapaklar) kaydedilmez.
Kaydedilen sayfalar çalışma alanından çıkarılır ve ikinci kez kaydedilmez. Bu sayede,
analiz sürerken tamamlanan belgeler üzerinde fiziksel işlem (zımbalama vb.) yapılabilir.

Bu ayar arka planda çalışan otomatik klasör taramalarını etkilemez.

## 8. Arşiv yapısı

Her kaynak PDF için kayıt zamanına göre ayrı bir işlem klasörü oluşturulur (ayraca göre
ayırmada çalışma alanının tamamı tek klasöre kaydedilir). İşlem klasörü, günün klasörü içindeki
kategori klasöründe yer alır:

```text
Arşiv/
└── 2026-10-21/
    ├── Fatura/
    │   └── 14-32-08_Manuel_001/
    │       ├── THAEK12026124_Fatura.pdf
    │       ├── Arar_islem_raporu.json
    │       └── Arar_onay.json
    └── 14-32-08_Tarama_2_001/          (eski sürümden, kategorisiz)
        ├── THAEK12026130.pdf
        ├── Arar_islem_raporu.json
        └── Arar_onay.json
```

| Dosya | İçerik |
| --- | --- |
| `<numara>_<kategori>.pdf` | Belgenin orijinal sayfaları (kayıpsız kopya). Eski sürümlerde kategorisiz kaydedilenlerde ad yalnızca numaradır. Aynı adlı dosya varsa `_02`, `_03` eklenir. |
| `Arar_islem_raporu.json` | Belgeler ve kategorileri, her sayfanın kaynağı, sayfa numarası, kararı, manuel olup olmadığı ve mühür türü. |
| `Arar_onay.json` | Kaynak PDF, kategori, kaydedilen dosyalar ve kaydın otomatik mi kullanıcı onayıyla mı yapıldığı. |

Aynı saniyede aynı etiketle yapılan kayıtlar `_002`, `_003` ile devam eder. Mevcut dosyaların
üzerine hiçbir zaman yazılmaz. Kaynak PDF analizden sonra değiştirilmişse kayıt engellenir.

## 9. Ayarlar

Ayarlar **Ayarları kaydet** ile kalıcı olur ve `.arar/settings.json` dosyasında saklanır.
**Varsayılana dön** tüm değerleri ekranda başlangıç değerlerine getirir; kalıcı olması için
kaydetmek gerekir. Kaydetmeden kapatılan pencere mevcut ayarları değiştirmez.
Tanımayı etkileyen ayarlar değiştirildikten sonra analizi yeniden başlatın.

### İşlem ayarları

| Ayar | Varsayılan | Açıklama |
| --- | --- | --- |
| Belge gruplama | Ortak devam sayfaları | Bkz. [Belge gruplama](#6-belge-gruplama) |
| Kapak olarak işaretlerken onay sor | Açık | Manuel kapak işaretlemede onay sorusu gösterir |
| Tarama bittiğinde uyarı göster | Açık | Elle başlatılan analiz tamamlanınca bildirim gösterir |
| Kapak veya kapak olabilecek sayfa bulununca taramayı durdur | Kapalı | Bkz. [Taramayı durdurma](#7-taramayı-durdurma-ve-kısmi-kayıt) |

### Mühür doğruluğu

| Ayar | Varsayılan | Açıklama |
| --- | --- | --- |
| PDF içindeki mühürler (eşik) | 85 | Metin ve ayrı görsellerden oluşan PDF'lerde kullanılır |
| Taranmış sayfalardaki mühürler (eşik) | 74 | Sayfanın tamamı tek görüntü olan PDF'lerde (tarayıcı çıktısı) kullanılır |
| Mühür bulunamazsa kullanıcı incelemesine al | Açık | Kapalıysa barkodlu ama mühürsüz sayfalar devam sayfası adayı olur |

Eşikler 50–99 arasında tam sayıdır ve doğruluk yüzdesi değildir. Düşük değer silik veya
eksik basılmış halkaları da kabul eder (yanlış eşleşme artabilir); yüksek değer daha
belirgin halka ister (soluk mühürler kaçabilir). Uygulama, PDF'in yapısına göre hangi
eşiğin geçerli olduğunu otomatik seçer.

### Mühür kararları

| Ayar | Varsayılan | Açıklama |
| --- | --- | --- |
| Soluk mavi mühürleri mavi olarak işle | Kapalı | Mavi renk içeren soluk mühürleri mavi sayar; siyah ve gri mühürler etkilenmez |
| Mavi + renksiz mühür birlikteyse incelemeye al | Açık | Kapalıysa sayfa doğrudan devam sayfası olur |
| Yalnızca renksiz mühür varsa incelemeye al | Açık | Siyah veya soluk mühür için geçerlidir; kapalıysa sayfa devam sayfası olur |
| Aynı barkodlu ikinci kapak (iptal sayfası) | Her seferinde uyar ve sor | Otomatik kaldır veya otomatik tut seçilebilir; bkz. [İptal sayfaları](#iptal-sayfaları-aynı-barkodlu-ikinci-kapak) |

Bu kurallar yalnızca Receiving Report barkodu bulunan sayfalara uygulanır ve sayfanın
PDF içindeki konumundan bağımsızdır.

### Örnek dosyalar

**Klasör seç** ile **Örnekleri aç** düğmesinin kullanacağı klasör belirlenir. Alt
klasörler de aranır.

### Otomatik tarama

Giriş klasörleri, ana arşiv klasörü, izlemenin açılıp kapatılması ve inceleme gerektirmeyen
taramaların otomatik kaydı. Bkz. [Otomatik klasör izleme](#4-otomatik-klasör-izleme).

### Kategoriler ayarı

**Ayarlar → Kategoriler** bölümünde kategoriler eklenir, adları değiştirilir veya kaldırılır.
Başlangıçta `Kategori 1`, `Kategori 2` ve `Kategori 3` bulunur.

- Ad klasör ve dosya adında kullanıldığı için `< > : " / \ | ? *` içeremez, en fazla 40
  karakterdir ve listede tek olmalıdır. En az bir kategori kalmalıdır.
- Ad değiştirildiğinde giriş klasörlerine yapılan atamalar yeni adı izler; kaldırılan
  kategorinin ataması silinir. Kuyrukta bekleyen taramalar ve arşivdeki belgeler değişmez.

### Ayraç

| Ayar | Varsayılan | Açıklama |
| --- | --- | --- |
| Ayraç barkodu veya barkodun içindeki yazı | Boş | Barkodunda bu yazı geçen sayfalar ayraçtır; boşsa yazısız renkli sayfalar. Bkz. [Ayraç sayfaları](#ayraç-sayfaları) |
| PDF'leri kapağa göre değil, ayraç sayfasına göre ayır | Kapalı | Bkz. [Ayraca göre ayırma](#ayraca-göre-ayırma) |
| Ayraç sayfalarını sayfa listesinde ve önizlemede göster | Kapalı | Ayraçlar her durumda kaydedilmez |

## 10. Sık karşılaşılan durumlar

| Durum | Yapılacak işlem |
| --- | --- |
| Otomatik PDF alınmıyor | İzlemenin açık ve uygulamanın çalışır olduğunu, PDF'in giriş klasörünün doğrudan içinde olduğunu ve dosya yazımının bittiğini kontrol edin. Üstteki izleme satırı hatayı gösterir. |
| Tarama "daha önce alınmış" | Aynı yol/boyut/zamana sahip dosya tekrar alınmaz. Listede bekleyen taramayı açın; tarayıcıda benzersiz dosya adı kullanın. |
| Kayıt klasörü bulunamıyor | **Ayarlar → Otomatik tarama** bölümünden erişilebilir bir ana arşiv klasörü seçin. |
| Ağ klasörüne erişilemiyor | Paylaşımı barındıran bilgisayarın açık ve ağa bağlı olduğunu, paylaşım izinlerini ve Dosya Gezgini'nden aynı yola erişilebildiğini kontrol edin. İzleme satırı hatayı gösterir; bağlantı geri gelince izleme kendiliğinden devam eder. |
| Analiz başlamıyor, kategori uyarısı çıkıyor | **Elle eklenen PDF'lerin kategorisi** listesinden seçim yapın. |
| Otomatik tarama kaydedilmiyor, **Kategori seçin** yazıyor | Taramayı listede seçip **Kategori ver…** listesinden kategorisini belirleyin, sonra onaylayın. |
| Kayıt düğmesi kapalı | Panelin üstündeki not nedenini yazar (ör. karar bekleyen sayfalar). |
| Taramayı açamıyorum | Analizi süren tarama açılamaz; elle eklenmiş PDF'ler varsa önce kaydedin veya temizleyin. |
| Mühür yanlış bulunuyor veya kaçıyor | Önizlemedeki mühür değerine bakarak [Mühür doğruluğu](#mühür-doğruluğu) eşiğini ayarlayın. |
| Ayraç sayfası belgeye eklendi veya bir belge sayfası ayraç sanıldı | **Ayraç sayfalarını göster** ayarını açın, sayfayı seçip sağdaki panelden doğru kararı verin. |
| "İptal sayfası bulundu" uyarısı | Aynı Receiving Report kapağı ikinci kez geldi. Sayfa tekrar taranmışsa **Sayfayı kaldır**, belgenin parçasıysa **Devam sayfası olarak tut** seçin. |
| Kaynak PDF değişmiş uyarısı | Dosya analizden sonra değiştirilmiştir; kaldırıp yeniden ekleyin. |

Kapsam dışı: doğrudan tarayıcı cihazı bağlantısı, parola korumalı PDF'ler ve belgenin tam
metninin OCR ile dışa aktarılması.

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
