from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bokeh.layouts import column
from bokeh.models import Band, ColumnDataSource, Div, Span
from bokeh.plotting import figure
import polars as pl

from trend_lens.domain.models import ChartCaption, ChartEvidence, ChartSpec, EpisodeRecord


@dataclass(slots=True)
class ChartPacket:
    specs: list[ChartSpec]
    captions: list[ChartCaption]
    evidence: list[ChartEvidence]
    views: list[Any]


def build_episode_chart_packet(
    episode: EpisodeRecord,
    market_bucket_fact: pl.DataFrame,
    market_deviation: pl.DataFrame,
    edge_bucket_fact: pl.DataFrame,
    party_bucket_fact: pl.DataFrame,
) -> ChartPacket:
    specs: list[ChartSpec] = []
    captions: list[ChartCaption] = []
    evidence: list[ChartEvidence] = []
    views: list[Any] = []

    market_window = market_bucket_fact.filter(pl.col("business_date") == episode.business_date)
    for chart in [
        _timeseries_with_baseline(episode, "unique_edges", "Why This Is An Episode", market_window, market_deviation),
        _timeseries_with_baseline(episode, "top_edge_share", "Concentration During The Disturbance", market_window, market_deviation),
        _timeseries_with_baseline(episode, "txn_count", "Pace Through Stress And Recovery", market_window, market_deviation),
        _ranked_party_chart(episode, party_bucket_fact),
        _ranked_edge_chart(episode, edge_bucket_fact),
    ]:
        views.append(chart[0])
        specs.append(chart[1])
        captions.append(chart[2])
        evidence.append(chart[3])
    return ChartPacket(specs=specs, captions=captions, evidence=evidence, views=views)


def _timeseries_with_baseline(episode: EpisodeRecord, metric: str, title: str, actual_df: pl.DataFrame, deviation_df: pl.DataFrame):
    merged = (
        deviation_df.filter(pl.col("metric") == metric)
        .join(actual_df.select(["bucket_ts", metric]), on="bucket_ts", how="left")
        .sort("bucket_ts")
    )
    source = ColumnDataSource(merged.to_dict(as_series=False))
    fig = figure(height=260, sizing_mode="stretch_width", x_axis_type="datetime", title=title, toolbar_location=None)
    fig.line("bucket_ts", metric, source=source, line_width=2, color="#16324F", legend_label="Actual")
    fig.line("bucket_ts", "baseline_median", source=source, line_width=2, color="#7A8CA5", line_dash="dashed", legend_label="Context baseline")
    band = Band(
        base="bucket_ts",
        lower="p25" if "p25" in merged.columns else "baseline_median",
        upper="baseline_p95",
        source=source,
        fill_alpha=0.15,
        fill_color="#B8C7D9",
    )
    fig.add_layout(band)
    _annotate_episode(fig, episode)
    fig.legend.location = "top_left"
    spec = ChartSpec(
        chart_id=f"{episode.episode_id}-{metric}",
        chart_type="time_series_with_baseline",
        title=title,
        subtitle="Actual versus comparable open context.",
        metric=metric,
        entities=["market"],
        params={"shade_episode": True},
    )
    caption = ChartCaption(
        chart_id=spec.chart_id,
        headline=title,
        body=f"{metric.replace('_', ' ').title()} moved away from its normal pattern, peaked during the episode, and then started moving back.",
    )
    evidence = ChartEvidence(
        chart_id=spec.chart_id,
        evidence_id=f"{spec.chart_id}-e1",
        summary=f"{metric} departed from baseline during the episode.",
        supporting_metrics=[metric],
    )
    return column(fig, Div(text=f"<div style='color:#445'>{caption.body}</div>")), spec, caption, evidence


def _ranked_party_chart(episode: EpisodeRecord, party_bucket_fact: pl.DataFrame):
    window = (
        party_bucket_fact.filter((pl.col("business_date") == episode.business_date) & (pl.col("bucket_ts").is_between(episode.boundary.start_ts, episode.boundary.end_ts)))
        .with_columns((pl.col("gross_in_amt").abs() + pl.col("gross_out_amt").abs()).alias("activity"))
        .group_by("party_id")
        .agg(pl.sum("activity").alias("activity"))
        .sort("activity", descending=True)
        .head(10)
    )
    source = ColumnDataSource(window.to_dict(as_series=False))
    fig = figure(height=280, sizing_mode="stretch_width", x_range=window["party_id"].to_list(), title="Who Got Hit First", toolbar_location=None)
    fig.vbar(x="party_id", top="activity", width=0.85, source=source, color="#A23E48")
    fig.xgrid.grid_line_color = None
    spec = ChartSpec(chart_id=f"{episode.episode_id}-party-rank", chart_type="ranked_bar", title="Who Got Hit First", subtitle="Parties with the most stressed-window activity.", metric="activity", entities=window["party_id"].to_list(), params={})
    caption = ChartCaption(chart_id=spec.chart_id, headline="A few parties dominated the disturbance", body="This helps separate a broad market freeze from a more localized disruption affecting a handful of participants.")
    evidence = ChartEvidence(chart_id=spec.chart_id, evidence_id=f"{spec.chart_id}-e1", summary="Ranked party activity shows where the disturbance concentrated.", supporting_metrics=["gross_in_amt", "gross_out_amt"])
    return column(fig, Div(text=f"<div style='color:#445'>{caption.body}</div>")), spec, caption, evidence


def _ranked_edge_chart(episode: EpisodeRecord, edge_bucket_fact: pl.DataFrame):
    window = (
        edge_bucket_fact.filter((pl.col("business_date") == episode.business_date) & (pl.col("bucket_ts").is_between(episode.boundary.start_ts, episode.boundary.end_ts)))
        .with_columns(pl.concat_str([pl.col("from_party_id"), pl.lit(" -> "), pl.col("to_party_id")]).alias("edge"))
        .group_by("edge")
        .agg(pl.sum("gross_amt").alias("gross_amt"))
        .sort("gross_amt", descending=True)
        .head(10)
    )
    source = ColumnDataSource(window.to_dict(as_series=False))
    fig = figure(height=300, sizing_mode="stretch_width", y_range=list(reversed(window["edge"].to_list())), title="Changed Relationships", toolbar_location=None)
    fig.hbar(y="edge", right="gross_amt", height=0.8, source=source, color="#2D6A4F")
    spec = ChartSpec(chart_id=f"{episode.episode_id}-edge-rank", chart_type="ranked_bar", title="Changed Relationships", subtitle="Edges with the most stressed-window flow.", metric="gross_amt", entities=window["edge"].to_list(), params={})
    caption = ChartCaption(chart_id=spec.chart_id, headline="A small set of relationships carried unusual weight", body="If a few edges dominate here while the broader network thins out, the event is more likely localized than market-wide.")
    evidence = ChartEvidence(chart_id=spec.chart_id, evidence_id=f"{spec.chart_id}-e1", summary="Dominant edge ranking highlights changed relationships.", supporting_metrics=["gross_amt"])
    return column(fig, Div(text=f"<div style='color:#445'>{caption.body}</div>")), spec, caption, evidence


def _annotate_episode(fig, episode: EpisodeRecord) -> None:
    for ts, color in [
        (episode.boundary.start_ts, "#A23E48"),
        (episode.boundary.peak_ts, "#D17A22"),
        (episode.boundary.recovery_onset_ts, "#2D6A4F"),
    ]:
        if ts is None:
            continue
        fig.add_layout(Span(location=ts.timestamp() * 1000, dimension="height", line_color=color, line_dash="dashed", line_width=1.5))
