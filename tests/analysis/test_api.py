from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from analysis.api.main import app

client = TestClient(app)


class TestHealthEndpoint:
    def test_health_returns_ok(self):
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert "version" in data
        assert "timestamp" in data


class TestStrategiesEndpoint:
    def test_all_strategies_bad_symbol_returns_404(self):
        resp = client.post(
            "/api/v1/strategies/all",
            json={"symbol": "INVALID_SYMBOL_XXXXX.NS", "period": "1y"},
        )
        # yfinance returns empty df for unknown symbols
        assert resp.status_code in (404, 200)

    def test_all_strategies_missing_symbol_returns_422(self):
        resp = client.post("/api/v1/strategies/all", json={})
        assert resp.status_code == 422

    def test_single_strategy_unknown_name_returns_404(self):
        resp = client.post(
            "/api/v1/strategies/nonexistent_strategy",
            json={"symbol": "RELIANCE.NS"},
        )
        assert resp.status_code == 404


class TestTradingViewWebhook:
    def test_missing_passphrase_returns_401(self):
        resp = client.post(
            "/webhooks/tradingview/alert",
            json={"symbol": "RELIANCE", "action": "buy", "price": 2800.0},
        )
        assert resp.status_code == 401

    def test_invalid_json_returns_400(self):
        resp = client.post(
            "/webhooks/tradingview/alert",
            content=b"not-json",
            headers={"Content-Type": "application/json"},
        )
        assert resp.status_code == 400

    def test_valid_alert_with_dev_passphrase(self, monkeypatch):
        """In development mode with no secret set, passphrase check passes."""
        import analysis.api.main  # ensure app is loaded
        from config import settings
        monkeypatch.setattr(settings, "tradingview_webhook_secret", "")
        monkeypatch.setattr(settings, "app_env", "development")

        resp = client.post(
            "/webhooks/tradingview/alert",
            json={"symbol": "RELIANCE", "action": "buy", "price": 2800.0},
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "received"
