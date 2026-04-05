from __future__ import annotations

import polars as pl


def _mad(values) -> float:
    if isinstance(values, pl.Series):
        if values.is_empty():
            return 0.0
        items = values.to_list()
    else:
        items = list(values) if values is not None else []
    if not items:
        return 0.0
    median = sorted(items)[len(items) // 2]
    deviations = sorted(abs(value - median) for value in items)
    return float(deviations[len(deviations) // 2])


def melt_metrics(df: pl.DataFrame, id_vars: list[str], metrics: list[str]) -> pl.DataFrame:
    return df.unpivot(index=id_vars, on=metrics, variable_name="metric", value_name="value")


def build_contextual_baseline(df: pl.DataFrame, key_cols: list[str], metrics: list[str], trailing_sessions: int = 20) -> pl.DataFrame:
    melted = melt_metrics(df, id_vars=["business_date", *key_cols], metrics=metrics)
    eligible = (
        melted.sort(["metric", *key_cols, "business_date"])
        .group_by(["metric", *key_cols], maintain_order=True)
        .tail(trailing_sessions)
    )
    return eligible.group_by(["metric", *key_cols]).agg(
        pl.mean("value").alias("mean"),
        pl.std("value").fill_null(0.0).alias("std"),
        pl.median("value").alias("median"),
        pl.col("value").implode().map_elements(_mad, return_dtype=pl.Float64).alias("mad"),
        pl.quantile("value", 0.05).alias("p05"),
        pl.quantile("value", 0.25).alias("p25"),
        pl.quantile("value", 0.50).alias("p50"),
        pl.quantile("value", 0.75).alias("p75"),
        pl.quantile("value", 0.95).alias("p95"),
        pl.len().alias("sample_size"),
    )


def join_deviation(actual_df: pl.DataFrame, baseline_df: pl.DataFrame, key_cols: list[str], metrics: list[str]) -> pl.DataFrame:
    melted_actual = melt_metrics(actual_df, id_vars=["business_date", "bucket_ts", *key_cols], metrics=metrics)
    robust_scale = pl.when(pl.col("mad").fill_null(0.0) > 0).then(pl.col("mad") * 1.4826).otherwise(pl.col("std").fill_null(1.0) + 1e-6)
    return (
        melted_actual.join(baseline_df, on=["metric", *key_cols], how="left")
        .with_columns(
            pl.col("median").alias("baseline_median"),
            pl.col("p95").alias("baseline_p95"),
            ((pl.col("value") - pl.col("median")) / robust_scale).fill_nan(0.0).fill_null(0.0).alias("robust_z"),
        )
        .with_columns(
            pl.col("value").alias("actual_value"),
            (pl.col("robust_z").abs() >= 2.5).alias("deviation_flag"),
            pl.col("robust_z").abs().alias("severity"),
        )
    )
