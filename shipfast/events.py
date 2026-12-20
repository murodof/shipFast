"""T5–T6: tracking events and delivery metrics."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import parse_datetime

EVENT_COLUMNS = ["event_id", "shipment_id", "type", "ts"]
METRIC_COLUMNS = ["shipment_id", "delivered_at", "transit_hours", "on_time"]


def read_events(folder) -> tuple[pd.DataFrame, dict]:
    """T5. Read every *.jsonl file in folder -> (events DataFrame, stats dict)."""
    files = [path for path in pathlib.Path(folder).glob("*.jsonl") if path.is_file()]
    files.sort(key=lambda path: path.name)

    lines = 0
    bad_lines = 0
    duplicates = 0
    seen = set()
    rows = []

    for path in files:
        with open(path, "rb") as file:
            for line in file:
                if not line.strip():
                    continue
                lines += 1
                try:
                    event = _parse_event(line)
                except ValueError:
                    bad_lines += 1
                    continue
                if event["event_id"] in seen:
                    duplicates += 1
                    continue
                seen.add(event["event_id"])
                rows.append(event)

    events = pd.DataFrame(rows, columns=EVENT_COLUMNS).astype({"ts": "datetime64[us]"})
    events = events.sort_values(["ts", "event_id"], ignore_index=True)
    stats = {
        "files": len(files),
        "lines": lines,
        "bad_lines": bad_lines,
        "duplicates": duplicates,
        "events": len(events),
    }
    return events, stats


def _parse_event(line: bytes) -> dict:
    data = json.loads(line.decode("utf-8"))
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")

    event = {}
    for column in EVENT_COLUMNS:
        value = data.get(column)
        if value is None or not str(value).strip():
            raise ValueError(f"missing {column}")
        event[column] = str(value)
    event["ts"] = parse_datetime(event["ts"])
    return event


def delivery_metrics(clean: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """T6. One row per clean shipment: shipment_id, delivered_at, transit_hours, on_time."""
    delivered = events[events["type"] == "delivered"]
    delivered_times = {}
    for shipment_id, ts in zip(delivered["shipment_id"], delivered["ts"]):
        delivered_times.setdefault(shipment_id, []).append(ts)

    rows = []
    for shipment in clean.sort_values("shipment_id").itertuples(index=False):
        delivered_at = None
        transit_hours = None
        on_time = None

        if shipment.status != "cancelled":
            for ts in delivered_times.get(shipment.shipment_id, []):
                if ts < shipment.created_at:
                    continue
                if delivered_at is None or ts < delivered_at:
                    delivered_at = ts

        if delivered_at is not None:
            seconds = (delivered_at - shipment.created_at).total_seconds()
            transit_hours = round(seconds / 3600, 2)
            if not pd.isna(shipment.promised_date):
                on_time = delivered_at.date() <= shipment.promised_date

        rows.append([shipment.shipment_id, delivered_at, transit_hours, on_time])

    return pd.DataFrame(rows, columns=METRIC_COLUMNS, dtype=object)
