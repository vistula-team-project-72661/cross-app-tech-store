import os
import tempfile

# Use a fresh temporary SQLite database and an address where no partner runs.
# This must happen BEFORE importing main, because main reads the settings on import.
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["PARTNER_API_URL"] = "http://127.0.0.1:9"
os.environ["PARTNER_TIMEOUT"] = "2"

import httpx
from fastapi.testclient import TestClient

import main

client = TestClient(main.app)

NEW_PRODUCT = {"name": "Test keyboard", "price": 149.5, "category": "Accessories", "description": "Test"}


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_sample_products_exist():
    response = client.get("/api/products")
    assert response.status_code == 200
    assert len(response.json()) >= 3


def test_crud_flow():
    # CREATE
    response = client.post("/api/products", json=NEW_PRODUCT)
    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "Test keyboard"
    product_id = created["id"]

    # READ
    response = client.get(f"/api/products/{product_id}")
    assert response.status_code == 200
    assert response.json()["price"] == 149.5

    # UPDATE
    changed = {**NEW_PRODUCT, "price": 99.99}
    response = client.put(f"/api/products/{product_id}", json=changed)
    assert response.status_code == 200
    assert response.json()["price"] == 99.99

    # DELETE
    response = client.delete(f"/api/products/{product_id}")
    assert response.status_code == 204
    assert client.get(f"/api/products/{product_id}").status_code == 404


def test_filter_by_category():
    response = client.get("/api/products", params={"category": "laptops"})
    assert response.status_code == 200
    assert all(p["category"].lower() == "laptops" for p in response.json())


def test_validation_errors():
    assert client.post("/api/products", json={**NEW_PRODUCT, "name": ""}).status_code == 422
    assert client.post("/api/products", json={**NEW_PRODUCT, "price": -1}).status_code == 422
    assert client.post("/api/products", json={"name": "No price"}).status_code == 422


def test_not_found():
    assert client.get("/api/products/999999").status_code == 404
    assert client.put("/api/products/999999", json=NEW_PRODUCT).status_code == 404
    assert client.delete("/api/products/999999").status_code == 404


def test_partner_unavailable_does_not_break_app():
    response = client.get("/api/external-products")
    assert response.status_code == 200
    data = response.json()
    assert data["available"] is False
    assert data["products"] == []
    # local products still work
    assert client.get("/api/products").status_code == 200


def test_partner_available(monkeypatch):
    partner_products = [{"id": 1, "name": "USB-C charger", "price": 79.0, "category": "Chargers", "description": ""}]

    def fake_get(url, timeout):
        return httpx.Response(200, json=partner_products, request=httpx.Request("GET", url))

    monkeypatch.setattr(main.httpx, "get", fake_get)
    data = client.get("/api/external-products").json()
    assert data["available"] is True
    assert data["products"] == partner_products


def test_partner_returns_wrong_format(monkeypatch):
    def fake_get(url, timeout):
        return httpx.Response(200, json={"not": "a list"}, request=httpx.Request("GET", url))

    monkeypatch.setattr(main.httpx, "get", fake_get)
    assert client.get("/api/external-products").json()["available"] is False
