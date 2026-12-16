# Faz 2: Ürün Yönetimi ve Akıllı Stok Takip Modülü

## Amaç
İşletmelerin kategorili ürün kartlarını yönetmesini, stok hareketlerini izlemesini ve kritik stok veya uzun süre satılmayan ürünleri otomatik tespit etmesini sağlamak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- MySQL `8.0.40`, SQLAlchemy `2.0.36`, PyMySQL `1.1.1`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] `categories`, `products` ve `stock_movements` ORM modellerini `business_id` ile tanımla.
- [x] `business_id`, `category_id`, `product_id` ve `created_at` sütunlarına indeks ekle.
- [x] Sayfalı (`limit`/`offset`) ve aramalı/filtreli ürün CRUD (`/api/products`) uçlarını yaz.
- [x] Silme işlemlerini veri bütünlüğü için `is_active=False` (soft delete) olarak uygula.
- [x] Kritik stok eşiği (`min_stock_level`) kontrolü ve kritik ürünleri dönen servisi yaz.
- [x] Stok giriş/çıkış hareket kaydı (`/api/stock/movements`) ve hareketsiz ürün raporunu geliştir.
- [x] Ürün ve Stok Yönetim ekranını (arama, kategori filtresi, yeşil/sarı/kırmızı stok rozetleri) tasarla.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Tüm sorgular `business_id` ile filtrelenir; negatif fiyat ve negatif stok Pydantic ile engellenir.
- **Performans:** Ürün listesi sayfalı (`limit`/`offset`) döner, N+1 sorgu önlenir ve ilgili sütunlar indekslenir.
- **UX & Tasarım:** Boş ürün listesinde yönlendirici empty state; kritik stoklar kırmızı rozetle vurgulanır.
- **Ön Yüz Kalitesi:** Arama kutusunda `debounce` uygulanır, tablo ve kartlar mobilde kırılmadan görünür.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile ürün CRUD, soft delete, kritik stok listeleme ve tenant izolasyonu testleri geçer.
- [x] Arayüzde ürün ekleme, stok güncelleme ve kritik stok filtreleme sorunsuz çalışır.
- [x] Hareketsiz ürün raporu ve boş durum (empty state) görünümü doğrulanır.
