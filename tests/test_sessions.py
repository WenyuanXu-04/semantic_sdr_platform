"""@req REQ-02 @req REQ-03 @req REQ-04 @req REQ-14 @req REQ-16
@req REQ-15 @req REQ-17 @req REQ-18 @req REQ-19 @req REQ-20 @req REQ-21 @req REQ-37 @req REQ-39

Supervisor contract tests never open devices. Actual software OFDM integration
is opt-in: SEMANTIC_SDR_RUN_LOOPBACK_TESTS=1. All execution is user initiated.
"""

from dataclasses import replace
import json
import multiprocessing as mp
import os
import random
import selectors
import signal
import re
import subprocess
import sys
import threading

import yaml
from pathlib import Path
import tempfile
import time
import unittest

from PIL import Image

from applications.image_transfer import supervise
from configs.runtime import ROOT, load_config


def blocked_initialization(config, mode, cancel, events):
    while not cancel.wait(0.01):
        pass
    events.put(("closed", True))


def blocked_shutdown(config, mode, cancel, events):
    events.put(("ready", time.monotonic()))
    events.put(("outcome", {"state": "FAILED", "error_code": "SESSION_ABORTED",
                            "error": "test fault", "sha256_verified": False}))
    while True:
        time.sleep(0.01)


def cooperative_cancel(config, mode, cancel, events):
    events.put(("ready", time.monotonic()))
    cancel.wait()
    events.put(("outcome", {"state": "CANCELLED", "error_code": "PROCESSING_ABORTED",
                            "sha256_verified": False}))
    events.put(("closed", True))


def staged_initialization_timeout(config, mode, cancel, events):
    events.put(("initialization", "e310.rx.open", "STARTED", time.monotonic()))
    cancel.wait()
    # Simulate the native call returning after the supervisor's deadline.
    events.put(("outcome", {"state": "CANCELLED", "error_code": "PROCESSING_ABORTED",
                            "sha256_verified": False}))
    events.put(("closed", True))


class SupervisorTests(unittest.TestCase):
    def config(self):
        config = load_config()
        return replace(config, session=replace(config.session, initialization_timeout_seconds=2,
                                               shutdown_timeout_seconds=0.2,
                                               poll_interval_seconds=0.005))

    def test_initialization_timeout_is_bounded(self):
        start = time.monotonic()
        result = supervise(self.config(), "loopback", worker_target=blocked_initialization)
        self.assertEqual(result["state"], "FAILED")
        self.assertEqual(result["error_code"], "INITIALIZATION_TIMEOUT")
        self.assertIsNone(result["goodput_bits_per_second"])
        self.assertLess(time.monotonic() - start, 6)

    def test_blocked_shutdown_does_not_claim_release(self):
        result = supervise(self.config(), "loopback", worker_target=blocked_shutdown)
        self.assertFalse(result["resource_release_confirmed"])
        self.assertEqual(result["cleanup_error_code"], "RELEASE_FAILURE")
        self.assertIsNone(result["goodput_bits_per_second"])

    def test_cancel_is_a_distinct_terminal_result(self):
        cancel = mp.get_context("spawn").Event()
        cancel.set()
        result = supervise(self.config(), "loopback", cancel, worker_target=cooperative_cancel)
        self.assertEqual(result["state"], "CANCELLED")
        self.assertIsNone(result["goodput_bits_per_second"])

    def test_timeout_retains_stage_and_is_not_user_cancellation(self):
        config = self.config()
        # Leave enough time for a spawned worker to import before reporting.
        config = replace(config, session=replace(config.session, shutdown_timeout_seconds=1))
        result = supervise(config, "loopback", worker_target=staged_initialization_timeout)
        self.assertEqual(result["state"], "FAILED")
        self.assertEqual(result["error_code"], "INITIALIZATION_TIMEOUT")
        self.assertEqual(result["initialization_stage"], "e310.rx.open")
        self.assertEqual(result["initialization_stage_status"], "STARTED")
        self.assertIsNone(result["goodput_bits_per_second"])


@unittest.skipUnless(os.environ.get("SEMANTIC_SDR_RUN_LOOPBACK_TESTS") == "1",
                     "Set SEMANTIC_SDR_RUN_LOOPBACK_TESTS=1 to run official OFDM integration")
class OfficialLoopbackTests(unittest.TestCase):
    def test_sigterm_requests_cooperative_stop_and_stdout_remains_json(self):
        # @req REQ-03 @req REQ-04 @req REQ-39 @req REQ-44
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "large.png"
            target = Path(directory) / "out.png"
            record = Path(directory) / "result.json"
            Image.frombytes("RGB", (512, 512),
                            random.Random(7).randbytes(512 * 512 * 3)).save(source)
            Image.new("RGB", (8, 8), "red").save(target)
            previous = target.read_bytes()
            command = [sys.executable, "-B", "-m", "applications.image_transfer",
                       "--mode", "loopback", "--input", str(source),
                       "--output", str(target), "--result", str(record)]
            process = subprocess.Popen(command, cwd=ROOT, stdout=subprocess.PIPE,
                                       stderr=subprocess.PIPE)
            selector = selectors.DefaultSelector()
            selector.register(process.stderr, selectors.EVENT_READ)
            diagnostics = b""
            try:
                deadline = time.monotonic() + 15
                while b"[PHASE] TRANSFER" not in diagnostics and time.monotonic() < deadline:
                    for key, _ in selector.select(0.1):
                        chunk = os.read(key.fileobj.fileno(), 4096)
                        if not chunk:
                            self.fail(diagnostics.decode(errors="replace"))
                        diagnostics += chunk
                self.assertIn(b"[PHASE] TRANSFER", diagnostics)
                process.send_signal(signal.SIGTERM)
                stdout, stderr = process.communicate(timeout=10)
                diagnostics += stderr
                result = json.loads(stdout)
                self.assertEqual(process.returncode, 130, diagnostics.decode(errors="replace"))
                self.assertEqual(result["state"], "CANCELLED", result)
                self.assertTrue(result["resource_release_confirmed"], result)
                self.assertEqual(target.read_bytes(), previous)
                self.assertEqual(json.loads(record.read_text()), result)
            finally:
                selector.close()
                if process.poll() is None:
                    process.kill()
                    process.communicate()

    def test_cli_phase_observation_preserves_delivery_and_release(self):
        # @req REQ-04 @req REQ-03 @req REQ-37 @req REQ-36
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "source.png"
            destination = Path(directory) / "received.png"
            record = Path(directory) / "result.json"
            Image.new("RGB", (31, 27), "green").save(source)
            run = subprocess.run(
                [sys.executable, "-B", "-m", "applications.image_transfer",
                 "--mode", "loopback", "--input", str(source),
                 "--output", str(destination), "--result", str(record)],
                cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout)
            result = json.loads(record.read_text())
            self.assertEqual(result["state"], "SUCCEEDED", result)
            self.assertTrue(result["sha256_verified"])
            self.assertTrue(result["resource_release_confirmed"])
            self.assertEqual(destination.read_bytes(), source.read_bytes())
            phases = re.findall(r"\[PHASE\] ([A-Z_]+) monotonic=([0-9.]+)", run.stdout)
            self.assertEqual([phase for phase, _ in phases],
                             ["INITIALIZATION", "WARMUP", "TRANSFER", "STOPPING", "WORKER_END"])
            times = [float(value) for _, value in phases]
            self.assertEqual(times, sorted(times))

    def test_corrupted_payload_iq_is_not_delivered_as_valid_bytes(self):
        import numpy as np
        import pmt
        from gnuradio import gr
        from phy.ofdm import ImageFlowgraph

        config = load_config()

        class CorruptFirstPayload(gr.sync_block):
            def __init__(self):
                gr.sync_block.__init__(self, name="Test-only payload erasure",
                                       in_sig=[np.complex64], out_sig=[np.complex64])
                self.region = None
                self.erased = 0

            def work(self, inputs, outputs):
                count = len(outputs[0])
                outputs[0][:] = inputs[0][:count]
                position = self.nitems_read(0)
                if self.region is None:
                    tags = self.get_tags_in_window(0, 0, count,
                                                   pmt.intern(config.phy.packet_length_tag_key))
                    if tags:
                        # Keep the public transmitter's two sync symbols and
                        # header intact. Erase only its first payload's IQ.
                        begin = tags[0].offset + 3 * (config.phy.fft_len + config.phy.cp_len)
                        self.region = (begin, tags[0].offset + pmt.to_long(tags[0].value))
                if self.region is not None:
                    low = max(position, self.region[0])
                    high = min(position + count, self.region[1])
                    if high > low:
                        outputs[0][low - position:high - position] = 0
                        self.erased += high - low
                return count

        flow = ImageFlowgraph(config, "loopback")
        erasure = CorruptFirstPayload()
        flow.disconnect(flow.iq_progress, flow.channel)
        flow.connect(flow.iq_progress, erasure, flow.channel)
        valid = b"Y" * config.link.reference_packet_bytes
        received = []
        try:
            flow.start_session()
            self.assertTrue(flow.admit(b"X" * config.link.reference_packet_bytes))
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not received:
                for _ in range(min(flow.available(), 4)):
                    flow.admit(valid)
                received.extend(flow.drain())
                time.sleep(0.005)
            self.assertGreater(erasure.erased, 0)
            self.assertTrue(received, "Receiver did not recover following valid packets")
            self.assertTrue(all(packet == valid for packet in received))
        finally:
            flow.shutdown()

    def test_cancel_with_pending_iq_preserves_output_and_allows_next_session(self):
        # @req REQ-03 @req REQ-17 @req REQ-40 @req REQ-41
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "large.png"
            destination = Path(directory) / "received.png"
            Image.frombytes("RGB", (512, 512),
                            random.Random(43).randbytes(512 * 512 * 3)).save(source)
            Image.new("RGB", (8, 8), "blue").save(destination)
            previous = destination.read_bytes()
            config = load_config(input_path=str(source), output_path=str(destination), timeout=12)
            cancel = mp.get_context("spawn").Event()
            timer = threading.Timer(1.2, cancel.set)
            timer.start()
            try:
                result = supervise(config, "loopback", cancel)
            finally:
                timer.cancel()
                timer.join()
            self.assertEqual(result['state'], 'CANCELLED', result)
            self.assertTrue(result['resource_release_confirmed'])
            self.assertEqual(destination.read_bytes(), previous)
            Image.new("RGB", (19, 17), "green").save(source)
            result = supervise(config, "loopback")
            self.assertEqual(result['state'], 'SUCCEEDED', result)
            self.assertTrue(result['resource_release_confirmed'])
            self.assertEqual(destination.read_bytes(), source.read_bytes())

    def test_full_image_progress_and_release(self):
        # @req REQ-40 @req REQ-41 @req REQ-42
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "full.png"
            destination = Path(directory) / "received.png"
            Image.frombytes("RGB", (127, 113),
                            random.Random(42).randbytes(127 * 113 * 3)).save(source)
            config = load_config(input_path=str(source), output_path=str(destination), timeout=12)
            result = supervise(config, "loopback")
            self.assertEqual(result['state'], 'SUCCEEDED', result)
            self.assertTrue(result['resource_release_confirmed'])
            self.assertEqual(source.read_bytes(), destination.read_bytes())
            self.assertEqual(result['tx_progress_scope'], 'software_sink_consumed_iq_not_rf_ack')
            self.assertLessEqual(result['tx_peak_pending_pdus'],
                                 result['tx_data_limit_pdus'] + result['tx_idle_limit_pdus'])
            self.assertLessEqual(result['tx_peak_idle_pdus'], result['tx_idle_limit_pdus'])
            self.assertGreater(result['tx_completed_pdus'], 0)
            self.assertGreater(result['tx_max_submit_to_sink_seconds'], 0)

    def test_modulation_matrix_image_roundtrip(self):
        # @req REQ-16 @req REQ-30 @req REQ-31 @req REQ-32 @req REQ-36
        # Incompressible image exercises multiple fragments and byte values
        # for each modulation pair, using explicit compatible packet profiles.
        # Every pair uses the real YAML loader.
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "matrix.png"
            Image.frombytes("RGB", (31, 27),
                            random.Random(20261015).randbytes(31 * 27 * 3)).save(source)
            expected = source.read_bytes()
            session_ids = set()
            for header in (1, 2, 3):
                for payload in (1, 2, 3):
                    with self.subTest(header=header, payload=payload):
                        raw = yaml.safe_load((ROOT / "configs/qpsk_ofdm.yaml").read_text())
                        raw.update(yaml.safe_load((ROOT / "configs/link.yaml").read_text()))
                        raw.update(yaml.safe_load((ROOT / "configs/application.yaml").read_text()))
                        raw.pop("logging", None)
                        raw["phy"].update(bps_header=header, bps_payload=payload)
                        # The installed official BPSK payload chain exhausts
                        # its tagged-stream output buffer at 512-byte packets.
                        # Keep its validated 256-byte profile explicit; the
                        # other integration tests exercise the default profile.
                        packet_bytes = 256 if payload == 1 else 512
                        raw["link"]["reference_packet_bytes"] = packet_bytes
                        config_path = Path(directory) / f"config_{header}_{payload}.yaml"
                        config_path.write_text(yaml.safe_dump(raw))
                        destination = Path(directory) / f"received_{header}_{payload}.png"
                        config = load_config(config_path, input_path=str(source),
                                             output_path=str(destination), timeout=10)
                        result = supervise(config, "loopback")
                        self.assertEqual(result["state"], "SUCCEEDED", result)
                        self.assertTrue(result["sha256_verified"])
                        self.assertTrue(result["resource_release_confirmed"])
                        self.assertEqual(destination.read_bytes(), expected)
                        self.assertGreater(result["fragment_count"], 1)
                        actual = result["configuration"]["phy"]
                        self.assertEqual((actual["bps_header"], actual["bps_payload"]),
                                         (header, payload))
                        self.assertEqual(result["configuration"]["link"]["reference_packet_bytes"],
                                         packet_bytes)
                        session_ids.add(result["session_id"])
            self.assertEqual(len(session_ids), 9)

    def test_image_roundtrip_and_repeat_session_release(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "image.png"
            destination = Path(directory) / "received.png"
            Image.new("RGB", (31, 27), (12, 120, 33)).save(source)
            config = load_config(input_path=str(source), output_path=str(destination), timeout=10)
            session_ids = []
            for _ in range(2):
                result = supervise(config, "loopback")
                self.assertEqual(result["state"], "SUCCEEDED", result)
                self.assertTrue(result["sha256_verified"])
                self.assertTrue(result["resource_release_confirmed"])
                self.assertEqual(source.read_bytes(), destination.read_bytes())
                self.assertEqual(result["feedback_scope"], "in_process_only")
                session_ids.append(result["session_id"])
            self.assertNotEqual(*session_ids)


@unittest.skipUnless(os.environ.get("SEMANTIC_SDR_RUN_E310_TESTS") == "1",
                     "Set SEMANTIC_SDR_RUN_E310_TESTS=1 only when the E310 RF path is ready")
class E310ImageTests(unittest.TestCase):
    def test_actual_device_image_roundtrip(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "image.png"
            destination = Path(directory) / "received.png"
            Image.new("RGB", (61, 57), (12, 120, 33)).save(source)
            config = load_config(input_path=str(source), output_path=str(destination),
                                 uri=os.environ.get("SEMANTIC_SDR_E310_URI"), timeout=30)
            result = supervise(config, "e310")
            self.assertEqual(result["state"], "SUCCEEDED", result)
            self.assertTrue(result["sha256_verified"])
            self.assertTrue(result["resource_release_confirmed"])
            self.assertIsNotNone(result["hardware_readback"])
            self.assertEqual(source.read_bytes(), destination.read_bytes())


if __name__ == "__main__":
    unittest.main()
