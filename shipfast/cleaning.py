"""T4: shipment cleaning."""
from __future__ import annotations

import json
import pathlib

import pandas as pd

from .parsing import normalize_phone, parse_amount, parse_date, parse_datetime, parse_weight

CLEAN_COLUMNS = ["shipment_id", "customer_phone", "carrier_code", "origin_city", "dest_city", "created_at",
                 "promised_date", "weight_kg", "cost", "currency", "status", "updated_at"]
VALID_STATUSES = {"created", "in_transit", "delivered", "cancelled", "lost"}


def load_reference(data_dir) -> tuple[list[dict], dict]:
    """Given: returns (carriers, cities) from carriers.json and cities.json."""
    d = pathlib.Path(data_dir)
    carriers = json.loads((d / "carriers.json").read_text(encoding="utf-8"))["carriers"]
    cities = json.loads((d / "cities.json").read_text(encoding="utf-8"))
    return carriers, cities


def read_shipments(path) -> pd.DataFrame:
    """Given: every column as a string, empty cells as "" (not NaN)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")


def clean_shipments(raw: pd.DataFrame, carriers: list[dict], cities: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """T4. Returns (clean, rejects). See TASKS.md for the exact rules, columns and order."""
    carrier_codes = {carrier["code"].strip().upper() for carrier in carriers}
    city_names = _city_lookup(cities)

    clean_rows = []
    reject_rows = []

    latest = {}
    for number, row in enumerate(raw.to_dict("records"), start=1):
        shipment_id = row["shipment_id"].strip()
        if not shipment_id:
            reject_rows.append({"row": number, "shipment_id": "", "reason": "MISSING_ID"})
            continue
        updated_at = parse_datetime(row["updated_at"])
        if shipment_id not in latest or updated_at >= latest[shipment_id]["updated_at"]:
            latest[shipment_id] = {"number": number, "updated_at": updated_at, "row": row}

    for shipment_id, version in latest.items():
        values, reason = _validate(version["row"], carrier_codes, city_names)
        if reason:
            reject_rows.append({"row": version["number"], "shipment_id": shipment_id, "reason": reason})
        else:
            values["shipment_id"] = shipment_id
            values["updated_at"] = version["updated_at"]
            clean_rows.append(values)

    clean = pd.DataFrame(clean_rows, columns=CLEAN_COLUMNS, dtype=object)
    clean = clean.astype({"created_at": "datetime64[us]", "updated_at": "datetime64[us]", "weight_kg": float})
    clean = clean.sort_values("shipment_id", ignore_index=True)

    rejects = pd.DataFrame(reject_rows, columns=["row", "shipment_id", "reason"])
    rejects = rejects.astype({"row": int})
    rejects = rejects.sort_values("row", ignore_index=True)
    return clean, rejects


def _city_lookup(cities: dict) -> dict:
    lookup = {}
    for canonical, aliases in cities.items():
        lookup[canonical.strip().casefold()] = canonical
        for alias in aliases:
            lookup[alias.strip().casefold()] = canonical
    return lookup


def _validate(row: dict, carrier_codes: set, city_names: dict) -> tuple[dict | None, str | None]:
    try:
        created_at = parse_datetime(row["created_at"])
        promised_date = parse_date(row["promised_date"])
    except ValueError:
        return None, "BAD_DATE"
    if created_at is None:
        return None, "BAD_DATE"

    try:
        weight = parse_weight(row["weight_kg"])
    except ValueError:
        return None, "BAD_WEIGHT"
    if weight is None or weight <= 0:
        return None, "BAD_WEIGHT"

    try:
        cost = parse_amount(row["cost"])
    except ValueError:
        return None, "BAD_COST"
    if cost is None or cost <= 0:
        return None, "BAD_COST"

    carrier_code = row["carrier_code"].strip().upper()
    if carrier_code not in carrier_codes:
        return None, "UNKNOWN_CARRIER"

    origin_city = city_names.get(row["origin_city"].strip().casefold())
    dest_city = city_names.get(row["dest_city"].strip().casefold())
    if origin_city is None or dest_city is None:
        return None, "UNKNOWN_CITY"

    status = row["status"].strip().lower().replace("-", "_").replace(" ", "_")
    if status == "canceled":
        status = "cancelled"
    if status not in VALID_STATUSES:
        return None, "BAD_STATUS"

    values = {
        "customer_phone": normalize_phone(row["customer_phone"]),
        "carrier_code": carrier_code,
        "origin_city": origin_city,
        "dest_city": dest_city,
        "created_at": created_at,
        "promised_date": promised_date,
        "weight_kg": weight,
        "cost": cost,
        "currency": row["currency"].strip().upper(),
        "status": status,
    }
    return values, None
