# Faz 10: PDF/Excel Raporlama, Testler ve Optimizasyon

## Amaç
Tarih aralıklı PDF ve Excel işletme raporlarını oluşturmak, uç durum (edge-case) testleriyle sistemi doğrulamak ve sorgu/arayüz performansını optimize etmek.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`
- `ReportLab` `4.2.5`, `openpyxl` `3.1.5`
- `pytest` `8.3.4`, `httpx` `0.28.1`
- HTML5 / CSS3 / JavaScript (ES6+)

## Adım Adım TODO Listesi
- [ ] `ReportLab 4.2.5` ile tarih aralıklı, KPI ve tablo özetli PDF İşletme Raporu (`/api/reports/pdf`) yaz.
- [ ] `openpyxl 3.1.5` ile ürün, stok, satış ve finans verilerini Excel (`.xlsx`) dışa aktarma ucunu yaz.
- [ ] `pytest` ile uç durum testlerini yaz: boş işletme, yetkisiz işletme erişimi (403/404), bozuk OCR görseli.
- [ ] Negatif stok/fiyat reddi ve yetersiz veriyle ML tahmin fallback senaryolarını testlerle doğrula.
- [ ] Yavaş SQL sorgularını (`EXPLAIN` / indeks kontrolü) ve frontend yüklenme hızlarını optimize et.
- [ ] Koyu mod arayüzde tüm ekranların mobil/masaüstü uyumluluğunu ve konsol hatasızlığını son kez kontrol et.
- [ ] `README.md`, `PROJE_MAKALESI.md` ve `PROJE_YOL_HARITASI.md` dosyalarını final durumuna göre güncelle.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Rapor indirme uçları `business_id` ve `owner` rol kontrolü olmadan dosya üretmez.
- **Performans:** Büyük raporlar belleği şişirmeden stream/temp yanıt olarak sunulur; indeksler doğrulanır.
- **UX & Tasarım:** Rapor indirme sırasında yüklenme göstergesi ve anlamlı dosya adı (`esnaf_rapor_YYYYMMDD.pdf`) verilir.
- **Ön Yüz Kalitesi:** Rapor indirme butonları ve tarih aralığı seçici koyu mod tasarım sistemiyle uyumludur.

## Tamamlanma Kriteri (Test)
- [ ] Tüm `pytest` test paketi (fonksiyonel + tüm uç durumlar) hatasız ve eksiksiz geçer.
- [ ] İndirilen PDF ve `.xlsx` dosyaları Türkçe karakterler bozulmadan sorunsuz açılır.
- [ ] Yetkisiz erişim (403/404) ve boş işletme senaryolarının tüm modüllerde güvenli çalıştığı doğrulanır.
