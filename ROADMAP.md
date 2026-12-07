# 🗺️ ESNAF AI — Proje Yol Haritası (Roadmap)

**Proje:** ESNAF AI — Yapay Zekâ Destekli Akıllı İşletme Yönetim ve Karar Destek Platformu  
**Ders:** Yapay Zekâ ve Bulut Teknolojileri (`YZP203`)  
**Geliştirici:** Hüseyin Ahmet Altun — Bartın Üniversitesi, Bartın MYO, Yapay Zekâ Operatörlüğü

---

## 📌 Yol Haritası Çalışma Prensibi (Token Dostu Mimari)

Bu yol haritası, yapay zekâ asistanlarıyla (Cursor, Claude, Gemini, ChatGPT vb.) geliştirme yaparken **bağlam (context) şişmesini önlemek** amacıyla modüler ve token dostu olarak tasarlanmıştır:

- Her geliştirme aşaması kendi bağımsız dosyasına (`roadmap/faz-1.md` – `roadmap/faz-6.md`) bölünmüştür.
- Her faz, yapay zekâ asistanında **ayrı bir sohbet (chat)** oturumunda ve yalnızca ilgili faz dosyası bağlama verilerek yürütülür.
- Bir faz yerel ortamda hatasız ayağa kaldırılıp test edilmeden ve GitHub'a düzenli commit atılmadan sonraki faza geçilmez.

---

## 🛠️ Teknoloji Yığını ve Sabit Sürümler

Geliştirme sürecinde uyumsuzluk yaşanmaması için tüm temel teknolojilerin sürümleri aşağıdaki şekilde sabitlenmiştir:

| Katman | Teknoloji | Sabit Sürüm | Kullanım Amacı |
| :--- | :--- | :--- | :--- |
| **Programlama Dili** | Python | `3.11.9` | Ana backend, veri analizi ve ML dili |
| **Backend Framework** | FastAPI | `0.115.6` | Yüksek performanslı REST API geliştirme |
| **ASGI Sunucu** | Uvicorn | `0.34.0` | FastAPI uygulamasını yerel/bulutta çalıştırma |
| **Veri Doğrulama** | Pydantic | `2.10.3` | API istek/yanıt şema kontrolü ve girdi güvenliği |
| **Veritabanı** | MySQL | `8.0.40` | Merkezi ilişkisel veritabanı yönetimi |
| **ORM & Sürücü** | SQLAlchemy / PyMySQL | `2.0.36` / `1.1.1` | Güvenli veritabanı modelleri ve parametreli sorgular |
| **Veri İşleme** | Pandas / NumPy | `2.2.3` / `2.1.3` | Veri temizleme, dönüşüm ve sayısal hesaplamalar |
| **Makine Öğrenmesi** | Scikit-learn | `1.6.0` | Satış/stok tahmini, K-Means kümeleme, müşteri kaybı analizi |
| **Model Saklama** | Joblib | `1.4.2` | Eğitilmiş ML modellerini diske kaydetme ve hızlı yükleme |
| **OCR Motoru** | Tesseract OCR / pytesseract | `5.4.0` / `0.3.13` | Fiş ve faturalardan otomatik metin/tutar çıkarma |
| **Görüntü İşleme** | Pillow (PIL) | `11.0.0` | OCR öncesi fiş görsellerini iyileştirme |
| **Kimlik & Güvenlik** | python-jose / passlib[bcrypt] | `3.3.0` / `1.7.4` | JWT tabanlı oturum yönetimi ve güvenli parola hashleme |
| **Ortam Değişkenleri** | python-dotenv | `1.0.1` | Gizli anahtar ve DB bilgilerini `.env` üzerinden yönetme |
| **Raporlama** | openpyxl / ReportLab | `3.1.5` / `4.2.5` | Excel (`.xlsx`) ve PDF rapor çıktıları üretme |
| **Frontend** | HTML5 / CSS3 / JavaScript (ES6+) | Standart | Modüler, hızlı ve bağımlılıksız web arayüzü |
| **Veri Görselleştirme** | Chart.js | `4.4.7` | İnteraktif satış, stok ve gelir-gider grafikleri |

---

## 🛡️ Temel Geliştirme İlkeleri (Öncelik Sırası)

Tüm geliştirme fazlarında ve `.cursor/rules/esnaf-ai-rules.mdc` kural dosyasında aşağıdaki **4 temel ilke** zorunlu standart olarak uygulanır:

1. **Güvenlik (Security):**
   - İşletmeler arası kesin veri izolasyonu (`business_id` filtresi olmadan veri sorgulanmaz).
   - Parolalar yalnızca `bcrypt` ile hashlenir; oturumlar süreli JWT ile doğrulanır.
   - Tüm SQL işlemleri SQLAlchemy ORM üzerinden parametreli yürütülür; gizli anahtarlar `.env` dosyasında saklanır.
   - Rol bazlı erişim kontrolü (İşletme Sahibi / Personel) ve güvenli dosya yükleme kontrolleri uygulanır.
2. **Performans ve Hız (Performance & Speed):**
   - Veritabanında sık sorgulanan alanlarda (`business_id`, `sale_date`, `product_id`) indeksleme yapılır.
   - Liste dönen tüm API uçları sayfalanır (`limit` / `offset`).
   - ML modelleri her istekte tekrar eğitilmez; `.joblib` dosyalarından önbellekli servis edilir.
3. **Kullanıcı Deneyimi (UX):**
   - Esnafın teknik bilgiye ihtiyaç duymadan anlayabileceği sade Türkçe arayüz ve hata mesajları.
   - Her işlemde yüklenme göstergesi (spinner) ve anlık başarı/uyarı bildirimleri (toast).
   - Veri olmayan ekranlarda yönlendirici boş durum (empty state) tasarımları.
4. **Front-End Tasarım Kalitesi:**
   - Göz yormayan koyu mod (dark mode) öncelikli, modern ve sade dashboard düzeni.
   - Masaüstü, tablet ve mobil ekranlarla tam uyumlu (responsive) yerleşim.
   - Kritik stok ve finansal uyarılar için net renk hiyerarşisi (yeşil/sarı/kırmızı) ve okunaklı Chart.js grafikleri.

---

## 📋 Faz Faz Genel Yol Haritası (TODO)

### 🔹 Faz 1: Temel Kurulum, Veritabanı Şeması ve Güvenli Kimlik Doğrulama
> Detaylı görev dosyası: [`roadmap/faz-1.md`](roadmap/faz-1.md)
- [ ] Proje klasör hiyerarşisi, sanal ortam (`venv`) ve sabit sürümlü `requirements.txt` kurulumu.
- [ ] `.env` yapısı ve MySQL `8.0.40` veritabanı bağlantısının kurulması.
- [ ] `businesses`, `users` tablolarının oluşturulması ve rol bazlı yetkilendirme.
- [ ] `bcrypt` + JWT tabanlı kayıt (`/register`) ve giriş (`/login`) API uçlarının geliştirilmesi.
- [ ] Giriş/Kayıt web ekranlarının hazırlanması ve yerel test.

### 🔹 Faz 2: Ürün, Akıllı Stok Yönetimi ve Satış Kayıt Modülü
> Detaylı görev dosyası: [`roadmap/faz-2.md`](roadmap/faz-2.md)
- [ ] `products`, `stock_movements`, `sales` ve `sale_items` tablolarının tasarlanması.
- [ ] Ürün ekleme, güncelleme, silme ve sayfalı listeleme CRUD API uçları.
- [ ] Hızlı satış kaydı girildiğinde stoktan otomatik düşüm yapan güvenli işlem (transaction) yapısı.
- [ ] Kritik stok eşiği kontrolü, tükenme uyarısı ve uzun süredir satılmayan ürün tespiti.
- [ ] Stok ve Hızlı Satış yönetim ekranlarının hazırlanması.

### 🔹 Faz 3: Müşteri Yönetimi, Akıllı Finans/Muhasebe ve OCR Fiş Okuma
> Detaylı görev dosyası: [`roadmap/faz-3.md`](roadmap/faz-3.md)
- [ ] `customers`, `expenses` ve `receipts` tablolarının oluşturulması.
- [ ] Günlük gelir-gider takibi, nakit akışı özeti ve ürün bazlı maliyet/kâr analizi.
- [ ] Tesseract OCR (`pytesseract` + `Pillow`) ile yüklenen fiş/fatura görsellerinden tarih ve tutar okuma servisi.
- [ ] Müşteri alışveriş geçmişi ve en çok tercih edilen ürünlerin takibi.
- [ ] Finans, Gider ve Fiş Yükleme arayüzlerinin geliştirilmesi.

### 🔹 Faz 4: Yapay Zekâ ve Makine Öğrenmesi Modelleri
> Detaylı görev dosyası: [`roadmap/faz-4.md`](roadmap/faz-4.md)
- [ ] Geçmiş satış verileriyle günlük/haftalık/aylık **Satış Tahmini** (Regresyon / Zaman Serisi).
- [ ] Benzer alışveriş alışkanlıklarına göre **Müşteri Gruplandırma** (K-Means Kümeleme).
- [ ] **Müşteri Kaybı (Churn) Riski** analizi (Sınıflandırma) ve **Stok Sipariş Öneri** modeli.
- [ ] Maliyet ve talep değişimlerine göre **Akıllı Fiyatlandırma** senaryo simülasyonu.
- [ ] Finansal harcamalarda **Anomali Tespiti** ve eğitilmiş modellerin `.joblib` olarak kaydedilmesi.

### 🔹 Faz 5: Yapay Zekâ İşletme Asistanı ve Akıllı Yönetim Paneli
> Detaylı görev dosyası: [`roadmap/faz-5.md`](roadmap/faz-5.md)
- [ ] İşletme sahibinin doğal dilde soru sorabileceği (ör. *"Bu hafta hangi ürünlerin stoğu azalabilir?"*) **Yapay Zekâ İşletme Asistanı** servisi.
- [ ] Günlük/haftalık/aylık özet kartları (KPI) ve kritik durum bildirim merkezi.
- [ ] Chart.js `4.4.7` ile interaktif satış, gider, stok ve tahmin grafiklerinin panele entegrasyonu.
- [ ] Koyu mod destekli, sade ve responsive ana yönetim panelinin tamamlanması.

### 🔹 Faz 6: PDF/Excel Raporlama, Fonksiyonel Testler ve Optimizasyon
> Detaylı görev dosyası: [`roadmap/faz-6.md`](roadmap/faz-6.md)
- [ ] `ReportLab` ile PDF işletme özeti ve `openpyxl` ile Excel satış/stok dışa aktarma modülü.
- [ ] Tüm API uçlarında fonksiyonel testler ve uç durum (edge-case) senaryolarının doğrulanması (boş veri, hatalı OCR görseli, yetkisiz erişim, negatif stok denemesi).
- [ ] Veritabanı sorgu hızı ve arayüz yüklenme performans kontrolleri.
- [ ] Final dokümantasyon güncellemeleri ve teslim öncesi kontrol.

---

## 🔄 GitHub ve Commit Standardı

Geliştirme süreci düzenli olarak GitHub üzerinden takip edilir. Her anlamlı değişiklik ayrı commit olarak gönderilir:
- `docs:` Dokümantasyon ve yol haritası güncellemeleri
- `feat:` Yeni modül veya özellik eklemeleri
- `fix:` Hata düzeltmeleri
- `chore:` Konfigürasyon, kural dosyaları ve bağımlılık güncellemeleri
