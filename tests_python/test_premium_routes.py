from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from starry_py.app import create_app
from starry_py.config import Settings


OWNER_ID = "1465049039153135639"
USER_ID = "76543210987654321"
ORDER_ID = "STARRY-ORDER-2026"


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = list(rows)
        self.limit_value = 0

    def sort(self, field: str, direction: int) -> FakeCursor:
        self.rows.sort(
            key=lambda row: row.get(field) or datetime.min.replace(tzinfo=UTC),
            reverse=direction < 0,
        )
        return self

    def limit(self, count: int) -> FakeCursor:
        self.limit_value = count
        return self

    async def to_list(self, length: int | None = None) -> list[dict[str, Any]]:
        maximum = self.limit_value or length or len(self.rows)
        return self.rows[:maximum]


class FakeOrders:
    def __init__(self) -> None:
        self.rows = [
            {
                "_id": "mongo-order-1",
                "orderId": ORDER_ID,
                "userId": USER_ID,
                "userTag": "Starry Buyer",
                "guildId": None,
                "guildName": "",
                "tier": "shield_plus",
                "tierName": "Starry Shield Plus",
                "amountEur": 10,
                "durationDays": 30,
                "method": "card",
                "status": "pending",
                "paymentDetails": {"providerSecret": "must-not-leak"},
                "internalCredential": "must-not-leak",
                "createdAt": datetime(2026, 12, 4, 12, 0, tzinfo=UTC),
            }
        ]

    async def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for row in self.rows:
            if row.get("orderId") == query.get("orderId"):
                return dict(row)
        return None

    def find(self, query: dict[str, Any]) -> FakeCursor:
        filtered = [
            row
            for row in self.rows
            if all(row.get(key) == value for key, value in query.items())
        ]
        return FakeCursor(filtered)


class FakeMongo(SimpleNamespace):
    async def close(self) -> None:
        return None


class FakeSessionService:
    def __init__(self, user_id: str) -> None:
        self.user_id = user_id

    async def get_session(self, token: object) -> Any:
        if token != "a" * 64:
            return None
        return SimpleNamespace(
            user={"id": self.user_id, "username": "test-user"},
            guilds=[],
        )


def _client(
    tmp_path: Path,
    user_id: str = USER_ID,
) -> tuple[TestClient, FakeOrders]:
    orders = FakeOrders()
    app = create_app(
        Settings.from_env(
            {
                "PORT": "10000",
                "STARRY_PUBLIC_DIR": str(tmp_path),
                "PUBLIC_BASE_URL": "https://starry.example",
            }
        )
    )
    client = TestClient(app)
    client.__enter__()
    app.state.mongo = FakeMongo(payment_orders=orders)
    app.state.mongo_status = "connected"
    app.state.session_service = FakeSessionService(user_id)
    return client, orders


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {'a' * 64}"}


def test_premium_tiers_return_current_eur_catalogue(tmp_path: Path) -> None:
    client, _ = _client(tmp_path)
    try:
        response = client.get("/api/premium/tiers")
        assert response.status_code == 200
        payload = response.json()
        assert payload["currency"] == "EUR"
        assert {
            item["id"]: item["amount"] for item in payload["tiers"]
        } == {
            "shield_plus": 10,
            "pro_cluster": 50,
            "platinum": 120,
            "lifetime": 800,
        }
        lifetime = next(
            item for item in payload["tiers"] if item["id"] == "lifetime"
        )
        assert lifetime["billing"] == "One-time"
        assert response.headers["cache-control"] == "public, max-age=300"
    finally:
        client.__exit__(None, None, None)


def test_premium_checkout_fails_closed_while_provider_not_configured(
    tmp_path: Path,
) -> None:
    client, _ = _client(tmp_path)
    try:
        response = client.post("/api/premium/checkout", json={"tier": "lifetime"})
        assert response.status_code == 503
        assert response.json()["code"] == "PAYMENTS_NOT_CONFIGURED"
        assert "No payment methods" in response.json()["error"]
    finally:
        client.__exit__(None, None, None)


def test_order_status_is_visible_only_to_order_owner_and_hides_internal_fields(
    tmp_path: Path,
) -> None:
    owner_client, _ = _client(tmp_path, user_id=USER_ID)
    other_client, _ = _client(tmp_path, user_id="12345678901234567")
    try:
        allowed = owner_client.get(
            f"/api/premium/order/{ORDER_ID.lower()}",
            headers=_headers(),
        )
        denied = other_client.get(
            f"/api/premium/order/{ORDER_ID}",
            headers=_headers(),
        )
        assert allowed.status_code == 200
        assert allowed.json()["order"]["orderId"] == ORDER_ID
        assert allowed.json()["order"]["amountEur"] == 10
        assert "userId" not in allowed.text
        assert "paymentDetails" not in allowed.text
        assert "internalCredential" not in allowed.text
        assert "must-not-leak" not in allowed.text
        assert denied.status_code == 404
    finally:
        owner_client.__exit__(None, None, None)
        other_client.__exit__(None, None, None)


def test_admin_orders_are_owner_only_and_filter_status(tmp_path: Path) -> None:
    owner_client, _ = _client(tmp_path, user_id=OWNER_ID)
    regular_client, _ = _client(tmp_path, user_id=USER_ID)
    try:
        owner_response = owner_client.get(
            "/api/admin/orders?status=pending",
            headers=_headers(),
        )
        regular_response = regular_client.get(
            "/api/admin/orders",
            headers=_headers(),
        )
        assert owner_response.status_code == 200
        assert owner_response.json()["count"] == 1
        assert owner_response.json()["orders"][0]["orderId"] == ORDER_ID
        assert "paymentDetails" not in owner_response.text
        assert "must-not-leak" not in owner_response.text
        assert regular_response.status_code == 403
    finally:
        owner_client.__exit__(None, None, None)
        regular_client.__exit__(None, None, None)


def test_admin_orders_reject_unknown_status_filter(tmp_path: Path) -> None:
    client, _ = _client(tmp_path, user_id=OWNER_ID)
    try:
        response = client.get(
            "/api/admin/orders?status=activated",
            headers=_headers(),
        )
        assert response.status_code == 400
    finally:
        client.__exit__(None, None, None)
