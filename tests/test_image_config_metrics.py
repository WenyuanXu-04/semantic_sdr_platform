"""@req REQ-01 @req REQ-04 @req REQ-05 @req REQ-06 @req REQ-07
@req REQ-08 @req REQ-22 @req REQ-23 @req REQ-24 @req REQ-25
@req REQ-29 @req REQ-30 @req REQ-31 @req REQ-32 @req REQ-38
"""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image
import yaml

from adapters.image import load_business, prepare_output, read_image, save_image
from configs.runtime import ConfigurationError, ROOT, load_config
from link.protocol import TransferError
from metrics.results import RecordError, make_result, save_result


class ImageTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.input = self.root / "in.png"
        self.output = self.root / "out.png"
        Image.new("RGB", (13, 17), (25, 60, 100)).save(self.input)

    def test_original_encoded_bytes_and_readable_output(self):
        data, info = read_image(self.input, 4096)
        prepare_output(self.input, self.output)
        received = save_image(data, self.output)
        self.assertEqual(self.output.read_bytes(), self.input.read_bytes())
        self.assertEqual((received["width"], received["height"]), (13, 17))
        self.assertEqual(info["business"], "image")

    def test_invalid_or_empty_input_is_rejected(self):
        for data in (b"", b"not an image"):
            source = self.root / "bad"
            source.write_bytes(data)
            with self.assertRaises(TransferError) as error:
                read_image(source, 4096)
            self.assertEqual(error.exception.code, "INVALID_INPUT")

    def test_unsupported_business_is_explicitly_rejected(self):
        with self.assertRaises(TransferError) as error:
            load_business("audio", self.input, 4096)
        self.assertEqual(error.exception.code, "UNSUPPORTED_BUSINESS")

    def test_invalid_output_content_preserves_previous_result(self):
        self.output.write_bytes(b"previous result")
        with self.assertRaises(TransferError):
            save_image(b"not an image", self.output)
        self.assertEqual(self.output.read_bytes(), b"previous result")

    def test_cancel_and_write_failure_preserve_output(self):
        data = self.input.read_bytes()
        self.output.write_bytes(b"previous result")
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(TransferError):
            save_image(data, self.output, cancel)
        with patch("adapters.image.os.replace", side_effect=OSError("write denied")):
            with self.assertRaises(TransferError) as error:
                save_image(data, self.output)
        self.assertEqual(error.exception.code, "OUTPUT_UNAVAILABLE")
        self.assertEqual(self.output.read_bytes(), b"previous result")
        self.assertEqual(list(self.root.glob("*.part")), [])

    def test_identical_paths_and_directory_output_rejected(self):
        with self.assertRaises(TransferError):
            prepare_output(self.input, self.input)
        with self.assertRaises(TransferError):
            prepare_output(self.input, self.root)


class ConfigTests(unittest.TestCase):
    def changed(self, update):
        raw = yaml.safe_load((ROOT / "configs/qpsk_ofdm.yaml").read_text())
        raw.update(yaml.safe_load((ROOT / "configs/link.yaml").read_text()))
        raw.update(yaml.safe_load((ROOT / "configs/application.yaml").read_text()))
        raw.pop("logging", None)
        update(raw)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.yaml"
            path.write_text(yaml.safe_dump(raw))
            return load_config(path)

    def test_frozen_snapshot_and_explicit_overrides(self):
        config = load_config(input_path="test.png", output_path="received.png", timeout=3)
        self.assertEqual(config.session.transfer_timeout_seconds, 3)
        original_rate = config.hardware.sample_rate_hz
        snapshot = config.snapshot()
        snapshot["hardware"]["sample_rate_hz"] = 99
        self.assertEqual(config.hardware.sample_rate_hz, original_rate)
        self.assertTrue(Path(config.input_path).is_absolute())

    def test_supported_modulation_pairs_and_recorded_snapshot(self):
        # @req REQ-30 @req REQ-31 @req REQ-32
        for header in (1, 2, 3):
            for payload in (1, 2, 3):
                with self.subTest(header=header, payload=payload):
                    config = self.changed(lambda v: v["phy"].update(
                        bps_header=header, bps_payload=payload))
                    self.assertEqual((config.phy.bps_header, config.phy.bps_payload),
                                     (header, payload))
                    snapshot = config.snapshot()["phy"]
                    self.assertEqual((snapshot["bps_header"], snapshot["bps_payload"]),
                                     (header, payload))

    def test_modulation_type_and_unsupported_values_rejected(self):
        # @req REQ-29 @req REQ-30
        for field in ("bps_header", "bps_payload"):
            for value in (0, -1, 4, 16, True, False, 1.0, "2", None):
                with self.subTest(field=field, value=value):
                    with self.assertRaises(ConfigurationError) as caught:
                        self.changed(lambda v: v["phy"].update({field: value}))
                    expected = ("INVALID_CONFIGURATION" if isinstance(value, bool)
                                or not isinstance(value, int) else "UNSUPPORTED_CONFIGURATION")
                    self.assertEqual(caught.exception.code, expected)
                    self.assertIn(field, str(caught.exception))

    def test_official_and_legacy_profile_allow_modulation_selection(self):
        # @req REQ-30 @req REQ-32
        for profile in ("official_ofdm_v1", "qpsk_ofdm_v1"):
            with self.subTest(profile=profile):
                def update(value):
                    value["profile"] = profile
                    value["phy"].update(bps_header=2, bps_payload=3)
                config = self.changed(update)
                self.assertEqual(config.profile, profile)
                self.assertEqual((config.phy.bps_header, config.phy.bps_payload), (2, 3))
        with self.assertRaises(ConfigurationError):
            self.changed(lambda v: v.update(profile="unknown_ofdm"))

    def test_unsupported_modulation_and_feedback_rejected(self):
        for change in (lambda v: v["phy"].update(bps_payload=4),
                       lambda v: v["link"].update(feedback_mode="wireless")):
            with self.assertRaises(ConfigurationError):
                self.changed(change)

    def test_bad_budgets_unknown_fields_and_tag_collision(self):
        changes = [lambda v: v["session"].update(transfer_timeout_seconds=float("nan")),
                   lambda v: v["link"].update(max_inflight_pdus=0),
                   lambda v: v["phy"].update(unknown_setting=1),
                   lambda v: v["phy"].update(frame_length_tag_key=v["phy"]["packet_length_tag_key"])]
        for change in changes:
            with self.assertRaises(ConfigurationError):
                self.changed(change)


class MetricsTests(unittest.TestCase):
    def test_only_verified_success_produces_goodput(self):
        config = load_config()
        for state, verified, duration in [("FAILED", False, 1), ("CANCELLED", False, 1),
                                           ("SUCCEEDED", False, 1), ("SUCCEEDED", True, 0),
                                           ("SUCCEEDED", True, None)]:
            result = make_result(config, "loopback", {"state": state, "sha256_verified": verified,
                                 "image_bytes": 100, "transfer_seconds": duration},
                                 total_seconds=4, resource_release_confirmed=True)
            self.assertIsNone(result["goodput_bits_per_second"])
        result = make_result(config, "loopback", {"state": "SUCCEEDED", "sha256_verified": True,
                             "image_bytes": 100, "transfer_seconds": 2},
                             total_seconds=4, resource_release_confirmed=True)
        self.assertEqual(result["goodput_bits_per_second"], 400)
        self.assertEqual(result["total_seconds"], 4)
        self.assertEqual(result["feedback_scope"], "in_process_only")

    def test_record_save_and_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "record.json"
            save_result({"state": "FAILED"}, target)
            self.assertEqual(json.loads(target.read_text())["state"], "FAILED")
            with patch("metrics.results.os.replace", side_effect=OSError("denied")):
                with self.assertRaises(RecordError):
                    save_result({"state": "SUCCEEDED"}, target)
            self.assertEqual(json.loads(target.read_text())["state"], "FAILED")


if __name__ == "__main__":
    unittest.main()
