from __future__ import annotations

import pytest
import pandas as pd

from analysis.technical import compute_indicators


class TestComputeIndicators:
    def test_returns_dict(self, bullish_data):
        result = compute_indicators(bullish_data)
        assert isinstance(result, dict)

    def test_contains_expected_keys(self, bullish_data):
        result = compute_indicators(bullish_data)
        expected = ["close", "rsi_14", "atr_14", "bb_upper", "bb_lower"]
        for key in expected:
            assert key in result, f"Missing key: {key}"

    def test_close_matches_last_bar(self, bullish_data):
        result = compute_indicators(bullish_data)
        assert result["close"] == round(bullish_data["close"].iloc[-1], 2)

    def test_no_none_values_returned(self, bullish_data):
        """None values should be filtered out of the output dict."""
        result = compute_indicators(bullish_data)
        assert None not in result.values()

    def test_insufficient_data_returns_partial_dict(self):
        """Short data may not have all indicators — must not raise."""
        short_df = pd.DataFrame(
            {"open": [100.0], "high": [105.0], "low": [99.0], "close": [102.0], "volume": [1_000_000]},
            index=pd.date_range("2024-01-01", periods=1, freq="D"),
        )
        result = compute_indicators(short_df)
        assert isinstance(result, dict)
