# Faz 8: Doğal Dil Destekli Yapay Zekâ İşletme Asistanı

## Amaç
Esnafın Türkçe doğal dilde sorduğu işletme sorularını anlayıp yalnızca kendi işletme verileri ve ML servisleri üzerinden anlık yanıt üreten sohbet asistanı kurmak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- SQLAlchemy `2.0.36`, Pandas `2.2.3`
- Scikit-learn `1.6.0` (niyet sınıflandırma / TF-IDF eşleştirme)
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [ ] Türkçe doğal dil sorularını analiz eden niyet (intent) ve tarih/ürün parametre çıkarım katmanını yaz.
- [ ] *"Geçen ay en çok hangi ürünü sattım?"* ve *"Hangi ürünlerim uzun zamandır satılmıyor?"* sorularını bağla.
- [ ] *"Bu hafta hangi ürünlerin stoğu azalabilir?"* sorusunu Faz 6 stok tahmin servisine bağla.
- [ ] *"Gelir ve gider durumum nasıl?"* ve *"Satışlarım geçen aya göre nasıl değişti?"* sorularını Faz 4'e bağla.
- [ ] Tüm sorguların yalnızca JWT'deki `business_id` ile çalışmasını garanti eden güvenlik filtresini ekle.
- [ ] Anlaşılamayan sorularda örnek soru önerileri sunan nazik Türkçe fallback yanıtı yaz.
- [ ] Hızlı soru butonları ve yazıyor göstergesi içeren modern koyu mod sohbet (chat) arayüzünü geliştir.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Asistan doğrudan ham SQL üretmez; yalnızca `business_id` izoleli güvenli servisleri çağırır.
- **Performans:** Sık sorulan özet sorgular hızlı SQL agregasyonlarıyla milisaniyeler içinde yanıtlanır.
- **UX & Tasarım:** Tek tıkla sorulabilen hazır soru çipleri ve sade, rakamları vurgulayan yanıt kartları.
- **Ön Yüz Kalitesi:** Koyu mod sohbet baloncukları, otomatik kaydırma ve mobil uyumlu mesaj giriş alanı.

## Tamamlanma Kriteri (Test)
- [ ] `pytest` ile 5 temel soru şablonunun doğru veri döndüğü ve `business_id` izolasyonu test edilir.
- [ ] Sohbet ekranında hızlı soru butonlarına basıldığında yüklenme animasyonu ve doğru yanıt görünür.
- [ ] Anlaşılamayan sorularda uygulamanın çökmeden örnek sorular önerdiği doğrulanır.
