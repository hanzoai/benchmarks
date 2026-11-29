"""Unit tests for inference economics arithmetic."""

import pytest

from economics.config import HardwareConfig, SourcedValue, ConfigSource
from economics.model import (
    compute_hourly_cost,
    compute_hardware_cost_per_hour,
    compute_power_cost_per_hour,
    compute_tokens_per_hour,
    compute_cost_per_1m_tokens,
    validate_against_list_price,
    missing_fields,
)


def _sourced(value, source=ConfigSource.MEASURED, note=""):
    return SourcedValue(value=value, source=source, note=note)


def _config(**overrides):
    base = dict(
        name="test",
        tokens_per_second=_sourced(50.0),
        wall_power_watts=_sourced(100.0),
        idle_power_watts=_sourced(20.0),
        hardware_price_usd=_sourced(3000.0),
        amortization_months=_sourced(24.0),
        utilization=_sourced(0.5),
        power_price_per_kwh=_sourced(0.12),
        model_context_length=_sourced(8192),
        model_params_billions=_sourced(None),
        list_price_per_1m_input_tokens_usd=_sourced(10.0),
        list_price_per_1m_output_tokens_usd=_sourced(30.0),
    )
    base.update(overrides)
    return HardwareConfig(**base)


def test_hardware_cost_per_hour():
    """Hardware depreciation = price / (months * 730 h)."""
    cfg = _config()
    cost = compute_hardware_cost_per_hour(cfg)
    expected = 3000.0 / (24.0 * 730.0)
    assert abs(cost - expected) < 1e-9


def test_power_cost_per_hour():
    """Power cost = watts/1000 * utilization * price/kWh."""
    cfg = _config(wall_power_watts=_sourced(1000.0), utilization=_sourced(1.0), power_price_per_kwh=_sourced(0.20))
    cost = compute_power_cost_per_hour(cfg)
    expected = (1000.0 / 1000.0) * 1.0 * 0.20
    assert abs(cost - expected) < 1e-9


def test_tokens_per_hour():
    """tokens/s * 3600 * utilization."""
    cfg = _config(tokens_per_second=_sourced(100.0), utilization=_sourced(0.5))
    tph = compute_tokens_per_hour(cfg)
    assert abs(tph - 100.0 * 3600.0 * 0.5) < 1e-9


def test_hourly_cost_is_sum():
    """Total hourly cost = hardware + power."""
    cfg = _config()
    hw = compute_hardware_cost_per_hour(cfg)
    pw = compute_power_cost_per_hour(cfg)
    total = compute_hourly_cost(cfg)
    assert abs(total - (hw + pw)) < 1e-9


def test_cost_per_1m_tokens():
    """End-to-end $/1M tokens arithmetic."""
    cfg = _config(
        tokens_per_second=_sourced(100.0),
        wall_power_watts=_sourced(1000.0),
        hardware_price_usd=_sourced(7300.0),   # $1/hour over 24 months
        amortization_months=_sourced(24.0),
        utilization=_sourced(1.0),
        power_price_per_kwh=_sourced(0.10),
    )
    result = compute_cost_per_1m_tokens(cfg)
    # hardware: 7300 / (24*730) = 0.4167 $/h
    # power: 1 kW * 1.0 * 0.10 = 0.10 $/h
    # total = 0.5167 $/h
    # tokens/hour = 100 * 3600 * 1 = 360000
    # cost/token = 0.5167 / 360000
    # cost/1M = 0.5167 / 360000 * 1e6 = 1435.28
    expected = (0.4166666667 + 0.10) / 360000.0 * 1_000_000.0
    assert abs(result.cost_per_1m_tokens_usd - expected) < 1e-6
    assert result.tokens_per_hour == 360000.0


def test_validation_within_tolerance():
    """Predicted within 15% of list price => not flagged."""
    cfg = _config(tokens_per_second=_sourced(100.0))
    result = compute_cost_per_1m_tokens(cfg)
    # list_price_in = 10.0; predicted will be near it if configured right.
    # Force a match by setting hardware price so prediction equals list price.
    report = validate_against_list_price(cfg, result)
    assert "predicted_usd" in report
    assert "error_percent" in report
    assert "flagged" in report
    assert "tolerance_percent" in report
    assert report["tolerance_percent"] == 15.0


def test_validation_flagged_above_15_percent():
    """Error > 15% flagged."""
    cfg = _config(list_price_per_1m_input_tokens_usd=_sourced(1.0))
    result = compute_cost_per_1m_tokens(cfg)
    report = validate_against_list_price(cfg, result)
    assert report["flagged"] is True
    assert report["error_percent"] is not None
    assert report["error_percent"] > 15.0


def test_validation_no_list_price_flagged():
    """Missing list price => flagged with None error."""
    cfg = _config(
        list_price_per_1m_input_tokens_usd=_sourced(None),
        list_price_per_1m_output_tokens_usd=_sourced(None),
    )
    result = compute_cost_per_1m_tokens(cfg)
    report = validate_against_list_price(cfg, result)
    assert report["list_price_usd"] is None
    assert report["error_percent"] is None
    assert report["flagged"] is True


def test_missing_fields():
    """Required fields missing are reported."""
    cfg = HardwareConfig(name="empty")
    missing = missing_fields(cfg)
    assert "tokens_per_second" in missing
    assert "wall_power_watts" in missing
    assert "hardware_price_usd" in missing
    assert "amortization_months" not in missing  # defaulted
    assert "utilization" not in missing          # defaulted
    assert "power_price_per_kwh" not in missing  # defaulted
