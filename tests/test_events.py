"""T5-T6 testlari: read_events va delivery_metrics."""
import datetime as dt
import json

import pandas as pd

from shipfast.events import delivery_metrics, read_events


def event(id, ts="2026-11-03T10:00:00+05:00", **other):
    return json.dumps({"event_id": id, "shipment_id": "SF-1", "type": "delivered", "ts": ts, **other})


def test_read_events(tmp_path):
    (tmp_path / "b.jsonl").write_text("\n".join([
        event("E1", shipment_id="LATE"),                      # takror: a.jsonl dagisi qoladi
        event("E0"),
    ]), encoding="utf-8")
    (tmp_path / "a.jsonl").write_bytes("\n".join([
        event("E3", ts="2026-11-03T10:00:00Z"),               # 15:00 Toshkent
        "", "   ",                                            # bo'sh: sanalmaydi
        event("E1", ts="bad"),                                # buzuq: E1 hali "ko'rilgan" emas
        event("E1"),
        event("E2", ts="2026-11-03T08:00:00+03:00"),
        event("E9")[:30], "[1, 2]", "null", '{"event_id": "E8"}',
        event("E7", shipment_id=""), event("E6", type=None), event("E5", ts=""), event("E4", ts=["x"]),
    ]).encode() + b'\n{"event_id": "\xd0')                    # harf o'rtasidan kesilgan
    (tmp_path / "notes.txt").write_text("ignore me")

    events, stats = read_events(tmp_path)
    assert stats == {"files": 2, "lines": 15, "bad_lines": 10, "duplicates": 1, "events": 4}
    assert list(events.columns) == ["event_id", "shipment_id", "type", "ts"]
    assert list(events.event_id) == ["E0", "E1", "E2", "E3"]
    assert list(events.shipment_id) == ["SF-1"] * 4
    assert list(events.ts) == [dt.datetime(2026, 11, 3, 10)] * 3 + [dt.datetime(2026, 11, 3, 15)]


def test_read_events_from_an_empty_folder(tmp_path):
    events, stats = read_events(str(tmp_path))
    assert list(events.columns) == ["event_id", "shipment_id", "type", "ts"]
    assert stats == {"files": 0, "lines": 0, "bad_lines": 0, "duplicates": 0, "events": 0}


CREATED = dt.datetime(2026, 11, 3, 10)


def metrics(events, status="in_transit", promised=dt.date(2026, 11, 5)):
    clean = pd.DataFrame([{"shipment_id": "SF-1", "created_at": CREATED, "promised_date": promised, "status": status}])
    ev = pd.DataFrame([{"event_id": str(i), "shipment_id": "SF-1", "type": t, "ts": ts} for i, (t, ts) in enumerate(events)],
                      columns=["event_id", "shipment_id", "type", "ts"])
    result = delivery_metrics(clean, ev)
    assert list(result.columns) == ["shipment_id", "delivered_at", "transit_hours", "on_time"]
    return tuple(result.iloc[0])[1:]


def test_earliest_delivery_not_before_creation():
    first = dt.datetime(2026, 11, 5, 23, 59)
    got = metrics([("delivered", dt.datetime(2026, 11, 6)), ("delivered", first),
                   ("delivered", dt.datetime(2026, 11, 3, 9, 59)), ("picked_up", dt.datetime(2026, 11, 3, 11))])
    assert got == (first, 61.98, True)


def test_event_exactly_at_creation_counts():
    assert metrics([("delivered", CREATED)]) == (CREATED, 0.0, True)


def test_late_delivery():
    assert metrics([("delivered", dt.datetime(2026, 11, 6, 0, 0))])[2] is False


def test_cancelled_is_never_delivered():
    assert metrics([("delivered", dt.datetime(2026, 11, 4))], status="cancelled") == (None, None, None)


def test_status_delivered_without_event_is_not_delivered():
    assert metrics([], status="delivered") == (None, None, None)


def test_no_promised_date_means_unknown_on_time():
    assert metrics([("delivered", dt.datetime(2026, 11, 4, 10))], promised=None) == (dt.datetime(2026, 11, 4, 10), 24.0, None)


def test_one_row_per_shipment_sorted():
    clean = pd.DataFrame([{"shipment_id": s, "created_at": CREATED, "promised_date": None, "status": "created"} for s in ("B", "A")])
    ev = pd.DataFrame(columns=["event_id", "shipment_id", "type", "ts"])
    assert list(delivery_metrics(clean, ev).shipment_id) == ["A", "B"]
