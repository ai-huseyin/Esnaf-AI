# Faz 7: Makine Öğrenmesi — Müşteri Analizi (K-Means & Churn) ve Fiyatlandırma

## Amaç
Müşterileri RFM (sıklık, harcama, güncellik) metrikleriyle segmentlere ayırmak, kayıp (churn) riskini skorlamak ve akıllı fiyatlandırma simülasyonu sunmak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- Pandas `2.2.3`, NumPy `2.1.3`
- Scikit-learn `1.6.0`, Joblib `1.4.2`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] Müşteri bazlı RFM (Recency, Frequency, Monetary) veri hazırlama fonksiyonunu yaz.
- [x] K-Means Kümeleme (`Scikit-learn`) ile müşterileri Sadık, Potansiyel ve Riskli segmentlerine ayır.
- [x] Uzun süredir alışveriş yapmayan müşteriler için Churn Riski skorlama modelini geliştir.
- [x] Riskli müşteriler için otomatik geri kazanım aksiyon önerileri (kampanya/indirim mesajı) üret.
- [x] Maliyet, satış hacmi ve talep esnekliğine dayalı Akıllı Fiyatlandırma simülasyon ucunu yaz.
- [x] Segmentasyon ve churn modellerini `joblib` ile önbellekle; az müşteri verisi için fallback ekle.
- [x] `/api/ml/customer-segments`, `/api/ml/churn-risk` ve `/api/ml/price-simulation` ekran kartlarını tasarla.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Fiyat simülasyonu ve müşteri analizi yalnızca yetkili işletme (`business_id`) verisiyle çalışır.
- **Performans:** RFM hesaplamaları Pandas ile vektörel yapılır; K-Means modeli `.joblib` ile önbelleklenir.
- **UX & Tasarım:** Sadık (yeşil), Potansiyel (sarı) ve Churn Riskli (kırmızı) müşteri rozetleri net ayrışır.
- **Ön Yüz Kalitesi:** Fiyat simülasyonu kaydırıcı/input alanı anlık kâr önizlemesiyle responsive çalışır.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile K-Means segmentasyonu, churn skoru aralığı (0-1) ve fiyat simülasyonu testleri geçer.
- [x] Arayüzde fiyat değişim yüzdesi girildiğinde tahmini satış ve kâr değişimi anlık hesaplanır.
- [x] Yetersiz müşteri sayısında güvenli fallback yanıtı döndüğü doğrulanır.
