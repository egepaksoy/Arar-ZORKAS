# Arar

**Mühür ve barkod tanıma ile çevrimdışı PDF belge ayırma uygulaması**

| | |
| --- | --- |
| **Ürün** | Arar |
| **Sürüm** | 1.5 |
| **Geliştiren** | ZORKAS A.Ş. |
| **Platform** | Windows 10 / 11 (x64) |
| **Arayüz dili** | Türkçe |
| **Çalışma modeli** | Tamamen çevrimdışı, yerel masaüstü uygulaması |

---

## 1. Genel bakış

Arar, toplu taranmış PDF dosyalarını içerdikleri belgelere göre otomatik olarak ayırır.
Bir tarama dosyasında art arda gelen birden fazla belge bulunduğunda uygulama her sayfayı
inceler, belgenin başlangıç (kapak) sayfalarını bulur, devam sayfalarını ilgili kapağa
bağlar ve her belgeyi **Receiving Report numarası ve kategori** adıyla ayrı bir PDF olarak arşivler.

Kapak kararı iki bulguya dayanır:

- **Receiving Report No barkodu:** Code 39 / Code 128 barkodları okunur; barkodun
  Receiving Report numarası olduğu, hemen üzerindeki "RECEIVING REPORT NO" başlığının
  yerel OCR ile okunmasıyla doğrulanır.
- **Mühür:** Sayfadaki yuvarlak mühürler şekillerinden bulunur ve mürekkep renkleri
  (mavi, siyah, soluk/renksiz) ayrıca belirlenir.

Kesin olmayan her durum kullanıcı onayına sunulur. Uygulama hiçbir sayfayı sessizce atmaz,
farklı kaynak dosyaları kendiliğinden birleştirmez ve mevcut dosyaların üzerine yazmaz.

## 2. Temel özellikler

**Tanıma**
- Code 39 ve Code 128 barkod okuma (0°, 90°, 180° ve 270° döndürülmüş sayfalar dahil)
- Barkod başlığının gömülü Tesseract OCR ile doğrulanması; şablon veya sabit numara gerektirmez
- Şablondan bağımsız yuvarlak mühür tespiti ve renk sınıflandırması
- Taranmış (tek görüntü) ve dijital olarak oluşturulmuş PDF'lerin otomatik ayrımı
- Belgelerin arasına konan yazısız renkli ayraç sayfalarının (boş veya barkodlu) tanınması;
  ayraçlar hiçbir zaman kaydedilmez, isteğe bağlı olarak önizlemede gösterilir
- Ayraçların ayarlarda verilen barkod yazısından tanınması ve isteğe bağlı olarak belgelerin
  kapağa göre değil ayraca göre ayrılması
- Birden fazla sayfalık kapakların tanınması: kapağın arkasından aynı barkodla ve mühürsüz
  gelen sayfalar kapağın parçası olarak aynı belgenin başında kalır
- Aynı Receiving Report kapağının ikinci kez gelmesi halinde iptal sayfası uyarısı;
  sayfa kullanıcı onayıyla veya ayara göre otomatik olarak kaldırılır ya da tutulur

**İş akışı**
- Elle PDF ekleme veya bir ya da daha fazla giriş klasörünün otomatik izlenmesi
- Elle ve otomatik taramalarda kategori seçimi; kategoriler ayarlardan düzenlenir ve giriş klasörlerine atanabilir
- Arka planda, birden fazla sayfayı aynı anda işleyen analiz; analiz sürerken tamamlanan sayfaları inceleyip karar verme
- Sayfa önizlemesi, yakınlaştırma ve tespit edilen barkod/mühür kutularının gösterimi
- İki gruplama kuralı: her kapakta yeni belge veya art arda kapaklara ortak devam sayfaları
- Belgeler arasında tarama durdurma ve tamamlanan belgeleri kısmi kaydetme
- Çoklu tarama seçimiyle toplu onay ve arşivleme

**Kayıt ve izlenebilirlik**
- Her belge için barkod numarası ve kategoriyle adlandırılmış, kayıpsız PDF çıktısı
- Tarih, kategori ve saat bazlı arşiv klasörleri, JSON işlem raporu ve onay kaydı
- Yeniden başlatmaya dayanıklı yerel tarama kuyruğu (SQLite)
- Analizden sonra değişen kaynak dosyaların kaydının engellenmesi

## 3. Çalışma prensibi

```text
Tarayıcı yazılımı ──► Giriş klasörü ──► Tarama kuyruğu ──► Sayfa analizi
                                                           │
                         ┌────────────────────────────────────┘
                         ▼
            Barkod + OCR başlık doğrulama, mühür tespiti
                         │
                         ▼
      Sayfa kararı (kapak / devam / inceleme) ──► Kullanıcı incelemesi
                         │
                         ▼
          Belge gruplama ──► Kullanıcı onayı ──► Arşiv (PDF + rapor)
```

Sayfa kararları aşağıdaki kurallara göre verilir:

| Receiving Report barkodu | Mühür durumu | Karar |
| --- | --- | --- |
| Var | Yalnızca mavi | **Kapak** (otomatik) |
| Var | Mavi + siyah/soluk | İnceleme; ayara göre devam sayfası |
| Var | Yalnızca siyah veya soluk | İnceleme; ayara göre devam sayfası |
| Var | Bulunamadı | İnceleme; ayara göre devam sayfası adayı |
| Başlık var, barkod okunamadı | — | İnceleme |
| Birden fazla farklı numara | — | İnceleme |
| Yok | Herhangi | **Devam sayfası** |
| İlk sayfada barkod da mühür de yok | — | Hata; dosyanın analizi durur |

Ayrıntılı kurallar ve ayarlar: [Kullanım Kılavuzu](docs/KULLANIM_KILAVUZU.md).

## 4. Güvenlik ve çevrimdışı çalışma

- Uygulamada web sunucusu, bulut hizmeti, telemetri veya güncelleme kontrolü yoktur.
- Başlangıçta Python seviyesinde soket oluşturma, bağlantı, dinleme ve DNS çözümleme engellenir.
- Giriş, arşiv ve örnek klasörleri yerel disklerde veya ağdaki diğer bilgisayarların
  paylaşılan klasörlerinde (`\\sunucu\paylaşım` yolları ve eşlenmiş ağ sürücüleri) olabilir.
  Bu klasörlere işletim sisteminin dosya sistemi üzerinden erişilir; Arar kendisi ağ
  bağlantısı açmaz. İnternet adresleri (URL) ve aygıt yolları kabul edilmez.
- OCR dil modeli ve tüm kütüphaneler kurulumla birlikte gelir; çalışma sırasında hiçbir
  dosya indirilmez.
- Tarayıcı cihazı doğrudan sürülmez; uygulama yalnızca tarayıcı yazılımının diske
  kaydettiği PDF'leri işler.

## 5. Sistem gereksinimleri

| Bileşen | Gereksinim |
| --- | --- |
| İşletim sistemi | Windows 10 veya Windows 11, 64 bit |
| Yetki | Standart kullanıcı (yönetici yetkisi gerekmez) |
| Disk | Kurulum için yerel disk alanı; belge arşivi yerel diskte veya ağ paylaşımında olabilir |
| Tarayıcı | Renkli, çok sayfalı PDF kaydedebilen herhangi bir belge tarayıcısı ve yazılımı |
| Ağ | Gerekmez; isteğe bağlı olarak ağdaki paylaşılan klasörler kullanılabilir |

Kurulum paketi Python çalışma ortamını, Tkinter'ı, tüm kütüphaneleri ve OCR modelini içerir.

## 6. Hızlı başlangıç

### Kurulum paketi ile (önerilen)

1. `dist/` klasöründeki `Arar-Setup-v<sürüm>-win-x64.exe` dosyasını hedef bilgisayara kopyalayın.
2. İsterseniz bütünlüğü yanındaki `.sha256` dosyasıyla doğrulayın:
   ```powershell
   Get-FileHash .\Arar-Setup-v*-win-x64.exe -Algorithm SHA256
   ```
3. Kurulum dosyasını çalıştırıp **Kur** düğmesine basın.
4. Arar'ı Başlat menüsünden veya masaüstü kısayolundan açın.
5. **Ayarlar → Otomatik tarama** bölümünden giriş klasörlerini ve ana arşiv klasörünü seçin.

### Kaynak koddan

Tkinter içeren CPython 3.12 (Windows x64) ile proje klasöründe:

```bat
baslat.bat
```

veya doğrudan `python main.py`. Ayrıntılar: [Kurulum ve Dağıtım](docs/KURULUM_VE_DAGITIM.md).

## 7. Dokümantasyon

| Belge | İçerik |
| --- | --- |
| [Kullanım Kılavuzu](docs/KULLANIM_KILAVUZU.md) | Arayüz, iş akışı, sayfa kararları, ayarlar ve arşiv yapısı |
| [Kurulum ve Dağıtım](docs/KURULUM_VE_DAGITIM.md) | Kurulum, güncelleme, kaldırma, bağımlılık hazırlığı, paket üretimi, sorun giderme |
| [Teknik Mimari](docs/TEKNIK_MIMARI.md) | Modüller, veri akışı, tanıma yöntemleri, eşzamanlılık ve veri bütünlüğü |
| [Yerel varlıklar](assets/README.md) | OCR dil modeli ve uygulama ikonları |

## 8. Proje yapısı

```text
Arar/
├── main.py                  Uygulama giriş noktası (bağımlılık kontrolü ve ağ engeli)
├── local_dependencies.py    libs/ klasöründeki paketlerin yalıtılmış yüklenmesi
├── prepare_local_libs.py    Bağımlılık hazırlama, doğrulama ve tek adımlı başlatma
├── baslat.bat / baslat.sh   Windows ve Unix başlatıcıları
├── setup_offline_libs.*     Geliştirme bilgisayarında bağımlılık hazırlığı
├── requirements.txt         Sabitlenmiş üçüncü taraf paket sürümleri
├── arar/
│   ├── app.py               Masaüstü arayüzü ve arka plan işlem koordinasyonu
│   ├── detection.py         Sayfa analizi ve kapak/devam/inceleme kararı
│   ├── parallel.py          Birden fazla sayfanın aynı anda analizi
│   ├── barcodes.py          Barkod bölgesi bulma, Code 39 ve Code 128 çözücü
│   ├── report_ocr.py        "RECEIVING REPORT NO" başlığının yerel OCR ile okunması
│   ├── stamps.py            Yuvarlak mühür tespiti ve renk sınıflandırması
│   ├── models.py            Ayarlar, sayfa sonuçları ve belge gruplama kuralları
│   ├── scanning.py          Klasör izleme, kalıcı tarama kuyruğu ve arşivleme
│   ├── exporter.py          Kayıpsız PDF çıktısı ve işlem raporu
│   └── offline.py           Ağ engeli ve dosya yolu doğrulaması
├── assets/                  OCR dil modeli ve uygulama ikonları
├── libs/                    Windows x64 / CPython 3.12 için hazır üçüncü taraf paketler
├── packaging/               Windows ve Linux kurulum paketi üretim betikleri
├── dist/                    Dağıtıma hazır Windows kurulum paketi ve SHA-256 özeti
├── docs/                    Kullanım, kurulum ve teknik dokümantasyon
└── tests/                   Birim, entegrasyon ve isteğe bağlı arayüz testleri
```

## 9. Testler

```powershell
python -S -m unittest discover -s tests -v
```

Testler; gruplama kurallarını, barkod okuma ve OCR başlık doğrulamasını, mühür tespitini,
PDF çıktısını, değişmiş kaynakların reddini, tarama kuyruğunu, bağımlılık yalıtımını ve
ağ engelini kapsar. Test PDF'leri geçici klasörlerde üretilir.

Masaüstü arayüz testleri görünür bir masaüstü oturumu gerektirir ve ayrıca etkinleştirilir:

```powershell
$env:ARAR_UI_TESTS = '1'
python -S -m unittest discover -s tests -v
Remove-Item Env:ARAR_UI_TESTS
```

Gerçek belge örnekleri depoya dahil değildir. Örnekler yerelde `Örnek/Kolay` klasörüne
konulursa bunlara bağlı entegrasyon testleri de çalışır; aksi hâlde bu testler atlanır.

## 10. Üçüncü taraf bileşenler

| Bileşen | Sürüm | Kullanım amacı | Lisans |
| --- | --- | --- | --- |
| Pillow | 12.3.0 | Görüntü işleme ve önizleme | MIT-CMU |
| NumPy | 2.3.5 | Sayısal görüntü hesaplamaları | BSD-3-Clause |
| OpenCV (headless) | 4.13.0.92 | Görüntü işleme (dönüşüm, morfoloji, çember tespiti) | Apache-2.0 |
| pypdf | 6.10.0 | PDF sayfalarının kayıpsız kopyalanması | BSD-3-Clause |
| pypdfium2 / PDFium | 5.13.0 | PDF sayfalarının görüntülenmesi | BSD-3-Clause, Apache-2.0 |
| tesserocr / Tesseract | 2.12.0 | Barkod başlığının OCR ile okunması | MIT / Apache-2.0 |
| Tesseract `eng` modeli | tessdata_fast 4.1.0 | İngilizce OCR dil modeli | Apache-2.0 |

Lisans metinleri `libs/*.dist-info/` ve `assets/tessdata/LICENSE` altında bulunur.

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
