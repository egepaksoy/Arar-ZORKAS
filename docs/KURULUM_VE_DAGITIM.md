# Arar — Kurulum ve Dağıtım Rehberi

Bu belge Arar'ın hedef bilgisayarlara kurulmasını, kaynak koddan çalıştırılmasını,
üçüncü taraf bağımlılıklarının hazırlanmasını ve kurulum paketlerinin yeniden üretilmesini
açıklar. Tüm adımlar hedef bilgisayarda internet bağlantısı olmadan uygulanabilir.

**Geliştiren:** ZORKAS A.Ş.

---

## İçindekiler

1. [Dağıtım seçenekleri](#1-dağıtım-seçenekleri)
2. [Windows kurulum paketi](#2-windows-kurulum-paketi)
3. [Kaynak koddan çalıştırma](#3-kaynak-koddan-çalıştırma)
4. [Bağımlılıkların hazırlanması](#4-bağımlılıkların-hazırlanması)
5. [Kurulum paketlerinin üretilmesi](#5-kurulum-paketlerinin-üretilmesi)
6. [Python ve platform uyumluluğu](#6-python-ve-platform-uyumluluğu)
7. [Sorun giderme](#7-sorun-giderme)

---

## 1. Dağıtım seçenekleri

| Seçenek | Hedef ortam | Hedefte gerekenler |
| --- | --- | --- |
| **Windows kurulum paketi** (önerilen) | Windows 10/11 x64 | Yok. Python, kütüphaneler ve OCR modeli pakettedir. |
| **Kaynak kod + hazır `libs/`** | Windows x64 | Tkinter içeren CPython 3.12.x |
| **Linux kurulum paketi** | Ubuntu 22.04+ / Debian 12+, x86_64 | glibc 2.35+ ve grafik masaüstü. Paket kaynaktan üretilir; teslimata dahil değildir. |

## 2. Windows kurulum paketi

### 2.1 Paket içeriği

`dist/Arar-Setup-v<sürüm>-win-x64.exe` (ör. `Arar-Setup-v1.5-win-x64.exe`) tek dosyalık bir
kurulum paketidir ve şunları içerir:

- CPython 3.12 çalışma ortamı, standart kütüphane ve Tcl/Tk
- `libs/` altındaki tüm üçüncü taraf paketler ve yerel (native) dosyalar
- Tesseract İngilizce OCR dil modeli
- Uygulama kaynak kodu, dokümantasyon ve kaldırıcı

Yanındaki `.sha256` dosyası dağıtım kopyasının bütünlüğünü doğrulamak içindir:

```powershell
Get-FileHash .\Arar-Setup-v*-win-x64.exe -Algorithm SHA256
```

Çıkan değer `.sha256` dosyasındaki değerle aynı olmalıdır. Paketin sürümü
dosya adındadır; kurulu sürüm Windows "Yüklü uygulamalar" listesinde ve `installed_files.json` dosyasında
görünür.

### 2.2 Kurulum

1. Kurulum dosyasını hedef bilgisayara (ör. USB bellek ile) kopyalayın.
2. Açık Arar pencerelerini kapatın.
3. Kurulum dosyasını çalıştırıp **Kur** düğmesine basın.

Kurulum yönetici yetkisi istemez ve yalnızca geçerli kullanıcı hesabına yapılır:

| Öğe | Konum |
| --- | --- |
| Uygulama | `%LOCALAPPDATA%\Programs\Arar` |
| Ayarlar ve tarama kuyruğu | `%LOCALAPPDATA%\Programs\Arar\app\.arar` |
| Varsayılan arşiv | `%LOCALAPPDATA%\Programs\Arar\app\Arşiv` (ayarlardan değiştirilebilir) |
| Kısayollar | Başlat menüsü ve isteğe bağlı masaüstü |
| Kaldırma kaydı | Windows "Yüklü uygulamalar" listesi |

Kurulum paketi kod imzalı değildir; Windows yayıncıyı tanımadığına dair uyarı gösterebilir.
Tarayıcı sürücüleri ve tarayıcı yazılımı pakete dahil değildir; ilgili cihazın kurulum
medyasından ayrıca kurulmalıdır.

### 2.3 Güncelleme

Arar'ı kapatıp yeni sürümün kurulum dosyasını çalıştırın. Güncelleme mevcut ayarları,
tarama kuyruğunu ve arşiv belgelerini korur. Uygulama açıkken kurulum engellenir.

### 2.4 Kaldırma

Windows uygulama listesinden veya kurulum klasöründeki `uninstall.cmd` ile kaldırın.
Kaldırıcı yalnızca paketle kurulan dosyaları siler; ayarlar, kaynak PDF'ler ve arşiv
belgeleri korunur. Kaldırıcı Türkçe karakterli kullanıcı ve klasör adlarını destekler.

## 3. Kaynak koddan çalıştırma

Proje klasörünü `libs/` ve `assets/` dahil olmak üzere eksiksiz olarak hedef bilgisayara
kopyalayın.

**Windows:** `baslat.bat` dosyasına çift tıklayın.
**Unix / Linux / macOS:** `sh baslat.sh` çalıştırın.

Başlatıcılar uygun Python yorumlayıcısını bulur, Tkinter desteğini ayrıca doğrular ve
`prepare_local_libs.py --launch` üzerinden yerel paketleri kontrol ederek uygulamayı açar.
Windows'ta uygulama konsolsuz açılır.

| Başlatıcı | Yorumlayıcı arama sırası |
| --- | --- |
| `baslat.bat` | `ARAR_PYTHON`, `.venv`, `py -3.12`, `python` — CPython 3.12 + Tkinter |
| `baslat.sh` | `ARAR_PYTHON`, `.venv`, `python3`, `python`, `python3.14` … `python3.11` — CPython 3.11+ |

Belirli bir yorumlayıcı kullanmak için `ARAR_PYTHON` ortam değişkenini ayarlayın.

Doğrudan çalıştırma da mümkündür; bu durumda yalnızca mevcut `libs/` kullanılır:

```bat
python main.py
python -S main.py
```

`-S` seçeneği sistem `site-packages` klasörünü tamamen devre dışı bırakır.

### Bağımlılık yalıtımı

`main.py` ve `arar` paketi, bağımlılıkları `local_dependencies.py` üzerinden yükler:

- `libs/` Python import yolunun başına eklenir.
- Kritik paketlerin (`PIL`, `numpy`, `pypdf`, `pypdfium2`, `pypdfium2_raw`, `tesserocr`,
  `cv2`) gerçekten `libs/` içinden yüklendiği doğrulanır; sistemdeki kopyalara sessizce geçilmez.
- `libs/arar_bundle.json` içindeki Python sürümü, platform ve mimari, yerel modüller
  yüklenmeden önce çalışma ortamıyla karşılaştırılır; uyumsuz paketler reddedilir.

Eksik veya uyumsuz `libs/` durumunda başlatıcı önce proje içindeki `wheelhouse/`
klasörünü, yoksa aynı sürümlerdeki kurulu paketleri kullanarak otomatik hazırlık yapar.
Bu akış internetten paket indirmez; yerel kaynak bulunamazsa anlaşılır bir hata gösterir.

## 4. Bağımlılıkların hazırlanması

> Bu bölüm yalnızca **geliştirme bilgisayarı** içindir. Depodaki `libs/` klasörü
> Windows x64 / CPython 3.12 için hazırdır; hedef bilgisayarda ek işlem gerekmez.

### 4.1 Sabitlenmiş sürümler

| Paket (`requirements.txt`) | Import adı | Sürüm | Görevi |
| --- | --- | --- | --- |
| Pillow | `PIL` | 12.3.0 | Görüntü işleme ve Tkinter önizlemesi |
| numpy | `numpy` | 2.3.5 | Barkod ve mühür hesaplamaları |
| opencv-python-headless | `cv2` | 4.13.0.92 | Görüntü dönüşümü, morfoloji ve çember tespiti |
| pypdf | `pypdf` | 6.10.0 | Orijinal PDF sayfalarının kayıpsız kopyalanması |
| pypdfium2 | `pypdfium2`, `pypdfium2_raw` | 5.13.0 | PDF sayfalarının görüntülenmesi (PDFium) |
| tesserocr | `tesserocr` | 2.12.0 | Gömülü Tesseract ile başlık okuma |

Mevcut `libs/` kopyası PyPI'deki resmî wheel dosyalarından, Python 3.12.2 (python.org),
Windows AMD64 ile hazırlanıp sınanmıştır. Windows
tesserocr paketi Tesseract ve Leptonica bileşenlerini içerir; ayrıca Tesseract kurulmaz.
OCR dil modeli `assets/tessdata/eng.traineddata` olarak projeyle taşınır.

Python çalışma ortamı ve standart kütüphane (`tkinter`, `sqlite3`, `json` vb.) `libs/`
içine dahil edilmez; normal bir CPython kurulumu bunları sağlar. Windows'un "embeddable"
Python ZIP dağıtımı Tkinter içermediği için yeterli değildir.

### 4.2 Hazırlama yöntemleri

| Komut | Kaynak | Ağ |
| --- | --- | --- |
| `setup_offline_libs.bat` | PyPI (hazır binary wheel) | Gerekir |
| `setup_offline_libs.bat --from-installed` | Aynı Python'a kurulu paketler | Gerekmez |
| `setup_offline_libs.bat --wheelhouse wheelhouse` | Yerel wheel klasörü | Gerekmez |

Linux / Unix / macOS için aynı seçenekler `./setup_offline_libs.sh` ile kullanılır.
Seçenekler `prepare_local_libs.py` betiğine aktarılır; betik doğrudan da çağrılabilir.

Hazırlık süreci:

1. Paketler proje içinde geçici bir klasöre kurulur (yalnızca hazır binary wheel kabul edilir).
2. Ayrı bir Python işleminde import, görüntü, NumPy, PDF görüntüleme ve OCR kontrolleri yapılır.
3. Doğrulama başarılıysa klasör `libs/` olarak yerleştirilir ve `arar_bundle.json` yazılır.

`--from-installed` seçeneği kesin sürümleri kontrol eder; paketlerin kayıtlı dosyalarını,
yerel kütüphanelerini, lisanslarını ve metadata'sını kopyalayıp içeriklerini doğrular.
Konsol başlatıcıları ve bytecode önbellekleri taşınmaz.

### 4.3 Güncelleme

Mevcut ve uyumlu bir `libs/` varsayılan olarak değiştirilmez. Bilinçli güncelleme için:

```bat
setup_offline_libs.bat --replace
setup_offline_libs.bat --replace --from-installed
setup_offline_libs.bat --replace --wheelhouse wheelhouse
```

Yeni paketler önce doğrulanır; başarılıysa eski klasör `libs.backup-<zaman>` adıyla
saklanır. Başarısız bir hazırlık mevcut `libs/` klasörünü değiştirmez. Başka bir platform
veya Python sürümü için hazırlanmış bir `libs/` bulunursa, yeni kopya doğrulandıktan sonra
eski klasör yedeklenerek otomatik değiştirilir. Güncelleme öncesinde Arar pencerelerini
kapatın; Windows açık DLL dosyalarını kilitleyebilir.

## 5. Kurulum paketlerinin üretilmesi

### 5.1 Windows

Gereksinimler: Windows x64, yerel CPython 3.12 x64 kurulumu, Windows'un yerleşik
.NET Framework C# derleyicisi (`csc.exe`) ve hazır `libs/` klasörü.

```powershell
python -S -B packaging/build_windows.py --python-home "C:\Python312"
```

Betik:

1. Uygulamayı, `libs/`, `assets/`, `docs/` ve Python çalışma ortamını (geliştirme
   `site-packages` klasörü hariç) bir hazırlık klasörüne kopyalar.
2. Türkçe karakterli bir test profilinde kaldırıcıyı sınar.
3. Kopyalanan çalışma ortamında Tkinter, SQLite, PDF okuma/görüntüleme, OCR ve ağ
   engelini doğrular.
4. `packaging/Setup.cs` dosyasını derleyerek tek dosyalık EXE üretir.
5. EXE içinden yükü yeniden çıkarıp aynı doğrulamaları tekrarlar.
6. `dist/` altına EXE ve `.sha256` dosyasını yazar, önceki sürümün kurulum dosyalarını oradan
   kaldırır (eski sürümler Git geçmişinde kalır).

Sürüm numarası varsayılan olarak `arar/__init__.py` içindeki `__version__` değerinden
alınır; `--version` ile değiştirilebilir. Derleme paket indirmez; yalnızca yerel dosyaları
kullanır. Çıktı `dist/Arar-Setup-v<sürüm>-win-x64.exe` ve `.sha256` özetidir.

### 5.2 Linux

Gereksinimler: Ubuntu/Debian x86_64, Tcl/Tk içeren CPython 3.11+, pip, masaüstü oturumu
ve `requirements.txt` sürümleri için bu Python/Linux'a uygun wheel dosyalarının bulunduğu
yerel bir klasör.

```sh
python3 packaging/build_unix.py --wheelhouse /yerel/wheelhouse
```

Derleme `--no-index` ile çalışır. Standart kütüphane, Tcl/Tk, gerekli paylaşılan
kütüphaneler ve lisans metinleri pakete alınır; paket açılışı, kurulum, güncelleme ve
kaldırma akışları doğrulanır. Çıktı `dist/Arar-Setup-v<sürüm>-linux-x64.run` dosyası ve `.sha256`
özetidir. Paketin gerektirdiği en düşük glibc sürümü derleme yapılan sistemin sürümüdür ve
kurulum sırasında denetlenir.

Linux paketinin hedefte kullanımı:

```sh
sh Arar-Setup-v1.5-linux-x64.run
sh Arar-Setup-v1.5-linux-x64.run --prefix "$HOME/Uygulamalar/Arar" --no-shortcuts
```

Varsayılan kurulum konumu `~/.local/share/arar/` (veya `$XDG_DATA_HOME/arar`) olup uygulama
menüsüne kısayol ve `~/.local/bin/arar` komutu eklenir. Kaldırma için kurulum klasöründeki
`kaldir.sh` kullanılır; ayarlar ve belgeler korunur. Paket macOS, BSD, ARM64 veya musl
tabanlı dağıtımlar için değildir.

## 6. Python ve platform uyumluluğu

- Hazırlık betiği CPython **3.11 ve üzerini** kabul eder; seçilen Python ve platform için
  sabitlenmiş sürümlerin binary wheel dosyaları bulunmalıdır.
- Depodaki `libs/` yalnızca **CPython 3.12, Windows x64** içindir. Windows ARM64, 32 bit
  Python, Python 3.11/3.13 veya Linux/macOS üzerinde bu dosyalar kullanılamaz; bu ortamlar
  için uygun yorumlayıcıyla ayrı hazırlık ve test gerekir.
- Pillow ve NumPy yerel modülleri Python'un ara sürümüne bağlıdır. `numpy.libs/` OpenBLAS
  ve yardımcı DLL'leri, `pypdfium2_raw/` PDFium DLL'ini içerir.
- `arar_bundle.json` bulunmayan, elle hazırlanmış bir `libs/` kopyasında platform kontrolü
  yapılamaz; dağıtım için her zaman hazırlık betiğini kullanın.

## 7. Sorun giderme

| Belirti | Neden ve çözüm |
| --- | --- |
| *Yerel bağımlılık klasörü bulunamadı / paketler eksik* | `libs/` eksik kopyalanmıştır. Klasörü eksiksiz yeniden taşıyın veya geliştirme bilgisayarında hazırlayın. Uygulama paket indirmez. |
| *Yerel paketler bu Python ile uyumlu değil* | `python --version` ve mimariyi kontrol edin. Depodaki `libs/` için CPython 3.12 x64 kullanın. |
| *DLL load failed* | Tüm `libs/` dosyalarının taşındığını ve Python mimarisini kontrol edin. Visual C++ çalışma zamanı eksikse ilgili çevrimdışı kurulumu uygulayın. |
| *No module named tkinter / TclError* | Tcl/Tk içeren normal bir Python kurulumu kullanın. Tkinter bir pip paketi değildir. |
| *libs zaten dolu* | Yenileme bilinçli olarak engellenir; `--replace` ile güncelleyin. |
| *OCR dil dosyası eksik* | `assets/tessdata/eng.traineddata` dosyasını geri yükleyin veya kurulumu yenileyin. |
| Kurulum "Arar çalışıyor" uyarısı veriyor | Tüm Arar pencerelerini kapatıp yeniden deneyin. |
| Ağ klasörü seçilemiyor veya izlenemiyor | Paylaşıma Dosya Gezgini'nden erişilebildiğini ve Arar'ı çalıştıran kullanıcının okuma/yazma izni olduğunu kontrol edin. Linux'ta paylaşımı önce sisteme bağlayın (ör. `/mnt/taramalar`). |

Uygulama güncellenirken veya taşınırken `.arar/` klasörünü (ayarlar ve bekleyen tarama
kuyruğu) koruyun. Uygulama kullanımıyla ilgili durumlar için
[Kullanım Kılavuzu](KULLANIM_KILAVUZU.md#10-sık-karşılaşılan-durumlar) belgesine bakın.

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
