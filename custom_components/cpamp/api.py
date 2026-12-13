"""Read-only CPA Manager Plus reports."""

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from yarl import URL

from .const import MGMT


class ManagerError(Exception):
    """Manager Server request failed."""


class AccessDenied(ManagerError):
    """Credential rejected."""


class InvalidReport(ManagerError):
    """Unexpected service or report."""


def normalized_url(value: str) -> str:
    """Canonical Manager Server root or reverse proxy prefix."""
    url = URL(value.strip())
    if (
        url.scheme not in {"http", "https"}
        or not url.host
        or url.user is not None
        or url.password is not None
        or url.query_string
        or url.fragment
        or not url.port
    ):
        raise ValueError("Invalid URL")
    return str(url).rstrip("/")


class ManagerClient:
    """Share Home Assistant's HTTP session across reports."""

    def __init__(
        self, base: str, key: str, session: aiohttp.ClientSession, client_key: str = ""
    ) -> None:
        self.base = normalized_url(base)
        self._key = key
        self._session = session
        self._client_key = client_key

    async def request(
        self,
        path: str,
        *,
        params: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Keep admin credentials away from the forwarded model-list request."""
        key = self._client_key if path == "/v1/models" else self._key
        try:
            async with self._session.request(
                "POST" if query is not None else "GET",
                self.base + path,
                params=params,
                json=query,
                headers={"Authorization": f"Bearer {key}"} if key else {},
                allow_redirects=False,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as response:
                if response.status in (401, 403):
                    raise AccessDenied
                if response.status != 200:
                    raise ManagerError(f"Manager returned HTTP {response.status}")
                try:
                    data = await response.json()
                except (ValueError, aiohttp.ContentTypeError) as err:
                    raise InvalidReport("Expected JSON") from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ManagerError("Manager connection failed") from err
        if not isinstance(data, dict):
            raise InvalidReport("Expected a JSON object")
        return data

    async def status(self) -> dict[str, Any]:
        """Verify server identity and authentication together."""
        data = await self.request("/status")
        if data.get("service") != "cpa-manager-plus" or not isinstance(data.get("collector"), dict):
            raise InvalidReport("Expected CPA Manager Plus")
        return data

    async def analytics(
        self, historical: bool, zone: str, *, devices: bool = False
    ) -> dict[str, Any]:
        """Ask SQLite for scalar summaries without requesting rows or timelines."""
        now = datetime.now(ZoneInfo(zone))
        end = int(now.timestamp() * 1000)
        start = (
            1
            if historical
            else int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
        )
        include: dict[str, Any] = {"summary": True}
        if historical:
            include["summary_profile"] = "compact"
        elif devices:
            include.update(credential_stats=True, api_key_stats=True)
        return await self.request(
            MGMT + "/monitoring/analytics",
            query={
                "from_ms": start,
                "to_ms": max(start + 1, end),
                "now_ms": end,
                "time_zone": zone,
                "include": include,
            },
        )
