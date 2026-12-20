# Esnaf-AI
# 🚀 ESNAF AI
### Yapay Zekâ Destekli Akıllı İşletme Yönetim ve Karar Destek Platformu

**ESNAF AI**, küçük ve orta ölçekli işletmelerin yönetim süreçlerini kolaylaştırmak, işletme verilerini analiz etmek ve geleceğe yönelik daha doğru kararlar alınmasına yardımcı olmak amacıyla geliştirilen yapay zekâ destekli bir işletme yönetim platformudur.

Geleneksel işletme yönetim sistemlerinden farklı olarak ESNAF AI, yalnızca verileri kaydetmeyi değil, bu verilerden anlamlı sonuçlar çıkarmayı, olası sorunları önceden tahmin etmeyi ve işletme sahiplerine akıllı öneriler sunmayı hedefler.

Projenin temel amacı; küçük işletmelerin de büyük işletmelerde kullanılan veri analizi ve yapay zekâ teknolojilerinden faydalanabilmesini sağlamaktır.

---

## 🎯 1. Projenin Amacı

Küçük ve orta ölçekli işletmelerde satış, stok, müşteri, personel ve finans yönetimi çoğu zaman birbirinden bağımsız yürütülmektedir.

Bu durum;
- Gereğinden fazla ürün sipariş edilmesine,
- Ürün stoklarının tükenmesine,
- Satış fırsatlarının kaçırılmasına,
- Gelir ve giderlerin yeterince analiz edilememesine,
- Müşteri alışkanlıklarının gözden kaçmasına,
- Geleceğe yönelik planlamaların zorlaşmasına

neden olabilmektedir.

ESNAF AI, bu süreçleri tek bir platformda birleştirerek işletmelerin geçmiş verilerinden öğrenen, mevcut durumlarını analiz eden ve geleceğe yönelik tahminler oluşturan bir sistem geliştirmeyi amaçlamaktadır.

## 🧠 2. Projenin Temel Özellikleri ve Modülleri

### 2.1. Akıllı Stok Yönetimi
- Ürünlerin mevcut stok durumunu takip etme.
- Kritik stok seviyelerini belirleme.
- Ürünlerin tükenme ihtimalini tahmin etme.
- Geçmiş satışlara göre sipariş önerileri oluşturma.
- Uzun süredir satılmayan ürünleri tespit etme.

### 2.2. Yapay Zekâ Destekli Satış Tahmini
- Geçmiş satış verilerini analiz etme.
- Günlük, haftalık ve aylık satış tahminleri oluşturma.
- Mevsimsel satış değişimlerini değerlendirme.
- Satışlarda artış veya düşüş eğilimlerini belirleme.
- İşletme sahibine geleceğe yönelik raporlar sunma.

### 2.3. Müşteri Davranış Analizi
- Müşteri alışveriş alışkanlıklarını inceleme.
- En çok tercih edilen ürünleri belirleme.
- Müşteri gruplarını benzer alışkanlıklarına göre sınıflandırma.
- Müşteri kaybı riskini analiz etme.
- Müşteri memnuniyetini geliştirmeye yönelik öneriler oluşturma.

### 2.4. Akıllı Finans ve Muhasebe Asistanı
- Günlük gelir ve gider takibi.
- Aylık finansal raporlama.
- Nakit akışı analizi.
- Ürün bazında gelir ve maliyet karşılaştırması.
- Finansal değişimlerin analiz edilmesi.
- Fiş ve faturalardan OCR teknolojisiyle veri çıkarılması.

### 2.5. Akıllı Fiyatlandırma Sistemi
- Ürün maliyetlerini analiz etme.
- Geçmiş satış verilerini değerlendirme.
- Talep değişimlerini inceleme.
- Farklı fiyat senaryolarının olası sonuçlarını tahmin etme.
- İşletme sahibine fiyatlandırma önerileri sunma.

### 2.6. Yapay Zekâ İşletme Asistanı
İşletme sahipleri, sistemle doğal dil kullanarak iletişim kurabilecektir.

Örnek sorular:
- Geçen ay en çok hangi ürünü sattım?
- Bu hafta hangi ürünlerin stoğu azalabilir?
- Gelir ve gider durumum nasıl?
- Satışlarım geçen aya göre nasıl değişti?
- Hangi ürünlerim uzun zamandır satılmıyor?

Yapay zekâ asistanı, işletmenin kayıtlı verilerini analiz ederek anlaşılır cevaplar ve raporlar sunmayı hedeflemektedir.

### 2.7. Akıllı Yönetim ve Raporlama Paneli
- Günlük, haftalık ve aylık işletme özeti.
- Satış ve gider grafikleri.
- Stok durum göstergeleri.
- Yapay zekâ tahmin sonuçları.
- Kritik durum bildirimleri.
- PDF ve Excel raporları.

---

## ⚙️ 3. Sistem Nasıl Çalışacak?

ESNAF AI, işletmeden alınan verileri merkezi bir veritabanında toplar ve bu verileri farklı analiz modüllerine aktarır.

Genel çalışma mantığı:

1. İşletme sahibi sisteme kayıt olur ve işletmesini oluşturur.
2. Ürün, stok, satış, gider ve müşteri bilgileri sisteme girilir.
3. Sistem verileri veritabanında düzenli şekilde saklar.
4. Yapay zekâ modelleri geçmiş ve mevcut verileri analiz eder.
5. Tahminleme algoritmaları geleceğe yönelik sonuçlar üretir.
6. Yapay zekâ asistanı analiz sonuçlarını anlaşılır bir dille sunar.
7. Yönetim panelinde raporlar, grafikler ve öneriler görüntülenir.

**Temel sistem akışı:**

Kullanıcı → Web Arayüzü → Backend API → Veritabanı → Yapay Zekâ Modelleri → Analiz ve Tahmin → Yönetim Paneli

---

## 🛠️ 4. Kullanılması Planlanan Teknolojiler

| Teknoloji | Kullanım Amacı |
|---|---|
| Python | Ana programlama dili |
| Pandas | Veri işleme ve analizi |
| NumPy | Sayısal hesaplamalar |
| Scikit-learn | Makine öğrenmesi modelleri |
| Flask / FastAPI | Backend ve API geliştirme |
| MySQL | Veritabanı yönetimi |
| HTML / CSS | Web arayüzü |
| JavaScript | Kullanıcı etkileşimleri |
| Chart.js | Grafik ve veri görselleştirme |
| OCR | Fiş ve fatura verilerini okuma |

*Teknoloji tercihleri geliştirme sürecinde ihtiyaçlara göre güncellenebilir.*

---

## 🤖 5. Yapay Zekâ ve Makine Öğrenmesi Yaklaşımı

Projede farklı problemler için farklı makine öğrenmesi yöntemlerinin kullanılması planlanmaktadır.

| Problem | Planlanan Yöntem |
|---|---|
| Satış tahmini | Regresyon ve zaman serisi analizi |
| Müşteri gruplandırma | K-Means kümeleme |
| Stok ihtiyacı tahmini | Talep tahmini modelleri |
| Müşteri kaybı analizi | Sınıflandırma |
| Finansal analiz | Veri analizi ve anomali tespiti |
| Fiş ve fatura okuma | OCR teknolojisi |

Modeller, uygun veri setleri üzerinde eğitilecek ve performansları ölçülecektir.

## 🔐 6. Güvenlik ve Veri Gizliliği

ESNAF AI geliştirilirken işletme verilerinin güvenliği temel önceliklerden biri olacaktır.

- Kullanıcı kimlik doğrulama sistemi.
- Yetkilendirme ve rol bazlı erişim.
- Güvenli parola saklama.
- Veritabanı güvenliği.
- İşletmelerin verilerinin birbirinden ayrılması.
- Kişisel verilerin korunmasına yönelik önlemler.

## 🎯 7. Projenin Hedef Kitlesi

ESNAF AI'ın öncelikli hedef kitlesi:

- Bakkallar ve marketler.
- Manavlar.
- Berberler ve kuaförler.
- Restoranlar ve kafeler.
- Küçük ve orta ölçekli mağazalar.
- Yerel işletmeler.
- Bağımsız ticari işletmeler.

Sistem, farklı sektörlerin ihtiyaçlarına göre genişletilebilecek modüler bir yapıda tasarlanacaktır.

## 🚀 8. Gelecek Geliştirme Hedefleri

Projenin ilerleyen aşamalarında aşağıdaki özelliklerin eklenmesi planlanmaktadır:

- Mobil uygulama desteği.
- Sesli komutlarla işletme yönetimi.
- Barkod okuyucu entegrasyonu.
- E-fatura ve e-arşiv entegrasyonları.
- Çok şubeli işletme yönetimi.
- Gelişmiş yapay zekâ raporlama sistemi.
- Tedarikçi ve sipariş yönetimi.
- Sektöre özel yapay zekâ modelleri.

## 📌 9. Projenin Mevcut Durumu

**Projenin 10 fazlı geliştirme yol haritası tamamlanmıştır.**

Bu GitHub deposunda FastAPI tabanlı çoklu işletme (multi-tenant) backend servisleri, SQLAlchemy ORM modelleri, Scikit-learn ML modelleri, Tesseract OCR entegrasyonu, ReportLab/openpyxl raporlama modülü, koyu mod duyarlı (responsive) web arayüzü ve `pytest` fonksiyonel/uç durum test paketi yer almaktadır.

## 👨‍💻 10. Geliştirici

**Hüseyin Ahmet Altun**

Bartın Üniversitesi  
Bartın Meslek Yüksekokulu  
Elektronik ve Otomasyon Bölümü  
Yapay Zekâ Operatörlüğü

Ders: Yapay Zekâ ve Bulut Teknolojileri  
Ders Kodu: YZP203

---

## 💡 Projenin Vizyonu

**ESNAF AI, işletmelerin yalnızca bugününü yönetmesini değil, yarınını da daha bilinçli planlamasını hedefler.**

Amacımız, yapay zekâ teknolojilerini herkes için erişilebilir hale getirerek küçük işletmelerin dijital dönüşümüne katkı sağlamaktır.

**ESNAF AI – İşletmenizi yönetin, verilerinizden öğrenin, geleceğinizi planlayın.**
