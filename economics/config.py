"""
Configuration types for the inference economics model.
"""
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum


class ConfigSource(str, Enum):
    """Source of a configuration value."""
    MEASURED = "measured"
    SPEC_SHEET = "spec_sheet"
    VENDOR_CLAIM = "vendor_claim"
    ESTIMATED = "estimated"
    TODO_MEASURE = "TODO: measure"


@dataclass
class SourcedValue:
    """A value with its source attribution."""
    value: Optional[float] = None
    source: ConfigSource = ConfigSource.TODO_MEASURE
    note: str = ""
    
    def __post_init__(self):
        if self.value is None and self.source == ConfigSource.TODO_MEASURE:
            self.note = self.note or "Not yet measured"
    
    def is_available(self) -> bool:
        return self.value is not None
    
    def __float__(self) -> float:
        if self.value is None:
            raise ValueError(f"Value not available (source: {self.source})")
        return float(self.value)


@dataclass
class HardwareConfig:
    """Hardware configuration with sourced values."""
    name: str
    
    # Compute performance
    tokens_per_second: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    
    # Power
    wall_power_watts: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    idle_power_watts: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    
    # Hardware cost
    hardware_price_usd: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    
    # Operational
    amortization_months: SourcedValue = field(default_factory=lambda: SourcedValue(value=24.0, source=ConfigSource.ESTIMATED, note="Standard amortization period"))
    utilization: SourcedValue = field(default_factory=lambda: SourcedValue(value=0.5, source=ConfigSource.ESTIMATED, note="Typical utilization assumption"))
    power_price_per_kwh: SourcedValue = field(default_factory=lambda: SourcedValue(value=0.12, source=ConfigSource.ESTIMATED, note="US average commercial electricity"))
    
    # Model specifics (for $/1M tokens calc)
    model_context_length: SourcedValue = field(default_factory=lambda: SourcedValue(value=8192, source=ConfigSource.ESTIMATED))
    model_params_billions: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    
    # List price comparison
    list_price_per_1m_input_tokens_usd: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    list_price_per_1m_output_tokens_usd: SourcedValue = field(default_factory=lambda: SourcedValue(source=ConfigSource.TODO_MEASURE))
    
    def get_available(self) -> dict:
        """Return dict of available (non-null) values."""
        result = {"name": self.name}
        for field_name, field_val in self.__dataclass_fields__.items():
            val = getattr(self, field_name)
            if isinstance(val, SourcedValue) and val.is_available():
                result[field_name] = {
                    "value": float(val),
                    "source": val.source.value,
                    "note": val.note
                }
        return result
    
    def get_missing(self) -> list[str]:
        """Return list of field names with missing values."""
        missing = []
        for field_name, field_val in self.__dataclass_fields__.items():
            val = getattr(self, field_name)
            if isinstance(val, SourcedValue) and not val.is_available():
                missing.append(field_name)
        return missing


def load_config(path: str) -> HardwareConfig:
    """Load hardware config from YAML file."""
    import yaml
    with open(path) as f:
        data = yaml.safe_load(f)
    
    # Convert dict to SourcedValue objects
    def to_sourced(val):
        if isinstance(val, dict):
            return SourcedValue(
                value=val.get("value"),
                source=ConfigSource(val.get("source", "TODO: measure")),
                note=val.get("note", "")
            )
        return SourcedValue(value=val, source=ConfigSource.ESTIMATED)
    
    config = HardwareConfig(name=data.get("name", "unknown"))
    for field_name, field_def in config.__dataclass_fields__.items():
        if field_name == "name":
            continue
        if field_name in data:
            setattr(config, field_name, to_sourced(data[field_name]))
    
    return config


def save_config(config: HardwareConfig, path: str) -> None:
    """Save hardware config to YAML file."""
    import yaml
    
    def to_dict(val: SourcedValue) -> dict:
        return {
            "value": val.value,
            "source": val.source.value,
            "note": val.note
        }
    
    data = {"name": config.name}
    for field_name, field_def in config.__dataclass_fields__.items():
        if field_name == "name":
            continue
        val = getattr(config, field_name)
        if isinstance(val, SourcedValue):
            data[field_name] = to_dict(val)
    
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)
