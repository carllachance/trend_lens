from __future__ import annotations

from pathlib import Path

import polars as pl

from trend_lens.data.mapping import normalize_event_frame


def scan_events(data_root: str | Path, mapping: dict[str, str] | None = None) -> pl.LazyFrame:
    events = pl.scan_parquet(str(Path(data_root) / "events" / "**" / "*.parquet"))
    return normalize_event_frame(events, mapping or {}) if mapping is not None else events


def scan_event_file(path: str | Path, mapping: dict[str, str]) -> pl.LazyFrame:
    target = Path(path)
    events = pl.scan_parquet(str(target / "**" / "*.parquet")) if target.is_dir() else pl.scan_parquet(str(target))
    return normalize_event_frame(events, mapping)


def available_business_dates_from_lazy(events: pl.LazyFrame) -> list:
    return events.select(pl.col("business_date").unique().sort()).collect()["business_date"].to_list()
