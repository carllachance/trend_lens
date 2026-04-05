from __future__ import annotations

from datetime import date

from trend_lens.analytics.episodes import detect_episodes
from trend_lens.analytics.features import collect_fact_tables
from trend_lens.data.io import scan_events
from trend_lens.data.synthetic import SyntheticConfig, generate_demo_dataset


def test_detect_episodes_from_synthetic_data(tmp_path):
    dates = [date(2026, 3, 27), date(2026, 3, 30), date(2026, 3, 31), date(2026, 4, 1), date(2026, 4, 2), date(2026, 4, 3)]
    generate_demo_dataset(SyntheticConfig(out_dir=tmp_path, business_dates=dates))
    facts = collect_fact_tables(scan_events(tmp_path))
    result = detect_episodes(
        market_bucket_fact=facts["market_bucket_fact"],
        party_bucket_fact=facts["party_bucket_fact"],
        edge_bucket_fact=facts["edge_bucket_fact"],
        target_date=dates[-1],
    )
    assert result.episodes
    assert result.episodes[0].severity_score > 0
