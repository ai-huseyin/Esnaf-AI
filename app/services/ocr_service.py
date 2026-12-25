"""Image validation, Pillow preprocessing, pytesseract OCR, and receipt field parsing."""

import io
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytesseract
from fastapi import HTTPException, status
from PIL import Image, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError
from pytesseract import TesseractError, TesseractNotFoundError

from app.core.config import settings

# Decompression Bomb protection (max 25 megapixels)
Image.MAX_IMAGE_PIXELS = 25_000_000

ALLOWED_EXTENSIONS: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}

ALLOWED_PIL_FORMATS: set[str] = {"JPEG", "PNG", "WEBP"}
_FORMAT_TO_EXT_MIME: dict[str, tuple[str, str]] = {
    "JPEG": (".jpg", "image/jpeg"),
    "PNG": (".png", "image/png"),
    "WEBP": (".webp", "image/webp"),
}

_SKIP_MERCHANT_KEYWORDS = (
    "FİŞ",
    "FIS",
    "FATURA",
    "E-ARŞİV",
    "E-ARSIV",
    "TARİH",
    "TARIH",
    "SAAT",
    "VERGİ",
    "VERGI",
    "V.D.",
    "TCKN",
    "VKN",
    "MERSİS",
    "MERSIS",
    "TEŞEKKÜR",
    "TESEKKUR",
    "HOŞGELDİNİZ",
    "HOSGELDINIZ",
    "TOPLAM",
    "KDV",
)

_TOTAL_LINE_KEYWORDS = (
    "GENEL TOPLAM",
    "ÖDENECEK TUTAR",
    "ODENECEK TUTAR",
    "ÖDENECEK",
    "ODENECEK",
    "TOPLAM TUTAR",
    "TOPLAM",
    "TUTAR",
    "GRAND TOTAL",
    "TOTAL",
    "AMOUNT DUE",
)

_DATE_PATTERNS = (
    # DD.MM.YYYY or DD/MM/YYYY or DD-MM-YYYY
    re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b"),
    # YYYY-MM-DD or YYYY.MM.DD or YYYY/MM/DD
    re.compile(r"\b(\d{4})[./-](\d{1,2})[./-](\d{1,2})\b"),
    # DD.MM.YY or DD/MM/YY
    re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{2})\b"),
)

_AMOUNT_PATTERN = re.compile(
    r"(?:₺|TL|TRY|\*)?\s*(\d{1,3}(?:[.\s]\d{3})*[.,]\d{2}|\d+[.,]\d{2})\s*(?:₺|TL|TRY)?",
    re.IGNORECASE,
)


@dataclass
class OcrExtractionResult:
    """Structured output from OCR and regex parsing."""

    raw_text: str
    merchant_name: str | None
    receipt_date: datetime | None
    total_amount: Decimal | None
    warning: str | None = None
    needs_manual_review: bool = False


def get_upload_root() -> Path:
    """Return resolved upload root directory."""
    root = Path(settings.UPLOAD_DIR)
    if not root.is_absolute():
        base_dir = Path(__file__).resolve().parent.parent.parent
        root = base_dir / root
    return root.resolve()


def _detect_magic_format(content: bytes) -> str | None:
    """Inspect magic bytes to determine real image format (JPEG, PNG, WEBP)."""
    if content.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "WEBP"
    return None


def strip_image_metadata(content: bytes, target_format: str) -> bytes:
    """Re-encode image without EXIF or embedded metadata while preserving orientation."""
    with Image.open(io.BytesIO(content)) as img:
        img = ImageOps.exif_transpose(img)
        if target_format == "JPEG" and img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        output = io.BytesIO()
        save_kwargs: dict[str, object] = {}
        if target_format == "JPEG":
            save_kwargs["quality"] = 92
        elif target_format == "WEBP":
            save_kwargs["quality"] = 90
        img.save(output, format=target_format, **save_kwargs)
        return output.getvalue()


def validate_receipt_upload(
    filename: str | None,
    content: bytes,
) -> tuple[str, str]:
    """Validate magic bytes, file size (max 5 MB), and Pillow image integrity.

    Returns (canonical_extension, canonical_mime_type) derived from real content.
    """
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dosya adı bulunamadı.",
        )

    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Desteklenmeyen dosya formatı. Yalnızca JPG, JPEG, PNG ve WEBP dosyaları yüklenebilir.",
        )

    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Yüklenen dosya boş.",
        )

    max_bytes = settings.MAX_RECEIPT_SIZE_BYTES
    if len(content) > max_bytes:
        max_mb = max_bytes / (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Dosya boyutu çok büyük. Maksimum {max_mb:.0f} MB yüklenebilir.",
        )

    magic_format = _detect_magic_format(content)
    if magic_format not in ALLOWED_PIL_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dosya içeriği geçerli bir JPG, PNG veya WEBP görseli değil.",
        )

    try:
        with Image.open(io.BytesIO(content)) as img:
            img_format = (img.format or "").upper()
            img.verify()
    except Image.DecompressionBombError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Görsel çözünürlüğü güvenlik sınırını aşıyor.",
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz veya bozuk görsel dosyası. Lütfen geçerli bir fiş fotoğrafı yükleyin.",
        ) from exc

    if img_format not in ALLOWED_PIL_FORMATS or img_format != magic_format:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Görsel içeriği desteklenen formatlarla (JPG, PNG, WEBP) eşleşmiyor.",
        )

    return _FORMAT_TO_EXT_MIME[img_format]


def save_receipt_file(business_id: int, ext: str, content: bytes) -> tuple[str, Path]:
    """Save receipt bytes under uploads/{business_id}/{uuid}{ext} safely."""
    upload_root = get_upload_root()
    business_dir = (upload_root / str(business_id)).resolve()
    if upload_root not in business_dir.parents and business_dir != upload_root:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz yükleme dizini.",
        )
    business_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"{uuid.uuid4().hex}{ext}"
    target_path = (business_dir / stored_filename).resolve()
    if business_dir not in target_path.parents:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Geçersiz dosya yolu.",
        )

    target_path.write_bytes(content)
    return stored_filename, target_path


def preprocess_receipt_image(content: bytes) -> Image.Image:
    """Preprocess image with Pillow 11: EXIF transpose, grayscale, contrast, noise reduction."""
    with Image.open(io.BytesIO(content)) as img:
        img = ImageOps.exif_transpose(img)
        if img.width < 900:
            scale = min(2.0, 900 / max(img.width, 1))
            new_size = (int(img.width * scale), int(img.height * scale))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        gray = img.convert("L")
        gray = ImageOps.autocontrast(gray, cutoff=1)
        contrasted = ImageEnhance.Contrast(gray).enhance(1.6)
        denoised = contrasted.filter(ImageFilter.MedianFilter(size=3))
        return denoised


def _parse_number_token(token: str) -> Decimal | None:
    """Parse Turkish or English formatted currency number into Decimal."""
    cleaned = token.replace(" ", "").strip()
    if not cleaned:
        return None

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            # 1.250,50 -> 1250.50
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            # 1,250.50 -> 1250.50
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")

    try:
        val = Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None
    if val <= 0:
        return None
    return val


def parse_receipt_date(text: str) -> datetime | None:
    """Extract the most plausible receipt date from OCR text."""
    for idx, pattern in enumerate(_DATE_PATTERNS):
        for match in pattern.finditer(text):
            g1, g2, g3 = match.groups()
            try:
                if idx == 1:
                    year, month, day = int(g1), int(g2), int(g3)
                elif idx == 2:
                    day, month, year = int(g1), int(g2), 2000 + int(g3)
                else:
                    day, month, year = int(g1), int(g2), int(g3)
                if 2000 <= year <= 2100:
                    return datetime(year, month, day, 12, 0, 0, tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def parse_total_amount(text: str) -> Decimal | None:
    """Extract total amount, prioritizing lines with total keywords."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    keyword_candidates: list[Decimal] = []

    for line in lines:
        upper = line.upper()
        if any(kw in upper for kw in _TOTAL_LINE_KEYWORDS):
            for match in _AMOUNT_PATTERN.finditer(line):
                val = _parse_number_token(match.group(1))
                if val is not None:
                    keyword_candidates.append(val)

    if keyword_candidates:
        return max(keyword_candidates)

    all_candidates: list[Decimal] = []
    for line in lines:
        for match in _AMOUNT_PATTERN.finditer(line):
            val = _parse_number_token(match.group(1))
            if val is not None:
                all_candidates.append(val)

    return max(all_candidates) if all_candidates else None


def parse_merchant_name(text: str) -> str | None:
    """Extract merchant/business name from top header lines."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:8]:
        cleaned = re.sub(r"\s+", " ", line).strip(" .:-_*#")
        if len(cleaned) < 3:
            continue
        upper = cleaned.upper()
        if any(kw in upper for kw in _SKIP_MERCHANT_KEYWORDS):
            continue
        if not any(ch.isalpha() for ch in cleaned):
            continue
        return cleaned[:160]
    return None


def parse_receipt_fields(raw_text: str) -> OcrExtractionResult:
    """Parse raw OCR text into structured receipt fields with fallback warnings."""
    cleaned_text = raw_text.strip()
    if not cleaned_text:
        return OcrExtractionResult(
            raw_text="",
            merchant_name=None,
            receipt_date=None,
            total_amount=None,
            warning="Görselden okunabilir metin çıkarılamadı. Lütfen fiş bilgilerini manuel olarak girin.",
            needs_manual_review=True,
        )

    merchant = parse_merchant_name(cleaned_text)
    receipt_date = parse_receipt_date(cleaned_text)
    total_amount = parse_total_amount(cleaned_text)

    missing_fields: list[str] = []
    if not merchant:
        missing_fields.append("işletme adı")
    if receipt_date is None:
        missing_fields.append("tarih")
    if total_amount is None:
        missing_fields.append("toplam tutar")

    warning: str | None = None
    needs_manual = False
    if missing_fields:
        needs_manual = True
        warning = (
            f"Bazı alanlar otomatik algılanamadı ({', '.join(missing_fields)}). "
            "Lütfen formu kontrol edip düzenleyin."
        )

    return OcrExtractionResult(
        raw_text=cleaned_text,
        merchant_name=merchant,
        receipt_date=receipt_date,
        total_amount=total_amount,
        warning=warning,
        needs_manual_review=needs_manual,
    )


def run_ocr_on_image_bytes(content: bytes) -> OcrExtractionResult:
    """Preprocess image and run pytesseract OCR (tur+eng) with safe fallback."""
    if settings.TESSERACT_CMD:
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD

    processed_image = preprocess_receipt_image(content)

    try:
        raw_text = pytesseract.image_to_string(processed_image, lang="tur+eng")
    except TesseractNotFoundError:
        return OcrExtractionResult(
            raw_text="",
            merchant_name=None,
            receipt_date=None,
            total_amount=None,
            warning="Tesseract OCR motoru sunucuda bulunamadı. Fiş görseli kaydedildi; bilgileri manuel girebilirsiniz.",
            needs_manual_review=True,
        )
    except TesseractError:
        try:
            raw_text = pytesseract.image_to_string(processed_image, lang="eng")
        except Exception:
            return OcrExtractionResult(
                raw_text="",
                merchant_name=None,
                receipt_date=None,
                total_amount=None,
                warning="Görsel OCR ile okunamadı. Lütfen fiş bilgilerini manuel olarak girin.",
                needs_manual_review=True,
            )
    except Exception:
        return OcrExtractionResult(
            raw_text="",
            merchant_name=None,
            receipt_date=None,
            total_amount=None,
            warning="Görsel işlenirken beklenmeyen bir OCR hatası oluştu. Lütfen bilgileri manuel girin.",
            needs_manual_review=True,
        )

    return parse_receipt_fields(raw_text)
