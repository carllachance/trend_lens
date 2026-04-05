from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import polars as pl

from trend_lens.analytics.baselines import build_contextual_baseline, join_deviation
from trend_lens.domain.models import EpisodeArchetype, EpisodeBoundary, EpisodeRecord, EpisodeState, EvidenceItem, Hypothesis, SymptomFamily, TraceStep


MARKET_EPISODE_METRICS = [
    "txn_count",
    "gross_amt",
    "unique_parties",
    "unique_edges",
    "top_edge_share",
    "top_to_party_share",
    "counterparty_entropy",
    "avg_trade_size",
]


@dataclass(slots=True)
class EpisodeDetectionResult:
    market_baseline: pl.DataFrame
    market_deviation: pl.DataFrame
    episodes: list[EpisodeRecord]


def detect_episodes(
    market_bucket_fact: pl.DataFrame,
    party_bucket_fact: pl.DataFrame,
    edge_bucket_fact: pl.DataFrame,
    target_date: date,
) -> EpisodeDetectionResult:
    target_market = market_bucket_fact.filter(pl.col("business_date") == target_date)
    history_market = market_bucket_fact.filter(pl.col("business_date") < target_date)
    baseline = build_contextual_baseline(history_market, key_cols=["window_label", "bucket_offset"], metrics=MARKET_EPISODE_METRICS)
    deviation = join_deviation(target_market, baseline, key_cols=["window_label", "bucket_offset"], metrics=MARKET_EPISODE_METRICS)

    disturbed = (
        deviation.filter(pl.col("deviation_flag"))
        .group_by(["business_date", "bucket_ts"])
        .agg(pl.max("severity").alias("max_severity"), pl.len().alias("metric_hits"), pl.col("metric").alias("metrics"))
        .sort("bucket_ts")
    )
    episodes = _cluster_disturbances(disturbed, deviation, party_bucket_fact, edge_bucket_fact, target_date)
    return EpisodeDetectionResult(market_baseline=baseline, market_deviation=deviation, episodes=episodes)


def _cluster_disturbances(disturbed: pl.DataFrame, deviation: pl.DataFrame, party_bucket_fact: pl.DataFrame, edge_bucket_fact: pl.DataFrame, target_date: date) -> list[EpisodeRecord]:
    if disturbed.is_empty():
        return []

    rows = disturbed.to_dicts()
    clusters: list[list[dict[str, Any]]] = [[rows[0]]]
    for row in rows[1:]:
        gap = (row["bucket_ts"] - clusters[-1][-1]["bucket_ts"]).total_seconds()
        if gap <= 3:
            clusters[-1].append(row)
        else:
            clusters.append([row])

    episodes: list[EpisodeRecord] = []
    for index, cluster in enumerate(clusters, start=1):
        start_ts = cluster[0]["bucket_ts"]
        end_ts = cluster[-1]["bucket_ts"]
        peak_row = max(cluster, key=lambda item: float(item["max_severity"]))
        peak_ts = peak_row["bucket_ts"]
        market_window = deviation.filter(pl.col("bucket_ts").is_between(start_ts, end_ts))
        severity_score = float(market_window["severity"].mean() or 0.0)
        breadth_score = float(market_window.group_by("bucket_ts").agg(pl.len().alias("hits"))["hits"].mean() or 0.0)
        recovery_score = _estimate_recovery_score(deviation, end_ts)
        archetypes, symptom_families, localized = _classify_episode(market_window, edge_bucket_fact, start_ts, end_ts, target_date)
        trace_steps = _build_trace_steps(party_bucket_fact, edge_bucket_fact, start_ts, peak_ts, end_ts, target_date)
        evidence_for = _market_evidence(market_window)
        recovery_onset_ts = end_ts if recovery_score > 0.45 else None
        summary, why_attention, test_meaning, why_matter, recovery_text = _plain_language_summary(localized, recovery_score, start_ts, end_ts)
        hypotheses = _hypotheses(archetypes, evidence_for)
        episodes.append(
            EpisodeRecord(
                episode_id=f"EP-{target_date:%Y%m%d}-{index:03d}",
                business_date=target_date,
                window_label="open",
                state=EpisodeState.RESOLVED if recovery_score > 0.65 else EpisodeState.RECOVERING if recovery_score > 0.35 else EpisodeState.STRESSED,
                archetypes=archetypes,
                symptom_families=symptom_families,
                boundary=EpisodeBoundary(start_ts=start_ts, peak_ts=peak_ts, end_ts=end_ts, recovery_onset_ts=recovery_onset_ts),
                severity_score=severity_score,
                breadth_score=breadth_score,
                recovery_score=recovery_score,
                localized=localized,
                summary=summary,
                why_attention=why_attention,
                test_meaning=test_meaning,
                why_matter=why_matter,
                recovery_text=recovery_text,
                evidence_for=evidence_for,
                evidence_against=[],
                unknowns=["The trigger is not directly observed in the event records, so the cause remains a bounded hypothesis."],
                trace_steps=trace_steps,
                hypotheses=hypotheses,
            )
        )
    return episodes


def _estimate_recovery_score(deviation: pl.DataFrame, end_ts) -> float:
    post = deviation.filter(pl.col("bucket_ts") > end_ts).group_by("bucket_ts").agg(pl.max("severity").alias("severity")).sort("bucket_ts").head(30)
    if post.is_empty():
        return 0.0
    below_threshold = post.filter(pl.col("severity") < 1.5).height
    return min(1.0, below_threshold / max(post.height, 1))


def _classify_episode(market_window: pl.DataFrame, edge_bucket_fact: pl.DataFrame, start_ts, end_ts, target_date: date) -> tuple[list[EpisodeArchetype], list[SymptomFamily], bool]:
    archetypes: list[EpisodeArchetype] = []
    symptoms: list[SymptomFamily] = []

    metric_severity = {
        row["metric"]: float(row["severity"])
        for row in market_window.group_by("metric").agg(pl.max("severity").alias("severity")).to_dicts()
    }
    if metric_severity.get("top_edge_share", 0.0) > 2.5:
        archetypes.append(EpisodeArchetype.CONCENTRATION_SPIKE)
        symptoms.append(SymptomFamily.COUNTERPARTY_CONCENTRATION)
    if metric_severity.get("unique_edges", 0.0) > 2.5:
        archetypes.append(EpisodeArchetype.FRAGMENTATION_OR_MISSING_EDGE)
        symptoms.append(SymptomFamily.MISSING_EDGE)
    if metric_severity.get("txn_count", 0.0) > 2.5:
        archetypes.append(EpisodeArchetype.DELAYED_RELEASE)
        symptoms.append(SymptomFamily.TIMING_DISTORTION)
    if not archetypes:
        archetypes = [EpisodeArchetype.SECURITY_SPECIFIC_DISTURBANCE]
        symptoms = [SymptomFamily.SECURITY_CONCENTRATION]

    edge_window = edge_bucket_fact.filter((pl.col("business_date") == target_date) & (pl.col("bucket_ts").is_between(start_ts, end_ts)))
    localized = edge_window.height < 100
    return archetypes, symptoms, localized


def _market_evidence(market_window: pl.DataFrame) -> list[EvidenceItem]:
    metric_map = {
        "top_edge_share": "A small part of the network carried more of the load than usual.",
        "unique_edges": "Fewer dealer relationships were active than expected.",
        "txn_count": "The pace of activity moved away from a normal open.",
        "avg_trade_size": "Trade sizes shifted away from the usual pattern.",
    }
    items: list[EvidenceItem] = []
    for row in market_window.sort("severity", descending=True).head(4).to_dicts():
        items.append(
            EvidenceItem(
                metric=row["metric"],
                plain_language=metric_map.get(row["metric"], f"{row['metric']} moved away from normal."),
                value=round(float(row["actual_value"]), 4),
                baseline=round(float(row["baseline_median"] or 0.0), 4),
                severity=round(float(row["severity"]), 2),
            )
        )
    return items


def _plain_language_summary(localized: bool, recovery_score: float, start_ts, end_ts):
    duration = int((end_ts - start_ts).total_seconds()) + 1
    summary = (
        f"A small part of the network carried too much of the load for about {duration} seconds."
        if localized
        else f"The disturbance spread broadly across the market for about {duration} seconds."
    )
    why_attention = "This caught attention because the market became less broad and more concentrated than usual."
    test_meaning = "Compared with similar opens over recent business days, several signals moved unusually far from normal at the same time."
    why_matter = "That suggests a real episode rather than a one-off noisy print."
    recovery_text = "Breadth recovered and the missing relationships resumed, which suggests the issue resolved." if recovery_score > 0.65 else "Some recovery evidence appeared, but it still looks only partly normalized."
    return summary, why_attention, test_meaning, why_matter, recovery_text


def _hypotheses(archetypes: list[EpisodeArchetype], evidence_for: list[EvidenceItem]) -> list[Hypothesis]:
    labels = {
        EpisodeArchetype.CONCENTRATION_SPIKE: "Temporary concentration spike among a few dealer routes",
        EpisodeArchetype.FRAGMENTATION_OR_MISSING_EDGE: "Missing or disrupted expected counterparty links",
        EpisodeArchetype.DELAYED_RELEASE: "Delayed release followed by catch-up activity",
        EpisodeArchetype.SECURITY_SPECIFIC_DISTURBANCE: "Security-specific pressure rather than full-market stress",
        EpisodeArchetype.CATCHUP_RECOVERY: "Catch-up behavior during recovery",
    }
    return [
        Hypothesis(
            hypothesis_id=f"H{index}",
            label=labels[archetype],
            status="candidate_explanation",
            evidence_for=[item.plain_language for item in evidence_for[:2]],
            evidence_against=["The event records do not directly identify the root operational trigger."],
            unknowns=["A venue-specific or participant-specific upstream cause remains unresolved."],
        )
        for index, archetype in enumerate(archetypes, start=1)
    ]


def _build_trace_steps(party_bucket_fact: pl.DataFrame, edge_bucket_fact: pl.DataFrame, start_ts, peak_ts, end_ts, target_date: date) -> list[TraceStep]:
    party_window = (
        party_bucket_fact.filter((pl.col("business_date") == target_date) & (pl.col("bucket_ts").is_between(start_ts, end_ts)))
        .with_columns((pl.col("gross_in_amt").abs() + pl.col("gross_out_amt").abs()).alias("activity"))
        .group_by("party_id")
        .agg(pl.sum("activity").alias("activity"))
        .sort("activity", descending=True)
    )
    edge_window = (
        edge_bucket_fact.filter((pl.col("business_date") == target_date) & (pl.col("bucket_ts").is_between(start_ts, end_ts)))
        .with_columns(pl.concat_str([pl.col("from_party_id"), pl.lit("->"), pl.col("to_party_id")]).alias("edge"))
        .group_by("edge")
        .agg(pl.sum("gross_amt").alias("gross_amt"))
        .sort("gross_amt", descending=True)
    )
    steps = [TraceStep(step_order=1, ts=start_ts, scope="market", entity_id="market", summary="The first broad signs of stress appeared in the opening flow.")]
    if party_window.height:
        row = party_window.row(0, named=True)
        steps.append(TraceStep(step_order=2, ts=peak_ts, scope="party", entity_id=row["party_id"], summary=f"Party {row['party_id']} became unusually central during the stressed window."))
    if edge_window.height:
        row = edge_window.row(0, named=True)
        steps.append(TraceStep(step_order=3, ts=peak_ts, scope="edge", entity_id=row["edge"], summary="A single relationship carried more activity than usual near the peak."))
    steps.append(TraceStep(step_order=4, ts=end_ts, scope="recovery", entity_id="market", summary="The market started moving back toward its normal breadth and pace."))
    return steps
