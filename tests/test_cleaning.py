"""T4 testlari: clean_shipments."""
import datetime as dt
from decimal import Decimal

import pandas as pd
import pytest

from shipfast.cleaning import CLEAN_COLUMNS, clean_shipments

CARRIERS = [{"code": "SWF", "name": "Swift", "active": True}, {"code": "OLD", "name": "Old", "active": False}]
CITIES = {"Tashkent": ["toshkent", "ташкент"], "Bukhara": ["buxoro"]}
GOOD = {"shipment_id": "SF-1", "customer_phone": "90-123-45-67", "carrier_code": "SWF", "origin_city": "Tashkent",
        "dest_city": "Bukhara", "created_at": "2026-11-03 10:00:00", "promised_date": "2026-11-05",
        "weight_kg": "1.5", "cost": "125 000", "currency": "UZS", "status": "Delivered",
        "updated_at": "2026-11-04 10:00:00"}


def run(*changes):
    return clean_shipments(pd.DataFrame([{**GOOD, **c} for c in changes]), CARRIERS, CITIES)


def reasons(rejects):
    return list(rejects.itertuples(index=False, name=None))


def test_normalises_every_column():
    clean, rejects = run({"shipment_id": " SF-1 ", "carrier_code": " swf ", "origin_city": " ТАШКЕНТ ",
                          "dest_city": "BUXORO", "currency": " uzs ", "status": " IN-TRANSIT "})
    assert list(clean.columns) == CLEAN_COLUMNS
    assert rejects.empty and list(rejects.columns) == ["row", "shipment_id", "reason"]
    assert clean.iloc[0].to_dict() == {
        "shipment_id": "SF-1", "customer_phone": "+998901234567", "carrier_code": "SWF", "origin_city": "Tashkent",
        "dest_city": "Bukhara", "created_at": dt.datetime(2026, 11, 3, 10), "promised_date": dt.date(2026, 11, 5),
        "weight_kg": 1.5, "cost": Decimal("125000.00"), "currency": "UZS", "status": "in_transit",
        "updated_at": dt.datetime(2026, 11, 4, 10)}


def test_missing_optional_values_are_none():
    clean, _ = run({"customer_phone": "n/a", "promised_date": ""})
    assert clean.loc[0, "customer_phone"] is None
    assert clean.loc[0, "promised_date"] is None


@pytest.mark.parametrize("change, reason", [
    ({"created_at": ""}, "BAD_DATE"),
    ({"created_at": "31.11.2026 10:00"}, "BAD_DATE"),
    ({"promised_date": "soon"}, "BAD_DATE"),
    ({"weight_kg": ""}, "BAD_WEIGHT"),
    ({"weight_kg": "heavy"}, "BAD_WEIGHT"),
    ({"weight_kg": "0"}, "BAD_WEIGHT"),
    ({"cost": "n/a"}, "BAD_COST"),
    ({"cost": "free"}, "BAD_COST"),
    ({"cost": "-5"}, "BAD_COST"),
    ({"carrier_code": "XXX"}, "UNKNOWN_CARRIER"),
    ({"origin_city": "Paris"}, "UNKNOWN_CITY"),
    ({"dest_city": ""}, "UNKNOWN_CITY"),
    ({"status": "teleported"}, "BAD_STATUS"),
])
def test_reject_reasons(change, reason):
    clean, rejects = run(change)
    assert clean.empty and list(clean.columns) == CLEAN_COLUMNS
    assert reasons(rejects) == [(1, "SF-1", reason)]


def test_first_reason_wins():
    order = [({"created_at": ""}, "BAD_DATE"), ({"weight_kg": "0"}, "BAD_WEIGHT"), ({"cost": ""}, "BAD_COST"),
             ({"carrier_code": "X"}, "UNKNOWN_CARRIER"), ({"dest_city": "X"}, "UNKNOWN_CITY"), ({"status": "X"}, "BAD_STATUS")]
    for i, (_, reason) in enumerate(order):
        broken = {k: v for change, _ in order[i:] for k, v in change.items()}
        assert reasons(run(broken)[1]) == [(1, "SF-1", reason)]


def test_missing_ids_are_all_rejected_with_row_numbers():
    clean, rejects = run({}, {"shipment_id": ""}, {"shipment_id": "  "})
    assert list(clean.shipment_id) == ["SF-1"]
    assert reasons(rejects) == [(2, "", "MISSING_ID"), (3, "", "MISSING_ID")]


def test_latest_version_wins_and_ties_go_to_the_later_row():
    clean, rejects = run(
        {"cost": "1", "updated_at": "2026-11-09 00:00:00"}, {"cost": "2", "updated_at": "2026-11-08 00:00:00"},
        {"shipment_id": "SF-0", "cost": "3"}, {"shipment_id": " SF-0", "cost": "4"})
    assert list(zip(clean.shipment_id, clean.cost)) == [("SF-0", Decimal("4.00")), ("SF-1", Decimal("1.00"))]
    assert rejects.empty


def test_invalid_latest_version_rejects_the_shipment():
    clean, rejects = run({}, {"cost": "free", "updated_at": "2026-11-05 00:00:00"})
    assert clean.empty
    assert reasons(rejects) == [(2, "SF-1", "BAD_COST")]


def test_inactive_carrier_and_canceled_spelling_are_valid():
    clean, _ = run({"carrier_code": "old", "status": "Canceled"})
    assert (clean.loc[0, "carrier_code"], clean.loc[0, "status"]) == ("OLD", "cancelled")
