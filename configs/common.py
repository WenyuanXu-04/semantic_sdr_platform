"""@req REQ-29: configuration parsing and shared validation primitives."""
import math
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[1]

class ConfigurationError(ValueError):
    def __init__(self, message, code="INVALID_CONFIGURATION"):
        super().__init__(message)
        self.code = code

def _read(path):
    try:
        source = Path(path).expanduser()
        source = source if source.is_absolute() else ROOT / source
        value = yaml.safe_load(source.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as error:
        raise ConfigurationError(str(error)) from error
    if not isinstance(value, dict):
        raise ConfigurationError(f"Configuration must be a mapping: {path}")
    return value

def _keys(mapping, allowed, required=()):
    if not isinstance(mapping, dict):
        raise ConfigurationError("Configuration section must be a mapping")
    unknown = set(mapping) - set(allowed)
    missing = set(required) - set(mapping)
    if unknown:
        raise ConfigurationError(f"Unknown configuration fields: {sorted(map(str, unknown))}")
    if missing:
        raise ConfigurationError(f"Missing configuration fields: {sorted(missing)}",
                                 "MISSING_CONFIGURATION")

def _record(kind, mapping, required=True):
    names = kind.__dataclass_fields__
    _keys(mapping, names, names if required else ())
    try:
        return kind(**mapping)
    except TypeError as error:
        raise ConfigurationError(str(error)) from error

def _number(value, label, low, high, integer=False):
    if (isinstance(value, bool) or not isinstance(value, (int, float))
            or not math.isfinite(value) or not low <= value <= high
            or (integer and not isinstance(value, int))):
        raise ConfigurationError(f"{label} must be {'an integer' if integer else 'finite'} in [{low}, {high}]")

def _path(value):
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError("Image paths must be nonempty strings")
    path = Path(value).expanduser()
    return str((path if path.is_absolute() else ROOT / path).resolve())
