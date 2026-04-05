from __future__ import annotations

from trend_lens.config import ProviderProfile
from trend_lens.providers.base import ModelProvider
from trend_lens.providers.openai_compatible import OpenAICompatibleProvider


class ProviderRegistry:
    def __init__(self) -> None:
        self._providers = {"openai_compatible": OpenAICompatibleProvider}

    def build(self, profile: ProviderProfile) -> ModelProvider:
        if profile.provider not in self._providers:
            raise ValueError(f"Unsupported provider: {profile.provider}")
        return self._providers[profile.provider](profile)


class ModelGateway:
    def __init__(self, registry: ProviderRegistry) -> None:
        self.registry = registry

    def for_profile(self, profile: ProviderProfile) -> ModelProvider:
        return self.registry.build(profile)
