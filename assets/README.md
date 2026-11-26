# Yerel varlıklar

Bu klasör, Arar'ın çalışması için gereken yerel dosyaları içerir. Çalışma sırasında hiçbir
dosya indirilmez.

| Dosya | Amaç |
| --- | --- |
| `tessdata/eng.traineddata` | Tesseract İngilizce OCR dil modeli. "RECEIVING REPORT NO" başlığının okunması için **zorunludur**. Kaynağı, SHA-256 özeti ve lisansı `tessdata/` klasöründedir. |

## Görseller

Bu klasörde ve kurulum paketinde görsel dosyası bulunmaz; uygulama hiçbir görsel dosyası
kullanmaz. Testler ihtiyaç duydukları etiket, barkod ve mühür görüntülerini kod içinde
kendileri çizer.

Uygulama mühürleri ve barkodları şablon eşleştirmesiyle **bulmaz**: mühürler yuvarlak halka
şekilleriyle, Receiving Report barkodu ise hemen yanındaki başlık yazısıyla tanınır.

---

**Arar**, ZORKAS A.Ş. tarafından geliştirilmiştir.
