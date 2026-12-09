"""@req REQ-29 @req REQ-31: application budgets, paths and diagnostics."""
from dataclasses import dataclass
from configs.common import ConfigurationError, _keys, _record, _number, _path

@dataclass(frozen=True)
class SessionConfig:
    initialization_timeout_seconds: float = 20.0
    transfer_timeout_seconds: float = 30.0
    shutdown_timeout_seconds: float = 5.0
    poll_interval_seconds: float = 0.002
    warmup_packets: int = 64

def load_application(raw, input_path=None, output_path=None, timeout=None):
    _keys(raw, ("session", "image_example", "logging"), ("image_example",))
    _keys(raw.get("session", {}), SessionConfig.__dataclass_fields__)
    values = dict(raw.get("session", {}))
    if timeout is not None:
        values["transfer_timeout_seconds"] = timeout
    session = _record(SessionConfig, values, required=False)
    for name in ("initialization_timeout_seconds", "transfer_timeout_seconds", "shutdown_timeout_seconds"):
        _number(getattr(session, name), name, 0.01, 86400)
    _number(session.poll_interval_seconds, "control polling", 0.0001, 1)
    _number(session.warmup_packets, "warmup packets", 0, 100000, True)
    image = raw["image_example"]
    _keys(image, ("input_path", "output_path"), ("input_path", "output_path"))
    diagnostics = raw.get("logging", {})
    _keys(diagnostics, ("level",))
    level = diagnostics.get("level", "INFO")
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        raise ConfigurationError("Unsupported log level")
    source = _path(input_path if input_path is not None else image["input_path"])
    target = _path(output_path if output_path is not None else image["output_path"])
    return session, source, target, level
