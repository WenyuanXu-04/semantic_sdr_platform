"""@req REQ-03 @req REQ-04 @req REQ-29 @req REQ-31 @req REQ-39 @req REQ-44"""
from dataclasses import replace
import io
import json
import multiprocessing as mp
from pathlib import Path
import queue
import selectors
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

import yaml
from PIL import Image

from applications.runtime import supervise
from applications.session import ImageSession
from configs.runtime import ROOT, load_config
from logger import close, configure, get_logger
from runtime_comm import FlowCompletion, PacketInbox
from errors import TransferError


class CommunicationTests(unittest.TestCase):
    def test_close_wakes_blocked_receiver_and_rejects_new_work(self):
        inbox = PacketInbox(1)
        entered = threading.Event()
        results = []
        def receive():
            entered.set()
            results.append(inbox.receive())
        thread = threading.Thread(target=receive)
        thread.start()
        self.assertTrue(entered.wait(1))
        inbox.close()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [None])
        self.assertFalse(inbox.offer(b"late"))

    def test_overflow_and_first_fault_are_visible(self):
        inbox = PacketInbox(1)
        self.assertTrue(inbox.offer(b"first"))
        self.assertFalse(inbox.offer(b"second"))
        inbox.fail("INVALID_PDU", "later fault")
        self.assertEqual(inbox.qsize(), 1)
        with self.assertRaises(TransferError) as caught:
            inbox.drain()
        self.assertEqual(caught.exception.code, "CAPACITY_EXCEEDED")
        inbox.close()

    def test_owned_bytes_and_bounded_wait(self):
        inbox = PacketInbox(1)
        payload = bytearray(b"original")
        inbox.offer(payload)
        payload[:] = b"modified"
        self.assertEqual(inbox.receive(), b"original")
        with self.assertRaises(queue.Empty):
            inbox.receive(timeout=0.01)


class LoggingTests(unittest.TestCase):
    def tearDown(self):
        close()

    def test_unavailable_log_configuration_has_explicit_failure(self):
        with self.assertRaises(TransferError) as caught:
            configure("NOT_A_LEVEL", io.StringIO())
        self.assertEqual(caught.exception.code, "LOG_UNAVAILABLE")

    def test_reconfigure_filter_and_concurrent_records(self):
        stream = io.StringIO()
        configure("WARNING", stream)
        configure("WARNING", stream)
        log = get_logger("test")
        log.info("hidden")
        def write(index):
            for count in range(10):
                log.warning("record-%s-%s", index, count)
        threads = [threading.Thread(target=write, args=(i,)) for i in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        lines = stream.getvalue().splitlines()
        self.assertEqual(len(lines), 40)
        self.assertNotIn("hidden", stream.getvalue())
        self.assertTrue(all(" WARNING " in line and "semantic_sdr.test:" in line for line in lines))
        close()
        self.assertFalse(stream.closed)


class ConfigurationLayersTests(unittest.TestCase):
    def test_legacy_and_split_settings_match_and_explicit_overrides_win(self):
        raw = yaml.safe_load((ROOT / "configs/qpsk_ofdm.yaml").read_text())
        raw.update(yaml.safe_load((ROOT / "configs/link.yaml").read_text()))
        application = yaml.safe_load((ROOT / "configs/application.yaml").read_text())
        raw.update({k: application[k] for k in ("session", "image_example")})
        with tempfile.TemporaryDirectory() as directory:
            legacy = Path(directory) / "legacy.yaml"
            legacy.write_text(yaml.safe_dump(raw))
            self.assertEqual(load_config(legacy).snapshot(), load_config().snapshot())
            raw["session"]["transfer_timeout_seconds"] = 7
            raw["link"]["reference_packet_bytes"] = 256
            legacy.write_text(yaml.safe_dump(raw))
            self.assertEqual(load_config(legacy).session.transfer_timeout_seconds, 7)
            explicit = load_config(legacy, app_path=ROOT / "configs/application.yaml",
                                   link_path=ROOT / "configs/link.yaml", timeout=9)
            self.assertEqual(explicit.session.transfer_timeout_seconds, 9)
            self.assertEqual(explicit.link, load_config().link)


class LifecycleTests(unittest.TestCase):
    def test_statistics_failure_still_cleans_owned_session(self):
        from applications.runtime import _transfer_worker
        session = Mock()
        session.outcome = {"state": "SUCCEEDED", "sha256_verified": True}
        session.summarize.side_effect = RuntimeError("statistics unavailable")
        events = Mock()
        with patch("applications.runtime.ImageSession", return_value=session):
            _transfer_worker(load_config(), "loopback", threading.Event(), events)
        session.close.assert_called_once()
        outcome = next(call.args[0][1] for call in events.put.call_args_list
                       if call.args[0][0] == "outcome")
        self.assertEqual(outcome["state"], "SUCCEEDED")
        self.assertIn("statistics unavailable", outcome["measurement_error"])
        self.assertIn((("closed", True),), [call.args for call in events.put.call_args_list])

    def test_process_start_failure_rolls_back_without_claiming_hardware_use(self):
        with patch("multiprocessing.context.SpawnProcess.start", side_effect=OSError("start rejected")):
            result = supervise(load_config(), "loopback")
        self.assertEqual(result["state"], "FAILED")
        self.assertEqual(result["error_code"], "SESSION_ABORTED")
        self.assertTrue(result["resource_release_confirmed"])
        self.assertIsNone(result["goodput_bits_per_second"])

    def test_device_is_released_if_flowgraph_construction_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "input.png"
            Image.new("RGB", (8, 8)).save(image)
            config = load_config(input_path=str(image), output_path=str(Path(directory)/"out.png"))
            events, cancel = Mock(), threading.Event()
            session = ImageSession(config, "e310", cancel, events, FlowCompletion())
            device = Mock()
            with patch("hardware.e310.E310", return_value=device), \
                 patch("phy.ofdm.ImageFlowgraph", side_effect=RuntimeError("graph rejected")):
                with self.assertRaisesRegex(RuntimeError, "graph rejected"):
                    session.initialize()
            session.close(None)
            session.close(None)
            device.close.assert_called_once()
