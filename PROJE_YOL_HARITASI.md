# 🗺️ ESNAF AI — Yapay Zekâ Destekli Akıllı İşletme Yönetimi Geliştirme Yol Haritası (Roadmap & TODO)

**Proje:** ESNAF AI — Yapay Zekâ Destekli Akıllı İşletme Yönetim ve Karar Destek Platformu  
**Ders:** Yapay Zekâ ve Bulut Teknolojileri (`YZP203`)  
**Geliştirici:** Hüseyin Ahmet Altun — Bartın Üniversitesi, Bartın MYO, Elektronik ve Otomasyon Bölümü, Yapay Zekâ Operatörlüğü  

---

## 📌 Yol Haritası Çalışma Prensibi (Token Dostu Modüler Mimari)

Bu yol haritası, yapay zekâ asistanlarıyla (Cursor, Claude, Gemini, ChatGPT vb.) geliştirme yaparken **bağlam (context) şişmesini önlemek** ve kod kalitesini en üst düzeyde tutmak için **11 bağımsız faza** bölünmüştür:

- Her fazın detaylı teknik görevleri kendi ayrı dosyasında (`roadmap/faz-1.md` – `roadmap/faz-11.md`) tutulur.
- Her faz, yapay zekâ asistanında **ayrı bir sohbet (chat)** oturumunda, yalnızca ilgili faz dosyası ve kural dosyası verilerek yürütülür.
- Bir faz yerel ortamda hatasız çalıştırılıp test edilmeden ve GitHub'a düzenli commit atılmadan sonraki faza geçilmez.

---

## 🛠️ Teknoloji Yığını ve Sabit Sürümler

Geliştirme sürecinde paket çakışmalarını önlemek için kullanılacak tüm teknolojiler ve sürümleri net olarak belirlenmiştir:

| Katman | Teknoloji | Sabit Sürüm | Kullanım Amacı |
| :--- | :--- | :--- | :--- |
| **Programlama Dili** | Python | `3.11.9` | Ana backend, veri işleme ve ML dili |
| **Backend Framework** | FastAPI | `0.115.6` | Yüksek performanslı ve asenkron REST API geliştirme |
| **ASGI Sunucu** | Uvicorn | `0.34.0` | FastAPI uygulamasını yerel/bulut ortamda ayağa kaldırma |
| **Veri Doğrulama** | Pydantic | `2.10.3` | API girdi/çıktı şema kontrolü ve veri güvenliği |
| **Veritabanı** | MySQL | `8.0.40` | Merkezi ilişkisel veritabanı yönetimi |
| **ORM & Sürücü** | SQLAlchemy / PyMySQL | `2.0.36` / `1.1.1` | Güvenli veritabanı modelleri ve parametreli sorgular |
| **Veri İşleme** | Pandas / NumPy | `2.2.3` / `2.1.3` | Veri temizleme, zaman serisi hazırlığı ve sayısal analiz |
| **Makine Öğrenmesi** | Scikit-learn | `1.6.0` | Regresyon, K-Means kümeleme, sınıflandırma, anomali tespiti |
| **Model Saklama** | Joblib | `1.4.2` | Eğitilmiş ML modellerini diske kaydetme ve hızlı yükleme |
| **OCR Motoru** | Tesseract OCR / pytesseract | `5.4.0` / `0.3.13` | Fiş ve fatura görsellerinden otomatik veri çıkarma |
| **Görüntü İşleme** | Pillow (PIL) | `11.0.0` | OCR öncesi görsel ön işleme (gri tonlama, kontrast) |
| **Güvenlik & Auth** | python-jose / passlib[bcrypt] | `3.3.0` / `1.7.4` | JWT kimlik doğrulama ve bcrypt parola hashleme |
| **Ortam Yönetimi** | python-dotenv | `1.0.1` | Veritabanı şifreleri ve gizli anahtarları `.env` ile yönetme |
| **Raporlama** | openpyxl / ReportLab | `3.1.5` / `4.2.5` | Excel (`.xlsx`) ve PDF işletme raporları oluşturma |
| **Test Aracı** | pytest / httpx | `8.3.4` / `0.28.1` | Fonksiyonel API testleri ve uç durum (edge-case) doğrulama |
| **Frontend** | HTML5 / CSS3 / JavaScript (ES6+) | Standart | Hafif, modüler ve hızlı web arayüzü |
| **Veri Görselleştirme** | Chart.js | `4.4.7` | İnteraktif satış, stok, nakit akışı ve tahmin grafikleri |

---

## 🛡️ Temel Geliştirme İlkeleri (Öncelik Sırası)

Tüm fazlarda ve `.cursor/rules/esnaf-ai-rules.mdc` kural dosyasında aşağıdaki **4 temel ilke** zorunlu standart olarak öncelenir:

1. **Güvenlik (Security):**
   - İşletmeler arası kesin veri izolasyonu (`business_id` filtresi olmadan hiçbir tablo sorgulanmaz).
   - Parolalar düz metin tutulmaz, yalnızca `bcrypt` ile hashlenir; oturumlar süreli JWT ile korunur.
   - SQL enjeksiyonuna karşı ham string birleştirme yasaktır; yalnızca SQLAlchemy ORM / parametreli sorgu kullanılır.
   - Rol bazlı erişim kontrolü (İşletme Sahibi / Personel), dosya boyutu/uzantı doğrulaması ve `.env` gizliliği uygulanır.
2. **Performans ve Hız (Performance & Speed):**
   - Veritabanında sık filtrelenen sütunlara (`business_id`, `product_id`, `sale_date`, `created_at`) indeks eklenir.
   - Liste dönen tüm API uçları sayfalanır (`limit` / `offset`), gereksiz toplu veri çekilmez.
   - ML modelleri her istekte sıfırdan eğitilmez; `.joblib` dosyalarından önbellekli servis edilir.
   - I/O işlemleri asenkron tasarlanır, arayüzde gereksiz tekrarlı istek atılmaz.
3. **Kullanıcı Deneyimi (UX):**
   - Teknik terimlerden arındırılmış, esnafın doğrudan anlayabileceği sade Türkçe arayüz ve hata mesajları.
   - Her form gönderimi, OCR taraması ve AI sorgusunda yüklenme göstergesi (spinner/skeleton) ve anlık bildirim (toast).
   - Veri girilmemiş ekranlarda yönlendirici boş durum (empty state) tasarımları.
   - Sık kullanılan işlemlere (Hızlı Satış, Stok Güncelle, Gider Ekle) en fazla 2 tıkla erişim.
4. **Front-End Tasarım Kalitesi:**
   - Göz yormayan koyu mod (dark mode) öncelikli, karmaşadan uzak, kart tabanlı modern dashboard düzeni.
   - CSS değişkenleri (`:root`) ile tutarlı renk, tipografi ve boşluk sistemi.
   - Masaüstü, tablet ve mobil ekranlarda kırılmadan çalışan tam duyarlı (responsive) tasarım.
   - Kritik stok, zarar ve anomali durumları için net görsel renk hiyerarşisi (yeşil/sarı/kırmızı).

---

## 📋 11 Fazlı Geliştirme Yol Haritası (TODO)

### 🔹 Faz 1: Proje Altyapısı, MySQL Veritabanı Şeması ve Güvenli Kimlik Doğrulama
> Detaylı faz dosyası: [`roadmap/faz-1.md`](roadmap/faz-1.md)
- [x] Proje klasör hiyerarşisinin, sanal ortamın (`venv`) ve sabit sürümlü `requirements.txt` dosyasının oluşturulması.
- [x] `.env`, `.env.example` ve `.gitignore` yapılandırmasının tamamlanması.
- [x] MySQL `8.0.40` bağlantısının SQLAlchemy `2.0.36` ile kurulması.
- [x] `businesses` ve `users` tablolarının oluşturulması, rol bazlı erişim (Sahip / Personel) altyapısının yazılması.
- [x] `bcrypt` parola hashleme + JWT tabanlı `/api/auth/register`, `/api/auth/login` ve `/api/auth/me` uçlarının geliştirilmesi.
- [x] `business_id` bazlı çoklu işletme veri izolasyonu (multi-tenancy) ara katmanının (dependency) yazılması.
- [x] Koyu mod destekli Giriş ve İşletme Kayıt ekranlarının hazırlanıp yerel ortamda test edilmesi.

### 🔹 Faz 2: Ürün Yönetimi ve Akıllı Stok Takip Modülü
> Detaylı faz dosyası: [`roadmap/faz-2.md`](roadmap/faz-2.md)
- [x] `categories`, `products` ve `stock_movements` tablolarının ilişkisel olarak tasarlanması.
- [x] Ürün ekleme, düzenleme, silme (soft delete) ve sayfalı/filtreli listeleme CRUD API uçlarının yazılması.
- [x] Kritik stok eşiği tanımlama ve stok eşiğinin altına düşen ürünleri otomatik tespit eden servisin geliştirilmesi.
- [x] Stok giriş/çıkış hareket kayıtlarının tutulması ve uzun süredir satılmayan (hareketsiz) ürünlerin raporlanması.
- [x] Ürün ve Stok Yönetim ekranının (arama, filtreleme, kritik stok renk rozetleri) geliştirilmesi.

### 🔹 Faz 3: Satış Yönetimi ve Müşteri Takip Modülü
> Detaylı faz dosyası: [`roadmap/faz-3.md`](roadmap/faz-3.md)
- [x] `customers`, `sales` ve `sale_items` tablolarının oluşturulması ve indekslenmesi.
- [x] Hızlı satış kaydı oluşturulduğunda ilgili ürünlerin stoğundan otomatik ve güvenli (transaction) düşüm yapılması.
- [x] Yetersiz stok veya negatif adet girişlerini engelleyen doğrulama kurallarının yazılması.
- [x] Müşteri profili oluşturma, müşteri alışveriş geçmişini izleme ve en çok tercih edilen ürünlerin listelenmesi.
- [x] Hızlı Satış (sepet mantığıyla) ve Müşteri Listesi arayüzlerinin geliştirilmesi.

### 🔹 Faz 4: Akıllı Finans, Muhasebe ve Nakit Akışı Modülü
> Detaylı faz dosyası: [`roadmap/faz-4.md`](roadmap/faz-4.md)
- [ ] `expenses` ve `cash_flow_logs` tablolarının oluşturulması (kira, fatura, tedarik, personel vb. gider kategorileri).
- [ ] Günlük, haftalık ve aylık gelir-gider takibi ile net kâr / nakit akışı hesaplama servislerinin yazılması.
- [ ] Ürün bazında birim maliyet, satış fiyatı ve kâr marjı karşılaştırma API uçlarının geliştirilmesi.
- [ ] Önceki dönemlere göre finansal değişim yüzdelerinin hesaplanması ve olağan dışı harcama artışlarının (anomali) tespiti.
- [ ] Finans ve Gider Takip ekranlarının hazırlanması.

### 🔹 Faz 5: OCR Destekli Fiş ve Fatura Okuma Servisi
> Detaylı faz dosyası: [`roadmap/faz-5.md`](roadmap/faz-5.md)
- [ ] `receipts` tablosunun ve güvenli dosya yükleme dizininin (uzantı + maks. 5 MB boyut kontrolü) kurulması.
- [ ] `Pillow` ile yüklenen fiş/fatura görsellerinin ön işlenmesi (gri tonlama, kontrast artırma, gürültü azaltma).
- [ ] `pytesseract` (Tesseract OCR `5.4.0`) ile görselden metin çıkarma ve regex tabanlı tarih, işletme adı, toplam tutar ayrıştırma.
- [ ] Okunan fiş verilerinin kullanıcı onayına sunularak tek tıkla Gider (Faz 4) kaydına dönüştürülmesi.
- [ ] Sürükle-bırak destekli Fiş Yükleme ve Önizleme/Düzenleme arayüzünün geliştirilmesi.

### 🔹 Faz 6: Makine Öğrenmesi — Satış Tahmini ve Stok Sipariş Önerileri
> Detaylı faz dosyası: [`roadmap/faz-6.md`](roadmap/faz-6.md)
- [ ] Geçmiş satış verilerini Pandas/NumPy ile temizleyip model eğitimine hazırlayan veri işleme hattının (pipeline) yazılması.
- [ ] `Scikit-learn` ile günlük, haftalık ve aylık **Satış Tahmini** (Regresyon / Zaman Serisi özellikleri) modelinin eğitilmesi.
- [ ] Mevsimsel değişimler ve satış artış/düşüş eğilimlerinin (trend) analiz edilmesi.
- [ ] Ürün bazlı tükenme süresi tahmini ve **Akıllı Sipariş Öneri** hesaplama servisinin yazılması.
- [ ] Eğitilmiş modellerin `joblib` ile kaydedilmesi ve performans metriklerinin (MAE / RMSE) loglanması.

### 🔹 Faz 7: Makine Öğrenmesi — Müşteri Analizi (K-Means & Churn) ve Akıllı Fiyatlandırma
> Detaylı faz dosyası: [`roadmap/faz-7.md`](roadmap/faz-7.md)
- [ ] Müşteri alışveriş sıklığı ve harcama tutarına (RFM) göre **K-Means Kümeleme** ile müşteri segmentasyonu (Sadık, Potansiyel, Riskli vb.).
- [ ] Uzun süredir alışveriş yapmayan müşteriler için sınıflandırma tabanlı **Müşteri Kaybı (Churn) Riski** skorlaması.
- [ ] Müşteri memnuniyetini ve geri kazanımı artıracak otomatik aksiyon önerilerinin üretilmesi.
- [ ] Ürün maliyeti, geçmiş satış hacmi ve talep esnekliğine göre **Akıllı Fiyatlandırma** senaryo simülasyonu ("Fiyat %10 artarsa tahmini satış ve kâr ne olur?").
- [ ] ML analiz sonuçlarını sunan API uçlarının ve arayüz kartlarının entegrasyonu.

### 🔹 Faz 8: Doğal Dil Destekli Yapay Zekâ İşletme Asistanı
> Detaylı faz dosyası: [`roadmap/faz-8.md`](roadmap/faz-8.md)
- [ ] İşletme sahibinin Türkçe doğal dil sorularını analiz eden niyet (intent) ve parametre çıkarım katmanının yazılması.
- [ ] Desteklenen temel soru şablonlarının veritabanı ve ML servislerine bağlanması:
  - *"Geçen ay en çok hangi ürünü sattım?"*
  - *"Bu hafta hangi ürünlerin stoğu azalabilir?"*
  - *"Gelir ve gider durumum nasıl?"*
  - *"Satışlarım geçen aya göre nasıl değişti?"*
  - *"Hangi ürünlerim uzun zamandır satılmıyor?"*
- [ ] Asistanın yalnızca oturum açan işletmenin (`business_id`) verilerini sorgulamasını garanti eden güvenlik katmanı.
- [ ] Hızlı soru öneri butonları içeren modern sohbet (chat) arayüzünün geliştirilmesi.

### 🔹 Faz 9: Akıllı Yönetim Paneli (Dashboard), Grafikler ve Bildirim Merkezi
> Detaylı faz dosyası: [`roadmap/faz-9.md`](roadmap/faz-9.md)
- [ ] Günlük, haftalık ve aylık işletme özeti KPI kartlarının (Toplam Satış, Net Kâr, Kritik Stok Sayısı, Aktif Müşteri) tek API ucunda toplanması.
- [ ] `Chart.js 4.4.7` ile interaktif grafiklerin kurulması (Satış & Gider karşılaştırması, Gelecek Ay Satış Tahmini, Kategori Dağılımı, Müşteri Segmentleri).
- [ ] Kritik durum bildirim merkezinin (tükenmek üzere olan ürünler, harcama anomalileri, müşteri kaybı uyarıları) eklenmesi.
- [ ] Tüm modüller arasında hızlı geçiş sağlayan responsive kenar menü (sidebar) ve üst bar (navbar) tasarımının tamamlanması.

### 🔹 Faz 10: PDF/Excel Raporlama, Fonksiyonel & Uç Durum Testleri ve Optimizasyon
> Detaylı faz dosyası: [`roadmap/faz-10.md`](roadmap/faz-10.md)
- [x] `ReportLab 4.2.5` ile tarih aralıklı, grafik/tablo özetli **PDF İşletme Raporu** oluşturma modülü.
- [x] `openpyxl 3.1.5` ile ürün, stok, satış ve finans kayıtlarını **Excel (`.xlsx`)** olarak dışa aktarma modülü.
- [x] `pytest` ile fonksiyonel testler ve uç durum (edge-case) senaryolarının doğrulanması:
  - Hiç verisi olmayan yeni işletme (boş durum kontrolü)
  - Başka işletmenin verisine yetkisiz erişim denemesi (403/404 kontrolü)
  - Bozuk veya metinsiz OCR fiş görseli yükleme
  - Negatif stok / geçersiz fiyat girişi
  - Yetersiz veriyle ML tahmin isteği (güvenli yedek/fallback mesajı)
- [x] Yavaş SQL sorgularının ve arayüz yüklenme hızlarının kontrol edilip iyileştirilmesi.
- [x] `README.md`, `PROJE_MAKALESI.md` ve `PROJE_YOL_HARITASI.md` final güncellemeleri.

### 🔹 Faz 11: Kapsamlı Güvenlik Sertleştirme ve Siber Saldırı Koruması (Security Hardening)
> Detaylı faz dosyası: [`roadmap/faz-11.md`](roadmap/faz-11.md)
- [x] `roadmap/faz-11.md` ve `PROJE_YOL_HARITASI.md` güvenlik fazı belgelendirmesinin tamamlanması.
- [x] Parola politikası, sabit `HS256` JWT doğrulaması ve IP/kullanıcı bazlı Rate Limiting (`429`) uygulanması.
- [x] Tüm modüllerde `get_current_user` ve JWT tabanlı `business_id` izolasyonunun (IDOR/BOLA) doğrulanması.
- [x] SQLi, Frontend XSS (`escapeHtml` / `textContent`), Excel Formula Injection ve Command Injection korumalarının uygulanması.
- [x] Fiş OCR yüklemelerinde magic bytes, 5 MB boyut sınırı, UUID dosya adı, `MAX_IMAGE_PIXELS` ve EXIF temizliğinin uygulanması.
- [x] Security Headers Middleware (CSP dahil), `.env` tabanlı CORS, Max Request Body Size, global `500` hata yakalayıcı ve log maskelemenin eklenmesi.
- [x] `tests/test_security.py` ile tüm güvenlik senaryolarının test edilip doğrulanması.

### 🔹 Faz 12: Akıllı Ürün Giriş Otomasyonu (Canlı Barkod Okuyucu & Sesli AI Stok Ekleme)
> Detaylı faz dosyası: [`roadmap/faz-12.md`](roadmap/faz-12.md)
- [x] `roadmap/faz-12.md` ve `PROJE_YOL_HARITASI.md` belgelendirmesinin tamamlanması.
- [x] `/products` `Failed to fetch` düzeltmesi, `Permissions-Policy` (`camera=(self), microphone=(self)`), CSP (`script-src` / `connect-src`) ve seçilebilir birim listesi güncellemeleri.
- [x] `GET /api/products/barcode-lookup/{barcode}` (yerel DB + OpenFoodFacts proxy) ucu ve `html5-qrcode` canlı kamera barkod tarama modalının geliştirilmesi.
- [x] `POST /api/products/parse-voice` Türkçe doğal dil ayrıştırıcı ve `Web Speech API` (+ metin yedek modu) sesli ürün ekleme arayüzünün geliştirilmesi.
- [x] Barkod lookup ve sesli ayrıştırıcı birim testlerinin yazılıp tüm test paketinin doğrulanması.

---

## 🔄 GitHub ve Düzenli Commit Standardı

Tüm geliştirme süreci düzenli olarak GitHub üzerinden yürütülür. Her görev/faz tamamlandığında açıklayıcı ön eklerle commit atılır:
- `docs:` Yol haritası, faz dosyaları ve teknik dokümantasyon
- `feat:` Yeni modül, API ucu veya arayüz özelliği
- `fix:` Hata düzeltmeleri ve uç durum iyileştirmeleri
- `test:` Fonksiyonel test ve doğrulama senaryoları
- `chore:` Kural dosyaları (`.cursor/rules`), bağımlılık ve yapılandırma güncellemeleri
