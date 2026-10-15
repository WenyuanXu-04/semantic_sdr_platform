"""@req REQ-29 @req REQ-30 @req REQ-31 @req REQ-32

Load once into frozen records. Never silently substitute an unsupported profile.
"""

from dataclasses import asdict, dataclass
import math
from pathlib import Path

import yaml


ROOT = Path(__file__).resolve().parents[1]


class ConfigurationError(ValueError):
    def __init__(self, message, code="INVALID_CONFIGURATION"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class PhyConfig:
    backend: str
    fft_len: int
    cp_len: int
    bps_header: int
    bps_payload: int
    packet_length_tag_key: str
    frame_length_tag_key: str
    scramble_bits: bool
    rolloff: int
    occupied_carriers: tuple
    pilot_carriers: tuple
    pilot_symbols: tuple
    sync_word1: object = None
    sync_word2: object = None


@dataclass(frozen=True)
class LinkConfig:
    reference_packet_bytes: int
    feedback_mode: str
    feedback_interval_seconds: float
    retry_holdoff_seconds: float
    max_image_bytes: int = 67108864
    max_inflight_pdus: int = 64
    receive_queue_packets: int = 4096
    max_attempts_per_chunk: int = 20


@dataclass(frozen=True)
class SessionConfig:
    initialization_timeout_seconds: float = 20.0
    transfer_timeout_seconds: float = 30.0
    shutdown_timeout_seconds: float = 5.0
    poll_interval_seconds: float = 0.002
    warmup_packets: int = 64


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


@dataclass(frozen=True)
class RunConfig:
    profile: str
    phy: PhyConfig
    link: LinkConfig
    session: SessionConfig
    hardware: HardwareConfig
    input_path: str
    output_path: str

    def snapshot(self):
        return asdict(self)


def _read(path):
    try:
        value = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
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


def load_config(phy_path=ROOT / "configs/qpsk_ofdm.yaml",
                hardware_path=ROOT / "configs/e310.yaml", *, input_path=None,
                output_path=None, uri=None, timeout=None):
    raw = _read(phy_path)
    device = _read(hardware_path)
    _keys(raw, ("profile", "phy", "link", "session", "image_example"),
          ("profile", "phy", "link", "image_example"))
    _keys(device, ("hardware",), ("hardware",))
    p = dict(raw["phy"]) if isinstance(raw["phy"], dict) else raw["phy"]
    if not isinstance(p, dict):
        raise ConfigurationError("phy must be a mapping")
    for key in ("occupied_carriers", "pilot_carriers", "pilot_symbols"):
        try:
            p[key] = tuple(tuple(row) for row in p[key])
        except (KeyError, TypeError) as error:
            raise ConfigurationError(f"Invalid or missing {key}") from error
    phy = _record(PhyConfig, p)
    link = _record(LinkConfig, raw["link"], required=False)
    _keys(raw.get("session", {}), SessionConfig.__dataclass_fields__)
    session_raw = raw.get("session", {}).copy()
    if timeout is not None:
        session_raw["transfer_timeout_seconds"] = timeout
    session = _record(SessionConfig, session_raw, required=False)
    _keys(device["hardware"], HardwareConfig.__dataclass_fields__, HardwareConfig.__dataclass_fields__)
    hardware_raw = dict(device["hardware"])
    if uri is not None:
        hardware_raw["uri"] = uri
    hardware = _record(HardwareConfig, hardware_raw)
    image = raw["image_example"]
    _keys(image, ("input_path", "output_path"), ("input_path", "output_path"))
    if raw["profile"] not in ("official_ofdm_v1", "qpsk_ofdm_v1") or phy.backend != "gnuradio_official_ofdm":
        raise ConfigurationError("Unsupported PHY profile", "UNSUPPORTED_CONFIGURATION")
    for name in ("fft_len", "cp_len", "rolloff"):
        _number(getattr(phy, name), name, 0, 4096, True)
    if (phy.fft_len, phy.cp_len, phy.rolloff) != (64, 16, 0):
        raise ConfigurationError("This profile supports FFT64/CP16 and zero rolloff only",
                                 "UNSUPPORTED_CONFIGURATION")
    # @req REQ-30: match the installed official OFDM constellation choices.
    # Header and payload are independent; the same snapshot configures TX/RX.
    for name in ("bps_header", "bps_payload"):
        value = getattr(phy, name)
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigurationError(f"{name} must be an integer: 1=BPSK, 2=QPSK, 3=8PSK")
        if value not in (1, 2, 3):
            raise ConfigurationError(f"Unsupported {name}={value}; use 1=BPSK, 2=QPSK, 3=8PSK",
                                     "UNSUPPORTED_CONFIGURATION")
    expected_data = tuple(list(range(-26, -21)) + list(range(-20, -7))
                          + list(range(-6, 0)) + list(range(1, 7))
                          + list(range(8, 21)) + list(range(22, 27)))
    for rows in (phy.occupied_carriers, phy.pilot_carriers, phy.pilot_symbols):
        for row in rows:
            for value in row:
                _number(value, "carrier or pilot", -64, 64, True)
    if (phy.occupied_carriers != (expected_data,)
            or phy.pilot_carriers != ((-21, -7, 7, 21),)
            or phy.pilot_symbols != ((1, 1, 1, -1),)
            or phy.sync_word1 is not None or phy.sync_word2 is not None):
        raise ConfigurationError("Unsupported carriers, pilots or synchronization words",
                                 "UNSUPPORTED_CONFIGURATION")
    for key in ("packet_length_tag_key", "frame_length_tag_key"):
        if not isinstance(getattr(phy, key), str) or not getattr(phy, key):
            raise ConfigurationError(f"{key} must be a nonempty string")
    if phy.packet_length_tag_key == phy.frame_length_tag_key:
        raise ConfigurationError("Packet and frame tag keys must differ", "CONFLICTING_CONFIGURATION")
    if link.feedback_mode != "local_loopback":
        raise ConfigurationError("Only in-process local_loopback feedback is implemented",
                                 "UNSUPPORTED_FEEDBACK")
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
    for label, value in [("scramble_bits", phy.scramble_bits),
                         *[(name, getattr(hardware, name)) for name in
                           ("quadrature_correction", "rf_dc_correction", "baseband_dc_correction",
                            "reapply_rx_gain_after_filter_setup")]]:
        if not isinstance(value, bool):
            raise ConfigurationError(f"{label} must be boolean")
    if not hardware.reapply_rx_gain_after_filter_setup:
        raise ConfigurationError("Final receive gain confirmation is required")
    # The official header's length is 12 bits and includes the PHY CRC32.
    _number(link.reference_packet_bytes, "packet bytes", 80, 4091, True)
    for label, value, high in [("image capacity", link.max_image_bytes, 67108864),
                               ("inflight PDUs", link.max_inflight_pdus, 1024),
                               ("receive queue", link.receive_queue_packets, 65536),
                               ("attempt budget", link.max_attempts_per_chunk, 1000)]:
        _number(value, label, 1, high, True)
    for name in ("feedback_interval_seconds", "retry_holdoff_seconds"):
        _number(getattr(link, name), name, 0.001, 60)
    for name in ("initialization_timeout_seconds", "transfer_timeout_seconds", "shutdown_timeout_seconds"):
        _number(getattr(session, name), name, 0.01, 86400)
    _number(session.poll_interval_seconds, "control polling", 0.0001, 1)
    _number(session.warmup_packets, "warmup packets", 0, 100000, True)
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
    return RunConfig(raw["profile"], phy, link, session, hardware,
                     _path(input_path if input_path is not None else image["input_path"]),
                     _path(output_path if output_path is not None else image["output_path"]))
