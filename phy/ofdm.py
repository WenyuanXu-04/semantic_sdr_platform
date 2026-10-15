"""@req REQ-14 @req REQ-15 @req REQ-16 @req REQ-17

Reference: installed gnuradio/digital/ofdm_txrx.py and the official
examples/digital/ofdm/ofdm_loopback.grc. No private receiver attributes are used.
Software IQ tags are blocked by channel_model, as in the official example.
"""

from dataclasses import asdict
import queue
import threading

import numpy as np
import pmt
from gnuradio import blocks, channels, digital, gr, pdu

from link.protocol import TransferError


class PacketPorts(gr.basic_block):
    def __init__(self, queue_capacity):
        gr.basic_block.__init__(self, name="Business PDU ports", in_sig=None, out_sig=None)
        self.received = queue.Queue(maxsize=queue_capacity)
        self.overflow = False
        self.invalid = False
        self.message_port_register_out(pmt.intern("tx"))
        self.message_port_register_in(pmt.intern("rx"))
        self.set_msg_handler(pmt.intern("rx"), self._receive)

    def publish(self, packet):
        if not isinstance(packet, bytes) or not packet:
            raise TransferError("INVALID_PDU", "PDU payload must be nonempty bytes")
        self.message_port_pub(pmt.intern("tx"),
                              pmt.cons(pmt.make_dict(), pmt.init_u8vector(len(packet), list(packet))))

    def _receive(self, message):
        # Never stop/wait, reassemble, or write files from the GNU Radio callback.
        if not pmt.is_pair(message) or not pmt.is_u8vector(pmt.cdr(message)):
            self.invalid = True
            return
        try:
            self.received.put_nowait(bytes(pmt.u8vector_elements(pmt.cdr(message))))
        except queue.Full:
            self.overflow = True


class PacketConsumption(gr.sync_block):
    """Return admission credits when PDU bytes enter the bounded stream graph."""
    def __init__(self, tag_key):
        gr.sync_block.__init__(self, name="PDU admission credits",
                               in_sig=[np.uint8], out_sig=[np.uint8])
        self.key = pmt.intern(tag_key)
        self._lock = threading.Lock()
        self._consumed = 0

    def work(self, inputs, outputs):
        count = len(outputs[0])
        outputs[0][:] = inputs[0][:count]
        tags = self.get_tags_in_window(0, 0, count, self.key)
        with self._lock:
            self._consumed += len(tags)
        return count

    def take(self):
        with self._lock:
            value, self._consumed = self._consumed, 0
        return value


class ImageFlowgraph(gr.top_block):
    def __init__(self, config, mode, progress=None):
        gr.top_block.__init__(self, "Semantic SDR image / official OFDM", catch_exceptions=True)
        self.progress = progress
        if mode not in ("loopback", "e310"):
            raise TransferError("UNSUPPORTED_MODE", mode)
        self.state = "NOT_READY"
        self.hardware = None
        self.ports = PacketPorts(config.link.receive_queue_packets)
        self.credits = PacketConsumption(config.phy.packet_length_tag_key)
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
        self.connect(self.to_stream, self.credits, self.tx, self.scale)
        self.connect(self.rx, self.to_pdu)
        self.msg_connect(self.to_pdu, "pdus", self.ports, "rx")
        if mode == "loopback":
            self.channel = channels.channel_model(noise_voltage=0.0, frequency_offset=0.0,
                                                  epsilon=1.0, taps=[1.0 + 0.0j],
                                                  noise_seed=0, block_tags=True)
            self.throttle = blocks.throttle(gr.sizeof_gr_complex,
                                            config.hardware.sample_rate_hz, True)
            self.connect(self.scale, self.channel, self.throttle, self.rx)
        else:
            # Software mode does not import or initialize any IIO device.
            if progress is not None:
                progress("dependencies.iio_import", "STARTED")
            from hardware.e310 import E310
            if progress is not None:
                progress("dependencies.iio_import", "COMPLETED")
            self.hardware = E310(config.hardware, progress=progress)
            self.connect(self.scale, self.hardware.sink)
            self.connect(self.hardware.source, self.rx)
        self.inflight = 0
        self.limit = config.link.max_inflight_pdus
        self.ended = threading.Event()
        self.wait_error = None
        self.waiter = None
        self.state = "READY"

    def start_session(self):
        if self.progress is not None:
            self.progress("phy.runtime.start", "STARTED")
        self.start()
        self.waiter = threading.Thread(target=self._observe_exit, daemon=True,
                                       name="ofdm-runtime-wait")
        self.waiter.start()
        self.state = "RUNNING"
        if self.hardware is not None:
            self.hardware.state = "RUNNING"
        if self.progress is not None:
            self.progress("phy.runtime.start", "COMPLETED")

    def _observe_exit(self):
        try:
            self.wait()
        except Exception as error:
            self.wait_error = str(error)
        finally:
            self.ended.set()

    def admit(self, packet):
        self.inflight = max(0, self.inflight - self.credits.take())
        if self.inflight >= self.limit:
            return False
        self.inflight += 1
        self.ports.publish(packet)
        return True

    def available(self):
        self.inflight = max(0, self.inflight - self.credits.take())
        return self.limit - self.inflight

    def drain(self, maximum=1024):
        if self.ports.overflow:
            raise TransferError("CAPACITY_EXCEEDED", "Receive PDU queue overflowed")
        if self.ports.invalid:
            raise TransferError("INVALID_PDU", "Malformed receive PDU")
        for _ in range(maximum):
            try:
                yield self.ports.received.get_nowait()
            except queue.Empty:
                return

    def shutdown(self):
        self.stop()
        if self.waiter is not None:
            self.waiter.join()  # The outside supervisor enforces the shutdown deadline.
        else:
            self.wait()
        self.disconnect_all()
        self.state = "STOPPED"
        if self.hardware is not None:
            self.hardware.close()
            self.hardware = None
