"""Phase 1 tests: registration, login, JWT auth, RBAC, and business_id isolation."""

from fastapi.testclient import TestClient


def _register_business(
    client: TestClient,
    business_name: str,
    full_name: str,
    email: str,
    password: str = "GucluSifre123",
) -> dict:
    response = client.post(
        "/api/auth/register",
        json={
            "business_name": business_name,
            "sector": "Perakende",
            "phone": "05551112233",
            "address": "Bartın Merkez",
            "full_name": full_name,
            "email": email,
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_health_and_frontend_pages(client: TestClient) -> None:
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    for path in ("/", "/login", "/register"):
        page = client.get(path)
        assert page.status_code == 200
        assert "ESNAF AI" in page.text


def test_register_and_duplicate_email_rejected(client: TestClient) -> None:
    data = _register_business(
        client,
        business_name="Altun Market",
        full_name="Hüseyin Altun",
        email="huseyin@altunmarket.com",
    )
    assert "access_token" in data
    assert data["user"]["role"] == "owner"
    assert "password_hash" not in data["user"]
    assert data["business"]["name"] == "Altun Market"

    dup = client.post(
        "/api/auth/register",
        json={
            "business_name": "Başka Market",
            "full_name": "Ali Veli",
            "email": "huseyin@altunmarket.com",
            "password": "GucluSifre123",
        },
    )
    assert dup.status_code == 409


def test_login_success_and_wrong_password_401(client: TestClient) -> None:
    _register_business(
        client,
        business_name="Yıldız Bakkal",
        full_name="Mehmet Yıldız",
        email="mehmet@yildiz.com",
        password="DogruParola99",
    )

    ok_resp = client.post(
        "/api/auth/login",
        json={"email": "mehmet@yildiz.com", "password": "DogruParola99"},
    )
    assert ok_resp.status_code == 200
    token = ok_resp.json()["access_token"]

    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == "mehmet@yildiz.com"

    bad_resp = client.post(
        "/api/auth/login",
        json={"email": "mehmet@yildiz.com", "password": "YanlisParola"},
    )
    assert bad_resp.status_code == 401

    no_auth = client.get("/api/auth/me")
    assert no_auth.status_code == 401


def test_multi_tenant_isolation_and_rbac(client: TestClient) -> None:
    biz_a = _register_business(
        client,
        business_name="İşletme A",
        full_name="Sahip A",
        email="sahipa@isletmea.com",
    )
    biz_b = _register_business(
        client,
        business_name="İşletme B",
        full_name="Sahip B",
        email="sahipb@isletmeb.com",
    )

    token_a = biz_a["access_token"]
    token_b = biz_b["access_token"]

    # Business A owner creates a staff member
    staff_resp = client.post(
        "/api/auth/staff",
        headers={"Authorization": f"Bearer {token_a}"},
        json={
            "full_name": "Personel A",
            "email": "personela@isletmea.com",
            "password": "PersonelSifre123",
        },
    )
    assert staff_resp.status_code == 201
    staff_a_id = staff_resp.json()["id"]
    assert staff_resp.json()["business_id"] == biz_a["business"]["id"]

    # Business B owner cannot see Business A's staff in list or detail
    list_b = client.get("/api/auth/staff", headers={"Authorization": f"Bearer {token_b}"})
    assert list_b.status_code == 200
    emails_b = [u["email"] for u in list_b.json()]
    assert emails_b == ["sahipb@isletmeb.com"]

    detail_cross = client.get(
        f"/api/auth/staff/{staff_a_id}",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert detail_cross.status_code == 404

    # Staff role cannot create another staff user (RBAC)
    staff_login = client.post(
        "/api/auth/login",
        json={"email": "personela@isletmea.com", "password": "PersonelSifre123"},
    )
    assert staff_login.status_code == 200
    staff_token = staff_login.json()["access_token"]

    forbidden = client.post(
        "/api/auth/staff",
        headers={"Authorization": f"Bearer {staff_token}"},
        json={
            "full_name": "Yetkisiz Deneme",
            "email": "yetkisiz@isletmea.com",
            "password": "Sifre12345",
        },
    )
    assert forbidden.status_code == 403
