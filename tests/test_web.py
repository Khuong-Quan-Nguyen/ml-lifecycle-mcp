import pytest
from starlette.testclient import TestClient

from ml_lifecycle_mcp.web import app, audit


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Point the shared audit logger at a scratch file so tests don't pollute
    # (or depend on) the real audit_log.jsonl.
    monkeypatch.setattr(audit, "log_path", tmp_path / "audit_log.jsonl")
    return TestClient(app)


def test_index_page_is_served(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "forecast console" in res.text


def test_forecast_endpoint_happy_path(client):
    res = client.post(
        "/api/forecast",
        json={"values": [1, 2, 3, 4, 5, 6, 7, 8], "horizon": 3},
    )
    assert res.status_code == 200
    body = res.json()
    assert len(body["forecast"]) == 3
    assert "method" in body


def test_forecast_endpoint_rejects_bad_payload(client):
    res = client.post("/api/forecast", json={"values": "not-a-list", "horizon": 3})
    assert res.status_code == 400


def test_forecast_endpoint_returns_422_for_model_errors(client):
    res = client.post("/api/forecast", json={"values": [1, 2], "horizon": 1})
    assert res.status_code == 422
    assert "error" in res.json()


def test_forecast_calls_are_recorded_in_shared_audit_log(client):
    client.post("/api/forecast", json={"values": [1, 2, 3, 4, 5], "horizon": 2})
    res = client.get("/api/audit?limit=5")
    assert res.status_code == 200
    entries = res.json()["entries"]
    assert len(entries) == 1
    assert entries[0]["tool"] == "forecast_timeseries_web"
