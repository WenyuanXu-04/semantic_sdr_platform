"""@req REQ-14 @req REQ-15 @req REQ-16 @req REQ-17

Reference: installed gnuradio/digital/ofdm_txrx.py and the official
examples/digital/ofdm/ofdm_loopback.grc. No private receiver attributes are used.
Software IQ tags are blocked by channel_model, as in the official example.
"""

from dataclasses import asdict
import math
import time

import numpy as np
import pmt
from gnuradio import blocks, channels, digital, gr, pdu

from errors import TransferError
from phy.tx_progress import TransmitLedger
from runtime_comm import PacketInbox


class PacketPorts(gr.basic_block):
    def __init__(self, queue_capacity, inbox=None):
        gr.basic_block.__init__(self, name="Business PDU ports", in_sig=None, out_sig=None)
        self.received = inbox if inbox is not None else PacketInbox(queue_capacity)
        self.message_port_register_out(pmt.intern("tx"))
        self.message_port_register_in(pmt.intern("rx"))
        self.set_msg_handler(pmt.intern("rx"), self._receive)

    @property
    def overflow(self):
        return self.received.fault_is("CAPACITY_EXCEEDED")

    @property
    def invalid(self):
        return self.received.fault_is("INVALID_PDU")

    def publish(self, packet):
        if not isinstance(packet, bytes) or not packet:
            raise TransferError("INVALID_PDU", "PDU payload must be nonempty bytes")
        self.message_port_pub(pmt.intern("tx"),
                              pmt.cons(pmt.make_dict(), pmt.init_u8vector(len(packet), list(packet))))

    def _receive(self, message):
        # Never stop/wait, reassemble, or write files from the GNU Radio callback.
        if not pmt.is_pair(message) or not pmt.is_u8vector(pmt.cdr(message)):
            self.received.fail("INVALID_PDU", "Malformed receive PDU")
            return
        self.received.offer(bytes(pmt.u8vector_elements(pmt.cdr(message))))



class IQProgress(gr.sync_block):
    """Observe public OFDM IQ tags; never modify data or the DSP implementation."""
    def __init__(self, tag_key, ledger):
        gr.sync_block.__init__(self, name="IQ frame progress",
                               in_sig=[np.complex64], out_sig=[np.complex64])
        self.key, self.ledger = pmt.intern(tag_key), ledger

    def work(self, inputs, outputs):
        count = min(len(inputs[0]), len(outputs[0]))
        outputs[0][:count] = inputs[0][:count]
        for tag in sorted(self.get_tags_in_window(0, 0, count, self.key),
                          key=lambda value: value.offset):
            self.ledger.frame(int(tag.offset), pmt.to_long(tag.value))
        return count


class ImageFlowgraph(gr.top_block):
    def __init__(self, config, mode, progress=None, *, hardware=None, inbox=None, ledger_lock=None):
        gr.top_block.__init__(self, "Semantic SDR image / official OFDM", catch_exceptions=True)
        self.progress = progress
        if mode not in ("loopback", "e310"):
            raise TransferError("UNSUPPORTED_MODE", mode)
        self.state = "NOT_READY"
        self.ports = PacketPorts(config.link.receive_queue_packets, inbox)
        # Two device work batches sustain the sink even when business PDUs
        # are sparse. The idle quota is shared with pending business frames.
        carriers = len(config.phy.occupied_carriers[0])
        payload_symbols = math.ceil((config.link.reference_packet_bytes + 4) * 8 /
                                    config.phy.bps_payload / carriers)
        frame_samples = (3 + payload_symbols) * (config.phy.fft_len + config.phy.cp_len)
        idle_limit = max(2, math.ceil(2 * config.hardware.buffer_samples / frame_samples) + 1)
        self.ledger = TransmitLedger(config.link.max_inflight_pdus, idle_limit, ledger_lock)
        self.iq_progress = IQProgress(config.phy.packet_length_tag_key, self.ledger)
        self.device_delay = (config.hardware.buffer_samples / config.hardware.sample_rate_hz
                             if mode == "e310" else 0.0)
        self.to_stream = pdu.pdu_to_tagged_stream(gr.types.byte_t, config.phy.packet_length_tag_key)
        self.to_pdu = pdu.tagged_stream_to_pdu(gr.types.byte_t, config.phy.packet_length_tag_key)
        # @req REQ-16: preserve independent header/payload selections for both TX and RX.
        kwargs = asdict(config.phy)
        kwargs.pop("backend")
        frame_key = kwargs.pop("frame_length_tag_key")
        if progress is not None:
            progress("phy.ofdm_tx.create", "STARTED")
        self.tx = digital.ofdm_tx(**kwargs, debug_log=False)
        if progress is not None:
            progress("phy.ofdm_tx.create", "COMPLETED")
        kwargs.pop("rolloff")
        if progress is not None:
            progress("phy.ofdm_rx.create", "STARTED")
        self.rx = digital.ofdm_rx(**kwargs, frame_length_tag_key=frame_key, debug_log=False)
        if progress is not None:
            progress("phy.ofdm_rx.create", "COMPLETED")
        self.scale = blocks.multiply_const_cc(config.hardware.tx_digital_scale)
        self.msg_connect(self.ports, "tx", self.to_stream, "pdus")
        self.connect(self.to_stream, self.tx, self.scale, self.iq_progress)
        self.connect(self.rx, self.to_pdu)
        self.msg_connect(self.to_pdu, "pdus", self.ports, "rx")
        if mode == "loopback":
            self.channel = channels.channel_model(noise_voltage=0.0, frequency_offset=0.0,
                                                  epsilon=1.0, taps=[1.0 + 0.0j],
                                                  noise_seed=0, block_tags=True)
            self.throttle = blocks.throttle(gr.sizeof_gr_complex,
                                            config.hardware.sample_rate_hz, True)
            self.connect(self.iq_progress, self.channel, self.throttle, self.rx)
            self._consumed_iq = lambda: self.throttle.nitems_written(0)
        else:
            if hardware is None:
                raise TransferError("DEVICE_UNAVAILABLE", "The runtime must supply E310 IQ endpoints")
            self.connect(self.iq_progress, hardware.sink)
            self._consumed_iq = lambda: hardware.sink.nitems_read(0)
            self.connect(hardware.source, self.rx)
        self.state = "READY"

    def start_session(self):
        if self.progress is not None:
            self.progress("phy.runtime.start", "STARTED")
        self.start()
        self.state = "RUNNING"
        if self.progress is not None:
            self.progress("phy.runtime.start", "COMPLETED")

    def _update_progress(self):
        self.ledger.advance(int(self._consumed_iq()), time.monotonic())

    def admit(self, packet, token=None, idle=False):
        if not isinstance(packet, bytes) or not packet:
            raise TransferError("INVALID_PDU", "PDU payload must be nonempty bytes")
        self._update_progress()
        if not self.ledger.register(token, idle, time.monotonic()):
            return False
        self.ports.publish(packet)
        return True

    def available(self):
        self._update_progress()
        return self.ledger.available()

    def idle_available(self):
        self._update_progress()
        return self.ledger.idle_available()

    def transmitted(self):
        self._update_progress()
        return self.ledger.take()

    def transmit_stats(self):
        self._update_progress()
        result = self.ledger.snapshot()
        result['tx_device_buffer_delay_estimate_seconds'] = self.device_delay
        return result

    def drain(self, maximum=1024):
        return self.ports.received.drain(maximum)

    def generated_samples(self):
        return int(self.scale.nitems_written(0))

    def request_stop(self):
        self.stop()

    def release(self):
        """Called only after the owning runtime has confirmed wait() completed."""
        self.disconnect_all()
        self.state = "STOPPED"

    def shutdown(self):
        """Synchronous convenience for standalone software/component tests."""
        self.request_stop()
        self.wait()
        self.release()
