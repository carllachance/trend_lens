# Trend Lens

Trend Lens is a local-first analytical application for investigating Treasury and Fed transaction disturbances in parquet event datasets. It turns raw event activity into contextual baselines, deviations, clustered episodes, chart evidence, and plain-language investigative explanations.

## Quick start

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -e .[dev]
python -m trend_lens.main --generate-demo-data
python -m trend_lens.main
```

The demo generator writes partitioned parquet data under `data/demo/events/business_date=...`.

## First-pass capabilities

- Polars lazy event scans and feature engineering
- Explicit schemas for raw, derived, baseline, deviation, episode, and chart tables
- Contextual baseline and deviation scoring
- Episode clustering and archetype classification
- Plain-language explanations that lead with the "so what"
- Bokeh chart packets with episode annotations
- Provider-pluggable model gateway with OpenAI-compatible profiles
- Panel UI with a visible Home/OpenAI vs Work/Eliza switch
- Collapsed advanced provider settings for work JWT, environment, model, and base URL
