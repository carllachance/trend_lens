from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
import math
import random

import polars as pl


@dataclass(slots=True)
class SyntheticConfig:
    out_dir: Path
    business_dates: list[date]
    seed: int = 7
    parties: int = 12
    cusips: int = 8


def generate_demo_dataset(config: SyntheticConfig) -> Path:
    rng = random.Random(config.seed)
    records: list[dict[str, object]] = []
    party_ids = [f"P{i:03d}" for i in range(1, config.parties + 1)]
    cusips = [f"91282C{i:03d}" for i in range(1, config.cusips + 1)]

    for business_date in config.business_dates:
        session_start = datetime.combine(business_date, time(9, 30, 0))
        event_index = 0
        for second in range(0, 600):
            ts = session_start + timedelta(seconds=second)
            txn_count = 18 + int(5 * math.sin(second / 30))
            scale = 1.0
            edge_override: tuple[str, str] | None = None
            disturbed_cusip = None

            if business_date == config.business_dates[-1] and 120 <= second <= 165:
                txn_count = 10
                scale = 2.8
                edge_override = ("P001", "P004")
            elif business_date == config.business_dates[-1] and 166 <= second <= 205:
                txn_count = 35
                scale = 1.6
                disturbed_cusip = cusips[0]
            elif business_date == config.business_dates[-2] and 200 <= second <= 240:
                txn_count = 8
                scale = 2.1
                edge_override = ("P006", "P009")

            for _ in range(txn_count):
                event_index += 1
                from_party = rng.choice(party_ids)
                to_party = rng.choice([party for party in party_ids if party != from_party])
                if edge_override and rng.random() < 0.45:
                    from_party, to_party = edge_override
                cusip = disturbed_cusip if disturbed_cusip and rng.random() < 0.55 else rng.choice(cusips)
                quantity = rng.randint(10, 80) * 100_000
                net_amt = quantity * (0.985 + rng.random() * 0.03) * scale
                records.append(
                    {
                        "event_id": f"{business_date:%Y%m%d}-{event_index:08d}",
                        "business_date": business_date,
                        "event_ts": ts,
                        "from_party_id": from_party,
                        "to_party_id": to_party,
                        "cusip": cusip,
                        "quantity": quantity,
                        "net_amt": round(net_amt, 2),
                        "channel": rng.choice(["FICC", "FEDWIRE", "BILATERAL"]),
                        "status": "settled" if rng.random() > 0.03 else "pending",
                    }
                )

    events = pl.DataFrame(records)
    event_root = config.out_dir / "events"
    for business_date, subset in events.partition_by("business_date", as_dict=True).items():
        partition_path = event_root / f"business_date={business_date[0]}"
        partition_path.mkdir(parents=True, exist_ok=True)
        subset.write_parquet(partition_path / "events.parquet")
    return config.out_dir
