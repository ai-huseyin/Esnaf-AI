"""Phase 2 functional tests for categories, products, stock movements, and isolation."""

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.models.inventory import Product


def _register_business(
    client: TestClient,
    business_name: str,
    email: str,
    password: str = "EsnafTest123!",
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Market",
            "full_name": f"{business_name} Sahibi",
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201
    return response.json()


def _create_staff_and_login(
    client: TestClient,
    owner_token: str,
    email: str,
    password: str = "Personel123!",
) -> str:
    create_resp = client.post(
        "/api/auth/staff",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "full_name": "Kasa Personeli",
            "email": email,
            "password": password,
        },
    )
    assert create_resp.status_code == 201

    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert login_resp.status_code == 200
    return login_resp.json()["access_token"]


def test_products_page_served(client: TestClient) -> None:
    response = client.get("/products")
    assert response.status_code == 200
    assert "Ürün ve Akıllı Stok Yönetimi" in response.text


def test_category_and_product_crud_pagination_and_validation(client: TestClient) -> None:
    auth = _register_business(client, "Yıldız Bakkal", "yildiz@esnaf.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    # Create category & reject duplicate
    cat_resp = client.post(
        "/api/categories",
        headers=headers,
        json={"name": "İçecekler", "description": "Soğuk ve sıcak içecekler"},
    )
    assert cat_resp.status_code == 201
    cat_id = cat_resp.json()["id"]

    dup_resp = client.post(
        "/api/categories",
        headers=headers,
        json={"name": "içecekler"},
    )
    assert dup_resp.status_code == 409

    # Reject negative price and negative stock
    bad_price = client.post(
        "/api/products",
        headers=headers,
        json={"name": "Hatalı Ürün", "sale_price": -10, "stock_quantity": 5},
    )
    assert bad_price.status_code == 422

    bad_stock = client.post(
        "/api/products",
        headers=headers,
        json={"name": "Hatalı Stok", "sale_price": 20, "stock_quantity": -1},
    )
    assert bad_stock.status_code == 422

    # Create 3 products
    p1 = client.post(
        "/api/products",
        headers=headers,
        json={
            "name": "Rize Çayı 1 Kg",
            "category_id": cat_id,
            "sku": "CAY-01",
            "unit": "Paket",
            "cost_price": 110,
            "sale_price": 150,
            "stock_quantity": 2,
            "min_stock_level": 5,
        },
    )
    assert p1.status_code == 201
    assert p1.json()["stock_status"] == "critical"
    p1_id = p1.json()["id"]

    p2 = client.post(
        "/api/products",
        headers=headers,
        json={
            "name": "Türk Kahvesi 250g",
            "category_id": cat_id,
            "sku": "KHV-01",
            "unit": "Paket",
            "cost_price": 60,
            "sale_price": 95,
            "stock_quantity": 7,
            "min_stock_level": 5,
        },
    )
    assert p2.status_code == 201
    assert p2.json()["stock_status"] == "warning"

    p3 = client.post(
        "/api/products",
        headers=headers,
        json={
            "name": "Maden Suyu 6lı",
            "sku": "MSU-01",
            "unit": "Koli",
            "cost_price": 30,
            "sale_price": 45,
            "stock_quantity": 25,
            "min_stock_level": 5,
        },
    )
    assert p3.status_code == 201
    assert p3.json()["stock_status"] == "normal"

    # Pagination
    page1 = client.get("/api/products?limit=2&offset=0", headers=headers)
    assert page1.status_code == 200
    body1 = page1.json()
    assert body1["total"] == 3
    assert len(body1["items"]) == 2
    assert body1["critical_count"] == 1
    assert body1["warning_count"] == 1

    # Search & category filter
    search_resp = client.get("/api/products?search=Kahve", headers=headers)
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1
    assert search_resp.json()["items"][0]["sku"] == "KHV-01"

    cat_filter = client.get(f"/api/products?category_id={cat_id}", headers=headers)
    assert cat_filter.status_code == 200
    assert cat_filter.json()["total"] == 2

    # Critical stock endpoint
    crit_resp = client.get("/api/products/critical", headers=headers)
    assert crit_resp.status_code == 200
    assert crit_resp.json()["total"] == 1
    assert crit_resp.json()["items"][0]["id"] == p1_id

    # Update & Soft delete
    upd_resp = client.patch(
        f"/api/products/{p1_id}",
        headers=headers,
        json={"sale_price": 165},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["sale_price"] == 165.0

    del_resp = client.delete(f"/api/products/{p1_id}", headers=headers)
    assert del_resp.status_code == 200

    get_deleted = client.get(f"/api/products/{p1_id}", headers=headers)
    assert get_deleted.status_code == 404


def test_stock_movements_and_insufficient_stock_guard(client: TestClient) -> None:
    auth = _register_business(client, "Bereket Kırtasiye", "bereket@esnaf.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    prod = client.post(
        "/api/products",
        headers=headers,
        json={
            "name": "A4 Fotokopi Kağıdı",
            "unit": "Paket",
            "sale_price": 120,
            "stock_quantity": 10,
            "min_stock_level": 3,
        },
    ).json()
    product_id = prod["id"]

    # Stock IN (+5 -> 15)
    in_resp = client.post(
        "/api/stock/movements",
        headers=headers,
        json={
            "product_id": product_id,
            "movement_type": "in",
            "quantity": 5,
            "reason": "Toptancı sevkiyatı",
        },
    )
    assert in_resp.status_code == 201
    assert in_resp.json()["previous_stock"] == 10
    assert in_resp.json()["new_stock"] == 15

    # Stock OUT exceeding stock (20 > 15 -> 400)
    bad_out = client.post(
        "/api/stock/movements",
        headers=headers,
        json={
            "product_id": product_id,
            "movement_type": "out",
            "quantity": 20,
            "reason": "Hatalı çıkış",
        },
    )
    assert bad_out.status_code == 400
    assert "Yetersiz stok" in bad_out.json()["detail"]

    # Valid stock OUT (-13 -> 2, becomes critical)
    out_resp = client.post(
        "/api/stock/movements",
        headers=headers,
        json={
            "product_id": product_id,
            "movement_type": "out",
            "quantity": 13,
            "reason": "Toplu çıkış",
        },
    )
    assert out_resp.status_code == 201
    assert out_resp.json()["new_stock"] == 2

    # Adjustment (= 8)
    adj_resp = client.post(
        "/api/stock/movements",
        headers=headers,
        json={
            "product_id": product_id,
            "movement_type": "adjustment",
            "quantity": 8,
            "reason": "Raf sayımı",
        },
    )
    assert adj_resp.status_code == 201
    assert adj_resp.json()["new_stock"] == 8

    # Movement history (initial + in + out + adjustment = 4)
    hist_resp = client.get(f"/api/stock/movements?product_id={product_id}", headers=headers)
    assert hist_resp.status_code == 200
    assert hist_resp.json()["total"] == 4


def test_inactive_products_report(client: TestClient, db_session: Session) -> None:
    auth = _register_business(client, "Anadolu Manav", "anadolu@esnaf.com")
    headers = {"Authorization": f"Bearer {auth['access_token']}"}

    old_prod = client.post(
        "/api/products",
        headers=headers,
        json={"name": "Kuru İncir 500g", "sale_price": 180, "stock_quantity": 12},
    ).json()
    fresh_prod = client.post(
        "/api/products",
        headers=headers,
        json={"name": "Taze Elma", "sale_price": 45, "stock_quantity": 20},
    ).json()

    # Backdate old_prod created_at by 45 days
    db_old = db_session.query(Product).filter(Product.id == old_prod["id"]).first()
    db_old.created_at = datetime.now(timezone.utc) - timedelta(days=45)
    db_session.commit()

    report = client.get("/api/products/inactive?days=30", headers=headers)
    assert report.status_code == 200
    body = report.json()
    assert body["total"] == 1
    assert body["items"][0]["id"] == old_prod["id"]
    assert body["items"][0]["days_without_sale"] >= 44
    assert all(item["id"] != fresh_prod["id"] for item in body["items"])


def test_inventory_multi_tenant_isolation_and_rbac(client: TestClient) -> None:
    owner_a = _register_business(client, "İşletme A", "a@esnaf.com")
    owner_b = _register_business(client, "İşletme B", "b@esnaf.com")

    headers_a = {"Authorization": f"Bearer {owner_a['access_token']}"}
    headers_b = {"Authorization": f"Bearer {owner_b['access_token']}"}

    # Business A creates category and product
    cat_a = client.post("/api/categories", headers=headers_a, json={"name": "Gıda"}).json()
    prod_a = client.post(
        "/api/products",
        headers=headers_a,
        json={"name": "Zeytinyağı", "category_id": cat_a["id"], "sale_price": 320, "stock_quantity": 10},
    ).json()

    # Business B cannot see, update, delete, or move stock on Business A's product
    assert client.get("/api/products", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/products/{prod_a['id']}", headers=headers_b).status_code == 404
    assert client.patch(
        f"/api/products/{prod_a['id']}",
        headers=headers_b,
        json={"name": "Hack"},
    ).status_code == 404
    assert client.delete(f"/api/products/{prod_a['id']}", headers=headers_b).status_code == 404
    assert client.post(
        "/api/stock/movements",
        headers=headers_b,
        json={"product_id": prod_a["id"], "movement_type": "in", "quantity": 5},
    ).status_code == 404

    # Staff RBAC: staff can record stock movement, cannot change price or delete product
    staff_token = _create_staff_and_login(client, owner_a["access_token"], "personel@esnaf.com")
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    staff_move = client.post(
        "/api/stock/movements",
        headers=staff_headers,
        json={"product_id": prod_a["id"], "movement_type": "in", "quantity": 3},
    )
    assert staff_move.status_code == 201
    assert staff_move.json()["new_stock"] == 13

    staff_price = client.patch(
        f"/api/products/{prod_a['id']}",
        headers=staff_headers,
        json={"sale_price": 1},
    )
    assert staff_price.status_code == 403

    staff_delete = client.delete(f"/api/products/{prod_a['id']}", headers=staff_headers)
    assert staff_delete.status_code == 403
