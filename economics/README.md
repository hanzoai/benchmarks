# Inference Economics Model

Computes $/1M tokens from hardware and operational parameters, with validation against measured list prices.

## Quick Start

```bash
# Run tests
make test

# Or directly:
python -m pytest economics/tests/test_model.py -v

# Compute economics for a hardware config
python -m economics.cli --config economics/configs/test_filled.yaml

# Validate against list price
python -m economics.cli --config economics/configs/test_filled.yaml --validate

# Check for missing required fields
python -m economics.cli --config economics/configs/gb10.yaml --check-missing

# Output as JSON
python -m economics.cli --config economics/configs/test_filled.yaml --json
```

## One-Command Regeneration

```bash
make test
```

Or run everything:

```bash
python -m pytest economics/tests/ -v && python -m economics.cli --config economics/configs/test_filled.yaml --validate
```

## Configuration

Each hardware configuration is a YAML file in `economics/configs/` with sourced values:

```yaml
name: "Hardware Name"
tokens_per_second:
  value: 100.0
  source: "measured"
  note: "Measured on target model"
wall_power_watts:
  value: 150.0
  source: "measured"
  note: "Under full inference load"
hardware_price_usd:
  value: 5000.0
  source: "spec_sheet"
  note: "MSRP at launch"
# ... all values must have source field
```

**Source types:**
- `measured` - directly measured on this hardware
- `spec_sheet` - from vendor specification sheet
- `vendor_claim` - from vendor marketing/pricing page
- `estimated` - reasonable assumption, documented in note
- `TODO: measure` - not yet measured (value is null)

## Three Required Hardware Configs

Per the issue requirements, configs exist for:
- `economics/configs/gb10.yaml` - NVIDIA GB10 Grace Blackwell Superchip
- `economics/configs/amd_strix_halo.yaml` - AMD Strix Halo (Ryzen AI MAX+)
- `economics/configs/apple_m_series.yaml` - Apple M-series (M1/M2/M3/M4 Max/Ultra)

All values are currently `null` with source `"TODO: measure"` - no invented numbers.

## Formula

```
hardware_depreciation_per_hour = hardware_price_usd / (amortization_months * 730)
power_cost_per_hour = (wall_power_watts / 1000) * utilization * power_price_per_kwh
total_cost_per_hour = hardware_depreciation_per_hour + power_cost_per_hour
tokens_per_hour = tokens_per_second * 3600 * utilization
cost_per_1m_tokens = (total_cost_per_hour / tokens_per_hour) * 1_000_000
```

## Validation

The model includes a validation function comparing predicted vs measured $/1M tokens:

```python
report = validate_against_list_price(config, result)
# Returns: predicted_usd, list_price_usd, error_percent, flagged, tolerance_percent (15%), reason
```

Flagged = True if error > 15% or list price unavailable.

## Tests

```bash
python -m pytest economics/tests/test_model.py -v
```

Tests cover:
- Hardware cost per hour arithmetic
- Power cost per hour arithmetic
- Tokens per hour arithmetic
- Hourly cost = hardware + power
- End-to-end $/1M tokens
- Validation within tolerance (not flagged)
- Validation flagged above 15%
- Validation missing list price (flagged)
- Missing required fields detection

## Notebook

Open `economics/notebooks/economics_demo.ipynb` for interactive exploration with sensitivity analysis and hardware comparison.
