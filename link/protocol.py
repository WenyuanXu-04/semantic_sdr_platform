"""@req REQ-09 @req REQ-10 @req REQ-11 @req REQ-12 @req REQ-13

Versioned business packets; unrelated to GNU Radio's own PHY packet header.
Every DATA packet describes the transfer, so any fragment may arrive first.
The receiver reconstructs from received bytes and never opens the source file.
"""

from dataclasses import dataclass
import hashlib
import heapq
import math
import struct
import uuid
import zlib


MAGIC = b"SSDR"
VERSION = 1
DATA = 1
IDLE = 0
IMAGE = 1
HEADER = struct.Struct("!4sBBBB16s32sQIIH")
CRC = struct.Struct("!I")


# Compatibility export for existing callers.
from errors import TransferError


@dataclass(frozen=True)
class Fragment:
    session: bytes
    digest: bytes
    size: int
    index: int
    count: int
    data: bytes


@dataclass(frozen=True)
class Feedback:
    session: bytes
    received: tuple
    complete: bool = False


class PacketCodec:
    def __init__(self, packet_bytes=256, max_image_bytes=67108864):
        self.packet_bytes = packet_bytes
        self.max_image_bytes = max_image_bytes
        self.capacity = packet_bytes - HEADER.size - CRC.size
        if self.capacity <= 0 or packet_bytes > 4091:
            raise TransferError("INVALID_TRANSFER", "Invalid business packet size")
        self.idle = self._encode(IDLE, b"\0" * 16, b"\0" * 32, 0, 0, 0, b"")

    def _encode(self, kind, session, digest, size, index, count, data):
        head = HEADER.pack(MAGIC, VERSION, kind, IMAGE, 0,
                           session, digest, size, index, count, len(data))
        body = head + data.ljust(self.capacity, b"\0")
        return body + CRC.pack(zlib.crc32(body) & 0xFFFFFFFF)

    def packet(self, data, session, digest, index):
        count = math.ceil(len(data) / self.capacity)
        chunk = data[index * self.capacity:(index + 1) * self.capacity]
        return self._encode(DATA, session, digest, len(data), index, count, chunk)

    def decode(self, packet):
        if not isinstance(packet, bytes) or len(packet) != self.packet_bytes:
            raise TransferError("INVALID_PACKET", "Unexpected packet length or type")
        if CRC.unpack(packet[-CRC.size:])[0] != zlib.crc32(packet[:-CRC.size]) & 0xFFFFFFFF:
            raise TransferError("INVALID_PACKET", "Business packet CRC failed")
        magic, version, kind, business, reserved, session, digest, size, index, count, length = HEADER.unpack_from(packet)
        if magic != MAGIC or version != VERSION or business != IMAGE or reserved != 0:
            raise TransferError("INVALID_PACKET", "Unsupported business packet header")
        if kind == IDLE:
            if packet != self.idle:
                raise TransferError("INVALID_PACKET", "Noncanonical idle packet")
            return None
        if kind != DATA or not 0 < size <= self.max_image_bytes:
            raise TransferError("INVALID_PACKET", "Unsupported kind or image capacity")
        expected = math.ceil(size / self.capacity)
        if (session == b"\0" * 16 or count != expected or index >= count
                or length != min(self.capacity, size - index * self.capacity)):
            raise TransferError("INVALID_PACKET", "Inconsistent fragment description")
        padding = packet[HEADER.size + length:-CRC.size]
        if any(padding):
            raise TransferError("INVALID_PACKET", "Nonzero fragment padding")
        return Fragment(session, digest, size, index, count,
                        packet[HEADER.size:HEADER.size + length])


class Sender:
    def __init__(self, codec, data, holdoff, max_attempts, session=None):
        if not isinstance(data, bytes) or not 0 < len(data) <= codec.max_image_bytes:
            raise TransferError("INVALID_TRANSFER", "Image exceeds transfer capacity or is empty")
        self.codec, self.data = codec, data
        self.session = session or uuid.uuid4().bytes
        if not isinstance(self.session, bytes) or len(self.session) != 16 or not any(self.session):
            raise TransferError("INVALID_TRANSFER", "Invalid session identity")
        self.digest = hashlib.sha256(data).digest()
        self.count = math.ceil(len(data) / codec.capacity)
        self.holdoff, self.max_attempts = holdoff, max_attempts
        self.acked = bytearray(self.count)
        self.attempts = [0] * self.count
        self.pending = set()
        self.last_selected = None
        self.retry_due = []
        self.initial_index = 0
        self.initial_packets = self.retry_packets = self.idle_packets = 0
        self.complete = False
        self.state = "READY"

    def feedback(self, value):
        if (not isinstance(value, Feedback) or value.session != self.session
                or self.complete or self.state == "CANCELLED"):
            return
        if any(not isinstance(i, int) or not 0 <= i < self.count for i in value.received):
            return
        for index in value.received:
            self.acked[index] = 1
        if value.complete and all(self.acked):
            self.complete = True
            self.state = "SUCCEEDED"

    def mark_transmitted(self, index, when, device_delay=0.0):
        """@req REQ-41: software handoff, not an over-the-air ACK.

        Waiting in the queue does not consume attempts or start a retry timer.
        A receiver ACK can precede this delayed control-thread observation.
        """
        if self.state == "CANCELLED":
            return
        if index not in self.pending:
            raise TransferError("TX_PROGRESS_FAILURE", "Unexpected or repeated transmit completion")
        self.pending.remove(index)
        self.attempts[index] += 1
        if not self.acked[index] and not self.complete:
            heapq.heappush(self.retry_due, (when + device_delay + self.holdoff, index))

    def next_packet(self, now):
        self.last_selected = None
        if self.complete or self.state == "CANCELLED":
            return None
        self.state = "TRANSFERRING"
        index = None
        while self.retry_due:
            deadline, candidate = self.retry_due[0]
            if self.acked[candidate]:
                heapq.heappop(self.retry_due)
                continue
            if deadline > now:
                break
            heapq.heappop(self.retry_due)
            if candidate in self.pending:
                raise TransferError("TX_PROGRESS_FAILURE", "A queued fragment became retry eligible")
            if self.attempts[candidate] >= self.max_attempts:
                self.state = "FAILED"
                raise TransferError("RECOVERY_EXHAUSTED", "Fragment recovery budget exhausted")
            index = candidate
            self.retry_packets += 1
            break
        if index is None and self.initial_index < self.count:
            index = self.initial_index
            self.initial_index += 1
            self.initial_packets += 1
        if index is None:
            self.state = "WAITING_FEEDBACK"
            return self.codec.idle
        self.pending.add(index)
        self.last_selected = index
        return self.codec.packet(self.data, self.session, self.digest, index)

    def cancel(self):
        self.state = "CANCELLED"
        self.data = b""
        self.retry_due.clear()
        self.pending.clear()


class Receiver:
    def __init__(self, codec, expected_session=None):
        self.codec, self.expected_session = codec, expected_session
        self.identity = None
        self.chunks = {}
        self.complete_data = None
        self.bad_packets = self.duplicates = self.idle_packets = self.foreign_packets = 0
        self.state = "READY"

    def accept(self, packet):
        if self.state in ("CANCELLED", "FAILED", "SUCCEEDED"):
            return False
        try:
            fragment = self.codec.decode(packet)
        except TransferError:
            self.bad_packets += 1
            return False
        if fragment is None:
            self.idle_packets += 1
            return False
        if self.expected_session is not None and fragment.session != self.expected_session:
            self.foreign_packets += 1
            return False
        identity = (fragment.session, fragment.digest, fragment.size, fragment.count)
        if self.identity is None:
            self.identity = identity
            self.state = "TRANSFERRING"
        if fragment.session != self.identity[0]:
            self.foreign_packets += 1
            return False
        if identity != self.identity:
            self.state = "FAILED"
            raise TransferError("PACKET_CONFLICT", "Transfer metadata changed within a session")
        previous = self.chunks.get(fragment.index)
        if previous is not None:
            if previous != fragment.data:
                self.state = "FAILED"
                raise TransferError("PACKET_CONFLICT", "Conflicting duplicate fragment")
            self.duplicates += 1
            return False
        self.chunks[fragment.index] = fragment.data
        if len(self.chunks) == fragment.count:
            data = b"".join(self.chunks[i] for i in range(fragment.count))
            if len(data) != fragment.size or hashlib.sha256(data).digest() != fragment.digest:
                self.state = "FAILED"
                raise TransferError("INTEGRITY_FAILURE", "Complete image SHA256 failed")
            self.complete_data = data
        return True

    def feedback(self, delivered=False):
        if self.identity is None:
            return None
        if delivered and self.complete_data is not None:
            self.state = "SUCCEEDED"
        return Feedback(self.identity[0], tuple(sorted(self.chunks)),
                        delivered and self.complete_data is not None)

    def cancel(self):
        self.chunks.clear()
        self.complete_data = None
        self.state = "CANCELLED"
