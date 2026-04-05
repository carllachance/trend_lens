from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import polars as pl

from trend_lens.analytics.episodes import EpisodeDetectionResult, detect_episodes
from trend_lens.analytics.explanations import NarrativeBundle, build_narrative
from trend_lens.analytics.features import collect_fact_tables
from trend_lens.charts.builder import ChartPacket, build_episode_chart_packet
from trend_lens.data.io import available_business_dates_from_lazy, scan_event_file, scan_events


OPTIONAL_DIAGNOSTICS = {
    "compare_to_contextual_baseline": "Uses comparable recent opens so the episode is measured against the right normal.",
    "rank_impacted_parties": "Ranks party impact to see who got hit first and whether the disturbance was concentrated.",
    "rank_changed_edges": "Ranks changed dealer relationships to test whether expected links dropped out or concentrated.",
    "check_security_concentration": "Checks whether a small set of securities explains the disturbance.",
    "test_recovery_pattern": "Checks whether breadth and concentration move back toward baseline after the peak.",
    "compare_party_vs_market_baseline": "Compares market stress with party-specific stress to distinguish broad versus localized behavior.",
}


@dataclass(slots=True)
class InvestigationResult:
    detection: EpisodeDetectionResult
    selected_episode_id: str | None
    narrative: NarrativeBundle | None
    chart_packet: ChartPacket | None
    diagnostics_run: list[str]
    fact_tables: dict[str, pl.DataFrame]


class InvestigationService:
    def __init__(self, data_root: str) -> None:
        self.data_root = data_root

    def load_events(self, source_mode: str = "synthetic", source_path: str | None = None, mapping: dict[str, str] | None = None) -> pl.LazyFrame:
        if source_mode == "synthetic":
            return scan_events(self.data_root, mapping=mapping)
        if not source_path:
            raise ValueError("A parquet path is required when using mapped file mode.")
        return scan_event_file(source_path, mapping or {})

    def available_business_dates(self, source_mode: str = "synthetic", source_path: str | None = None, mapping: dict[str, str] | None = None) -> list[date]:
        return available_business_dates_from_lazy(self.load_events(source_mode=source_mode, source_path=source_path, mapping=mapping))

    def investigate(
        self,
        business_date: date,
        episode_id: str | None = None,
        allow_extra_analysis: bool = True,
        source_mode: str = "synthetic",
        source_path: str | None = None,
        mapping: dict[str, str] | None = None,
    ) -> InvestigationResult:
        events = self.load_events(source_mode=source_mode, source_path=source_path, mapping=mapping)
        fact_tables = collect_fact_tables(events)
        detection = detect_episodes(
            market_bucket_fact=fact_tables["market_bucket_fact"],
            party_bucket_fact=fact_tables["party_bucket_fact"],
            edge_bucket_fact=fact_tables["edge_bucket_fact"],
            target_date=business_date,
        )
        selected = self._select_episode(detection, episode_id)
        diagnostics_run: list[str] = []
        narrative = None
        chart_packet = None
        if selected:
            if allow_extra_analysis:
                diagnostics_run = self._choose_diagnostics(selected)
            narrative = build_narrative(
                selected,
                extra_analysis=[f"Ran `{name}` because it materially improves the explanation. {OPTIONAL_DIAGNOSTICS[name]}" for name in diagnostics_run],
            )
            chart_packet = build_episode_chart_packet(
                selected,
                market_bucket_fact=fact_tables["market_bucket_fact"],
                market_deviation=detection.market_deviation,
                edge_bucket_fact=fact_tables["edge_bucket_fact"],
                party_bucket_fact=fact_tables["party_bucket_fact"],
            )
        return InvestigationResult(
            detection=detection,
            selected_episode_id=selected.episode_id if selected else None,
            narrative=narrative,
            chart_packet=chart_packet,
            diagnostics_run=diagnostics_run,
            fact_tables=fact_tables,
        )

    def _select_episode(self, detection: EpisodeDetectionResult, episode_id: str | None):
        if not detection.episodes:
            return None
        if episode_id:
            for episode in detection.episodes:
                if episode.episode_id == episode_id:
                    return episode
        return max(detection.episodes, key=lambda episode: episode.severity_score)

    def _choose_diagnostics(self, episode) -> list[str]:
        diagnostics = ["compare_to_contextual_baseline", "test_recovery_pattern"]
        if episode.localized:
            diagnostics.extend(["rank_impacted_parties", "rank_changed_edges"])
        else:
            diagnostics.append("compare_party_vs_market_baseline")
        return diagnostics
