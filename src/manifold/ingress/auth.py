"""Ingress authentication port and constant-time static API-key authenticator."""

from __future__ import annotations

import hmac
import os
from typing import Protocol

from manifold.domain.errors import AuthenticationError

DEFAULT_DEV_API_KEYS = "tenant_dev:mk-dev-local"


class IngressAuthenticator(Protocol):
    """Port for authenticating incoming gateway requests into a tenant_id."""

    def authenticate(self, authorization_header: str | None) -> str:
        """Validate the Authorization header and return the resolved tenant_id."""
        ...


class StaticApiKeyAuthenticator:
    """Constant-time Bearer token authenticator backed by an in-memory key map."""

    def __init__(self, api_keys: dict[str, str]) -> None:
        self._api_keys: tuple[tuple[str, str], ...] = tuple(api_keys.items())

    @classmethod
    def from_env(cls, env_var: str = "MANIFOLD_API_KEYS") -> StaticApiKeyAuthenticator:
        """Load `tenant_id:api_key` pairs from an environment variable."""
        raw = os.environ.get(env_var, "").strip() or DEFAULT_DEV_API_KEYS
        api_keys: dict[str, str] = {}
        for entry in raw.split(","):
            item = entry.strip()
            if not item:
                continue
            if ":" not in item:
                raise ValueError(
                    f"Invalid {env_var} entry {item!r}; expected 'tenant_id:api_key'."
                )
            tenant_id, api_key = item.split(":", 1)
            tenant_id = tenant_id.strip()
            api_key = api_key.strip()
            if not tenant_id or not api_key:
                raise ValueError(
                    f"Invalid {env_var} entry {item!r}; tenant_id and api_key must be non-empty."
                )
            api_keys[api_key] = tenant_id
        return cls(api_keys=api_keys)

    def authenticate(self, authorization_header: str | None) -> str:
        """Verify `Bearer <token>` across all configured keys in constant time."""
        if not authorization_header:
            raise AuthenticationError("Missing Authorization header.")

        parts = authorization_header.strip().split()
        if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1]:
            raise AuthenticationError("Authorization header must use 'Bearer <token>' format.")

        token = parts[1]
        matched_tenant: str | None = None
        for configured_key, tenant_id in self._api_keys:
            if hmac.compare_digest(token, configured_key):
                matched_tenant = tenant_id

        if matched_tenant is None:
            raise AuthenticationError("Invalid API key.")
        return matched_tenant
