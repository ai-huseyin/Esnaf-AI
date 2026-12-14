# Faz 4: Akıllı Finans, Muhasebe ve Nakit Akışı Modülü

## Amaç
İşletmenin gelir-gider dengesini, net kârını, ürün bazlı kâr marjını takip etmek ve olağan dışı harcama artışlarını (anomali) tespit etmek.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Pydantic `2.10.3`
- MySQL `8.0.40`, SQLAlchemy `2.0.36`, PyMySQL `1.1.1`
- Pandas `2.2.3`, NumPy `2.1.3`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [ ] `expenses` (kira, fatura, tedarik, personel vb.) ve `cash_flow_logs` ORM modellerini oluştur.
- [ ] `expenses.business_id`, `expenses.expense_date` ve `cash_flow_logs.created_at` indekslerini ekle.
- [ ] Gider ekleme/listeleme (`/api/expenses`) ve nakit akışı özet (`/api/finance/summary`) uçlarını yaz.
- [ ] Günlük, haftalık ve aylık gelir-gider ile net kâr hesaplama servisini geliştir.
- [ ] Ürün bazlı birim maliyet, satış fiyatı ve kâr marjı karşılaştırma ucunu yaz.
- [ ] Önceki dönemlere göre değişim yüzdesi ve harcama anomalisi (z-skor/eşik) tespit servisini ekle.
- [ ] Finans ve Gider Takip ekranını (kâr/zarar renk hiyerarşisi ve hızlı gider formu) tasarla.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Finansal özet ve gider silme işlemleri yalnızca `owner` rolüne ve `business_id` sahibine açıktır.
- **Performans:** Dönemsel toplamlar SQL agregasyonu (`SUM`, `GROUP BY`) ile hızlıca hesaplanır.
- **UX & Tasarım:** Kâr yeşil, zarar ve harcama anomalisi kırmızı kart/rozet ile net gösterilir.
- **Ön Yüz Kalitesi:** Koyu mod finans kartları `:root` değişkenleriyle tutarlı ve responsive olarak sunulur.

## Tamamlanma Kriteri (Test)
- [ ] `pytest` ile net kâr hesabı, rol yetki kontrolü (`staff` kısıtı) ve anomali tespiti testleri geçer.
- [ ] Finans ekranında gider eklendiğinde nakit akışı ve kâr özeti doğru güncellenir.
- [ ] Ürün bazlı kâr marjı hesaplama ve dönem karşılaştırma yüzdeleri doğrulanır.
