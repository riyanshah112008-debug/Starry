"""Read-only premium catalogue and order status APIs.

Checkout remains disabled until a payment provider and signed webhook are configured.
No route in this module can create orders or activate entitlements.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse

from starry_py.config import Settings
from starry_py.policies.payment_order_access import can_access_premium_order
from starry_py.web.auth_routes import (
    FixedWindowRateLimiter,
    _auth_ready,
    _bearer_token,
    _no_store,
)

logger = logging.getLogger(__name__)
ORDER_ID_PATTERN = re.compile(r"[A-Z0-9_-]{5,64}")
ORDER_STATUSES = {"pending", "verifying", "completed", "rejected", "cancelled"}

TIER_CONFIG: dict[str, dict[str, Any]] = {
    "shield_plus": {
        "id": "shield_plus",
        "name": "Starry Shield Plus",
        "eur": 10,
        "durationDays": 30,
        "maxGuilds": 1,
        "badge": "ESSENTIAL",
        "features": [
            "24/7 voice channel persistence",
            "Studio DSP audio filters",
            "Emergency server lockdown controls",
            "Web CAPTCHA verification gateway",
            "Advanced emoji and animated sticker tools",
            "Flag-reaction translation tools",
            "Enhanced moderation appeals and audit tools",
            "Premium economy and mini-game perks",
        ],
    },
    "pro_cluster": {
        "id": "pro_cluster",
        "name": "Starry Pro Cluster",
        "eur": 50,
        "durationDays": 30,
        "maxGuilds": 3,
        "badge": "PROFESSIONAL",
        "features": [
            "Everything in Shield Plus",
            "Premium access across up to 3 servers",
            "Custom multi-bot worker nodes",
            "Worker role specialization and cluster controls",
            "Expanded server-wide premium capacity",
        ],
    },
    "platinum": {
        "id": "platinum",
        "name": "Starry Platinum",
        "eur": 120,
        "durationDays": 30,
        "maxGuilds": 10,
        "badge": "ULTIMATE",
        "features": [
            "Everything in Pro Cluster",
            "Premium access across up to 10 servers",
            "Expanded multi-bot cluster capacity",
            "Highest standard premium server allowance",
            "Priority access to Starry feature releases",
        ],
    },
    "lifetime": {
        "id": "lifetime",
        "name": "Starry Supreme Lifetime",
        "eur": 800,
        "durationDays": -1,
        "maxGuilds": 9999,
        "badge": "LIFETIME",
        "features": [
            "Everything in Platinum",
            "One-time payment — no recurring subscription",
            "Lifetime premium entitlement",
            "Unlimited server redemptions, subject to fair-use safeguards",
            "Standard Premium feature updates included",
        ],
    },
}


def _json_value(value: Any, depth: int = 0) -> Any:
    if depth > 6:
        return None
    if value is None or isinstance(value, (str, bool, int, float)):
        return value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {
            str(key): _json_value(nested, depth + 1)
            for key, nested in value.items()
            if not re.search(
                r"(token|secret|password|authorization|cookie|credential|session|api[_-]?key)",
                str(key),
                re.IGNORECASE,
            )
        }
    if isinstance(value, list):
        return [_json_value(item, depth + 1) for item in value[:100]]
    return None


def _public_order(order: Mapping[str, Any]) -> dict[str, Any]:
    fields = (
        "orderId",
        "status",
        "tier",
        "tierName",
        "amountEur",
        "amountInr",
        "amountUsd",
        "method",
        "cryptoCoin",
        "guildId",
        "createdAt",
        "submittedAt",
        "completedAt",
    )
    return {key: _json_value(order.get(key)) for key in fields if key in order}


def _admin_order(order: Mapping[str, Any]) -> dict[str, Any]:
    fields = (
        "orderId",
        "userId",
        "userTag",
        "guildId",
        "guildName",
        "tier",
        "tierName",
        "amountEur",
        "amountInr",
        "amountUsd",
        "durationDays",
        "method",
        "cryptoCoin",
        "status",
        "utr",
        "notes",
        "verifiedBy",
        "createdAt",
        "submittedAt",
        "completedAt",
    )
    return {key: _json_value(order.get(key)) for key in fields if key in order}


def create_premium_router(settings: Settings) -> APIRouter:
    router = APIRouter()
    checkout_limiter = FixedWindowRateLimiter(10, 60)

    @router.get("/api/premium/tiers")
    async def get_premium_tiers() -> JSONResponse:
        tiers = [
            {
                "id": tier["id"],
                "name": tier["name"],
                "price": f"€{tier['eur']}",
                "amount": tier["eur"],
                "billing": "One-time" if tier["durationDays"] == -1 else "Monthly",
                "durationDays": tier["durationDays"],
                "maxGuilds": tier["maxGuilds"],
                "badge": tier["badge"],
                "features": tier["features"],
            }
            for tier in TIER_CONFIG.values()
        ]
        response = JSONResponse(
            {"success": True, "currency": "EUR", "tiers": tiers}
        )
        response.headers["Cache-Control"] = "public, max-age=300"
        return response

    @router.post("/api/premium/checkout")
    async def create_checkout(request: Request) -> JSONResponse:
        remote_ip = request.client.host if request.client else "unknown"
        if not checkout_limiter.allow(remote_ip):
            return JSONResponse(
                {"success": False, "code": "RATE_LIMITED", "error": "Rate limit exceeded."},
                status_code=429,
            )
        return JSONResponse(
            {
                "success": False,
                "code": "PAYMENTS_NOT_CONFIGURED",
                "error": (
                    "Starry checkout is not active yet. No payment methods "
                    "are currently accepting money."
                ),
            },
            status_code=503,
        )

    @router.get("/api/premium/order/{order_id}")
    async def get_premium_order(order_id: str, request: Request) -> JSONResponse:
        normalized_id = order_id.strip().upper()
        if not ORDER_ID_PATTERN.fullmatch(normalized_id):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Order not found."},
                    status_code=404,
                ),
                private=True,
            )
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )
        token = _bearer_token(request)
        if not token:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )
        try:
            session = await request.app.state.session_service.get_session(token)
            if session is None:
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Discord login required."},
                        status_code=401,
                    ),
                    private=True,
                )
            order = await request.app.state.mongo.payment_orders.find_one(
                {"orderId": normalized_id}
            )
            if not isinstance(order, Mapping) or not can_access_premium_order(
                order,
                {"user": session.user, "guilds": session.guilds},
                tuple(settings.bot_owner_ids),
            ):
                return _no_store(
                    JSONResponse(
                        {"success": False, "error": "Order not found."},
                        status_code=404,
                    ),
                    private=True,
                )
        except Exception as exc:
            logger.error("Premium order lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Unable to retrieve order status."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse({"success": True, "order": _public_order(order)}),
            private=True,
        )

    @router.get("/api/admin/orders")
    async def get_admin_orders(
        request: Request,
        status: str | None = Query(default=None),
    ) -> JSONResponse:
        if not _auth_ready(request):
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Session service temporarily unavailable."},
                    status_code=503,
                ),
                private=True,
            )
        token = _bearer_token(request)
        if not token:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )
        try:
            session = await request.app.state.session_service.get_session(token)
        except Exception as exc:
            logger.error("Admin orders session lookup failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not verify dashboard access."},
                    status_code=503,
                ),
                private=True,
            )
        if session is None:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Discord login required."},
                    status_code=401,
                ),
                private=True,
            )
        if str(session.user.get("id") or "") not in settings.bot_owner_ids:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Forbidden. Bot owners only."},
                    status_code=403,
                ),
                private=True,
            )
        if status is not None and status not in ORDER_STATUSES:
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Invalid order status filter."},
                    status_code=400,
                ),
                private=True,
            )
        query = {"status": status} if status else {}
        try:
            cursor = (
                request.app.state.mongo.payment_orders.find(query)
                .sort("createdAt", -1)
                .limit(50)
            )
            records = await cursor.to_list(length=50)
            orders = [
                _admin_order(order)
                for order in records
                if isinstance(order, Mapping)
            ]
        except Exception as exc:
            logger.error("Admin orders query failed (%s)", type(exc).__name__)
            return _no_store(
                JSONResponse(
                    {"success": False, "error": "Could not load payment orders."},
                    status_code=500,
                ),
                private=True,
            )
        return _no_store(
            JSONResponse({"success": True, "count": len(orders), "orders": orders}),
            private=True,
        )

    return router
