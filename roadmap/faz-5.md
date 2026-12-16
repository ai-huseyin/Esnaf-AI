# Faz 5: OCR Destekli Fiş ve Fatura Okuma Servisi

## Amaç
Esnafın yüklediği fiş ve fatura görsellerinden otomatik olarak tarih, işletme adı ve toplam tutar çıkarıp tek tıkla gider kaydına dönüştürmek.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- MySQL `8.0.40`, SQLAlchemy `2.0.36`
- Tesseract OCR `5.4.0`, `pytesseract` `0.3.13`, Pillow `11.0.0`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] `receipts` ORM modelini ve `business_id` bazlı güvenli `uploads/` dizin yapısını kur.
- [x] Yalnızca `.jpg`, `.jpeg`, `.png`, `.webp` ve maks. 5 MB dosya kabul eden doğrulama katmanını yaz.
- [x] Pillow `11.0.0` ile gri tonlama, kontrast artırma ve gürültü azaltma ön işleme fonksiyonunu yaz.
- [x] `pytesseract` (`tur+eng`) ile metin çıkarma ve regex ile tarih, firma, toplam tutar ayrıştırma servisini kur.
- [x] `/api/receipts/scan` ve onay sonrası `/api/receipts/{id}/to-expense` uçlarını geliştir.
- [x] Metinsiz/bozuk görsellerde kullanıcıyı yormayan güvenli hata ve manuel düzenleme akışı ekle.
- [x] Sürükle-bırak destekli Fiş Yükleme, önizleme ve onay/düzenleme arayüzünü oluştur.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Dosya boyutu/uzantı kontrolü sunucuda yapılır, dosya adları UUID ile sanitize edilir.
- **Performans:** Görsel işleme ve OCR çağrısı asenkron akışı bloklamadan yönetilir.
- **UX & Tasarım:** Tarama sırasında spinner gösterilir; çıkarılan alanlar düzenlenebilir formda sunulur.
- **Ön Yüz Kalitesi:** Sürükle-bırak alanı koyu modda belirgin kenarlık ve görsel önizleme ile tasarlanır.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile geçerli fiş tarama, 5 MB/uzantı reddi ve metinsiz görsel fallback testleri geçer.
- [x] Arayüzde fiş yüklenip düzenlendikten sonra tek tıkla Gider (Faz 4) kaydı oluşur.
- [x] Başka işletmeye ait fiş ID'sine erişim denemesinin 403/404 döndüğü doğrulanır.
