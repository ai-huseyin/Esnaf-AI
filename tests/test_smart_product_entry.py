"""Phase 12 tests for barcode lookup (local + OpenFoodFacts proxy) and Turkish voice parser."""

from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.rate_limit import reset_rate_limiter
from app.services.voice_parser import parse_voice_product_text


def _register_and_headers(client: TestClient, business_name: str, email: str) -> dict[str, str]:
    reset_rate_limiter()
    res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Market",
            "full_name": f"{business_name} Sahibi",
            "email": email,
            "password": "EsnafTest123!",
        },
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_smart_entry_endpoints_require_auth(client: TestClient) -> None:
    """Barcode lookup and voice parser endpoints must reject unauthenticated requests."""
    res_barcode = client.get("/api/products/barcode-lookup/8690504012345")
    assert res_barcode.status_code == 401

    res_voice = client.post(
        "/api/products/parse-voice",
        json={"text": "10 adet çay ekle satış 50"},
    )
    assert res_voice.status_code == 401


def test_barcode_lookup_local_match_and_tenant_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local barcode match returns existing product only for the owning business."""
    headers_a = _register_and_headers(client, "Barkod Market A", "barkoda@esnaf.com")
    headers_b = _register_and_headers(client, "Barkod Market B", "barkodb@esnaf.com")

    create_res = client.post(
        "/api/products",
        headers=headers_a,
        json={
            "name": "Ülker Çikolatalı Gofret",
            "barcode": "8690504011111",
            "unit": "Adet",
            "cost_price": 8.0,
            "sale_price": 12.0,
            "stock_quantity": 25,
            "min_stock_level": 5,
        },
    )
    assert create_res.status_code == 201

    # Business A finds its own product locally
    res_a = client.get("/api/products/barcode-lookup/8690504011111", headers=headers_a)
    assert res_a.status_code == 200
    data_a = res_a.json()
    assert data_a["found"] is True
    assert data_a["source"] == "local"
    assert data_a["existing_product"]["name"] == "Ülker Çikolatalı Gofret"
    assert data_a["existing_product"]["stock_quantity"] == 25

    # Mock OpenFoodFacts to return not found so Business B doesn't hit network
    class _NotFoundResp:
        status_code = 200

        def json(self):
            return {"status": 0}

    async def _mock_get(_self, _url, **_kwargs):
        return _NotFoundResp()

    monkeypatch.setattr(httpx.AsyncClient, "get", _mock_get)

    # Business B must NOT see Business A's product
    res_b = client.get("/api/products/barcode-lookup/8690504011111", headers=headers_b)
    assert res_b.status_code == 200
    data_b = res_b.json()
    assert data_b["found"] is False
    assert data_b["source"] == "none"
    assert data_b["existing_product"] is None


def test_barcode_lookup_openfoodfacts_hit_and_timeout_fallback(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """OpenFoodFacts proxy returns clean product metadata and handles timeouts gracefully."""
    headers = _register_and_headers(client, "Katalog Market", "katalog@esnaf.com")

    class _HitResp:
        status_code = 200

        def json(self):
            return {
                "status": 1,
                "product": {
                    "product_name_tr": "Süzme Peynir",
                    "brands": "Sütaş",
                    "categories": "Süt Ürünleri, Peynirler",
                    "quantity": "500 g",
                },
            }

    async def _mock_hit(_self, _url, **_kwargs):
        return _HitResp()

    monkeypatch.setattr(httpx.AsyncClient, "get", _mock_hit)

    hit_res = client.get("/api/products/barcode-lookup/8690504022222", headers=headers)
    assert hit_res.status_code == 200
    hit_data = hit_res.json()
    assert hit_data["found"] is True
    assert hit_data["source"] == "openfoodfacts"
    assert hit_data["name"] == "Sütaş Süzme Peynir"
    assert hit_data["brand"] == "Sütaş"
    assert hit_data["unit"] == "Gram"
    assert hit_data["category_hint"] == "Süt Ürünleri"

    async def _mock_timeout(_self, _url, **_kwargs):
        raise httpx.TimeoutException("Timed out")

    monkeypatch.setattr(httpx.AsyncClient, "get", _mock_timeout)

    timeout_res = client.get("/api/products/barcode-lookup/8690504033333", headers=headers)
    assert timeout_res.status_code == 200
    timeout_data = timeout_res.json()
    assert timeout_data["found"] is False
    assert timeout_data["source"] == "none"


def test_barcode_lookup_rejects_invalid_format(client: TestClient) -> None:
    """Invalid barcode strings must be rejected with 422."""
    headers = _register_and_headers(client, "Format Market", "format@esnaf.com")

    short_res = client.get("/api/products/barcode-lookup/12", headers=headers)
    assert short_res.status_code == 422

    bad_chars = client.get("/api/products/barcode-lookup/869$%!", headers=headers)
    assert bad_chars.status_code == 422


def test_voice_parser_examples_and_api(client: TestClient) -> None:
    """Turkish voice parser extracts name, quantity, unit, prices, and min stock accurately."""
    p1 = parse_voice_product_text(
        "30 adet Ülker çikolatalı gofret ekle, alış 8 lira, satış 12 lira, kritik stok 10"
    )
    assert p1.stock_quantity == 30
    assert p1.unit == "Adet"
    assert p1.name == "Ülker çikolatalı gofret"
    assert p1.cost_price == 8.0
    assert p1.sale_price == 12.0
    assert p1.min_stock_level == 10

    p2 = parse_voice_product_text("15 tane Sütaş süt alış 25 satış 35")
    assert p2.stock_quantity == 15
    assert p2.unit == "Adet"
    assert p2.name == "Sütaş süt"
    assert p2.cost_price == 25.0
    assert p2.sale_price == 35.0
    assert p2.min_stock_level is None

    p3 = parse_voice_product_text("5 kilo domates ekle alış 20,50 satış 35 tl kritik 3")
    assert p3.stock_quantity == 5
    assert p3.unit == "Kg"
    assert p3.name == "Domates"
    assert p3.cost_price == 20.5
    assert p3.sale_price == 35.0
    assert p3.min_stock_level == 3

    p4 = parse_voice_product_text("10 koli Coca Cola 1 litre alış 150 satış 220")
    assert p4.stock_quantity == 10
    assert p4.unit == "Koli"
    assert p4.name == "Coca Cola 1 litre"
    assert p4.cost_price == 150.0
    assert p4.sale_price == 220.0

    headers = _register_and_headers(client, "Sesli Market", "sesli@esnaf.com")
    api_res = client.post(
        "/api/products/parse-voice",
        headers=headers,
        json={"text": "20 paket Rize çayı ekle alış 70 satış 95 kritik stok 4"},
    )
    assert api_res.status_code == 200
    body = api_res.json()
    assert body["stock_quantity"] == 20
    assert body["unit"] == "Paket"
    assert body["name"] == "Rize çayı"
    assert body["cost_price"] == 70.0
    assert body["sale_price"] == 95.0
    assert body["min_stock_level"] == 4

    empty_res = client.post(
        "/api/products/parse-voice",
        headers=headers,
        json={"text": "a"},
    )
    assert empty_res.status_code == 422
