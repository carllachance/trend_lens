from __future__ import annotations

from datetime import date, datetime, timedelta

import polars as pl

from trend_lens.agent.investigator import InvestigationService


def test_investigation_supports_mapped_parquet_fields(tmp_path):
    rows = []
    base_ts = datetime(2026, 4, 3, 9, 30, 0)
    for idx in range(200):
        rows.append(
            {
                "trade_id": f"T{idx:04d}",
                "trade_date": "2026-04-03",
                "timestamp": (base_ts + timedelta(seconds=idx % 60)).isoformat(),
                "seller": "P001" if idx < 80 else "P002",
                "buyer": "P003" if idx < 80 else "P004",
                "security_id": "91282C001",
                "qty": 1000000,
                "amount": 1000000 + idx,
                "venue": "FICC",
                "state": "settled",
            }
        )
    source_path = tmp_path / "mapped.parquet"
    pl.DataFrame(rows).write_parquet(source_path)

    service = InvestigationService(data_root=str(tmp_path))
    mapping = {
        "event_id": "trade_id",
        "business_date": "trade_date",
        "event_ts": "timestamp",
        "from_party_id": "seller",
        "to_party_id": "buyer",
        "cusip": "security_id",
        "quantity": "qty",
        "net_amt": "amount",
        "channel": "venue",
        "status": "state",
    }

    dates = service.available_business_dates(source_mode="mapped", source_path=str(source_path), mapping=mapping)
    assert dates == [date(2026, 4, 3)]

