"""@req REQ-13 @req REQ-14 @req REQ-17

PDU boundary tests require GNU Radio but never start an RF or software flowgraph.
"""

import unittest

import pmt

from link.protocol import TransferError
from phy.ofdm import PacketPorts


class PhyBoundaryTests(unittest.TestCase):
    def test_empty_and_wrong_type_transmit_payloads_rejected(self):
        ports = PacketPorts(2)
        for data in (b"", "not bytes"):
            with self.assertRaises(TransferError) as error:
                ports.publish(data)
            self.assertEqual(error.exception.code, "INVALID_PDU")

    def test_receive_capacity_is_bounded(self):
        ports = PacketPorts(2)
        message = pmt.cons(pmt.make_dict(), pmt.init_u8vector(3, [1, 2, 3]))
        for _ in range(3):
            ports._receive(message)
        self.assertEqual(ports.received.qsize(), 2)
        self.assertTrue(ports.overflow)

    def test_malformed_message_is_not_a_valid_payload(self):
        ports = PacketPorts(2)
        ports._receive(pmt.PMT_NIL)
        self.assertTrue(ports.invalid)
        self.assertEqual(ports.received.qsize(), 0)


if __name__ == "__main__":
    unittest.main()
