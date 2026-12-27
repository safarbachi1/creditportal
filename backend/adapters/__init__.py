"""Provider adapter package registry."""

from .base import AdapterResult, ProviderAdapter
from .digipay import DigiPayAdapter
from .nesiba import NesibaAdapter
from .tara import TaraAdapter

_ADAPTERS: dict[str, ProviderAdapter] = {
    "digipay": DigiPayAdapter(),
    "tara": TaraAdapter(),
    "nesiba": NesibaAdapter(),
}


def get_adapter(provider_id: str) -> ProviderAdapter | None:
    return _ADAPTERS.get(provider_id)


def list_adapters() -> list[ProviderAdapter]:
    return list(_ADAPTERS.values())


__all__ = [
    "AdapterResult",
    "ProviderAdapter",
    "DigiPayAdapter",
    "TaraAdapter",
    "NesibaAdapter",
    "get_adapter",
    "list_adapters",
]
