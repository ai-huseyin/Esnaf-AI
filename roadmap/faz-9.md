# Faz 9: Akıllı Yönetim Paneli (Dashboard), Grafikler ve Bildirim Merkezi

## Amaç
Tüm işletme KPI'larını, interaktif Chart.js grafiklerini, kritik uyarı bildirimlerini ve responsive navigasyonu tek bir modern yönetim panelinde birleştirmek.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- SQLAlchemy `2.0.36`
- HTML5 / CSS3 / JavaScript (ES6+)
- Chart.js `4.4.7`
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] Toplam Satış, Net Kâr, Kritik Stok Sayısı ve Aktif Müşteri KPI'larını tek uçta (`/api/dashboard/summary`) topla.
- [x] `Chart.js 4.4.7` ile Satış & Gider karşılaştırma ve Gelecek Ay Satış Tahmini grafiklerini kur.
- [x] Kategori bazlı satış dağılımı ve K-Means Müşteri Segmentleri grafiklerini entegre et.
- [x] Kritik stok, harcama anomalisi ve churn riski uyarılarını toplayan Bildirim Merkezi (`/api/notifications`) yaz.
- [x] Tüm modüllere en fazla 2 tıkla ulaşım sağlayan responsive kenar menü (sidebar) ve üst bar (navbar) tasarla.
- [x] Veri olmayan yeni işletmeler için yönlendirici boş durum (empty state) dashboard görünümü ekle.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Dashboard ve bildirim uçları yalnızca oturum açan kullanıcının `business_id` verisini döner.
- **Performans:** KPI'lar tek toplu API isteğiyle çekilir; grafikler gereksiz yeniden çizim yapmaz.
- **UX & Tasarım:** Koyu modda uyumlu Chart.js renk paleti, mobil uyumlu çekmece menü ve net alarm renkleri.
- **Ön Yüz Kalitesi:** Kart düzeni `:root` CSS değişkenleriyle tutarlı, yatay taşmasız ve ferah görünür.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile dashboard özet ve bildirim uçlarının boş veri ve dolu veri senaryoları geçer.
- [x] Masaüstü, tablet ve mobil genişliklerde grafikler ve sidebar kırılmadan görüntülenir.
- [x] Kritik stok ve anomali uyarılarının bildirim merkezinde doğru öncelikle listelendiği doğrulanır.
