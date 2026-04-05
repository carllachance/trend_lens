from __future__ import annotations

from collections.abc import Iterator
import json

import httpx

from trend_lens.config import ProviderProfile
from trend_lens.providers.base import ModelProvider, ModelRequest, ModelResponse


class OpenAICompatibleProvider(ModelProvider):
    name = "openai_compatible"

    def __init__(self, profile: ProviderProfile) -> None:
        self.profile = profile

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        token = self.profile.resolved_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if self.profile.environment:
            headers["X-Environment"] = self.profile.environment
        return headers

    def _payload(self, request: ModelRequest, stream: bool) -> dict[str, object]:
        messages = []
        if request.system:
            messages.append({"role": "system", "content": request.system})
        messages.append({"role": "user", "content": request.prompt})
        return {
            "model": self.profile.model,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": stream,
        }

    def generate(self, request: ModelRequest) -> ModelResponse:
        endpoint = self.profile.base_url.rstrip("/") + "/chat/completions"
        with httpx.Client(timeout=30.0) as client:
            response = client.post(endpoint, json=self._payload(request, stream=False), headers=self._headers())
            response.raise_for_status()
            payload = response.json()
        content = payload["choices"][0]["message"]["content"]
        return ModelResponse(content=content, model=payload.get("model", self.profile.model), usage=payload.get("usage", {}), raw=payload)

    def stream(self, request: ModelRequest) -> Iterator[str]:
        endpoint = self.profile.base_url.rstrip("/") + "/chat/completions"
        with httpx.Client(timeout=30.0) as client:
            with client.stream("POST", endpoint, json=self._payload(request, stream=True), headers=self._headers()) as response:
                response.raise_for_status()
                for line in response.iter_lines():
                    if not line or not line.startswith("data: "):
                        continue
                    if line == "data: [DONE]":
                        break
                    chunk = json.loads(line[6:])
                    delta = chunk["choices"][0]["delta"].get("content", "")
                    if delta:
                        yield delta

    def supports(self, feature: str) -> bool:
        features = {
            "generate": True,
            "stream": True,
            "chat": True,
            "embeddings": self.profile.feature_flags.get("embeddings", False),
        }
        return features.get(feature, False)
