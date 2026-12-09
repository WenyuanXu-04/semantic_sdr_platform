"""@req REQ-40 @req REQ-41 @req REQ-42

Use exact sample counts and a fake clock; these tests never open a device.
"""
import unittest

from phy.tx_progress import TransmitLedger
from link.protocol import Feedback, PacketCodec, Sender, TransferError


class TransmitProgressTests(unittest.TestCase):
    def test_half_frame_does_not_release_credit(self):
        ledger = TransmitLedger(1, 2)
        self.assertTrue(ledger.register(3, False, 1.0))
        ledger.frame(0, 100)
        ledger.advance(99, 2.0)
        self.assertEqual(ledger.available(), 0)
        self.assertEqual(ledger.take(), [])
        ledger.advance(100, 3.0)
        self.assertEqual(ledger.available(), 0)  # unread completion owns credit
        self.assertEqual(ledger.take(), [(3, 3.0)])
        self.assertEqual(ledger.available(), 1)
        ledger.advance(100, 4.0)
        self.assertEqual(ledger.take(), [])
        self.assertEqual(ledger.snapshot()['tx_completed_pdus'], 1)

    def test_fifo_maps_idle_and_data_without_changing_iq(self):
        ledger = TransmitLedger(2, 3)
        ledger.register(None, True, 0)
        ledger.register(7, False, 1)
        ledger.frame(0, 100)
        ledger.frame(100, 150)
        ledger.advance(249, 2)
        self.assertEqual(ledger.take(), [])
        self.assertEqual(ledger.snapshot()['tx_completed_idle_pdus'], 1)
        ledger.advance(250, 3)
        self.assertEqual(ledger.take(), [(7, 3)])
        self.assertEqual(ledger.snapshot()['tx_progress_scope'],
                         'software_sink_consumed_iq_not_rf_ack')

    def test_idle_and_completion_storage_are_bounded(self):
        ledger = TransmitLedger(2, 3)
        for i in range(3):
            self.assertTrue(ledger.register(None, True, 0))
        self.assertFalse(ledger.register(None, True, 0))
        self.assertTrue(ledger.register(0, False, 0))
        self.assertTrue(ledger.register(1, False, 0))
        self.assertFalse(ledger.register(2, False, 0))
        for i in range(5):
            ledger.frame(i * 10, 10)
        ledger.advance(50, 1)
        for _ in range(20):
            self.assertEqual(ledger.available(), 0)
            ledger.advance(50, 1)
        self.assertEqual(len(ledger.take()), 2)
        self.assertEqual(ledger.available(), 2)

    def test_bad_tag_or_counter_is_a_visible_failure(self):
        ledger = TransmitLedger(1, 1)
        ledger.frame(0, 100)
        with self.assertRaises(TransferError):
            ledger.available()
        ledger = TransmitLedger(1, 1)
        ledger.advance(10, 1)
        with self.assertRaises(TransferError):
            ledger.advance(9, 2)

    def test_queued_fragment_does_not_retry_or_consume_attempts(self):
        codec = PacketCodec()
        sender = Sender(codec, b'abc', 0.2, 2)
        sender.next_packet(0)
        self.assertEqual(sender.attempts, [0])
        self.assertEqual(sender.next_packet(100), codec.idle)
        self.assertEqual(sender.retry_packets, 0)
        sender.mark_transmitted(0, 100, device_delay=0.05)
        self.assertEqual(sender.next_packet(100.24), codec.idle)
        self.assertNotEqual(sender.next_packet(100.26), codec.idle)
        self.assertEqual(sender.next_packet(200), codec.idle)
        self.assertEqual(sender.attempts, [1])

    def test_expired_missing_fragment_precedes_unsent_data(self):
        sender = Sender(PacketCodec(), b'x' * 600, 0.2, 3)
        sender.next_packet(0)
        sender.mark_transmitted(0, 0)
        self.assertEqual(sender.codec.decode(sender.next_packet(0.3)).index, 0)
        self.assertEqual(sender.initial_packets, 1)

    def test_ack_before_observed_handoff_never_creates_a_retry(self):
        sender = Sender(PacketCodec(), b'abc', 0.2, 3)
        sender.next_packet(0)
        sender.feedback(Feedback(sender.session, (0,)))
        sender.mark_transmitted(0, 1)
        self.assertFalse(sender.retry_due)
        self.assertFalse(sender.complete)  # fragment ACK is not file delivery
        self.assertEqual(sender.next_packet(20), sender.codec.idle)
        sender.feedback(Feedback(sender.session, (0,), True))
        self.assertIsNone(sender.next_packet(21))

    def test_repeated_handoff_fails_and_cancel_discards_pending(self):
        sender = Sender(PacketCodec(), b'abc', 0.2, 3)
        sender.next_packet(0)
        sender.mark_transmitted(0, 0)
        with self.assertRaises(TransferError):
            sender.mark_transmitted(0, 1)
        sender.next_packet(1)
        sender.cancel()
        sender.mark_transmitted(0, 2)
        self.assertFalse(sender.pending)
