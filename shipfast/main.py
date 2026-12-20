"""T10: the pipeline.

    python -m shipfast.main --data data --out out --api-url http://localhost:8000 --api-key dev-key [--dsn ...]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

import pandas as pd

from .api import ApiClient
from .cleaning import clean_shipments, load_reference, read_shipments
from .events import delivery_metrics, read_events
from .load import load_shipments
from .report import carrier_report


DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"


def format_column(column, spec: str) -> list:
    return [None if pd.isna(value) else format(value, spec) for value in column]


def write_csv(frame: pd.DataFrame, path: pathlib.Path) -> None:
    frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")


def write_clean(clean: pd.DataFrame, path: pathlib.Path) -> None:
    table = clean.copy()
    table["created_at"] = format_column(clean["created_at"], DATETIME_FORMAT)
    table["promised_date"] = format_column(clean["promised_date"], DATE_FORMAT)
    table["weight_kg"] = format_column(clean["weight_kg"], ".3f")
    table["cost"] = format_column(clean["cost"], ".2f")
    table["updated_at"] = format_column(clean["updated_at"], DATETIME_FORMAT)
    write_csv(table, path)


def write_metrics(metrics: pd.DataFrame, path: pathlib.Path) -> None:
    table = metrics.copy()
    table["delivered_at"] = format_column(metrics["delivered_at"], DATETIME_FORMAT)
    table["transit_hours"] = format_column(metrics["transit_hours"], ".2f")
    table["on_time"] = metrics["on_time"].map({True: "true", False: "false"})
    write_csv(table, path)


def write_report(report: pd.DataFrame, path: pathlib.Path) -> None:
    table = report.copy()
    table["on_time_rate"] = format_column(report["on_time_rate"], ".4f")
    table["avg_transit_hours"] = format_column(report["avg_transit_hours"], ".2f")
    table["revenue_usd"] = format_column(report["revenue_usd"], ".2f")
    write_csv(table, path)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--api-url", required=True)
    ap.add_argument("--api-key", required=True)
    ap.add_argument("--dsn", help="optional: also load the clean shipments into PostgreSQL")
    args = ap.parse_args(argv)

    data = pathlib.Path(args.data)
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    carriers, cities = load_reference(data)
    raw = read_shipments(data / "shipments.csv")
    clean, rejects = clean_shipments(raw, carriers, cities)

    events, event_stats = read_events(data / "events")
    metrics = delivery_metrics(clean, events)

    client = ApiClient(args.api_url, args.api_key)
    report = carrier_report(clean, metrics, carriers, client.get_rate)
    customers = client.get_all_customers()

    if args.dsn:
        load_shipments(clean, args.dsn)

    write_clean(clean, out / "clean_shipments.csv")
    write_csv(rejects, out / "rejects.csv")
    write_metrics(metrics, out / "delivery_metrics.csv")
    write_report(report, out / "carrier_report.csv")

    rejects_by_reason = {}
    for reason in sorted(rejects["reason"]):
        rejects_by_reason[reason] = rejects_by_reason.get(reason, 0) + 1

    summary = {
        "rows_read": len(raw),
        "clean": len(clean),
        "rejected": len(rejects),
        "rejects_by_reason": rejects_by_reason,
        "events": event_stats,
        "customers": len(customers),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
