"""Image use-case orchestration in the application runtime layer.

@req REQ-01 @req REQ-02 @req REQ-03 @req REQ-04 @req REQ-37
@req REQ-40 @req REQ-41 @req REQ-42
All link and image state remains in the worker's single control domain.
"""
import gc
import hashlib
import time

from adapters.image import deliver_business, load_business, prepare_output
from errors import TransferError
from link.protocol import PacketCodec, Receiver, Sender
from logger import phase
from runtime_comm import PacketInbox, new_lock


class ImageSession:
    def __init__(self, config, mode, cancel, events, completion):
        self.config, self.mode = config, mode
        self.cancel, self.events, self.completion = cancel, events, completion
        self.flow = self.hardware = None
        self.sender = self.receiver = None
        self.started = self.first_data = self.finished = None
        self.inbox = PacketInbox(config.link.receive_queue_packets)
        self.ledger_lock = new_lock()
        self.outcome = {"state": "FAILED", "error_code": None, "error": None,
                        "sha256_verified": False, "input_path": config.input_path,
                        "output_path": config.output_path, "session_id": None}

    def progress(self, stage, status):
        if status == "STARTED" and self.cancel.is_set() and not stage.endswith(".close"):
            raise TransferError("PROCESSING_ABORTED", "Initialization cancelled")
        self.events.put(("initialization", stage, status, time.monotonic()))

    def initialize(self):
        self.progress('business.image.read', 'STARTED')
        self.data, self.image_info = load_business(
            'image', self.config.input_path, self.config.link.max_image_bytes)
        prepare_output(self.config.input_path, self.config.output_path)
        self.progress('business.image.read', 'COMPLETED')
        self.codec = PacketCodec(self.config.link.reference_packet_bytes, self.config.link.max_image_bytes)
        self.sender = Sender(self.codec, self.data, self.config.link.retry_holdoff_seconds,
                             self.config.link.max_attempts_per_chunk)
        self.receiver = Receiver(self.codec, expected_session=self.sender.session)
        self.outcome.update(session_id=self.sender.session.hex(), image_bytes=len(self.data),
                            expected_sha256=self.sender.digest.hex(), image=self.image_info)
        self.events.put(('context', dict(self.outcome)))
        if self.cancel.is_set():
            raise TransferError('PROCESSING_ABORTED', 'Cancelled before initialization')
        self.progress('dependencies.phy_import', 'STARTED')
        from phy.ofdm import ImageFlowgraph
        from gnuradio import gr
        self.progress('dependencies.phy_import', 'COMPLETED')
        self.progress('phy.graph.create', 'STARTED')
        if self.mode == 'e310':
            self.progress('dependencies.iio_import', 'STARTED')
            from hardware.e310 import E310
            self.progress('dependencies.iio_import', 'COMPLETED')
            hardware = E310(self.config.hardware, progress=self.progress)
            self.hardware = hardware
        self.flow = ImageFlowgraph(self.config, self.mode, progress=self.progress,
                                   hardware=self.hardware, inbox=self.inbox, ledger_lock=self.ledger_lock)
        self.progress('phy.graph.create', 'COMPLETED')
        self.outcome['gnuradio_version'] = gr.version()
        self.outcome['hardware_readback'] = self.hardware.readback if self.hardware else None

    def begin_transfer(self):
        self.started = time.monotonic()
        phase("WARMUP", self.started)
        self.events.put(("ready", self.started))

    def transfer(self):
        self.warmup = self.config.session.warmup_packets
        self.last_feedback = self.started
        while True:
            now = time.monotonic()
            self._check_running(now)
            self._consume_progress()
            self._receive_packets()
            if self.sender.complete:
                return
            self._update_feedback(now)
            self._supply_packets()
            self.cancel.wait(self.config.session.poll_interval_seconds)

    def _check_running(self, now):
        if self.cancel.is_set():
            self.receiver.cancel()
            raise TransferError("PROCESSING_ABORTED", "Transfer cancelled")
        if now - self.started >= self.config.session.transfer_timeout_seconds:
            raise TransferError("TRANSFER_TIMEOUT", "Image transfer deadline exceeded")
        if self.completion.is_set():
            code = "DATA_PATH_FAILURE" if self.mode == "e310" else "STREAM_FAILURE"
            raise TransferError(code, self.completion.error or "GNU Radio ended before image completion")

    def _consume_progress(self):
        for index, handed_off in self.flow.transmitted():
            self.sender.mark_transmitted(index, handed_off, self.flow.device_delay)

    def _receive_packets(self):
        for packet in self.flow.drain():
            self.receiver.accept(packet)
            if self.receiver.complete_data is None:
                continue
            if self.cancel.is_set():
                self.receiver.cancel()
                raise TransferError("PROCESSING_ABORTED", "Cancelled before delivery")
            data = self.receiver.complete_data
            info = deliver_business("image", data, self.config.output_path, self.cancel)
            self.finished = time.monotonic()
            self.sender.feedback(self.receiver.feedback(delivered=True))
            self.outcome.update(state="SUCCEEDED", sha256_verified=True,
                                received_sha256=hashlib.sha256(data).hexdigest(), received_image=info)
            return

    def _update_feedback(self, now):
        if now - self.last_feedback >= self.config.link.feedback_interval_seconds:
            feedback = self.receiver.feedback()
            if feedback is not None:
                self.sender.feedback(feedback)
            self.last_feedback = now

    def _supply_packets(self):
        if self.warmup:
            for _ in range(min(self.warmup, self.flow.idle_available())):
                if not self.flow.admit(self.codec.idle, idle=True):
                    break
                self.warmup -= 1
        if self.warmup:
            return
        for _ in range(self.flow.available()):
            packet = self.sender.next_packet(time.monotonic())
            if packet is None or packet == self.codec.idle:
                break
            if not self.flow.admit(packet, token=self.sender.last_selected):
                raise TransferError("TX_PROGRESS_FAILURE", "Reserved send slot was unavailable")
            if self.first_data is None:
                self.first_data = time.monotonic()
                phase("TRANSFER", self.first_data)
                self.events.put(("transfer_started", self.first_data))
        for _ in range(self.flow.idle_available()):
            if not self.flow.admit(self.codec.idle, idle=True):
                break
            self.sender.idle_packets += 1

    def fail(self, error):
        if self.cancel.is_set():
            if self.sender is not None:
                self.sender.cancel()
            if self.receiver is not None:
                self.receiver.cancel()
        self.outcome.update(state="CANCELLED" if self.cancel.is_set() else "FAILED",
                            error_code=getattr(error, "code", "SESSION_ABORTED"), error=str(error))

    def summarize(self):
        if self.first_data is not None:
            self.outcome['transfer_seconds'] = (self.finished or time.monotonic()) - self.first_data
        else:
            self.outcome['transfer_seconds'] = None
        if self.sender is not None:
            self.outcome.update(initial_packets=self.sender.initial_packets,
                                retry_packets=self.sender.retry_packets,
                                idle_packets=self.sender.idle_packets, fragment_count=self.sender.count)
        if self.receiver is not None:
            self.outcome.update(received_fragments=len(self.receiver.chunks),
                                bad_packets=self.receiver.bad_packets,
                                duplicate_packets=self.receiver.duplicates,
                                foreign_packets=self.receiver.foreign_packets)
        if self.flow is not None:
            self.outcome['tx_iq_samples'] = self.flow.generated_samples()
            try:
                self.outcome.update(self.flow.transmit_stats())
            except Exception as error:
                self.outcome['tx_progress_error'] = str(error)
        return self.outcome

    def close(self, observer):
        # This worker alone owns the resources. The parent enforces the deadline.
        try:
            if self.flow is not None:
                self.flow.request_stop()
                if observer is not None:
                    observer.join()
                    if self.completion.error:
                        raise TransferError("RELEASE_FAILURE", self.completion.error)
                else:
                    self.flow.wait()
                self.flow.release()
                self.flow = None
            gc.collect()
            if self.hardware is not None:
                self.hardware.close()
                self.hardware = None
        finally:
            self.inbox.close()
