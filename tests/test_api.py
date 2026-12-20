"""T7 testlari: ApiClient haqiqiy lokal HTTP serverga qarshi (requests mock qilinmagan)."""
import datetime as dt
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from shipfast.api import ApiClient, ApiError

DAY = dt.date(2026, 11, 3)


@pytest.fixture
def api():
    """Navbatdagi javoblarni (status, body, headers, delay) beradigan server; so'rovlarni yozib boradi."""
    replies, seen, waits = [], [], []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen.append((self.path, self.headers.get("X-API-Key")))
            status, body, headers, delay = replies.pop(0) if len(replies) > 1 else replies[0]
            time.sleep(delay)
            raw = json.dumps(body).encode()
            try:
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()

    class Api:
        requests, sleeps = seen, waits
        client = ApiClient(f"http://127.0.0.1:{server.server_port}", "secret", timeout=0.3, sleep=waits.append)

        @staticmethod
        def reply(status, body=None, headers=None, delay=0):
            """Oxirgi qo'shilgan javob cheksiz takrorlanadi."""
            replies.append((status, body, headers or {}, delay))

    yield Api
    server.shutdown()
    server.server_close()


def test_success_sends_key_and_params(api):
    api.reply(200, {"ok": 1})
    assert api.client.get_json("/x", {"a": "b"}) == {"ok": 1}
    assert api.requests == [("/x?a=b", "secret")]
    assert api.sleeps == []


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_retries_until_max_with_exponential_backoff(api, status):
    api.reply(status)
    with pytest.raises(ApiError) as error:
        api.client.get_json("/x")
    assert error.value.status == status
    assert len(api.requests) == 5
    assert api.sleeps == [0.5, 1.0, 2.0, 4.0]


def test_retry_after_replaces_backoff_for_that_wait_only(api):
    api.reply(503)
    api.reply(429, headers={"Retry-After": "7"})
    api.reply(500)
    api.reply(200, "done")
    assert api.client.get_json("/x") == "done"
    assert api.sleeps == [0.5, 7.0, 2.0]


def test_timeout_is_retried(api):
    api.reply(200, "slow", delay=0.8)
    api.reply(200, "fast")
    assert api.client.get_json("/x") == "fast"
    assert api.sleeps == [0.5]


def test_connection_error_has_no_status():
    waits = []
    client = ApiClient("http://127.0.0.1:9", "k", max_retries=2, sleep=waits.append)
    with pytest.raises(ApiError) as error:
        client.get_json("/x")
    assert error.value.status is None
    assert waits == [0.5, 1.0]


def test_status_is_from_the_last_attempt(api):
    api.reply(503)
    api.reply(200, delay=0.8)
    api.client.max_retries = 1
    with pytest.raises(ApiError) as error:
        api.client.get_json("/x")
    assert error.value.status is None


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_other_errors_are_not_retried(api, status):
    api.reply(status)
    with pytest.raises(ApiError) as error:
        api.client.get_json("/x")
    assert error.value.status == status
    assert len(api.requests) == 1 and api.sleeps == []


def test_rates_are_cached(api):
    api.reply(200, {"rates": {"UZS": 12800}})
    assert api.client.get_rates(DAY) == {"UZS": 12800}
    assert api.client.get_rate(DAY, "UZS") == 12800.0
    assert isinstance(api.client.get_rate(DAY, "UZS"), float)
    assert [path for path, _ in api.requests] == ["/rates?date=2026-11-03"]


def test_rates_fall_back_to_previous_days_and_cache_the_result(api):
    api.reply(404)
    api.reply(404)
    api.reply(200, {"rates": {"UZS": 1}})
    for _ in range(2):
        assert api.client.get_rates(DAY) == {"UZS": 1}
    assert [path[-10:] for path, _ in api.requests] == ["2026-11-03", "2026-11-02", "2026-11-01"]


def test_rates_go_back_at_most_seven_days(api):
    api.reply(404)
    with pytest.raises(ApiError) as error:
        api.client.get_rates(DAY)
    assert error.value.status == 404
    assert [path[-10:] for path, _ in api.requests][-1] == "2026-10-27"
    assert len(api.requests) == 8


def test_only_404_falls_back(api):
    api.reply(401)
    with pytest.raises(ApiError) as error:
        api.client.get_rates(DAY)
    assert error.value.status == 401
    assert len(api.requests) == 1


def test_usd_needs_no_request(api):
    assert api.client.get_rate(DAY, "USD") == 1.0
    assert api.requests == []


def test_all_customers_follow_next_page(api):
    api.reply(200, {"items": [1, 2], "next_page": 2})
    api.reply(200, {"items": [3], "next_page": None})
    assert api.client.get_all_customers() == [1, 2, 3]
    assert [path for path, _ in api.requests] == ["/customers?page=1", "/customers?page=2"]
