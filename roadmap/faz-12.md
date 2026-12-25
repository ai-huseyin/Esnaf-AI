# Faz 12: Akıllı Ürün Giriş Otomasyonu (Canlı Barkod Okuyucu & Sesli AI Stok Ekleme)

## Amaç
Ürün ve stok giriş süreçlerini hızlandırmak için mevcut güvenlik standartlarını (Faz 11) koruyarak `/products` sayfasındaki `Failed to fetch` / güvenlik başlığı uyumsuzluklarını gidermek, canlı kamera ile barkod tarama (`html5-qrcode` + sunucu tarafı `OpenFoodFacts` proxy) ve Türkçe sesli komutlarla akıllı ürün ekleme (`Web Speech API` + kural/regex tabanlı doğal dil ayrıştırıcı) özelliklerini sisteme kazandırmak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Starlette Middleware
- `Pydantic` `2.10.3`, `SQLAlchemy` `2.0.36`, `httpx` `0.28.1`
- `html5-qrcode` (CDN), `Web Speech API` (`SpeechRecognition` / `webkitSpeechRecognition`, `tr-TR`)
- `pytest` `8.3.4`

## Adım Adım TODO Listesi

### 1. Yol Haritası ve Belgelendirme
- [x] `roadmap/faz-12.md` dosyasını diğer fazlarla aynı formatta (Amaç, Teknolojiler, `[ ]` TODO Listesi, Öncelenen İlkeler, Tamamlanma Kriteri) oluştur.
- [x] `PROJE_YOL_HARITASI.md` dosyasına Faz 12 bölümünü ve `roadmap/faz-12.md` bağlantısını ekle.

### 2. Acil Düzeltme (`Failed to fetch`) ve Güvenlik Başlığı Güncellemesi
- [x] `/products` sayfasındaki `Failed to fetch` ve profil "Yükleniyor..." sorununu gider: CORS (`allow_origins`) ve CSP (`connect-src`) ayarlarının hem `http://127.0.0.1:8000` hem `http://localhost:8000` isteklerine izin verdiğini, frontend `fetch` yollarının göreceli (`/api/...`) olduğunu doğrula.
- [x] Faz 11 Security Headers Middleware içindeki `Permissions-Policy` başlığını `camera=(self), microphone=(self), geolocation=()` olarak güncelle (kamera ve mikrofon yalnızca kendi origin'imizden çalışabilsin).
- [x] CSP (`script-src`) başlığını `html5-qrcode` CDN'ini (ör. `unpkg.com` veya `cdn.jsdelivr.net`) engellemeyecek şekilde güvenli olarak güncelle.
- [x] Ürün ekleme formundaki "Birim" alanını serbest metin yerine seçilebilir liste (`Adet`, `Kg`, `Gram`, `Litre`, `Paket`, `Koli`, `Porsiyon`, `Bardak`) yap.

### 3. Canlı Kamera Barkod Okuyucu + Otomatik Ürün Bilgisi (Backend Proxy)
- [x] Backend'de `GET /api/products/barcode-lookup/{barcode}` ucunu ekle (`Depends(get_current_user)` zorunlu, barkod format doğrulamalı ve rate-limitli):
  - Önce işletmenin kendi veritabanında bu barkod kayıtlı mı kontrol et (kayıtlıysa mevcut ürün bilgisini ve stoğunu döndür, "Stok Artır" kolaylığı sağla).
  - Kayıtlı değilse sunucu tarafından `OpenFoodFacts` API'sine (`https://world.openfoodfacts.org/api/v2/product/{barcode}.json`) kısa timeout'lu (5 sn) güvenli istek atıp ürün adı, marka, kategori ve miktar bilgisini sade Türkçe JSON olarak döndür (bulunamazsa veya internet yoksa hata patlatmadan `found: false` dön).
- [x] `Ürünler & Stok` sayfasına **"Kamerayla Barkod Tara"** butonu ve koyu modlu tarama modalı ekle (`html5-qrcode` kullanarak):
  - Kamera açılıp barkod okunduğunda kısa onay sesi/bildirimi ver, kamerayı güvenli şekilde kapat, `/api/products/barcode-lookup/{barcode}` sonucunu otomatik olarak "Yeni Ürün Ekle" formuna (Ad, Barkod, Kategori, Birim) doldur; kullanıcı sadece alış/satış fiyatı ve stok girip kaydetsin.
  - Kamera izni reddedilirse veya cihazda kamera yoksa kullanıcıya anlaşılır Türkçe uyarı göster.

### 4. Sesli AI ile Ürün Ekleme (Web Speech API + Akıllı Ayrıştırıcı)
- [x] Backend'de `POST /api/products/parse-voice` ucunu ekle (`Depends(get_current_user)` zorunlu):
  - Örnek Türkçe cümleleri ayrıştıran kural/regex tabanlı akıllı parser yaz: *"30 adet Ülker çikolatalı gofret ekle, alış 8 lira, satış 12 lira, kritik stok 10"* veya *"15 tane Sütaş süt alış 25 satış 35"*.
  - Ürün adı, başlangıç stoğu, birim, alış maliyeti, satış fiyatı ve kritik stok eşiğini yapılandırılmış JSON olarak döndür.
- [x] `Ürünler & Stok` sayfasına **"Sesle Ürün Ekle"** mikrofon butonu ekle:
  - Tarayıcının yerleşik Türkçe ses tanıma API'sini (`SpeechRecognition` / `webkitSpeechRecognition`, `lang = 'tr-TR'`) kullan; dinlerken kırmızı nabız animasyonu ve canlı konuşma metni göster.
  - Konuşma bitince metni `/api/products/parse-voice` ucuna gönder, dönen verileri "Yeni Ürün Ekle" formuna otomatik doldurup kullanıcı onayına sun (kullanıcı kontrol edip tek tıkla kaydetsin).
  - Tarayıcı `Web Speech API` desteklemiyorsa (ör. bazı masaüstü tarayıcılar) aynı kutudan metin yazıp "Metinden Doldur" diyebileceği yedek mod (fallback) sun.

### 5. Test ve Kapanış
- [x] `tests/` altında barkod lookup (geçerli/bulunamayan/geçersiz barkod + yetkisiz `401`) ve sesli metin ayrıştırıcı (`parse-voice`) için birim testleri yazıp çalıştır.
- [x] Tüm testler geçince `roadmap/faz-12.md` ve `PROJE_YOL_HARITASI.md` içindeki Faz 12 `[ ]` kutucuklarını `[x]` yap.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Kamera ve mikrofon izinleri yalnızca `self` origin'e açılır; barkod lookup ve sesli ayrıştırma uçları JWT kimlik doğrulaması, `business_id` izolasyonu, girdi doğrulama ve rate limiting ile korunur.
- **Performans:** Harici `OpenFoodFacts` istekleri asenkron ve 5 saniye timeout'lu çalışır; yerel veritabanı araması önceliklendirilerek gereksiz dış ağ çağrısı önlenir.
- **UX & Tasarım:** Koyu mod uyumlu kamera tarama ve sesli dinleme modalları, anlık sesli/görsel geri bildirimler ve Web Speech API olmayan tarayıcılar için metin yedek modu sunulur.

## Tamamlanma Kriteri (Test)
- [x] `GET /api/products/barcode-lookup/{barcode}` ucu yerel eşleşme, OpenFoodFacts proxy, bulunamayan ürün (`found: false`), geçersiz barkod (`422`) ve yetkisiz erişim (`401`) senaryolarında doğrulanır.
- [x] `POST /api/products/parse-voice` ucu çeşitli Türkçe ürün cümlelerini doğru alanlara ayrıştırır ve yetkisiz erişimde `401` döner.
- [x] Tüm `pytest` test paketi hatasız geçer.
