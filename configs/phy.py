"""@req REQ-29 @req REQ-30: official OFDM configuration."""
from dataclasses import dataclass
from configs.common import ConfigurationError, _keys, _record, _number, _path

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

def load_phy(raw, profile):
    p = dict(raw) if isinstance(raw, dict) else raw
    if not isinstance(p, dict):
        raise ConfigurationError("phy must be a mapping")
    for key in ("occupied_carriers", "pilot_carriers", "pilot_symbols"):
        try:
            p[key] = tuple(tuple(row) for row in p[key])
        except (KeyError, TypeError) as error:
            raise ConfigurationError(f"Invalid or missing {key}") from error
    phy = _record(PhyConfig, p)
    if profile not in ("official_ofdm_v1", "qpsk_ofdm_v1") or phy.backend != "gnuradio_official_ofdm":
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
    if not isinstance(phy.scramble_bits, bool):
        raise ConfigurationError("scramble_bits must be boolean")
    return phy
