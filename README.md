# ESNAF AI — Yapay Zekâ Destekli Akıllı İşletme Yönetim ve Karar Destek Platformu

**ESNAF AI**, küçük ve orta ölçekli işletmelerin (KOBİ / esnaf) stok, satış, müşteri, finans, fiş OCR, makine öğrenmesi tahminleri ve raporlama süreçlerini tek bir koyu mod web platformunda birleştiren karar destek sistemidir.

## Temel Özellikler

- **Çoklu İşletme İzolasyonu & RBAC:** `business_id` bazlı tam veri izolasyonu, `bcrypt` parola hashleme, süreli JWT kimlik doğrulama ve İşletme Sahibi (`owner`) / Personel (`staff`) rol ayrımı.
- **Ürün & Akıllı Stok Takibi:** Kategori, barkod/SKU, kritik stok eşiği uyarıları, stok hareket kayıtları ve hareketsiz ürün tespiti.
- **Hızlı Satış (POS) & Müşteri Yönetimi:** Transaction güvenli stok düşümü, ödeme yöntemleri, müşteri profilleri ve alışveriş geçmişi.
- **Finans & Nakit Akışı:** Gelir-gider takibi, ürün bazlı kâr marjı analizi, dönem karşılaştırmaları ve olağan dışı harcama anomalisi tespiti.
- **OCR Destekli Fiş Okuma:** `Pillow` görüntü ön işleme + `Tesseract OCR` ile fiş/fatura görsellerinden otomatik tutar, tarih ve işletme adı çıkarma ve tek tıkla gider kaydına dönüştürme.
- **Makine Öğrenmesi Modülleri:**
  - Günlük, haftalık ve aylık **Satış Tahmini** (Ridge Regression + `joblib` model önbellekleme + istatistiksel fallback) ve **Akıllı Stok Sipariş Önerileri**.
  - **RFM & K-Means Müşteri Segmentasyonu**, **Churn Riski** skorlaması ve **Akıllı Fiyatlandırma** senaryo simülasyonu.
- **Doğal Dil AI İşletme Asistanı:** Türkçe doğal dil sorularını analiz ederek yalnızca oturum açan işletmenin verileri üzerinden yanıt üretir.
- **Akıllı Yönetim Paneli & Bildirim Merkezi:** KPI kartları, `Chart.js 4.4.7` interaktif grafikleri ve önceliklendirilmiş bildirim merkezi.
- **PDF & Excel Raporlama:** `ReportLab 4.2.5` ile Türkçe karakter destekli PDF performans raporu (`/api/reports/pdf`) ve `openpyxl 3.1.5` ile çok sayfalı Excel (`.xlsx`) dışa aktarma (`/api/reports/excel`).

## Kurulum ve Çalıştırma

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Tarayıcıdan `http://127.0.0.1:8000` adresini açarak işletme kaydı oluşturabilir veya giriş yapabilirsiniz.

## Testleri Çalıştırma

```powershell
.\venv\Scripts\python.exe -m pytest -v
```

## Geliştirici

**Hüseyin Ahmet Altun** — Bartın Üniversitesi, Bartın MYO, Elektronik ve Otomasyon Bölümü, Yapay Zekâ Operatörlüğü (`YZP203`)
