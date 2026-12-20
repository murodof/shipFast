"""T8 testlari: carrier_report."""
import datetime as dt
from decimal import Decimal

import pandas as pd

from shipfast.report import REPORT_COLUMNS, carrier_report

CARRIERS = [{"code": "SWF", "name": "Swift"}, {"code": "ORZ", "name": "Orzu"}, {"code": "KRV", "name": "Karvon"}]
RATES = {"UZS": 12800.0, "KZT": 500.0, "USD": 1.0}


def test_report():
    day = dt.datetime(2026, 11, 3, 10)
    clean = pd.DataFrame([
        ("S1", "SWF", "delivered", Decimal("128000.00"), "UZS", day),    # 10 $
        ("S2", "SWF", "in_transit", Decimal("5.55"), "USD", day),
        ("S3", "SWF", "delivered", Decimal("1000.00"), "KZT", day),      # 2 $
        ("S4", "SWF", "created", Decimal("1.00"), "USD", day),
        ("S5", "SWF", "cancelled", Decimal("999.00"), "USD", day),
        ("S6", "ORZ", "created", Decimal("3.00"), "USD", day),
    ], columns=["shipment_id", "carrier_code", "status", "cost", "currency", "created_at"])
    metrics = pd.DataFrame([
        ("S6", None, None, None),
        ("S1", day, 10.0, True), ("S2", day, 20.5, False), ("S3", day, 30.0, True), ("S4", day, 1.11, None),
        ("S5", None, None, None),
    ], columns=["shipment_id", "delivered_at", "transit_hours", "on_time"], dtype=object)
    asked = []

    def get_rate(date, currency):
        asked.append((date, currency))
        return RATES[currency]

    report = carrier_report(clean, metrics, CARRIERS, get_rate)
    assert list(report.columns) == REPORT_COLUMNS
    assert list(report.itertuples(index=False, name=None)) == [
        ("KRV", "Karvon", 0, 0, None, None, 0.0),
        ("ORZ", "Orzu", 1, 0, None, None, 3.0),
        ("SWF", "Swift", 4, 4, 0.6667, 15.4, 18.55),
    ]
    assert all(type(date) is dt.date for date, _ in asked)


def test_report_without_shipments():
    clean = pd.DataFrame(columns=["shipment_id", "carrier_code", "status", "cost", "currency", "created_at"])
    metrics = pd.DataFrame(columns=["shipment_id", "delivered_at", "transit_hours", "on_time"])
    report = carrier_report(clean, metrics, CARRIERS, None)
    assert list(report.carrier_code) == ["KRV", "ORZ", "SWF"]
    assert list(report.revenue_usd) == [0.0, 0.0, 0.0]
