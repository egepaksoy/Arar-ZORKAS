# Tesseract İngilizce OCR modeli

| | |
| --- | --- |
| **Dosya** | `eng.traineddata` (Tesseract LSTM, İngilizce, hızlı model) |
| **Kaynak** | https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0 |
| **SHA-256** | `7d4322bd2a7749724879683fc3912cb542f19906c83bcc1a52132556427170b2` |
| **Lisans** | Apache-2.0 — kaynaktan kopyalanan `LICENSE` dosyasına bakın |

Model Arar ile birlikte dağıtılır ve çalışma sırasında indirilmez. OCR motorunun kendisi
`libs/` altındaki sabitlenmiş tesserocr paketi tarafından, kendi lisanslarıyla birlikte sağlanır.

Bütünlük kontrolü (PowerShell):

```powershell
Get-FileHash .\eng.traineddata -Algorithm SHA256
```
