"""Map a provider name from ``Settings`` to a built-in provider instance."""

from nexusagent.anthropic_provider import AnthropicProvider
from nexusagent.gemini_provider import GeminiProvider
from nexusagent.http_provider import HttpProvider
from nexusagent.openai_provider import OpenAIProvider
from nexusagent.provider import Provider, ProviderConfig, ProviderConfigurationError
from nexusagent.providers import FakeProvider


def create_provider(name: str, config: ProviderConfig | None = None) -> Provider:
    if name == "fake":
        return FakeProvider(config)

    if name == "http":
        return HttpProvider(config)

    if name == "openai":
        return OpenAIProvider(config)

    if name == "anthropic":
        return AnthropicProvider(config)

    if name == "gemini":
        return GeminiProvider(config)

    raise ProviderConfigurationError(f"Unsupported provider: {name!r}")
