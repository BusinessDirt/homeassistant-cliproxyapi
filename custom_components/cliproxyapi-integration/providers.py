"""Non-secret inventory projected from upstream provider key groups."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ProviderRoute:
    """Effective model selection for a provider key or keyless group."""

    channel: str
    models: tuple[tuple[str, str], ...]
    excluded: tuple[str, ...]
    prefix: str


@dataclass(frozen=True)
class Providers:
    """Configured key count and distinct effective routing policies."""

    count: int
    routes: frozenset[ProviderRoute]


def _objects(value: object) -> list[dict[str, Any]]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise ValueError("Invalid provider configuration list")
    return value


def _route(channel: str, group: dict[str, Any], key: dict[str, Any]) -> ProviderRoute:
    def effective(name: str) -> Any:
        value = key.get(name)
        return group.get(name) if value is None else value

    models = []
    for model in _objects(effective("models")):
        name = model.get("name")
        alias = model.get("alias") or name
        if not isinstance(name, str) or not isinstance(alias, str):
            raise ValueError("Invalid provider model")
        models.append((name.strip(), alias.strip()))
    excluded = effective("excluded-models") or []
    prefix = effective("prefix") or ""
    if (
        not isinstance(excluded, list)
        or not all(isinstance(x, str) for x in excluded)
        or not isinstance(prefix, str)
    ):
        raise ValueError("Invalid model routing fields")
    return ProviderRoute(channel, tuple(models), tuple(excluded), prefix.strip())


def parse_providers(data: object) -> Providers:
    """Count configured upstream key entries and discard all key material."""
    if data is None:
        return Providers(0, frozenset())
    if not isinstance(data, dict):
        raise ValueError("Invalid provider section")
    count = 0
    routes: set[ProviderRoute] = set()
    for channel, groups in data.items():
        for group in _objects(groups):
            keys = _objects(group.get("keys"))
            count += sum(
                isinstance(k.get("api-key"), str) and bool(k["api-key"].strip()) for k in keys
            )
            if group.get("disabled"):
                continue
            for key in keys or ([{}] if channel == "openai-compatibility" else []):
                if not key.get("disabled"):
                    routes.add(_route(channel, group, key))
    return Providers(count, frozenset(routes))
