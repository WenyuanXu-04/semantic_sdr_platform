"""@req REQ-29 @req REQ-30: packet and recovery settings."""
from dataclasses import dataclass
from configs.common import ConfigurationError, _keys, _record, _number, _path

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

def load_link(raw):
    link = _record(LinkConfig, raw, required=False)
    if link.feedback_mode != "local_loopback":
        raise ConfigurationError("Only in-process local_loopback feedback is implemented", "UNSUPPORTED_FEEDBACK")
    # The official header's length is 12 bits and includes the PHY CRC32.
    _number(link.reference_packet_bytes, "packet bytes", 80, 4091, True)
    for label, value, high in [("image capacity", link.max_image_bytes, 67108864),
                               ("inflight PDUs", link.max_inflight_pdus, 1024),
                               ("receive queue", link.receive_queue_packets, 65536),
                               ("attempt budget", link.max_attempts_per_chunk, 1000)]:
        _number(value, label, 1, high, True)
    for name in ("feedback_interval_seconds", "retry_holdoff_seconds"):
        _number(getattr(link, name), name, 0.001, 60)
    return link
