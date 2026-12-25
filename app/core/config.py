"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Centralized application settings backed by .env variables."""

    _WEAK_SECRET_PLACEHOLDERS = {
        "esnaf-ai-local-dev-only-secret-key",
        "buraya-guclu-ve-rastgele-bir-gizli-anahtar-yazin",
        "secret",
        "changeme",
    }

    def __init__(self) -> None:
        self.APP_NAME: str = os.getenv("APP_NAME", "ESNAF AI")
        self.APP_ENV: str = os.getenv("APP_ENV", "development").strip().lower()
        self.is_production: bool = self.APP_ENV in ("production", "prod")
        debug_default = "False" if self.is_production else "True"
        self.DEBUG: bool = (
            os.getenv("DEBUG", debug_default).strip().lower() in ("true", "1", "yes")
            and not self.is_production
        )
        self.DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
        if not self.DATABASE_URL:
            if self.is_production:
                raise RuntimeError(
                    "DATABASE_URL ortam değişkeni üretim ortamında zorunludur."
                )
            self.DATABASE_URL = "sqlite:///./esnaf_ai_local.db"
        # JWT secret: prefer JWT_SECRET_KEY, fallback to SECRET_KEY from .env
        self.SECRET_KEY: str = (
            os.getenv("JWT_SECRET_KEY", "").strip()
            or os.getenv("SECRET_KEY", "").strip()
        )
        if not self.SECRET_KEY:
            if self.is_production:
                raise RuntimeError(
                    "JWT_SECRET_KEY veya SECRET_KEY ortam değişkeni üretim ortamında zorunludur."
                )
            self.SECRET_KEY = "esnaf-ai-local-dev-only-secret-key"
        elif self.is_production and (
            self.SECRET_KEY in self._WEAK_SECRET_PLACEHOLDERS
            or len(self.SECRET_KEY) < 32
        ):
            raise RuntimeError(
                "Üretim ortamında SECRET_KEY en az 32 karakterli güçlü ve benzersiz bir değer olmalıdır."
            )
        # Lock JWT algorithm to HS256 to prevent algorithm-confusion / 'none' attacks
        self.ALGORITHM: str = "HS256"
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
        )
        raw_origins = os.getenv(
            "ALLOWED_ORIGINS",
            "http://127.0.0.1:8000,http://localhost:8000",
        )
        self.ALLOWED_ORIGINS: list[str] = [
            origin.strip()
            for origin in raw_origins.split(",")
            if origin.strip() and origin.strip() != "*"
        ]
        raw_proxies = os.getenv("TRUSTED_PROXIES", "")
        self.TRUSTED_PROXIES: set[str] = {
            proxy.strip() for proxy in raw_proxies.split(",") if proxy.strip()
        }
        self.MAX_REQUEST_BODY_BYTES: int = int(
            os.getenv("MAX_REQUEST_BODY_BYTES", str(6 * 1024 * 1024))
        )
        self.UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "uploads")
        self.MAX_RECEIPT_SIZE_BYTES: int = int(
            os.getenv("MAX_RECEIPT_SIZE_BYTES", str(5 * 1024 * 1024))
        )
        self.TESSERACT_CMD: str = os.getenv("TESSERACT_CMD", "")
        self.MODELS_DIR: str = os.getenv("MODELS_DIR", "models")


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()


settings = get_settings()
