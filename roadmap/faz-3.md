# Faz 3: Satış Yönetimi ve Müşteri Takip Modülü

## Amaç
Hızlı satış (sepet) işlemi sırasında stoktan atomik (transaction) düşüm yapmak ve müşteri profilleri ile alışveriş geçmişini takip etmek.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- MySQL `8.0.40`, SQLAlchemy `2.0.36`, PyMySQL `1.1.1`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] `customers`, `sales` ve `sale_items` ORM modellerini `business_id` ilişkisiyle oluştur.
- [x] `sales.business_id`, `sales.sale_date` ve `sale_items.product_id` sütunlarını indeksle.
- [x] Satış oluşturma (`/api/sales`) ucunu veritabanı transaction'ı içinde atomik olarak yaz.
- [x] Satış anında yetersiz stok, pasif ürün veya negatif adet girişlerini engelleyen doğrulama ekle.
- [x] Satış sonrası `products.stock_quantity` güncellemesi ve `stock_movements` çıkış kaydı oluştur.
- [x] Müşteri CRUD (`/api/customers`), alışveriş geçmişi ve en çok alınan ürün uçlarını yaz.
- [x] En fazla 2 tıkla erişilen Hızlı Satış (sepet) ve Müşteri Listesi arayüzlerini geliştir.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Stok düşümü tek transaction içinde yapılır; başka işletmenin ürün/müşteri ID'si reddedilir.
- **Performans:** Satış ve müşteri listeleri `limit`/`offset` ile sayfalanır, tarih indeksleri kullanılır.
- **UX & Tasarım:** Hızlı Satış ekranında anlık toplam hesaplama, toast bildirim ve sade Türkçe stok uyarısı.
- **Ön Yüz Kalitesi:** Sepet paneli koyu mod kart yapısıyla masaüstü ve mobilde en fazla 2 tıkla erişilebilir olur.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile başarılı satış + stok düşümü ve yetersiz stokta rollback (400) testleri geçer.
- [x] Arayüzde sepetten satış yapıldığında stok miktarı ve müşteri geçmişi anlık güncellenir.
- [x] Negatif adet veya pasif ürün satış denemelerinin engellendiği doğrulanır.
