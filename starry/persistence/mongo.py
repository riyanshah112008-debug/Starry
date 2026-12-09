"""Async MongoDB adapter with explicit database and collection contracts.

This adapter is intentionally not connected to the production application yet.
The database name and Mongoose collection-name parity must be confirmed before
any route or write path is switched to it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol
from urllib.parse import unquote, urlsplit

from pymongo import AsyncMongoClient


_DATABASE_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,63}")
_COLLECTION_NAME_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,120}")


class MongoConfigurationError(ValueError):
    """Raised when the MongoDB environment is incomplete or ambiguous."""


class MongoUnavailableError(RuntimeError):
    """Raised when MongoDB cannot be reached."""


class AsyncMongoClientLike(Protocol):
    admin: Any

    def __getitem__(self, name: str) -> Any: ...

    async def close(self) -> None: ...


@dataclass(frozen=True, slots=True)
class MongooseCollectionNames:
    """Explicit collection names corresponding to current Mongoose models."""

    oauth_sessions: str = "oauthsessions"
    oauth_login_grants: str = "oauthlogingrants"
    oauth_login_handoffs: str = "oauthloginhandoffs"
    turnstile_token_receipts: str = "turnstiletokensreceipts"
    audit_events: str = "auditevents"
    welcome_settings: str = "welcomesettings"
    server_settings: str = "serversettings"
    premium_guilds: str = "premiumguilds"
    level_settings: str = "levelsettings"
    level_users: str = "levelusers"
    users: str = "users"
    payment_orders: str = "paymentorders"
    user_spotify: str = "userspotifies"
    spotify_oauth_states: str = "spotifyoauthstates"
    booster_roles: str = "boosterroles"


def database_name_from_uri(uri: str) -> str | None:
    """Read only the database path from a Mongo URI; never return credentials."""
    if not isinstance(uri, str) or not uri.strip():
        raise MongoConfigurationError("MONGO_URI must be configured.")

    parsed = urlsplit(uri.strip())
    if parsed.scheme not in {"mongodb", "mongodb+srv"} or not parsed.netloc:
        raise MongoConfigurationError("MONGO_URI must be a valid MongoDB connection URI.")

    path = parsed.path.lstrip("/")
    if not path:
        return None

    raw_name = path.split("/", 1)[0]
    name = unquote(raw_name)
    if not _DATABASE_NAME_PATTERN.fullmatch(name):
        raise MongoConfigurationError("MongoDB database name contains unsupported characters.")
    return name


def resolve_database_name(uri: str, explicit_name: str | None = None) -> str:
    """Resolve the DB name without silently switching databases."""
    uri_name = database_name_from_uri(uri)
    configured_name = explicit_name.strip() if isinstance(explicit_name, str) else ""

    if configured_name and not _DATABASE_NAME_PATTERN.fullmatch(configured_name):
        raise MongoConfigurationError("STARRY_MONGO_DATABASE contains unsupported characters.")
    if uri_name and configured_name and uri_name != configured_name:
        raise MongoConfigurationError(
            "STARRY_MONGO_DATABASE conflicts with the database path in MONGO_URI."
        )

    selected = configured_name or uri_name
    if not selected:
        raise MongoConfigurationError(
            "MONGO_URI has no database path; set STARRY_MONGO_DATABASE explicitly."
        )
    return selected


class MongoRuntime:
    """Owns one AsyncMongoClient instance for one asyncio event loop."""

    def __init__(
        self,
        client: AsyncMongoClientLike,
        database_name: str,
        collection_names: MongooseCollectionNames | None = None,
    ) -> None:
        self._client = client
        self.database_name = database_name
        self.database = client[database_name]
        self.collection_names = collection_names or MongooseCollectionNames()
        self._closed = False

    @classmethod
    async def connect(
        cls,
        uri: str,
        *,
        database_name: str | None = None,
        collection_names: MongooseCollectionNames | None = None,
        client_factory: Any = AsyncMongoClient,
    ) -> MongoRuntime:
        selected_database = resolve_database_name(uri, database_name)
        client = client_factory(
            uri,
            serverSelectionTimeoutMS=5_000,
            socketTimeoutMS=45_000,
            maxPoolSize=10,
        )
        try:
            await client.admin.command("ping")
        except Exception as exc:
            await client.close()
            raise MongoUnavailableError("MongoDB connection check failed.") from exc
        return cls(client, selected_database, collection_names)

    @classmethod
    async def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        *,
        client_factory: Any = AsyncMongoClient,
    ) -> MongoRuntime:
        import os

        values = os.environ if env is None else env
        uri = values.get("MONGO_URI", "")
        database_name = values.get("STARRY_MONGO_DATABASE")
        if not uri:
            raise MongoConfigurationError("MONGO_URI must be configured.")
        return await cls.connect(
            uri,
            database_name=database_name,
            client_factory=client_factory,
        )

    def collection(self, name: str) -> Any:
        """Return an explicitly named collection, rejecting unsafe names."""
        if not isinstance(name, str) or not _COLLECTION_NAME_PATTERN.fullmatch(name):
            raise ValueError("Invalid MongoDB collection name.")
        return self.database[name]

    @property
    def oauth_sessions(self) -> Any:
        return self.collection(self.collection_names.oauth_sessions)

    @property
    def oauth_login_grants(self) -> Any:
        return self.collection(self.collection_names.oauth_login_grants)

    @property
    def oauth_login_handoffs(self) -> Any:
        return self.collection(self.collection_names.oauth_login_handoffs)

    @property
    def turnstile_token_receipts(self) -> Any:
        return self.collection(self.collection_names.turnstile_token_receipts)

    @property
    def audit_events(self) -> Any:
        return self.collection(self.collection_names.audit_events)

    @property
    def welcome_settings(self) -> Any:
        return self.collection(self.collection_names.welcome_settings)

    @property
    def server_settings(self) -> Any:
        return self.collection(self.collection_names.server_settings)

    @property
    def premium_guilds(self) -> Any:
        return self.collection(self.collection_names.premium_guilds)

    @property
    def level_settings(self) -> Any:
        return self.collection(self.collection_names.level_settings)

    @property
    def level_users(self) -> Any:
        return self.collection(self.collection_names.level_users)

    @property
    def users(self) -> Any:
        return self.collection(self.collection_names.users)

    @property
    def payment_orders(self) -> Any:
        return self.collection(self.collection_names.payment_orders)

    @property
    def user_spotify(self) -> Any:
        return self.collection(self.collection_names.user_spotify)

    @property
    def spotify_oauth_states(self) -> Any:
        return self.collection(self.collection_names.spotify_oauth_states)

    @property
    def booster_roles(self) -> Any:
        return self.collection(self.collection_names.booster_roles)

    async def close(self) -> None:
        if not self._closed:
            await self._client.close()
            self._closed = True
