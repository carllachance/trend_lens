from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ModelRequest:
    prompt: str
    system: str = ""
    temperature: float = 0.1
    max_tokens: int = 800
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class ModelResponse:
    content: str
    model: str
    usage: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


class ModelProvider(ABC):
    name: str

    @abstractmethod
    def generate(self, request: ModelRequest) -> ModelResponse:
        raise NotImplementedError

    @abstractmethod
    def stream(self, request: ModelRequest) -> Iterator[str]:
        raise NotImplementedError

    @abstractmethod
    def supports(self, feature: str) -> bool:
        raise NotImplementedError
