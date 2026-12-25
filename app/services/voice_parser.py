"""Rule- and regex-based Turkish voice transcript parser for smart product entry."""

import re

from app.schemas.inventory import VoiceParseResponse

_UNIT_MAP: dict[str, str] = {
    "adet": "Adet",
    "tane": "Adet",
    "kg": "Kg",
    "kilo": "Kg",
    "kilogram": "Kg",
    "gram": "Gram",
    "gr": "Gram",
    "litre": "Litre",
    "lt": "Litre",
    "paket": "Paket",
    "pkt": "Paket",
    "koli": "Koli",
    "kutu": "Koli",
    "porsiyon": "Porsiyon",
    "bardak": "Bardak",
}

_COST_RE = re.compile(
    r"(?:alış\s*(?:fiyatı|maliyeti|bedeli)?|maliyet(?:i)?|geliş(?:i)?)"
    r"\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(?:tl|lira|₺)?",
    re.IGNORECASE | re.UNICODE,
)

_SALE_RE = re.compile(
    r"(?:satış\s*(?:fiyatı|bedeli)?|fiyat(?:ı)?)"
    r"\s*[:=]?\s*(\d+(?:[.,]\d+)?)\s*(?:tl|lira|₺)?",
    re.IGNORECASE | re.UNICODE,
)

_MIN_STOCK_RE = re.compile(
    r"(?:kritik\s*(?:stok|eşik|seviye)?|min(?:imum)?\s*stok|eşik)"
    r"\s*[:=]?\s*(\d+)(?:\s*(?:adet|tane|kg|kilo|kilogram|gram|gr|litre|lt|paket|pkt|koli|kutu|porsiyon|bardak))?",
    re.IGNORECASE | re.UNICODE,
)

_QTY_UNIT_RE = re.compile(
    r"\b(\d+)\s*(adet|tane|kg|kilogram|kilo|gram|gr|litre|lt|paket|pkt|koli|kutu|porsiyon|bardak)\b",
    re.IGNORECASE | re.UNICODE,
)

_LEADING_QTY_RE = re.compile(r"^\s*(\d+)\s+")

_FILLER_RE = re.compile(
    r"\b(?:ürün(?:ü)?\s*ekle|stok\s*ekle|ekle|ekleyelim|kaydet|oluştur|lütfen)\b",
    re.IGNORECASE | re.UNICODE,
)


def _to_float(raw: str) -> float:
    return round(float(raw.replace(",", ".")), 2)


def _remove_span(text: str, start: int, end: int) -> str:
    return f"{text[:start]} {text[end:]}"


def parse_voice_product_text(raw_text: str) -> VoiceParseResponse:
    """Parse a Turkish spoken/typed product command into structured fields."""
    working = raw_text.strip()
    notes: list[str] = []

    cost_price: float | None = None
    sale_price: float | None = None
    min_stock_level: int | None = None
    stock_quantity: int | None = None
    unit = "Adet"

    cost_match = _COST_RE.search(working)
    if cost_match:
        cost_price = _to_float(cost_match.group(1))
        working = _remove_span(working, cost_match.start(), cost_match.end())
        notes.append(f"Alış maliyeti: {cost_price} ₺")

    sale_match = _SALE_RE.search(working)
    if sale_match:
        sale_price = _to_float(sale_match.group(1))
        working = _remove_span(working, sale_match.start(), sale_match.end())
        notes.append(f"Satış fiyatı: {sale_price} ₺")

    min_match = _MIN_STOCK_RE.search(working)
    if min_match:
        min_stock_level = int(min_match.group(1))
        working = _remove_span(working, min_match.start(), min_match.end())
        notes.append(f"Kritik stok: {min_stock_level}")

    qty_match = _QTY_UNIT_RE.search(working)
    if qty_match:
        stock_quantity = int(qty_match.group(1))
        raw_unit = qty_match.group(2).lower()
        unit = _UNIT_MAP.get(raw_unit, "Adet")
        working = _remove_span(working, qty_match.start(), qty_match.end())
        notes.append(f"Miktar: {stock_quantity} {unit}")
    else:
        lead_match = _LEADING_QTY_RE.match(working)
        if lead_match:
            stock_quantity = int(lead_match.group(1))
            working = _remove_span(working, lead_match.start(), lead_match.end())
            notes.append(f"Miktar: {stock_quantity} {unit}")

    working = _FILLER_RE.sub(" ", working)
    working = re.sub(r"[,;:\.\!\?]+", " ", working)
    cleaned_name = re.sub(r"\s+", " ", working).strip()

    if cleaned_name:
        cleaned_name = cleaned_name[0].upper() + cleaned_name[1:]
        cleaned_name = cleaned_name[:160]
    else:
        cleaned_name = None

    return VoiceParseResponse(
        raw_text=raw_text.strip(),
        name=cleaned_name,
        stock_quantity=stock_quantity,
        unit=unit,
        cost_price=cost_price,
        sale_price=sale_price,
        min_stock_level=min_stock_level,
        notes=notes,
    )
