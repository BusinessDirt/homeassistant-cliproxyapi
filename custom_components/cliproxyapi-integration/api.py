"""Async client for the CLIProxyAPI v8 management API."""

from collections.abc import Awaitable, Callable
from fnmatch import fnmatchcase
from typing import Any
from urllib.parse import quote
from uuid import UUID

import aiohttp

from .providers import Providers, parse_providers


class CLIProxyAPIError(Exception):
    """Base class for management API errors."""


class CLIProxyAPIConnectionError(CLIProxyAPIError):
    """The server could not be reached or returned an HTTP error."""


class CLIProxyAPIAuthenticationError(CLIProxyAPIError):
    """The management API denied access."""


class CLIProxyAPIEndpointNotFoundError(CLIProxyAPIError):
    """The requested management endpoint was not found."""


class CLIProxyAPIResponseError(CLIProxyAPIError):
    """The server returned an invalid response."""


async def single_attempt(
    request: aiohttp.ClientRequest,
    handler: Callable[[aiohttp.ClientRequest], Awaitable[aiohttp.ClientResponse]],
) -> aiohttp.ClientResponse:
    """Surface an ambiguous disconnect before aiohttp retries an idempotent GET."""
    try:
        return await handler(request)
    except (aiohttp.ClientOSError, aiohttp.ServerDisconnectedError) as err:
        raise CLIProxyAPIConnectionError("Queue delivery interrupted") from err


class CLIProxyAPIClient:
    """Make authenticated requests using a caller-owned aiohttp session."""

    def __init__(self, base_url: str, management_key: str, session: aiohttp.ClientSession) -> None:
        self._base_url = f"{base_url.rstrip('/')}/v8/management"
        self._management_key = management_key
        self._session = session

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        """Send a request and decode its JSON response."""
        try:
            async with self._session.request(
                method,
                f"{self._base_url}/{path.lstrip('/')}",
                headers={"Authorization": f"Bearer {self._management_key}"},
                timeout=aiohttp.ClientTimeout(total=5),
                allow_redirects=False,
                **kwargs,
            ) as response:
                if response.status in (401, 403):
                    raise CLIProxyAPIAuthenticationError
                if response.status == 404:
                    raise CLIProxyAPIEndpointNotFoundError
                if response.status != 200:
                    raise CLIProxyAPIConnectionError(f"HTTP {response.status}")
                try:
                    return await response.json()
                except (aiohttp.ContentTypeError, ValueError, UnicodeDecodeError) as err:
                    raise CLIProxyAPIResponseError from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CLIProxyAPIConnectionError from err

    async def async_get_config(self) -> dict[str, Any]:
        """Return the v8 configuration for connection validation."""
        result = await self._request("GET", "config")
        if not isinstance(result, dict):
            raise CLIProxyAPIResponseError
        return result

    async def async_get_credentials(self) -> list[dict[str, Any]]:
        """Return credential records from the management API."""
        result = await self._request("GET", "credentials")
        if not isinstance(result, dict) or not isinstance(result.get("files"), list):
            raise CLIProxyAPIResponseError
        if any(not isinstance(item, dict) for item in result["files"]):
            raise CLIProxyAPIResponseError
        return list(result["files"])

    async def async_get_credential_models(self, credential: str) -> list[dict[str, Any]]:
        """Return the model definitions registered for one credential."""
        result = await self._request("GET", "credentials/models", params={"name": credential})
        if not isinstance(result, dict) or not isinstance(result.get("models"), list):
            raise CLIProxyAPIResponseError
        models = result["models"]
        if any(
            not isinstance(model, dict) or not isinstance(model.get("id"), str) or not model["id"]
            for model in models
        ):
            raise CLIProxyAPIResponseError
        return list(models)

    async def async_get_model_ids(
        self, credentials: list[dict[str, Any]] | None = None
    ) -> set[str]:
        """Collect unique registered model IDs for enabled credentials."""
        if credentials is None:
            credentials = await self.async_get_credentials()
        model_ids: set[str] = set()
        for credential in credentials:
            if not isinstance(credential, dict):
                raise CLIProxyAPIResponseError
            if credential.get("disabled") is True:
                continue
            name = credential.get("id") or credential.get("name")
            if not isinstance(name, str) or not name:
                raise CLIProxyAPIResponseError
            models = await self.async_get_credential_models(name)
            model_ids.update(model["id"] for model in models)
        return model_ids

    async def async_server_id(self) -> str:
        """Validate the deployment without popping usage events."""
        result = await self._request("GET", "server/server-id")
        value = result.get("server-id") if isinstance(result, dict) else None
        if not isinstance(value, str):
            raise CLIProxyAPIResponseError
        try:
            return str(UUID(value))
        except ValueError as err:
            raise CLIProxyAPIResponseError from err

    async def async_pop_usage(self, count: int) -> list[object]:
        """Pop one bounded batch from the proxy."""
        result = await self._request(
            "GET",
            "observability/usage/queue",
            params={"count": count},
        )
        if not isinstance(result, list):
            raise CLIProxyAPIResponseError
        return result

    async def async_get_providers(self) -> Providers:
        """Read only the upstream key subtree. An omitted subtree returns 404."""
        try:
            data = await self._request("GET", "config/api-keys")
        except CLIProxyAPIEndpointNotFoundError:
            return Providers(0, frozenset())
        try:
            return parse_providers(data)
        except ValueError as err:
            raise CLIProxyAPIResponseError from err

    async def async_provider_models(self, providers: Providers) -> set[str]:
        """Resolve configured aliases and inherited catalogs once per channel."""
        force_prefix = False
        if any(route.prefix for route in providers.routes):
            try:
                force_prefix = await self._request("GET", "config/routing/force-model-prefix")
            except CLIProxyAPIEndpointNotFoundError:
                pass
            if not isinstance(force_prefix, bool):
                raise CLIProxyAPIResponseError
        catalogs: dict[str, tuple[tuple[str, str], ...]] = {}
        ids: set[str] = set()
        for route in providers.routes:
            models = route.models
            if not models and route.channel != "openai-compatibility":
                channel = "gemini" if route.channel == "interactions" else route.channel
                if channel not in catalogs:
                    data = await self._request(
                        "GET", "routing/model-definitions/" + quote(channel, safe="")
                    )
                    if not isinstance(data, dict) or not isinstance(data.get("models"), list):
                        raise CLIProxyAPIResponseError
                    catalog = []
                    for model in data["models"]:
                        if not isinstance(model, dict) or not isinstance(model.get("id"), str):
                            raise CLIProxyAPIResponseError
                        catalog.append((model["id"], model["id"]))
                    catalogs[channel] = tuple(catalog)
                models = catalogs[channel]
            for name, alias in models:
                if any(
                    fnmatchcase(value.lower(), pattern.lower())
                    for value in (name, alias)
                    for pattern in route.excluded
                ):
                    continue
                if not route.prefix or not force_prefix or route.prefix == alias:
                    ids.add(alias)
                if route.prefix:
                    ids.add(f"{route.prefix}/{alias}")
        return ids
