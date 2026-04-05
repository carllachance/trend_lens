from __future__ import annotations

from trend_lens.domain.models import TableSchema


SCHEMAS: list[TableSchema] = [
    TableSchema("events", "event", ["event_id"], ["business_date", "event_ts", "from_party_id", "to_party_id", "cusip", "quantity", "net_amt", "channel", "status"], "Raw event-level transaction or settlement records."),
    TableSchema("party_master", "party", ["party_id"], ["party_name", "party_type", "dealer_flag"], "Party attributes for enrichment and grouping."),
    TableSchema("security_master", "security", ["cusip"], ["issuer", "tenor_bucket", "security_type"], "Security metadata for concentration and issuer analysis."),
    TableSchema("market_bucket_fact", "bucket", ["business_date", "bucket_ts"], ["window_label", "bucket_offset", "txn_count", "gross_amt", "net_amt_signed", "unique_parties", "unique_edges", "unique_cusips", "top_edge_share", "top_to_party_share", "counterparty_entropy", "cusip_entropy", "avg_trade_size"], "Market-wide features by bucket."),
    TableSchema("party_bucket_fact", "bucket", ["business_date", "bucket_ts", "party_id"], ["window_label", "bucket_offset", "txns_in", "txns_out", "gross_in_amt", "gross_out_amt", "net_flow", "unique_counterparties", "top_counterparty_share", "counterparty_entropy", "unique_cusips", "top_cusip_share"], "Party-level features by bucket."),
    TableSchema("edge_bucket_fact", "bucket", ["business_date", "bucket_ts", "from_party_id", "to_party_id"], ["window_label", "bucket_offset", "txn_count", "gross_amt", "net_amt", "unique_cusips", "avg_trade_size", "present_flag", "absent_flag", "resumed_flag"], "Directed edge features by bucket."),
    TableSchema("market_baseline", "baseline", ["window_label", "bucket_offset"], ["metric", "mean", "std", "median", "mad", "p05", "p25", "p50", "p75", "p95", "sample_size"], "Contextual market baseline statistics."),
    TableSchema("party_baseline", "baseline", ["party_id", "window_label", "bucket_offset"], ["metric", "mean", "std", "median", "mad", "p05", "p25", "p50", "p75", "p95", "sample_size"], "Contextual party baseline statistics."),
    TableSchema("edge_baseline", "baseline", ["from_party_id", "to_party_id", "window_label", "bucket_offset"], ["metric", "mean", "std", "median", "mad", "p05", "p25", "p50", "p75", "p95", "sample_size"], "Contextual edge baseline statistics."),
    TableSchema("market_signal_deviation", "signal", ["business_date", "bucket_ts", "metric"], ["actual_value", "baseline_median", "baseline_p95", "robust_z", "deviation_flag", "severity"], "Market feature deviations versus comparable context."),
    TableSchema("party_signal_deviation", "signal", ["business_date", "bucket_ts", "party_id", "metric"], ["actual_value", "baseline_median", "baseline_p95", "robust_z", "deviation_flag", "severity"], "Party feature deviations versus comparable context."),
    TableSchema("edge_signal_deviation", "signal", ["business_date", "bucket_ts", "from_party_id", "to_party_id", "metric"], ["actual_value", "baseline_median", "baseline_p95", "robust_z", "deviation_flag", "severity"], "Edge feature deviations versus comparable context."),
    TableSchema("episode_fact", "episode", ["episode_id"], ["business_date", "window_label", "start_ts", "peak_ts", "end_ts", "recovery_onset_ts", "state", "severity_score", "breadth_score", "recovery_score", "localized_flag"], "Episode-level summary facts."),
    TableSchema("episode_market_signal", "episode", ["episode_id", "metric"], ["peak_value", "baseline_value", "severity"], "Episode-linked market evidence."),
    TableSchema("episode_party_signal", "episode", ["episode_id", "party_id", "metric"], ["peak_value", "baseline_value", "severity"], "Episode-linked party evidence."),
    TableSchema("episode_edge_signal", "episode", ["episode_id", "from_party_id", "to_party_id", "metric"], ["peak_value", "baseline_value", "severity"], "Episode-linked edge evidence."),
    TableSchema("episode_security_signal", "episode", ["episode_id", "cusip", "metric"], ["peak_value", "baseline_value", "severity"], "Episode-linked security concentration evidence."),
    TableSchema("episode_trace_step", "episode", ["episode_id", "step_order"], ["ts", "scope", "entity_id", "summary"], "Ordered propagation or recovery trace."),
    TableSchema("episode_hypothesis", "episode", ["episode_id", "hypothesis_id"], ["label", "status", "evidence_for", "evidence_against", "unknowns"], "Candidate causes and ambiguity-preserving reasoning."),
    TableSchema("episode_chart_spec", "chart", ["episode_id", "chart_id"], ["chart_type", "title", "subtitle", "metric", "entities", "params"], "Reusable chart specification metadata."),
    TableSchema("episode_chart_evidence", "chart", ["episode_id", "chart_id", "evidence_id"], ["summary", "supporting_metrics"], "Per-chart evidence mapping."),
    TableSchema("episode_chart_caption", "chart", ["episode_id", "chart_id"], ["headline", "body"], "Plain-language chart captions."),
]
