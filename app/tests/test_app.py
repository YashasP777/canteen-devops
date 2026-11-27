import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402


@pytest.fixture
def client(tmp_path):
    app = create_app(f"sqlite:///{tmp_path / 'test.db'}")
    app.config["TESTING"] = True
    return app.test_client()


def place(client, **overrides):
    data = {"name": "Priya", "item": "Masala Dosa", "quantity": 2}
    data.update(overrides)
    return client.post("/api/orders", json=data)


def test_home_page_shows_menu(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "Masala Dosa" in res.get_data(as_text=True)


def test_health_is_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_place_order_calculates_amount(client):
    res = place(client)
    assert res.status_code == 201
    body = res.get_json()
    assert body["amount"] == 120  # 2 x Rs.60
    assert body["status"] == "placed"


@pytest.mark.parametrize("bad", [
    {"name": ""},
    {"item": "Pizza"},
    {"quantity": 0},
    {"quantity": 11},
    {"quantity": "abc"},
])
def test_invalid_orders_are_rejected(client, bad):
    assert place(client, **bad).status_code == 400


def test_order_moves_through_kitchen_stages(client):
    order_id = place(client).get_json()["id"]
    statuses = [client.post(f"/api/orders/{order_id}/advance").get_json()["status"]
                for _ in range(4)]
    assert statuses == ["preparing", "ready", "collected", "collected"]


def test_advance_unknown_order_returns_404(client):
    assert client.post("/api/orders/999/advance").status_code == 404


def test_form_order_redirects_with_message(client):
    res = client.post("/order", data={"name": "Arjun", "item": "Samosa", "quantity": "3"},
                      follow_redirects=True)
    assert res.status_code == 200
    assert "placed!" in res.get_data(as_text=True)


def test_metrics_endpoint_reports_orders(client):
    place(client, item="Veg Biryani", quantity=1)
    text = client.get("/metrics").get_data(as_text=True)
    assert 'canteen_orders_placed_total{item="Veg Biryani"}' in text
    assert "canteen_orders_pending 1.0" in text


def test_kitchen_page_loads(client):
    place(client)
    res = client.get("/kitchen")
    assert res.status_code == 200
    assert "Preparing" in res.get_data(as_text=True)


def test_chaos_endpoints_disabled_by_default(client):
    assert client.post("/admin/crash").status_code == 403
    assert client.post("/admin/break-health").status_code == 403
