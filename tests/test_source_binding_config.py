from __future__ import annotations

from pathlib import Path

import trend_lens.config as config_module
from trend_lens.config import AppConfig, SourceBinding, load_config, save_config


def test_source_binding_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config_module, "CONFIG_PATH", tmp_path / "profiles.json")

    config = AppConfig.default()
    config.source_bindings["home"] = SourceBinding(
        source_mode="mapped",
        source_path=str(Path("C:/data/example.parquet")),
        mapping={"event_id": "trade_id", "business_date": "trade_date"},
    )
    save_config(config)

    loaded = load_config()
    assert loaded.get_source_binding("home").source_mode == "mapped"
    assert loaded.get_source_binding("home").source_path.endswith("example.parquet")
    assert loaded.get_source_binding("home").mapping["event_id"] == "trade_id"

