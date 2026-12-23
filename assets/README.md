# Yerel varlıklar

Bu klasör, Arar'ın çalışması için gereken yerel dosyaları içerir. Çalışma sırasında hiçbir
dosya indirilmez.

| Dosya | Amaç |
| --- | --- |
| `tessdata/eng.traineddata` | Tesseract İngilizce OCR dil modeli. "RECEIVING REPORT NO" başlığının okunması için **zorunludur**. Kaynağı, SHA-256 özeti ve lisansı `tessdata/` klasöründedir. |
| `icons/arar.ico` | Pencere, kısayol ve kurulum dosyası ikonu (16–256 piksel). Logo, koyu görev çubuğunda da görünmesi için beyaz zemin üzerindedir. |
| `icons/logo.png` | Uygulamanın üst çubuğundaki logo. |

## Görseller

Depoda ve kurulum paketinde yukarıdaki iki ikon dışında görsel dosyası bulunmaz; paketleme
betiği bunu denetler. Testler ihtiyaç duydukları etiket, barkod ve mühür görüntülerini kod içinde
kendileri çizer.

Uygulama mühürleri ve barkodları şablon eşleştirmesiyle **bulmaz**: mühürler yuvarlak halka
şekilleriyle, Receiving Report barkodu ise hemen yanındaki başlık yazısıyla tanınır.

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
