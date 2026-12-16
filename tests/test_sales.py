"""Phase 3 tests: sales transactions, atomic stock deduction, customer history, and tenant isolation."""

from fastapi.testclient import TestClient


def _register_and_login(
    client: TestClient,
    business_name: str,
    email: str,
    password: str = "GucluSifre123",
    full_name: str = "İşletme Sahibi",
) -> str:
    reg_res = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Market",
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert reg_res.status_code == 201
    return reg_res.json()["access_token"]


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _create_product(
    client: TestClient,
    token: str,
    name: str,
    sale_price: float,
    stock_quantity: int,
    min_stock_level: int = 3,
) -> dict:
    res = client.post(
        "/api/products",
        headers=_auth_headers(token),
        json={
            "name": name,
            "unit": "Adet",
            "cost_price": round(sale_price * 0.6, 2),
            "sale_price": sale_price,
            "stock_quantity": stock_quantity,
            "min_stock_level": min_stock_level,
        },
    )
    assert res.status_code == 201
    return res.json()


def test_sales_and_customers_pages_served(client: TestClient) -> None:
    """Quick Sale and Customers HTML pages should be served."""
    sales_res = client.get("/sales")
    assert sales_res.status_code == 200
    assert "Hızlı Satış" in sales_res.text

    customers_res = client.get("/customers")
    assert customers_res.status_code == 200
    assert "Müşteri Profilleri" in customers_res.text


def test_customer_crud_search_pagination_and_rbac(client: TestClient) -> None:
    """Customer CRUD, search, pagination, and owner-only soft delete should work."""
    owner_token = _register_and_login(client, "Çınar Market", "owner@cinar.com")

    c1 = client.post(
        "/api/customers",
        headers=_auth_headers(owner_token),
        json={"full_name": "Ahmet Yılmaz", "phone": "05321112233", "notes": "Sadık müşteri"},
    )
    assert c1.status_code == 201
    c1_id = c1.json()["id"]

    c2 = client.post(
        "/api/customers",
        headers=_auth_headers(owner_token),
        json={"full_name": "Ayşe Demir", "phone": "05334445566"},
    )
    assert c2.status_code == 201

    list_res = client.get(
        "/api/customers?search=Ahmet&limit=10&offset=0",
        headers=_auth_headers(owner_token),
    )
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1
    assert list_res.json()["items"][0]["full_name"] == "Ahmet Yılmaz"

    patch_res = client.patch(
        f"/api/customers/{c1_id}",
        headers=_auth_headers(owner_token),
        json={"phone": "05329998877"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["phone"] == "05329998877"

    # Staff user cannot delete customers
    staff_reg = client.post(
        "/api/auth/staff",
        headers=_auth_headers(owner_token),
        json={
            "full_name": "Kasiyer Ali",
            "email": "ali@cinar.com",
            "password": "StaffSifre123",
        },
    )
    assert staff_reg.status_code == 201
    staff_login = client.post(
        "/api/auth/login",
        json={"email": "ali@cinar.com", "password": "StaffSifre123"},
    )
    staff_token = staff_login.json()["access_token"]

    staff_del = client.delete(f"/api/customers/{c1_id}", headers=_auth_headers(staff_token))
    assert staff_del.status_code == 403

    owner_del = client.delete(f"/api/customers/{c1_id}", headers=_auth_headers(owner_token))
    assert owner_del.status_code == 200


def test_atomic_sale_deducts_stock_and_logs_movement(client: TestClient) -> None:
    """Successful sale should deduct stock, set last_sold_at, and create OUT stock movement."""
    token = _register_and_login(client, "Bereket Bakkal", "owner@bereket.com")
    tea = _create_product(client, token, "Rize Çay", sale_price=120.0, stock_quantity=10)
    sugar = _create_product(client, token, "Toz Şeker", sale_price=45.0, stock_quantity=8)

    customer_res = client.post(
        "/api/customers",
        headers=_auth_headers(token),
        json={"full_name": "Mehmet Kaya", "phone": "05421234567"},
    )
    customer_id = customer_res.json()["id"]

    sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "customer_id": customer_id,
            "payment_method": "card",
            "discount_amount": 15.0,
            "note": "Kasa satışı",
            "items": [
                {"product_id": tea["id"], "quantity": 2},
                {"product_id": sugar["id"], "quantity": 1},
            ],
        },
    )
    assert sale_res.status_code == 201
    sale = sale_res.json()
    assert sale["total_amount"] == 285.0
    assert sale["discount_amount"] == 15.0
    assert sale["final_amount"] == 270.0
    assert sale["customer_name"] == "Mehmet Kaya"
    assert len(sale["items"]) == 2

    # Verify stock quantities decreased
    products_res = client.get("/api/products", headers=_auth_headers(token))
    products_by_id = {p["id"]: p for p in products_res.json()["items"]}
    assert products_by_id[tea["id"]]["stock_quantity"] == 8
    assert products_by_id[tea["id"]]["last_sold_at"] is not None
    assert products_by_id[sugar["id"]]["stock_quantity"] == 7

    # Verify stock movement OUT logged
    mov_res = client.get(
        f"/api/stock/movements?product_id={tea['id']}&movement_type=out",
        headers=_auth_headers(token),
    )
    assert mov_res.status_code == 200
    movements = mov_res.json()["items"]
    assert len(movements) == 1
    assert movements[0]["movement_type"] == "out"
    assert movements[0]["quantity"] == 2
    assert movements[0]["previous_stock"] == 10
    assert movements[0]["new_stock"] == 8


def test_insufficient_stock_rolls_back_entire_sale(client: TestClient) -> None:
    """If any item lacks stock, the entire transaction must roll back with 400."""
    token = _register_and_login(client, "Yıldız Gıda", "owner@yildiz.com")
    item_ok = _create_product(client, token, "Süt", sale_price=30.0, stock_quantity=10)
    item_low = _create_product(client, token, "Tereyağı", sale_price=200.0, stock_quantity=2)

    sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "payment_method": "cash",
            "items": [
                {"product_id": item_ok["id"], "quantity": 3},
                {"product_id": item_low["id"], "quantity": 5},
            ],
        },
    )
    assert sale_res.status_code == 400
    assert "Yetersiz stok" in sale_res.json()["detail"]

    # First item's stock must remain untouched (10)
    products_res = client.get("/api/products", headers=_auth_headers(token))
    products_by_id = {p["id"]: p for p in products_res.json()["items"]}
    assert products_by_id[item_ok["id"]]["stock_quantity"] == 10
    assert products_by_id[item_low["id"]]["stock_quantity"] == 2

    # No sale record should exist
    sales_res = client.get("/api/sales", headers=_auth_headers(token))
    assert sales_res.json()["total"] == 0


def test_sale_validation_negative_qty_inactive_product_and_excess_discount(client: TestClient) -> None:
    """Negative/zero quantities, inactive products, and excess discounts must be rejected."""
    token = _register_and_login(client, "Anadolu Şarküteri", "owner@anadolu.com")
    prod = _create_product(client, token, "Beyaz Peynir", sale_price=150.0, stock_quantity=10)

    neg_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={"items": [{"product_id": prod["id"], "quantity": -2}]},
    )
    assert neg_res.status_code == 422

    excess_disc_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "discount_amount": 500.0,
            "items": [{"product_id": prod["id"], "quantity": 1}],
        },
    )
    assert excess_disc_res.status_code == 400

    # Soft delete product then attempt sale
    del_res = client.delete(f"/api/products/{prod['id']}", headers=_auth_headers(token))
    assert del_res.status_code == 200

    inactive_sale_res = client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={"items": [{"product_id": prod["id"], "quantity": 1}]},
    )
    assert inactive_sale_res.status_code == 400
    assert "Pasif ürün" in inactive_sale_res.json()["detail"]


def test_customer_history_and_favorite_products(client: TestClient) -> None:
    """Customer history endpoint should return aggregated spend and top preferred products."""
    token = _register_and_login(client, "Kahve Durağı", "owner@kahve.com")
    latte = _create_product(client, token, "Latte", sale_price=90.0, stock_quantity=50)
    espresso = _create_product(client, token, "Espresso", sale_price=70.0, stock_quantity=50)

    cust = client.post(
        "/api/customers",
        headers=_auth_headers(token),
        json={"full_name": "Zeynep Arslan"},
    ).json()

    client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "customer_id": cust["id"],
            "items": [
                {"product_id": latte["id"], "quantity": 2},
                {"product_id": espresso["id"], "quantity": 1},
            ],
        },
    )
    client.post(
        "/api/sales",
        headers=_auth_headers(token),
        json={
            "customer_id": cust["id"],
            "items": [{"product_id": latte["id"], "quantity": 3}],
        },
    )

    hist_res = client.get(
        f"/api/customers/{cust['id']}/history",
        headers=_auth_headers(token),
    )
    assert hist_res.status_code == 200
    hist = hist_res.json()
    assert hist["customer"]["purchase_count"] == 2
    assert hist["customer"]["total_spent"] == 520.0
    assert hist["total_sales"] == 2
    assert hist["favorite_products"][0]["product_id"] == latte["id"]
    assert hist["favorite_products"][0]["total_quantity"] == 5


def test_sales_and_customers_multi_tenant_isolation(client: TestClient) -> None:
    """Business B must not access or use Business A's customers, products, or sales."""
    token_a = _register_and_login(client, "İşletme A", "a@sales.com")
    token_b = _register_and_login(client, "İşletme B", "b@sales.com")

    prod_a = _create_product(client, token_a, "Gizli Ürün A", sale_price=50.0, stock_quantity=10)
    cust_a = client.post(
        "/api/customers",
        headers=_auth_headers(token_a),
        json={"full_name": "Müşteri A"},
    ).json()
    sale_a = client.post(
        "/api/sales",
        headers=_auth_headers(token_a),
        json={
            "customer_id": cust_a["id"],
            "items": [{"product_id": prod_a["id"], "quantity": 1}],
        },
    ).json()

    # Business B cannot sell A's product
    b_sell_a = client.post(
        "/api/sales",
        headers=_auth_headers(token_b),
        json={"items": [{"product_id": prod_a["id"], "quantity": 1}]},
    )
    assert b_sell_a.status_code == 404

    # Business B cannot view A's sale or customer history
    assert client.get(f"/api/sales/{sale_a['id']}", headers=_auth_headers(token_b)).status_code == 404
    assert (
        client.get(f"/api/customers/{cust_a['id']}/history", headers=_auth_headers(token_b)).status_code
        == 404
    )
