#!/usr/bin/env python3
"""
CLI for the inference economics model.

Usage:
    python -m economics.cli --config economics/configs/gb10.yaml
    python -m economics.cli --config economics/configs/gb10.yaml --json
    python -m economics.cli --validate --config economics/configs/gb10.yaml
"""

import argparse
import json
import sys

from economics.config import load_config
from economics.model import compute_cost_per_1m_tokens, validate_against_list_price, missing_fields


def main():
    parser = argparse.ArgumentParser(description="Inference Economics Model")
    parser.add_argument("--config", required=True, help="Path to hardware config YAML")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--validate", action="store_true", help="Run validation against list price")
    parser.add_argument("--check-missing", action="store_true", help="Check for missing required fields")
    args = parser.parse_args()

    config = load_config(args.config)

    if args.check_missing:
        missing = missing_fields(config)
        if args.json:
            print(json.dumps({"missing": missing}))
        else:
            if missing:
                print(f"Missing required fields: {missing}")
            else:
                print("All required fields present")
        return 0 if not missing else 1

    result = compute_cost_per_1m_tokens(config)

    if args.validate:
        report = validate_against_list_price(config, result)
        if args.json:
            print(json.dumps(report, indent=2))
        else:
            print(f"Predicted: ${report['predicted_usd']:.4f}/1M tokens")
            if report["list_price_usd"] is not None:
                print(f"List price: ${report['list_price_usd']:.4f}/1M tokens")
                print(f"Error: {report['error_percent']:.1f}%")
                print(f"Tolerance: {report['tolerance_percent']}%")
                print(f"Flagged: {report['flagged']}")
            else:
                print("List price: NOT AVAILABLE")
            print(f"Reason: {report['reason']}")
        return 0

    output = {
        "hardware": result.hardware_name,
        "cost_per_hour_usd": result.cost_per_hour_usd,
        "hardware_cost_per_hour_usd": result.hardware_cost_per_hour_usd,
        "power_cost_per_hour_usd": result.power_cost_per_hour_usd,
        "tokens_per_hour": result.tokens_per_hour,
        "utilization_percent": result.utilization_percent,
        "cost_per_token_usd": result.cost_per_token_usd,
        "cost_per_1m_tokens_usd": result.cost_per_1m_tokens_usd,
        "list_price_per_1m_usd": result.list_price_per_1m_usd,
        "list_price_margin_percent": result.list_price_margin_percent,
    }

    if args.json:
        print(json.dumps(output, indent=2))
    else:
        print(f"Hardware: {result.hardware_name}")
        print(f"Hourly cost: ${result.cost_per_hour_usd:.6f} (hw: ${result.hardware_cost_per_hour_usd:.6f}, power: ${result.power_cost_per_hour_usd:.6f})")
        print(f"Tokens/hour: {result.tokens_per_hour:,.0f} @ {result.utilization_percent:.1f}% util")
        print(f"Cost/token: ${result.cost_per_token_usd:.10f}")
        print(f"Cost/1M tokens: ${result.cost_per_1m_tokens_usd:.4f}")
        if result.list_price_per_1m_usd:
            print(f"List price: ${result.list_price_per_1m_usd:.4f}/1M tokens")
            print(f"Margin: {result.list_price_margin_percent:.1f}%")

    return 0


if __name__ == "__main__":
    sys.exit(main())
