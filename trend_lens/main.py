from __future__ import annotations

import argparse
from datetime import date, timedelta
from pathlib import Path

from trend_lens.data.synthetic import SyntheticConfig, generate_demo_dataset


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Trend Lens local analytical app")
    parser.add_argument("--data-root", default="data/demo", help="Root directory containing parquet tables.")
    parser.add_argument("--generate-demo-data", action="store_true", help="Generate synthetic parquet demo data and exit.")
    parser.add_argument("--port", type=int, default=5006, help="Panel server port.")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    data_root = Path(args.data_root)

    if args.generate_demo_data:
        business_dates = [date.today() - timedelta(days=offset) for offset in range(6, 0, -1)]
        generate_demo_dataset(SyntheticConfig(out_dir=data_root, business_dates=business_dates))
        print(f"Demo data written to {data_root}")
        return

    import panel as pn

    from trend_lens.ui.app import TrendLensApp

    app = TrendLensApp(str(data_root))
    pn.serve(app.view(), port=args.port, show=False, autoreload=False)


if __name__ == "__main__":
    main()
