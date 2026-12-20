"""Application configuration loaded from environment variables."""

import os
from functools import lru_cache
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Centralized application settings backed by .env variables."""

    def __init__(self) -> None:
        self.APP_NAME: str = os.getenv("APP_NAME", "ESNAF AI")
        self.APP_ENV: str = os.getenv("APP_ENV", "development")
        self.DEBUG: bool = os.getenv("DEBUG", "True").lower() in ("true", "1", "yes")
        self.DATABASE_URL: str = os.getenv(
            "DATABASE_URL",
            "mysql+pymysql://root:root@127.0.0.1:3306/esnaf_ai",
        )
        self.SECRET_KEY: str = os.getenv("SECRET_KEY", "")
        if not self.SECRET_KEY:
            if self.APP_ENV == "production":
                raise RuntimeError("SECRET_KEY ortam değişkeni üretim ortamında zorunludur.")
            self.SECRET_KEY = "esnaf-ai-local-dev-only-secret-key"
        self.ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
        self.ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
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
