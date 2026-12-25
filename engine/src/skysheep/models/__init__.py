from __future__ import annotations

from importlib import import_module
from typing import TYPE_CHECKING

from .base import (
    Provider,
    ProviderDone,
    ProviderError,
    ProviderEvent,
    ProviderTextDelta,
    ProviderToolUse,
)

if TYPE_CHECKING:
    from .anthropic_provider import AnthropicProvider, to_anthropic_messages
    from .openai_compat import OpenAICompatProvider, to_openai_messages

_LAZY_EXPORTS = {
    "AnthropicProvider": (".anthropic_provider", "AnthropicProvider"),
    "to_anthropic_messages": (".anthropic_provider", "to_anthropic_messages"),
    "OpenAICompatProvider": (".openai_compat", "OpenAICompatProvider"),
    "to_openai_messages": (".openai_compat", "to_openai_messages"),
}


def __getattr__(name: str):
    target = _LAZY_EXPORTS.get(name)
    if target is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attr_name = target
    val = getattr(import_module(module_name, __name__), attr_name)
    globals()[name] = val
    return val


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_EXPORTS))


__all__ = [
    "Provider",
    "ProviderDone",
    "ProviderError",
    "ProviderEvent",
    "ProviderTextDelta",
    "ProviderToolUse",
    "OpenAICompatProvider",
    "AnthropicProvider",
    "to_openai_messages",
    "to_anthropic_messages",
]
