"""T10 testi: butun pipeline kichik ma'lumotda, haqiqiy mock API bilan."""
import json
import threading

from mock_api.server import make_server
from shipfast.main import main

HEADER = "shipment_id,customer_phone,carrier_code,origin_city,dest_city,created_at,promised_date,weight_kg,cost,currency,status,updated_at\n"


def test_pipeline_writes_all_files(tmp_path):
    data, out = tmp_path / "data", tmp_path / "new" / "out"
    (data / "events").mkdir(parents=True)
    (data / "carriers.json").write_text(json.dumps({"carriers": [{"code": "SWF", "name": "Swift"}, {"code": "ORZ", "name": "Orzu"}]}))
    (data / "cities.json").write_text(json.dumps({"Tashkent": ["ташкент"]}), encoding="utf-8")
    (data / "shipments.csv").write_text(
        HEADER + "SF-2,,SWF,ташкент,Tashkent,2026-11-03 10:00,,2,7,USD,created,2026-11-03 10:00:00\n"
        "SF-1,901234567,SWF,Tashkent,Tashkent,2026-11-03 10:00,2026-11-05,1500g,12.5,USD,delivered,2026-11-04 10:00:00\n"
        "SF-3,,SWF,Tashkent,Tashkent,2026-11-03 10:00,,2,free,USD,created,2026-11-03 10:00:00\n", encoding="utf-8")
    (data / "events" / "a.jsonl").write_text(
        '{"event_id": "E1", "shipment_id": "SF-1", "type": "delivered", "ts": "2026-11-04T10:30:00+05:00"}\nbroken\n')

    server = make_server(port=0, flaky=False)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        code = main(["--data", str(data), "--out", str(out), "--api-url", f"http://127.0.0.1:{server.server_port}",
                     "--api-key", "dev-key"])
    finally:
        server.shutdown()
        server.server_close()

    def lines(name):
        return (out / name).read_text(encoding="utf-8").splitlines()

    assert code == 0
    assert lines("clean_shipments.csv") == [
        HEADER.strip(),
        "SF-1,+998901234567,SWF,Tashkent,Tashkent,2026-11-03 10:00:00,2026-11-05,1.500,12.50,USD,delivered,2026-11-04 10:00:00",
        "SF-2,,SWF,Tashkent,Tashkent,2026-11-03 10:00:00,,2.000,7.00,USD,created,2026-11-03 10:00:00"]
    assert lines("rejects.csv") == ["row,shipment_id,reason", "3,SF-3,BAD_COST"]
    assert lines("delivery_metrics.csv") == [
        "shipment_id,delivered_at,transit_hours,on_time", "SF-1,2026-11-04 10:30:00,24.50,true", "SF-2,,,"]
    assert lines("carrier_report.csv") == [
        "carrier_code,carrier_name,shipments,delivered,on_time_rate,avg_transit_hours,revenue_usd",
        "ORZ,Orzu,0,0,,,0.00", "SWF,Swift,2,1,1.0000,24.50,19.50"]
    assert json.loads((out / "summary.json").read_text()) == {
        "rows_read": 3, "clean": 2, "rejected": 1, "rejects_by_reason": {"BAD_COST": 1},
        "events": {"files": 1, "lines": 2, "bad_lines": 1, "duplicates": 0, "events": 1}, "customers": 2500}
