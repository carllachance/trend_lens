from __future__ import annotations

from trend_lens.config import ProviderProfile
from trend_lens.providers.registry import ModelGateway, ProviderRegistry


def test_registry_builds_openai_compatible_provider():
    gateway = ModelGateway(ProviderRegistry())
    provider = gateway.for_profile(
        ProviderProfile(
            name="work",
            label="Work / Eliza",
            provider="openai_compatible",
            base_url="https://example.com/v1",
            model="gpt-test",
            auth_token="secret",
        )
    )
    assert provider.supports("generate")
