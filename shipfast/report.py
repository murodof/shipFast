"""T8: carrier report."""
from __future__ import annotations

import pandas as pd

REPORT_COLUMNS = ["carrier_code", "carrier_name", "shipments", "delivered", "on_time_rate",
                  "avg_transit_hours", "revenue_usd"]


def carrier_report(clean: pd.DataFrame, metrics: pd.DataFrame, carriers: list[dict], get_rate) -> pd.DataFrame:
    """T8. One row per carrier in carriers.json, sorted by carrier_code. get_rate(date, currency) -> float."""
    active = clean[clean["status"] != "cancelled"]
    merged = active.merge(metrics, on="shipment_id", how="left")

    rows = []
    for carrier in sorted(carriers, key=lambda c: c["code"]):
        own = merged[merged["carrier_code"] == carrier["code"]]
        hours = own.loc[own["delivered_at"].notna(), "transit_hours"]
        on_time = own["on_time"].dropna()

        on_time_rate = None
        if len(on_time) > 0:
            on_time_count = sum(1 for value in on_time if value)
            on_time_rate = round(on_time_count / len(on_time), 4)

        avg_transit_hours = None
        if len(hours) > 0:
            avg_transit_hours = round(float(hours.sum()) / len(hours), 2)

        revenue = 0.0
        for cost, currency, created_at in zip(own["cost"], own["currency"], own["created_at"]):
            revenue += float(cost) / get_rate(created_at.date(), currency)

        rows.append({
            "carrier_code": carrier["code"],
            "carrier_name": carrier["name"],
            "shipments": len(own),
            "delivered": len(hours),
            "on_time_rate": on_time_rate,
            "avg_transit_hours": avg_transit_hours,
            "revenue_usd": round(revenue, 2),
        })

    report = pd.DataFrame(rows, columns=REPORT_COLUMNS, dtype=object)
    return report.astype({"shipments": int, "delivered": int, "revenue_usd": float})
