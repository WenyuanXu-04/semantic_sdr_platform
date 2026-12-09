"""@req REQ-09 @req REQ-10 @req REQ-11 @req REQ-12 @req REQ-13"""

import hashlib
import unittest

from link.protocol import Feedback, PacketCodec, Receiver, Sender, TransferError


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.codec = PacketCodec(256, 4096)
        self.data = bytes(range(256)) * 5
        self.sender = Sender(self.codec, self.data, 0.2, 3, session=b"A" * 16)

    def packets(self, sender=None):
        sender = sender or self.sender
        return [sender.next_packet(0) for _ in range(sender.count)]

    def test_out_of_order_duplicates_and_full_identity(self):
        receiver = Receiver(self.codec)
        packets = self.packets()
        receiver.accept(packets[-1])
        receiver.accept(packets[-1])
        for packet in reversed(packets[:-1]):
            receiver.accept(packet)
        self.assertEqual(receiver.complete_data, self.data)
        self.assertEqual(receiver.duplicates, 1)
        self.assertEqual(receiver.identity[1], hashlib.sha256(self.data).digest())
        self.assertFalse(receiver.feedback().complete)
        self.sender.feedback(receiver.feedback(delivered=True))
        self.assertTrue(self.sender.complete)

    def test_missing_and_crc_failure_never_complete(self):
        receiver = Receiver(self.codec)
        packets = self.packets()
        corrupt = bytearray(packets[-1])
        corrupt[-1] ^= 1
        for packet in packets[:-1]:
            receiver.accept(packet)
        self.assertFalse(receiver.accept(bytes(corrupt)))
        self.assertIsNone(receiver.complete_data)
        self.assertEqual(receiver.bad_packets, 1)

    def test_new_session_of_same_image_is_not_mixed(self):
        receiver = Receiver(self.codec, expected_session=self.sender.session)
        other = Sender(self.codec, self.data, 0.2, 3, session=b"B" * 16)
        self.assertFalse(receiver.accept(other.next_packet(0)))
        self.assertEqual(receiver.foreign_packets, 1)
        self.assertIsNone(receiver.identity)
        for packet in self.packets():
            receiver.accept(packet)
        self.assertEqual(receiver.complete_data, self.data)

    def test_conflicting_duplicate_is_terminal(self):
        receiver = Receiver(self.codec)
        receiver.accept(self.sender.next_packet(0))
        conflict = self.codec.packet(b"x" * len(self.data), self.sender.session, self.sender.digest, 0)
        with self.assertRaises(TransferError) as error:
            receiver.accept(conflict)
        self.assertEqual(error.exception.code, "PACKET_CONFLICT")

    def test_complete_business_sha_is_required(self):
        receiver = Receiver(self.codec)
        wrong_digest = b"\0" * 32
        with self.assertRaises(TransferError) as error:
            for index in range(self.sender.count):
                receiver.accept(self.codec.packet(self.data, self.sender.session, wrong_digest, index))
        self.assertEqual(error.exception.code, "INTEGRITY_FAILURE")
        self.assertIsNone(receiver.complete_data)

    def test_selective_retry_and_idle_holdoff(self):
        self.packets()
        for index in range(self.sender.count):
            self.sender.mark_transmitted(index, 0)
        self.sender.feedback(Feedback(self.sender.session, tuple(range(1, self.sender.count))))
        self.assertEqual(self.sender.next_packet(0.1), self.codec.idle)
        self.assertEqual(self.codec.decode(self.sender.next_packet(0.3)).index, 0)
        self.sender.feedback(Feedback(b"B" * 16, (0,), True))
        self.assertFalse(self.sender.complete)

    def test_recovery_budget_exhausts(self):
        sender = Sender(self.codec, b"abc", 0.2, 2)
        sender.next_packet(0)
        sender.mark_transmitted(0, 0)
        sender.next_packet(0.3)
        sender.mark_transmitted(0, 0.3)
        with self.assertRaises(TransferError) as error:
            sender.next_packet(0.6)
        self.assertEqual(error.exception.code, "RECOVERY_EXHAUSTED")

    def test_capacity_and_cancel(self):
        with self.assertRaises(TransferError):
            Sender(self.codec, b"x" * 4097, 0.2, 2)
        receiver = Receiver(PacketCodec(256, 100))
        self.assertFalse(receiver.accept(self.sender.next_packet(0)))
        self.assertIsNone(receiver.identity)
        receiver = Receiver(self.codec)
        receiver.accept(self.codec.packet(self.data, self.sender.session, self.sender.digest, 0))
        receiver.cancel()
        self.assertEqual(receiver.state, "CANCELLED")
        self.assertEqual(receiver.chunks, {})
        self.assertFalse(receiver.accept(self.codec.packet(self.data, self.sender.session, self.sender.digest, 0)))
        self.sender.cancel()
        self.assertIsNone(self.sender.next_packet(1))


if __name__ == "__main__":
    unittest.main()
