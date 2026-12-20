"""T9 testlari. Kerak: docker compose up -d. Alohida vaqtinchalik baza ishlatiladi, asosiy bazaga tegilmaydi."""
import datetime as dt
import os
from decimal import Decimal

import pandas as pd
import psycopg
import pytest

from shipfast.cleaning import CLEAN_COLUMNS
from shipfast.load import load_shipments

SERVER = os.environ.get("SHIPFAST_TEST_DSN", "postgresql://shipfast:shipfast@localhost:5433/shipfast")
DB = "shipfast_pytest"


@pytest.fixture
def dsn():
    try:
        admin = psycopg.connect(SERVER, autocommit=True, connect_timeout=2)
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL ishlamayapti")
    with admin:
        admin.execute(f"DROP DATABASE IF EXISTS {DB}")
        admin.execute(f"CREATE DATABASE {DB}")
        yield psycopg.conninfo.make_conninfo(SERVER, dbname=DB)
        admin.execute(f"DROP DATABASE {DB} WITH (FORCE)")


def shipments(*changes):
    base = {"shipment_id": "SF-1", "customer_phone": None, "carrier_code": "SWF", "origin_city": "Tashkent",
            "dest_city": "Bukhara", "created_at": dt.datetime(2026, 11, 3, 10), "promised_date": None, "weight_kg": 1.5,
            "cost": Decimal("10.00"), "currency": "USD", "status": "created", "updated_at": dt.datetime(2026, 11, 4)}
    frame = pd.DataFrame([{**base, **c} for c in changes], columns=CLEAN_COLUMNS, dtype=object)
    return frame.astype({"created_at": "datetime64[us]", "updated_at": "datetime64[us]", "weight_kg": float})


def rows(dsn):
    with psycopg.connect(dsn) as conn:
        return conn.execute("SELECT shipment_id, status, updated_at FROM shipfast.shipments ORDER BY 1").fetchall()


def test_insert_stores_every_column(dsn):
    load_shipments(shipments({}, {"shipment_id": "SF-2", "customer_phone": "+998901234567",
                                  "promised_date": dt.date(2026, 11, 5)}), dsn)
    with psycopg.connect(dsn) as conn:
        first, second = conn.execute("SELECT * FROM shipfast.shipments ORDER BY 1").fetchall()
    assert first == ("SF-1", None, "SWF", "Tashkent", "Bukhara", dt.datetime(2026, 11, 3, 10), None, Decimal("1.500"),
                     Decimal("10.00"), "USD", "created", dt.datetime(2026, 11, 4))
    assert second[1] == "+998901234567" and second[6] == dt.date(2026, 11, 5)


def test_rerun_and_older_data_change_nothing_but_newer_wins(dsn):
    old, stored, new = dt.datetime(2026, 11, 3), dt.datetime(2026, 11, 4), dt.datetime(2026, 11, 5)
    for _ in range(2):
        load_shipments(shipments({}), dsn)
    load_shipments(shipments({"status": "lost", "updated_at": old}), dsn)
    load_shipments(shipments({"status": "lost", "updated_at": stored}), dsn)
    assert rows(dsn) == [("SF-1", "created", stored)]
    load_shipments(shipments({"status": "delivered", "updated_at": new}), dsn)
    assert rows(dsn) == [("SF-1", "delivered", new)]


def test_empty_frame(dsn):
    load_shipments(shipments(), dsn)
    assert rows(dsn) == []
