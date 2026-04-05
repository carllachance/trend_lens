from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from typing import Any


class EpisodeState(StrEnum):
    NORMAL = "normal"
    STRESSED = "stressed"
    RECOVERING = "recovering"
    RESOLVED = "resolved"


class SymptomFamily(StrEnum):
    TIMING_DISTORTION = "timing_distortion"
    COUNTERPARTY_CONCENTRATION = "counterparty_concentration"
    MISSING_EDGE = "missing_edge_fragmentation"
    FLOW_IMBALANCE = "flow_imbalance"
    SECURITY_CONCENTRATION = "security_specific_concentration"


class EpisodeArchetype(StrEnum):
    CONCENTRATION_SPIKE = "concentration_spike"
    FRAGMENTATION_OR_MISSING_EDGE = "fragmentation_or_missing_edge"
    DELAYED_RELEASE = "delayed_release"
    SECURITY_SPECIFIC_DISTURBANCE = "security_specific_disturbance"
    CATCHUP_RECOVERY = "catchup_recovery"


@dataclass(slots=True)
class TableSchema:
    name: str
    grain: str
    keys: list[str]
    columns: list[str]
    description: str


@dataclass(slots=True)
class EpisodeBoundary:
    start_ts: datetime
    peak_ts: datetime
    end_ts: datetime
    recovery_onset_ts: datetime | None = None


@dataclass(slots=True)
class EvidenceItem:
    metric: str
    plain_language: str
    value: float | str
    baseline: float | str | None = None
    severity: float | None = None
    supports: str = "for"


@dataclass(slots=True)
class TraceStep:
    step_order: int
    ts: datetime
    scope: str
    entity_id: str
    summary: str
    evidence: list[EvidenceItem] = field(default_factory=list)


@dataclass(slots=True)
class Hypothesis:
    hypothesis_id: str
    label: str
    status: str
    evidence_for: list[str]
    evidence_against: list[str]
    unknowns: list[str]


@dataclass(slots=True)
class ChartSpec:
    chart_id: str
    chart_type: str
    title: str
    subtitle: str
    metric: str
    entities: list[str]
    params: dict[str, Any]


@dataclass(slots=True)
class ChartEvidence:
    chart_id: str
    evidence_id: str
    summary: str
    supporting_metrics: list[str]


@dataclass(slots=True)
class ChartCaption:
    chart_id: str
    headline: str
    body: str


@dataclass(slots=True)
class EpisodeRecord:
    episode_id: str
    business_date: date
    window_label: str
    state: EpisodeState
    archetypes: list[EpisodeArchetype]
    symptom_families: list[SymptomFamily]
    boundary: EpisodeBoundary
    severity_score: float
    breadth_score: float
    recovery_score: float
    localized: bool
    summary: str
    why_attention: str
    test_meaning: str
    why_matter: str
    recovery_text: str
    evidence_for: list[EvidenceItem]
    evidence_against: list[EvidenceItem]
    unknowns: list[str]
    trace_steps: list[TraceStep] = field(default_factory=list)
    hypotheses: list[Hypothesis] = field(default_factory=list)
    chart_specs: list[ChartSpec] = field(default_factory=list)
    chart_captions: list[ChartCaption] = field(default_factory=list)
