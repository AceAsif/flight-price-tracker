import pytest
import requests

import track_prices as tp


def test_real_row_is_not_suspect():
    row = {"gate": "Trip.com", "distance": 860, "found_at": "2026-12-01T14:23:11"}
    assert not tp._is_suspect(row)


def test_fake_row_is_suspect():
    row = {"gate": "", "distance": 0, "found_at": "2026-12-01T00:00:00"}
    assert tp._is_suspect(row)


def test_midnight_with_utc_offset_is_suspect():
    row = {"gate": None, "distance": 0, "found_at": "2026-12-01T00:00:00+00:00"}
    assert tp._is_suspect(row)


class FakeResp:
    def __init__(self, status, payload=None):
        self.status_code, self._payload, self.headers = status, payload, {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._payload


def run_retry(monkeypatch, responses):
    calls = []

    def fake_get(*a, **k):
        calls.append(1)
        r = responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(tp.requests, "get", fake_get)
    monkeypatch.setattr(tp.time, "sleep", lambda s: None)
    return calls


def test_retries_connection_error_and_5xx(monkeypatch):
    calls = run_retry(monkeypatch, [requests.ConnectionError(), FakeResp(503),
                                    FakeResp(200, {"success": True})])
    assert tp._get_with_retry("u", "t", {}) == {"success": True}
    assert len(calls) == 3


def test_other_4xx_not_retried(monkeypatch):
    calls = run_retry(monkeypatch, [FakeResp(401), FakeResp(200, {"success": True})])
    with pytest.raises(requests.HTTPError):
        tp._get_with_retry("u", "t", {})
    assert len(calls) == 1


def test_gives_up_after_max_retries(monkeypatch):
    calls = run_retry(monkeypatch, [requests.Timeout()] * tp.MAX_RETRIES)
    with pytest.raises(requests.Timeout):
        tp._get_with_retry("u", "t", {})
    assert len(calls) == tp.MAX_RETRIES
