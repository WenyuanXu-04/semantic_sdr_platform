"""@req REQ-29 @req REQ-31: E310 settings and capability checks."""
from dataclasses import dataclass
from configs.common import ConfigurationError, _keys, _record, _number, _path

@dataclass(frozen=True)
class HardwareConfig:
    backend: str
    uri: str
    center_frequency_hz: int
    sample_rate_hz: int
    rf_bandwidth_hz: int
    buffer_samples: int
    tx_channel: int
    rx_channel: int
    tx_attenuation_db: float
    tx_digital_scale: float
    rx_gain_mode: str
    rx_manual_gain_db: float
    filter_source: str
    filter_passband_hz: int
    filter_stopband_hz: int
    quadrature_correction: bool
    rf_dc_correction: bool
    baseband_dc_correction: bool
    reapply_rx_gain_after_filter_setup: bool

def load_hardware(raw, uri=None):
    values = dict(raw) if isinstance(raw, dict) else raw
    _keys(values, HardwareConfig.__dataclass_fields__, HardwareConfig.__dataclass_fields__)
    if uri is not None:
        values["uri"] = uri
    hardware = _record(HardwareConfig, values)
    if hardware.backend != "gr_iio" or (hardware.tx_channel, hardware.rx_channel) != (0, 0):
        raise ConfigurationError("Only gr-iio channel zero is supported", "UNSUPPORTED_CONFIGURATION")
    _number(hardware.tx_channel, "TX channel", 0, 0, True)
    _number(hardware.rx_channel, "RX channel", 0, 0, True)
    if not isinstance(hardware.uri, str) or not hardware.uri:
        raise ConfigurationError("Device URI must be a nonempty string")
    if hardware.rx_gain_mode not in ("manual", "slow_attack", "fast_attack", "hybrid"):
        raise ConfigurationError("Unsupported receive gain mode")
    if hardware.filter_source != "Design":
        raise ConfigurationError("Only designed filters are supported", "UNSUPPORTED_CONFIGURATION")
    for name in ("quadrature_correction", "rf_dc_correction", "baseband_dc_correction", "reapply_rx_gain_after_filter_setup"):
        if not isinstance(getattr(hardware, name), bool):
            raise ConfigurationError(f"{name} must be boolean")
    if not hardware.reapply_rx_gain_after_filter_setup:
        raise ConfigurationError("Final receive gain confirmation is required")
    for name in ("sample_rate_hz", "rf_bandwidth_hz", "buffer_samples", "center_frequency_hz",
                 "filter_passband_hz", "filter_stopband_hz"):
        _number(getattr(hardware, name), name, 1, 6000000000, True)
    _number(hardware.buffer_samples, "IIO buffer samples", 1024, 1048576, True)
    if not 0 < hardware.filter_passband_hz < hardware.filter_stopband_hz < hardware.sample_rate_hz / 2:
        raise ConfigurationError("Filter edges must be ordered below Nyquist", "CONFLICTING_CONFIGURATION")
    if hardware.rf_bandwidth_hz > hardware.sample_rate_hz:
        raise ConfigurationError("RF bandwidth exceeds the configured sample rate", "CONFLICTING_CONFIGURATION")
    _number(hardware.tx_digital_scale, "TX scale", 0.000001, 1)
    _number(hardware.tx_attenuation_db, "TX attenuation", 0, 89.75)
    _number(hardware.rx_manual_gain_db, "RX manual gain", -10, 73)
    return hardware
