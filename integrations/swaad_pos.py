"""Optional integration connector to Swaad POS REST API."""
from __future__ import annotations

import logging
import os
from typing import Any, Optional
import httpx

logger = logging.getLogger("voice_agent.integrations.swaad")

SWAAD_API_BASE = os.getenv("SWAAD_API_BASE", "").rstrip("/")
SWAAD_API_KEY = os.getenv("SWAAD_API_KEY", "")


class SwaadPOSClient:
    """Connector for querying Swaad POS tables, reservations, and orders."""

    def __init__(self, base_url: Optional[str] = None, api_key: Optional[str] = None):
        self.base_url = (base_url or SWAAD_API_BASE).rstrip("/")
        self.api_key = api_key or SWAAD_API_KEY

    @property
    def is_configured(self) -> bool:
        return bool(self.base_url)

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def get_tables(self, tenant: str) -> list[dict[str, Any]]:
        if not self.is_configured:
            return []
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                res = await client.get(
                    f"{self.base_url}/api/tenants/{tenant}/tables",
                    headers=self._headers(),
                )
                if res.status_code == 200:
                    return res.json().get("data", [])
        except Exception as exc:
            logger.warning("Failed to fetch tables from Swaad POS: %s", exc)
        return []
