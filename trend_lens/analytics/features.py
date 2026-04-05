from __future__ import annotations

import math

import polars as pl


MARKET_METRICS = [
    "txn_count",
    "gross_amt",
    "net_amt_signed",
    "unique_parties",
    "unique_edges",
    "unique_cusips",
    "top_edge_share",
    "top_to_party_share",
    "counterparty_entropy",
    "cusip_entropy",
    "avg_trade_size",
]

PARTY_METRICS = [
    "txns_in",
    "txns_out",
    "gross_in_amt",
    "gross_out_amt",
    "net_flow",
    "unique_counterparties",
    "top_counterparty_share",
    "counterparty_entropy",
    "unique_cusips",
    "top_cusip_share",
]

EDGE_METRICS = [
    "txn_count",
    "gross_amt",
    "net_amt",
    "unique_cusips",
    "avg_trade_size",
    "present_flag",
    "absent_flag",
    "resumed_flag",
]


def with_bucket_columns(events: pl.LazyFrame, bucket_seconds: int = 1) -> pl.LazyFrame:
    return (
        events
        .with_columns(
            pl.col("event_ts").dt.replace_time_zone(None),
            pl.col("event_ts").dt.truncate(f"{bucket_seconds}s").alias("bucket_ts"),
            (pl.col("event_ts").dt.hour() * 3600 + pl.col("event_ts").dt.minute() * 60 + pl.col("event_ts").dt.second()).alias("seconds_since_midnight"),
        )
        .with_columns(
            (pl.col("seconds_since_midnight") - (9 * 3600 + 30 * 60)).alias("bucket_offset"),
            pl.when(pl.col("seconds_since_midnight") < (9 * 3600 + 45 * 60)).then(pl.lit("open")).otherwise(pl.lit("intraday")).alias("window_label"),
            pl.concat_str([pl.col("from_party_id"), pl.lit("->"), pl.col("to_party_id")]).alias("edge_id"),
        )
    )


def _entropy(series) -> float:
    if isinstance(series, pl.Series):
        if series.is_empty():
            return 0.0
        values = series.to_list()
    else:
        values = list(series) if series is not None else []
    if not values:
        return 0.0
    counts: dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    total = sum(counts.values())
    return float(-sum((count / total) * math.log(count / total, 2) for count in counts.values() if count))


def build_market_bucket_fact(events: pl.LazyFrame) -> pl.LazyFrame:
    prepared = with_bucket_columns(events)
    edge_counts = prepared.group_by(["business_date", "bucket_ts", "edge_id"]).agg(pl.len().alias("edge_txn_count"))
    top_edge = edge_counts.group_by(["business_date", "bucket_ts"]).agg((pl.max("edge_txn_count") / pl.sum("edge_txn_count")).alias("top_edge_share"))
    top_to_party = (
        prepared.group_by(["business_date", "bucket_ts", "to_party_id"]).agg(pl.len().alias("to_party_count"))
        .group_by(["business_date", "bucket_ts"])
        .agg((pl.max("to_party_count") / pl.sum("to_party_count")).alias("top_to_party_share"))
    )
    return (
        prepared.group_by(["business_date", "bucket_ts", "window_label", "bucket_offset"])
        .agg(
            pl.len().alias("txn_count"),
            pl.col("net_amt").abs().sum().alias("gross_amt"),
            pl.col("net_amt").sum().alias("net_amt_signed"),
            (pl.col("from_party_id").n_unique() + pl.col("to_party_id").n_unique()).alias("unique_parties"),
            pl.col("edge_id").n_unique().alias("unique_edges"),
            pl.col("cusip").n_unique().alias("unique_cusips"),
            pl.col("to_party_id").implode().map_elements(_entropy, return_dtype=pl.Float64).alias("counterparty_entropy"),
            pl.col("cusip").implode().map_elements(_entropy, return_dtype=pl.Float64).alias("cusip_entropy"),
            pl.col("net_amt").abs().mean().alias("avg_trade_size"),
        )
        .join(top_edge, on=["business_date", "bucket_ts"], how="left")
        .join(top_to_party, on=["business_date", "bucket_ts"], how="left")
        .sort(["business_date", "bucket_ts"])
    )


def build_party_bucket_fact(events: pl.LazyFrame) -> pl.LazyFrame:
    prepared = with_bucket_columns(events)
    base = (
        prepared.group_by(["business_date", "bucket_ts", "window_label", "bucket_offset", pl.col("from_party_id").alias("party_id")])
        .agg(
            pl.len().alias("txns_out"),
            pl.col("net_amt").sum().alias("gross_out_amt"),
            pl.col("to_party_id").n_unique().alias("unique_counterparties"),
            pl.col("cusip").n_unique().alias("unique_cusips"),
            pl.col("to_party_id").implode().map_elements(_entropy, return_dtype=pl.Float64).alias("counterparty_entropy"),
        )
    )
    inbound = (
        prepared.group_by(["business_date", "bucket_ts", pl.col("to_party_id").alias("party_id")])
        .agg(
            pl.len().alias("txns_in"),
            pl.col("net_amt").sum().alias("gross_in_amt"),
        )
    )
    cp_share = (
        prepared.group_by(["business_date", "bucket_ts", pl.col("from_party_id").alias("party_id"), "to_party_id"])
        .agg(pl.len().alias("cp_count"))
        .group_by(["business_date", "bucket_ts", "party_id"])
        .agg((pl.max("cp_count") / pl.sum("cp_count")).alias("top_counterparty_share"))
    )
    cusip_share = (
        prepared.group_by(["business_date", "bucket_ts", pl.col("from_party_id").alias("party_id"), "cusip"])
        .agg(pl.len().alias("cusip_count"))
        .group_by(["business_date", "bucket_ts", "party_id"])
        .agg((pl.max("cusip_count") / pl.sum("cusip_count")).alias("top_cusip_share"))
    )
    return (
        base.join(inbound, on=["business_date", "bucket_ts", "party_id"], how="left")
        .join(cp_share, on=["business_date", "bucket_ts", "party_id"], how="left")
        .join(cusip_share, on=["business_date", "bucket_ts", "party_id"], how="left")
        .with_columns(
            pl.col("txns_in").fill_null(0),
            pl.col("gross_in_amt").fill_null(0.0),
            (pl.col("gross_in_amt") - pl.col("gross_out_amt")).alias("net_flow"),
            pl.col("top_counterparty_share").fill_null(0.0),
            pl.col("top_cusip_share").fill_null(0.0),
        )
        .sort(["business_date", "bucket_ts", "party_id"])
    )


def build_edge_bucket_fact(events: pl.LazyFrame) -> pl.LazyFrame:
    prepared = with_bucket_columns(events)
    return (
        prepared.group_by(["business_date", "bucket_ts", "window_label", "bucket_offset", "from_party_id", "to_party_id"])
        .agg(
            pl.len().alias("txn_count"),
            pl.col("net_amt").abs().sum().alias("gross_amt"),
            pl.col("net_amt").sum().alias("net_amt"),
            pl.col("cusip").n_unique().alias("unique_cusips"),
            pl.col("net_amt").abs().mean().alias("avg_trade_size"),
        )
        .with_columns(pl.lit(1).alias("present_flag"), pl.lit(0).alias("absent_flag"), pl.lit(0).alias("resumed_flag"))
        .sort(["business_date", "bucket_ts", "from_party_id", "to_party_id"])
    )


def collect_fact_tables(events: pl.LazyFrame) -> dict[str, pl.DataFrame]:
    return {
        "market_bucket_fact": build_market_bucket_fact(events).collect(),
        "party_bucket_fact": build_party_bucket_fact(events).collect(),
        "edge_bucket_fact": build_edge_bucket_fact(events).collect(),
    }
