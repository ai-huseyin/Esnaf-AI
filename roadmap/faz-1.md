# Faz 1: Proje Altyapısı, MySQL Şeması ve Güvenli Kimlik Doğrulama

## Amaç
ESNAF AI projesinin klasör yapısını, veritabanı bağlantısını, çoklu işletme (`business_id`) veri izolasyonunu ve rol bazlı JWT kimlik doğrulama altyapısını kurmak.

## Kullanılacak Teknolojiler
- Python `3.11.9`, FastAPI `0.115.6`, Uvicorn `0.34.0`, Pydantic `2.10.3`
- MySQL `8.0.40`, SQLAlchemy `2.0.36`, PyMySQL `1.1.1`
- `python-jose` `3.3.0`, `passlib[bcrypt]` `1.7.4`, `python-dotenv` `1.0.1`
- HTML5 / CSS3 / JavaScript (ES6+)
- `pytest` `8.3.4`, `httpx` `0.28.1`

## Adım Adım TODO Listesi
- [x] `app/` (routers, models, schemas, services, core), `static/` ve `tests/` klasör hiyerarşisini oluştur.
- [x] `venv` kur ve `requirements.txt` paketlerini yükle; `.env.example` dosyasını hazırla.
- [x] `app/core/config.py` ve `app/core/database.py` ile MySQL `8.0.40` bağlantısını kur.
- [x] `businesses` ve `users` (`owner` / `staff` rolleri, `business_id` indeksi) ORM modellerini yaz.
- [x] `bcrypt` parola hashleme ve süreli JWT üretim/doğrulama yardımcılarını yaz.
- [x] `get_current_user` ve `business_id` izolasyon bağımlılığını (dependency) oluştur.
- [x] `/api/auth/register`, `/api/auth/login` ve `/api/auth/me` uçlarını geliştir.
- [x] Koyu mod (`:root` CSS değişkenli) Giriş ve İşletme Kayıt sayfalarını oluştur.

## Bu Fazda Öncelenen İlkeler
- **Güvenlik:** Parolalar yalnızca `bcrypt` ile hashlenir; `business_id` JWT'den okunur, `.env` gizli tutulur.
- **Performans:** `users.business_id` ve `users.email` sütunları indekslenir.
- **UX & Tasarım:** Koyu modda sade Türkçe hata mesajları, yüklenme göstergesi ve responsive form düzeni.

## Tamamlanma Kriteri (Test)
- [x] `pytest` ile kayıt, giriş, hatalı parola (401) ve başka işletme verisine erişim engeli testleri geçer.
- [x] Uvicorn ayağa kalkar, tarayıcıdan kayıt ve giriş akışı hatasız çalışır.
