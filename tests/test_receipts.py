"""Tests for Phase 5: OCR receipt scanning, validation, fallback, expense conversion, and tenant isolation."""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pytesseract import TesseractNotFoundError

from app.core.config import settings
from app.services import ocr_service


def _register_and_login(
    client: TestClient,
    email: str,
    business_name: str,
    password: str = "GucluSifre123!",
) -> tuple[str, int]:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "business_type": "Market",
            "phone": "05551112233",
            "full_name": "İşletme Sahibi",
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201, reg_res.text
    business_id = reg_res.json()["business"]["id"]

    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login_res.status_code == 200, login_res.text
    return login_res.json()["access_token"], business_id


def _make_image_bytes(fmt: str = "PNG", size: tuple[int, int] = (320, 180)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=(245, 245, 245))
    img.save(buf, format=fmt)
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _isolated_upload_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path / "uploads"))


def test_scan_valid_receipt_extracts_fields_and_serves_image(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valid receipt image is preprocessed, OCR-parsed, stored with UUID, and retrievable."""
    token, business_id = _register_and_login(
        client,
        email="ocr1@esnaf.ai",
        business_name="Anadolu Bakkal",
    )

    sample_ocr_text = (
        "ÖZCAN TOPTAN GIDA LTD. ŞTİ.\n"
        "TARİH: 15.12.2026\n"
        "SAAT: 14:22\n"
        "TOPLAM KDV: 45,00\n"
        "GENEL TOPLAM: 1.250,50 TL\n"
    )
    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: sample_ocr_text,
    )

    img_bytes = _make_image_bytes("PNG")
    res = client.post(
        "/api/receipts/scan",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": ("toptan_fis.png", img_bytes, "image/png")},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["merchant_name"] == "ÖZCAN TOPTAN GIDA LTD. ŞTİ"
    assert body["total_amount"] == 1250.50
    assert body["receipt_date"].startswith("2026-12-15")
    assert body["status"] == "scanned"
    assert body["needs_manual_review"] is False
    assert body["stored_filename"] != "toptan_fis.png"
    assert body["stored_filename"].endswith(".png")

    stored_path = Path(settings.UPLOAD_DIR) / str(business_id) / body["stored_filename"]
    assert stored_path.exists()

    img_res = client.get(
        body["image_url"],
        headers={"Authorization": f"Bearer {token}"},
    )
    assert img_res.status_code == 200
    assert img_res.headers["content-type"].startswith("image/png")


def test_reject_invalid_extension_corrupt_image_and_oversize(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Server rejects unsupported extensions, corrupt bytes, and >5MB files."""
    token, _ = _register_and_login(
        client,
        email="ocr_val@esnaf.ai",
        business_name="Doğrulama Market",
    )
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Unsupported extension
    bad_ext = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("fatura.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert bad_ext.status_code == 400

    # 2. Corrupt image bytes with valid extension
    corrupt_img = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("bozuk.jpg", b"not-an-image-bytes", "image/jpeg")},
    )
    assert corrupt_img.status_code == 400

    # 3. Exceeds 5 MB limit
    monkeypatch.setattr(settings, "MAX_RECEIPT_SIZE_BYTES", 5 * 1024 * 1024)
    oversized = b"0" * (5 * 1024 * 1024 + 1)
    too_big = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("dev_fis.png", oversized, "image/png")},
    )
    assert too_big.status_code == 413


def test_textless_image_and_missing_tesseract_fallback_to_manual_review(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Blank OCR output or missing Tesseract binary returns safe manual-edit fallback."""
    token, _ = _register_and_login(
        client,
        email="ocr_fallback@esnaf.ai",
        business_name="Fallback Kırtasiye",
    )
    headers = {"Authorization": f"Bearer {token}"}
    img_bytes = _make_image_bytes("JPEG")

    # Case A: Empty OCR text
    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: "   \n  ",
    )
    res_blank = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("bos.jpg", img_bytes, "image/jpeg")},
    )
    assert res_blank.status_code == 201, res_blank.text
    blank_body = res_blank.json()
    assert blank_body["status"] == "manual_required"
    assert blank_body["needs_manual_review"] is True
    assert blank_body["ocr_warning"]

    # Case B: Tesseract binary missing
    def _raise_not_found(*_args, **_kwargs):
        raise TesseractNotFoundError()

    monkeypatch.setattr(ocr_service.pytesseract, "image_to_string", _raise_not_found)
    res_missing = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("no_tess.jpg", img_bytes, "image/jpeg")},
    )
    assert res_missing.status_code == 201, res_missing.text
    missing_body = res_missing.json()
    assert missing_body["status"] == "manual_required"
    assert missing_body["needs_manual_review"] is True
    assert "manuel" in missing_body["ocr_warning"].lower()


def test_convert_receipt_to_expense_creates_faz4_expense_and_cashflow(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Converting a reviewed receipt creates a Faz 4 Expense and prevents double conversion."""
    token, _ = _register_and_login(
        client,
        email="ocr_exp@esnaf.ai",
        business_name="Bereket Kasap",
    )
    headers = {"Authorization": f"Bearer {token}"}

    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: "METROPOL TEDARİK\n10.12.2026\nTOPLAM: 420,00 TL",
    )

    scan_res = client.post(
        "/api/receipts/scan",
        headers=headers,
        files={"file": ("kasap_fis.webp", _make_image_bytes("WEBP"), "image/webp")},
    )
    assert scan_res.status_code == 201
    receipt_id = scan_res.json()["id"]

    convert_res = client.post(
        f"/api/receipts/{receipt_id}/to-expense",
        headers=headers,
        json={
            "merchant_name": "Metropol Tedarik A.Ş.",
            "total_amount": 435.75,
            "receipt_date": "2026-12-10T12:00:00Z",
            "category": "supplies",
            "payment_method": "card",
            "notes": "Et ve ambalaj alımı",
        },
    )
    assert convert_res.status_code == 200, convert_res.text
    conv_body = convert_res.json()
    assert conv_body["receipt"]["status"] == "converted"
    assert conv_body["receipt"]["expense_id"] == conv_body["expense"]["id"]
    assert conv_body["expense"]["title"] == "Metropol Tedarik A.Ş."
    assert conv_body["expense"]["amount"] == 435.75
    assert conv_body["expense"]["category"] == "supplies"

    # Verify expense is listed in Faz 4 /api/expenses
    exp_list = client.get("/api/expenses", headers=headers)
    assert exp_list.status_code == 200
    assert exp_list.json()["total"] == 1
    assert exp_list.json()["items"][0]["id"] == conv_body["expense"]["id"]

    # Second conversion attempt must fail cleanly
    dup_res = client.post(
        f"/api/receipts/{receipt_id}/to-expense",
        headers=headers,
        json={
            "merchant_name": "Metropol Tedarik A.Ş.",
            "total_amount": 435.75,
            "category": "supplies",
            "payment_method": "card",
        },
    )
    assert dup_res.status_code == 400


def test_cross_tenant_receipt_access_denied(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Accessing, viewing image, or converting another business's receipt returns 404."""
    token_a, _ = _register_and_login(
        client,
        email="tenant_a_ocr@esnaf.ai",
        business_name="İşletme A",
    )
    token_b, _ = _register_and_login(
        client,
        email="tenant_b_ocr@esnaf.ai",
        business_name="İşletme B",
    )

    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: "TEDARİK A\n01.12.2026\nTOPLAM: 100,00 TL",
    )

    scan_res = client.post(
        "/api/receipts/scan",
        headers={"Authorization": f"Bearer {token_a}"},
        files={"file": ("a_fis.png", _make_image_bytes("PNG"), "image/png")},
    )
    assert scan_res.status_code == 201
    receipt_id = scan_res.json()["id"]

    headers_b = {"Authorization": f"Bearer {token_b}"}
    assert client.get(f"/api/receipts/{receipt_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/receipts/{receipt_id}/image", headers=headers_b).status_code == 404
    assert (
        client.post(
            f"/api/receipts/{receipt_id}/to-expense",
            headers=headers_b,
            json={
                "merchant_name": "Yetkisiz",
                "total_amount": 100.0,
                "category": "other",
                "payment_method": "cash",
            },
        ).status_code
        == 404
    )
    assert client.delete(f"/api/receipts/{receipt_id}", headers=headers_b).status_code == 404


def test_pillow_preprocessing_returns_grayscale_image() -> None:
    """Pillow preprocessing converts RGB receipt bytes into denoised grayscale Image."""
    raw_bytes = _make_image_bytes("PNG", size=(400, 200))
    processed = ocr_service.preprocess_receipt_image(raw_bytes)
    assert processed.mode == "L"
    assert processed.width >= 800
