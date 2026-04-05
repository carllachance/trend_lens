from __future__ import annotations

from dataclasses import dataclass

from trend_lens.domain.models import EpisodeRecord


METRIC_PLAIN_LANGUAGE = {
    "txn_count": "pace of activity",
    "gross_amt": "gross value moving through the market",
    "unique_parties": "breadth of active participants",
    "unique_edges": "breadth of active dealer relationships",
    "top_edge_share": "share carried by the busiest relationship",
    "top_to_party_share": "share arriving at the busiest receiving party",
    "counterparty_entropy": "diversity of counterparty routing",
    "cusip_entropy": "diversity of securities involved",
    "avg_trade_size": "typical trade size",
}


@dataclass(slots=True)
class NarrativeBundle:
    so_what: str
    why_attention: str
    test_meaning: str
    why_matter: str
    recovery: str
    extra_analysis: list[str]


def build_narrative(episode: EpisodeRecord, extra_analysis: list[str] | None = None) -> NarrativeBundle:
    return NarrativeBundle(
        so_what=episode.summary,
        why_attention=episode.why_attention,
        test_meaning=episode.test_meaning,
        why_matter=episode.why_matter,
        recovery=episode.recovery_text,
        extra_analysis=extra_analysis or [],
    )
