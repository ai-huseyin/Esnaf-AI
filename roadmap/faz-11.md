# Faz 11: Kapsamlı Güvenlik Sertleştirme ve Siber Saldırı Koruması (Security Hardening)

## Amaç
ESNAF AI platformunun kimlik doğrulama, yetkilendirme (IDOR/BOLA), girdi/çıktı enjeksiyonları (SQLi, XSS, Formula & Command Injection), dosya yükleme (Fiş OCR), ağ/CORS/HTTP güvenlik başlıkları ve hata/log yönetimi katmanlarını endüstri standartlarına göre sertleştirmek ve otomatik güvenlik testleriyle doğrulamak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Starlette Middleware
- `Pydantic` `2.10.3`, `SQLAlchemy` `2.0.36`
- `python-jose[cryptography]` `3.3.0`, `passlib[bcrypt]` `1.7.4`
- `Pillow` `11.0.0`, `pytesseract` `0.3.13`, `openpyxl` `3.1.5`
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi

### 1. Yol Haritası ve Belgelendirme
- [x] `roadmap/faz-11.md` dosyasını diğer fazlarla aynı formatta oluştur.
- [x] `PROJE_YOL_HARITASI.md` dosyasına Faz 11 bölümünü ve `roadmap/faz-11.md` bağlantısını ekle.

### 2. Kimlik Doğrulama, Oturum ve Brute-Force Koruması
- [x] Tüm parolaların `passlib[bcrypt]` ile güvenli cost faktöründe hashlendiğini doğrula; kayıt/şifre güncellemede güçlü parola politikası (min. 8 karakter, büyük/küçük harf, rakam) zorunlu kıl.
- [x] JWT doğrulamasında algoritmayı sabit `HS256` ile kilitle (`none` algoritmasını reddet), `exp` süresini zorunlu tut ve `JWT_SECRET_KEY` / `SECRET_KEY` değerinin `.env` üzerinden okunduğunu doğrula.
- [x] `/api/auth/login`, `/api/auth/register`, Fiş OCR yükleme ve AI analiz uçlarına IP/kullanıcı bazlı Rate Limiting ekle (aşım durumunda `429 Too Many Requests`).

### 3. Yetkilendirme ve Çoklu İşletme İzolasyonu (IDOR / BOLA)
- [x] `inventory` (products), `sales`, `customers`, `finance`, `receipts`, `reports`, `ml` (predictions) ve `assistant` (ai) router'larının tamamında `Depends(get_current_user)` zorunluluğunu doğrula.
- [x] Tüm `SELECT`, `UPDATE`, `DELETE` sorgularında `business_id` filtresinin yalnızca JWT token'dan alındığını doğrula; istemciden gelen `business_id` değerine asla güvenme.

### 4. Enjeksiyon Korumaları (SQLi, XSS, Formula & Command Injection)
- [x] Ham SQL veya string birleştirme kullanılan yerleri parametreli SQLAlchemy ORM sorgularına çevir; Pydantic şemalarına tip, uzunluk ve değer aralığı doğrulaması ekle.
- [x] `static/js/` altındaki tüm JS dosyalarında kullanıcı/veritabanı kaynaklı verilerin `innerHTML` ile basıldığı yerleri `textContent` veya güvenli HTML escape fonksiyonuyla değiştir.
- [x] Excel (`.xlsx`) ve CSV dışa aktarmalarında `=`, `+`, `-`, `@` ile başlayan hücreleri Formula Injection'a karşı sanitize et.
- [x] Tesseract OCR ve sistem çağrılarında `subprocess` / `shell=True` kullanımını kontrol et ve yasakla.

### 5. Fiş OCR Dosya Yükleme Güvenliği
- [x] Yüklenen dosyaları uzantıya göre değil, gerçek içerik (magic bytes + Pillow doğrulaması) ile kontrol et (yalnızca gerçek PNG/JPG/JPEG/WEBP kabul et).
- [x] Sunucu tarafında katı 5 MB dosya boyutu sınırı uygula.
- [x] Path Traversal (`../../`) koruması için kullanıcı dosya adını yoksayıp `UUID` tabanlı güvenli dosya adı üret.
- [x] Decompression Bomb koruması için `Image.MAX_IMAGE_PIXELS` sınırını tanımla ve görsellerdeki EXIF/metadata bilgilerini temizleyerek işle.

### 6. Ağ, CORS ve HTTP Güvenlik Başlıkları
- [x] FastAPI'ye Security Headers Middleware ekle (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`).
- [x] Mevcut CDN'leri (Chart.js, Lucide, Google Fonts) bozmayacak şekilde sıkı bir `Content-Security-Policy (CSP)` başlığı ekle.
- [x] CORS ayarlarında `allow_origins=["*"]` varsa kaldır, izin verilen origin'leri `.env` üzerinden yönet; Max Request Body Size sınırı ekle.

### 7. Gizli Bilgiler, Hata Yönetimi ve Log Güvenliği
- [x] Kod tabanında hardcoded şifre, API anahtarı, DB URL veya secret taraması yap; `.env` dosyasının `.gitignore` içinde olduğunu doğrula.
- [x] Global Exception Handler ekle: `500` hatalarında traceback, SQL sorgusu veya dosya yolu sızdırma; genel Türkçe hata mesajı dön, detayı yalnızca sunucu loguna yaz.
- [x] Loglarda parola, JWT token ve hassas verileri maskele.

### 8. Otomatik Güvenlik Testleri ve Kapanış
- [x] `tests/test_security.py` dosyasında kapsamlı güvenlik testlerini (401, IDOR, Rate Limit 429, SQLi/XSS, sahte dosya/boyut reddi, HTTP güvenlik başlıkları) yaz ve çalıştır.
- [x] Tüm testler geçtikten sonra `roadmap/faz-11.md` ve `PROJE_YOL_HARITASI.md` içindeki `[ ]` kutucuklarını `[x]` olarak güncelle.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Savunmada derinlik (Defense in Depth): kimlik doğrulama, tenant izolasyonu, girdi doğrulama, çıktı kodlama, güvenli dosya işleme ve sıkı HTTP başlıkları birlikte uygulanır.
- **Performans:** Rate limiter ve security middleware bellek içi hafif yapılarla asenkron akışı yavaşlatmadan çalışır.
- **UX & Tasarım:** Güvenlik reddi (429, 422, 413, 500) durumlarında teknik detay sızdırılmadan esnaf dostu net Türkçe mesajlar dönülür.

## Tamamlanma Kriteri (Test)
- [x] `tests/test_security.py` ve mevcut tüm `pytest` test paketi hatasız ve eksiksiz geçer.
- [x] Tüm korumalı uçlar tokensız erişimde `401`, çapraz işletme erişiminde `403`/`404`, rate limit aşımında `429` döner.
- [x] Tüm HTTP yanıtlarında güvenlik başlıkları (`X-Frame-Options`, `X-Content-Type-Options`, `CSP` vb.) doğrulanır.
