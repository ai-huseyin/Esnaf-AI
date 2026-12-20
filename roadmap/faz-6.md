# Faz 6: Makine Öğrenmesi — Satış Tahmini ve Stok Sipariş Önerileri

## Amaç
Geçmiş satış verilerinden günlük/haftalık/aylık satış tahmini üretmek, trendleri analiz etmek ve ürün bazlı akıllı stok sipariş önerileri sunmak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- Pandas `2.2.3`, NumPy `2.1.3`
- Scikit-learn `1.6.0`, Joblib `1.4.2`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] `business_id` bazlı geçmiş satış verilerini Pandas/NumPy ile temizleyip zaman serisi özelliklerine (gün, hafta, ay) dönüştür.
- [x] Scikit-learn `1.6.0` ile günlük/haftalık/aylık Satış Tahmini regresyon modelini eğit.
- [x] Mevsimsel değişimleri ve satış artış/düşüş eğilimlerini (trend) hesaplayan servisi yaz.
- [x] Günlük ortalama satış hızı üzerinden ürün tükenme günü ve Akıllı Sipariş Önerisi hesapla.
- [x] Eğitilen modelleri `models/{business_id}_sales.joblib` olarak kaydet ve MAE/RMSE metriklerini logla.
- [x] Yetersiz geçmiş veri durumunda çökmeyen güvenli istatistiksel yedek (fallback) yanıtını ekle.
- [x] `/api/ml/sales-forecast` ve `/api/ml/reorder-suggestions` uçlarını ve arayüz kartlarını oluştur.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Her işletmenin modeli ve eğitim verisi kendi `business_id` alanı içinde izole tutulur.
- **Performans:** Modeller her istekte eğitilmez; `.joblib` dosyalarından önbellekli servis edilir.
- **UX & Tasarım:** Yetersiz veri durumunda teknik hata yerine yönlendirici Türkçe bilgi mesajı gösterilir.
- **Ön Yüz Kalitesi:** Sipariş önerileri aciliyet derecesine göre sarı/kırmızı rozetlerle kartlarda sunulur.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile model eğitimi, `.joblib` önbellek okuma ve yetersiz veri fallback testleri geçer.
- [x] Tahmin ve sipariş önerisi uçları makul değerler ve MAE/RMSE metrikleriyle yanıt döner.
- [x] Modellerin farklı `business_id` değerleri arasında karışmadığı doğrulanır.
