from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl


CANONICAL_FIELDS: list[tuple[str, str]] = [
    ("event_id", "Stable unique event identifier."),
    ("business_date", "Business session date for partitioning and contextual baselines."),
    ("event_ts", "Event timestamp used for bucketization and episode timing."),
    ("from_party_id", "Sending, delivering, or source party identifier."),
    ("to_party_id", "Receiving, settling, or destination party identifier."),
    ("cusip", "Security identifier or closest equivalent."),
    ("quantity", "Transaction quantity or units."),
    ("net_amt", "Signed or unsigned monetary amount used for flow and trade size analysis."),
    ("channel", "Venue, channel, or workflow label."),
    ("status", "Lifecycle state such as settled or pending."),
]


FIELD_ALIASES: dict[str, list[str]] = {
    "event_id": ["event_id", "id", "transaction_id", "trade_id"],
    "business_date": ["business_date", "trade_date", "settle_date", "date"],
    "event_ts": ["event_ts", "timestamp", "event_time", "trade_ts", "created_at"],
    "from_party_id": ["from_party_id", "source_party", "seller", "dealer_from", "from_party"],
    "to_party_id": ["to_party_id", "dest_party", "buyer", "dealer_to", "to_party"],
    "cusip": ["cusip", "security_id", "security", "instrument_id"],
    "quantity": ["quantity", "qty", "par_amount", "face_amount"],
    "net_amt": ["net_amt", "amount", "net_amount", "gross_amount", "cash_amount"],
    "channel": ["channel", "venue", "source_system", "workflow"],
    "status": ["status", "state", "settlement_status"],
}


@dataclass(slots=True)
class FieldMapping:
    source_label: str
    source_path: str
    columns: list[str]
    mapping: dict[str, str]


def inspect_parquet_schema(path: str | Path) -> list[str]:
    target = Path(path)
    if target.is_dir():
        lazy = pl.scan_parquet(str(target / "**" / "*.parquet"))
    else:
        lazy = pl.scan_parquet(str(target))
    return list(lazy.collect_schema().names())


def guess_mapping(columns: list[str]) -> dict[str, str]:
    lowered = {column.lower(): column for column in columns}
    guesses: dict[str, str] = {}
    for canonical, aliases in FIELD_ALIASES.items():
        for alias in aliases:
            if alias.lower() in lowered:
                guesses[canonical] = lowered[alias.lower()]
                break
    return guesses


def normalize_event_frame(events: pl.LazyFrame, mapping: dict[str, str]) -> pl.LazyFrame:
    rename_map = {source: target for target, source in mapping.items() if source and source != target}
    normalized = events.rename(rename_map) if rename_map else events
    for required, _ in CANONICAL_FIELDS:
        if required not in normalized.collect_schema().names():
            if required in {"channel", "status"}:
                normalized = normalized.with_columns(pl.lit("unknown").alias(required))
            elif required == "quantity":
                normalized = normalized.with_columns(pl.lit(0.0).alias(required))
            else:
                raise ValueError(f"Missing required mapped field: {required}")

    return (
        normalized
        .with_columns(
            pl.col("business_date").cast(pl.Utf8).str.strptime(pl.Date, strict=False).alias("business_date"),
            pl.col("event_ts").cast(pl.Utf8).str.strptime(pl.Datetime, strict=False).alias("event_ts"),
            pl.col("quantity").cast(pl.Float64, strict=False).fill_null(0.0).alias("quantity"),
            pl.col("net_amt").cast(pl.Float64, strict=False).fill_null(0.0).alias("net_amt"),
            pl.col("channel").cast(pl.Utf8).fill_null("unknown").alias("channel"),
            pl.col("status").cast(pl.Utf8).fill_null("unknown").alias("status"),
        )
        .filter(pl.col("business_date").is_not_null() & pl.col("event_ts").is_not_null())
    )
