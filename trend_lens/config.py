from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


CONFIG_DIR = Path.home() / ".trend_lens"
CONFIG_PATH = CONFIG_DIR / "profiles.json"


@dataclass(slots=True)
class ProviderProfile:
    name: str
    label: str
    provider: str = "openai_compatible"
    base_url: str = ""
    model: str = ""
    auth_token: str = ""
    auth_env_var: str = ""
    environment: str = ""
    feature_flags: dict[str, bool] = field(default_factory=dict)

    def resolved_token(self) -> str:
        if self.auth_token:
            return self.auth_token
        if self.auth_env_var:
            return os.getenv(self.auth_env_var, "")
        return ""


@dataclass(slots=True)
class SourceBinding:
    source_mode: str = "synthetic"
    source_path: str = ""
    mapping: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class AppConfig:
    active_profile: str
    profiles: dict[str, ProviderProfile]
    source_bindings: dict[str, SourceBinding]

    @classmethod
    def default(cls) -> "AppConfig":
        return cls(
            active_profile="home",
            profiles={
                "home": ProviderProfile(
                    name="home",
                    label="Home / OpenAI",
                    base_url="https://api.openai.com/v1",
                    model=os.getenv("TREND_LENS_HOME_MODEL", "gpt-4.1-mini"),
                    auth_env_var="OPENAI_API_KEY",
                    environment="home",
                ),
                "work": ProviderProfile(
                    name="work",
                    label="Work / Eliza",
                    base_url=os.getenv("TREND_LENS_ELIZA_BASE_URL", "https://eliza.local/v1"),
                    model=os.getenv("TREND_LENS_WORK_MODEL", "gpt-4.1-mini"),
                    auth_env_var="ELIZA_JWT",
                    environment=os.getenv("TREND_LENS_WORK_ENV", "dev"),
                ),
            },
            source_bindings={
                "home": SourceBinding(),
                "work": SourceBinding(),
            },
        )

    def get_active_profile(self) -> ProviderProfile:
        return self.profiles[self.active_profile]

    def get_source_binding(self, profile_name: str | None = None) -> SourceBinding:
        key = profile_name or self.active_profile
        if key not in self.source_bindings:
            self.source_bindings[key] = SourceBinding()
        return self.source_bindings[key]


def load_config() -> AppConfig:
    if not CONFIG_PATH.exists():
        config = AppConfig.default()
        save_config(config)
        return config

    payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    profiles = {
        name: ProviderProfile(name=name, **{key: value for key, value in values.items() if key != "name"})
        for name, values in payload["profiles"].items()
    }
    bindings_payload = payload.get("source_bindings", {})
    source_bindings = {
        name: SourceBinding(**values)
        for name, values in bindings_payload.items()
    }
    return AppConfig(active_profile=payload["active_profile"], profiles=profiles, source_bindings=source_bindings)


def save_config(config: AppConfig) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "active_profile": config.active_profile,
        "profiles": {name: asdict(profile) for name, profile in config.profiles.items()},
        "source_bindings": {name: asdict(binding) for name, binding in config.source_bindings.items()},
    }
    CONFIG_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
