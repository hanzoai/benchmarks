"""
Inference economics core arithmetic.

Computes $/1M tokens from hardware and operational parameters,
and validates predictions against measured list prices.

All arithmetic is deterministic and side-effect free.
"""

from dataclasses import dataclass
from typing import Optional

from .config import ConfigSource, HardwareConfig


@dataclass
class EconomicsResult:
    """Result of an economics computation."""
    hardware_name: str
    cost_per_hour_usd: float
    cost_per_token_usd: float
    cost_per_1m_tokens_usd: float
    list_price_per_1m_usd: Optional[float] = None
    list_price_margin_percent: Optional[float] = None
    hardware_cost_per_hour_usd: float = 0.0
    power_cost_per_hour_usd: float = 0.0
    tokens_per_hour: float = 0.0
    utilization_percent: float = 0.0


def compute_hourly_cost(config: HardwareConfig) -> float:
    """Compute total hardware + power cost per hour."""
    hardware_cost = compute_hardware_cost_per_hour(config)
    power_cost = compute_power_cost_per_hour(config)
    return hardware_cost + power_cost


def compute_hardware_cost_per_hour(config: HardwareConfig) -> float:
    """Hardware depreciation cost per hour (hardware price / amortization)."""
    hours_per_month = 730.0  # standard month
    months = float(config.amortization_months)
    price = float(config.hardware_price_usd)
    return price / (months * hours_per_month)


def compute_power_cost_per_hour(config: HardwareConfig) -> float:
    """Power cost per hour: wall power (kW) * utilization * $/kWh."""
    watts = float(config.wall_power_watts)
    util = float(config.utilization)
    price = float(config.power_price_per_kwh)
    return (watts / 1000.0) * util * price


def compute_tokens_per_hour(config: HardwareConfig) -> float:
    """Tokens per hour at given throughput and utilization."""
    tps = float(config.tokens_per_second)
    util = float(config.utilization)
    return tps * 3600.0 * util


def compute_cost_per_1m_tokens(config: HardwareConfig) -> EconomicsResult:
    """Compute $/1M tokens from a hardware config."""
    hourly = compute_hourly_cost(config)
    hardware_cost = compute_hardware_cost_per_hour(config)
    power_cost = compute_power_cost_per_hour(config)
    tph = compute_tokens_per_hour(config)
    
    cost_per_token = hourly / tph if tph > 0 else 0.0
    cost_per_1m = cost_per_token * 1_000_000.0
    
    util = float(config.utilization)
    list_price_in = float(config.list_price_per_1m_input_tokens_usd) if config.list_price_per_1m_input_tokens_usd.is_available() else None
    list_price_out = float(config.list_price_per_1m_output_tokens_usd) if config.list_price_per_1m_output_tokens_usd.is_available() else None
    
    list_price = None
    margin = None
    if list_price_in is not None:
        list_price = list_price_in
        margin = (list_price_in - cost_per_1m) / list_price_in * 100.0 if list_price_in > 0 else None
    elif list_price_out is not None:
        list_price = list_price_out
        margin = (list_price_out - cost_per_1m) / list_price_out * 100.0 if list_price_out > 0 else None
    
    return EconomicsResult(
        hardware_name=config.name,
        cost_per_hour_usd=hourly,
        cost_per_token_usd=cost_per_token,
        cost_per_1m_tokens_usd=cost_per_1m,
        list_price_per_1m_usd=list_price,
        list_price_margin_percent=margin,
        hardware_cost_per_hour_usd=hardware_cost,
        power_cost_per_hour_usd=power_cost,
        tokens_per_hour=tph,
        utilization_percent=util * 100.0,
    )


def missing_fields(config: HardwareConfig) -> list[str]:
    """Return field names needed but missing from config."""
    required = [
        "tokens_per_second",
        "wall_power_watts",
        "hardware_price_usd",
        "amortization_months",
        "utilization",
        "power_price_per_kwh",
    ]
    missing = []
    for name in required:
        val = getattr(config, name)
        if isinstance(val, __import__("economics.config", fromlist=["SourcedValue"]).SourcedValue) and not val.is_available():
            missing.append(name)
    return missing


def validate_against_list_price(config: HardwareConfig, result: EconomicsResult) -> dict:
    """Compare predicted vs measured list prices and flag >15% error.
    
    Returns a dict with:
      - predicted_usd: predicted $/1M tokens
      - list_price_usd: measured list price $/1M tokens (or None)
      - error_percent: relative error (or None if list price unavailable)
      - flagged: True if error > 15% (or if list price unavailable)
      - tolerance_percent: tolerance threshold (15%)
    """
    tolerance_percent = 15.0
    prediction = result.cost_per_1m_tokens_usd
    list_price = result.list_price_per_1m_usd
    
    if list_price is None or list_price <= 0:
        return {
            "predicted_usd": prediction,
            "list_price_usd": None,
            "error_percent": None,
            "flagged": True,
            "tolerance_percent": tolerance_percent,
            "reason": "No list price available to validate against",
        }
    
    error_percent = abs(prediction - list_price) / list_price * 100.0
    flagged = error_percent > tolerance_percent
    
    return {
        "predicted_usd": prediction,
        "list_price_usd": list_price,
        "error_percent": error_percent,
        "flagged": flagged,
        "tolerance_percent": tolerance_percent,
        "reason": "within tolerance" if not flagged else f"error {error_percent:.1f}% exceeds {tolerance_percent}% tolerance",
    }
