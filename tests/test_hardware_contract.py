"""@req REQ-18 @req REQ-19 @req REQ-21

Public API contract tests use doubles; these never constitute hardware evidence.
"""

import unittest
from unittest.mock import Mock, patch

from configs.runtime import load_config
from hardware.e310 import DeviceAttributes, E310
from link.protocol import TransferError


class HardwareContractTests(unittest.TestCase):
    def attributes(self, config, mismatch=False):
        attributes = Mock()
        attributes.library_name = "libiio.so.0"
        attributes.library_version = "0.26"
        attributes.channel.side_effect = lambda name, output=False: (name, output)
        values = {
            (("altvoltage0", True), "frequency"): str(config.center_frequency_hz),
            (("altvoltage1", True), "frequency"): str(config.center_frequency_hz),
            (("voltage0", False), "sampling_frequency"): str(config.sample_rate_hz),
            (("voltage0", True), "sampling_frequency"): str(config.sample_rate_hz),
            (("voltage0", False), "rf_bandwidth"): str(config.rf_bandwidth_hz),
            (("voltage0", True), "rf_bandwidth"): str(config.rf_bandwidth_hz),
            (("voltage0", True), "hardwaregain"): str(-config.tx_attenuation_db),
            (("voltage0", False), "hardwaregain"): str(config.rx_manual_gain_db),
            (("voltage0", False), "gain_control_mode"): config.rx_gain_mode,
        }
        if mismatch:
            values[(("voltage0", False), "sampling_frequency")] = "999"
        attributes.read.side_effect = lambda channel, attribute: values[(channel, attribute)]
        return attributes

    def test_final_gain_follows_both_filter_configurations(self):
        config = load_config().hardware
        source, sink = Mock(), Mock()
        order = []
        source.set_filter_params.side_effect = lambda *args: order.append("rx_filter")
        sink.set_filter_params.side_effect = lambda *args: order.append("tx_filter")
        source.set_gain_mode.side_effect = lambda *args: order.append("final_gain")
        attributes = self.attributes(config)
        with patch("hardware.e310.iio.fmcomms2_source_fc32", return_value=source) as make_source, \
             patch("hardware.e310.iio.fmcomms2_sink_fc32", return_value=sink) as make_sink, \
             patch("hardware.e310.DeviceAttributes", return_value=attributes):
            device = E310(config)
        make_source.assert_called_once_with(config.uri, [True, True, False, False], config.buffer_samples)
        make_sink.assert_called_once_with(config.uri, [True, True, False, False], config.buffer_samples, False)
        self.assertEqual(order, ["rx_filter", "tx_filter", "final_gain"])
        self.assertEqual(device.state, "READY")
        self.assertEqual(device.readback["rx_gain_mode"], config.rx_gain_mode)
        attributes.close.assert_called_once()
        device.close()
        self.assertEqual(device.state, "STOPPED")
        self.assertIsNone(device.source)

    def test_readback_mismatch_rejects_device(self):
        config = load_config().hardware
        attributes = self.attributes(config, mismatch=True)
        with patch("hardware.e310.iio.fmcomms2_source_fc32", return_value=Mock()), \
             patch("hardware.e310.iio.fmcomms2_sink_fc32", return_value=Mock()), \
             patch("hardware.e310.DeviceAttributes", return_value=attributes):
            with self.assertRaises(TransferError) as error:
                E310(config)
        self.assertEqual(error.exception.code, "CONFIGURATION_INCONSISTENT")
        attributes.close.assert_called_once()

    def test_unavailable_device_does_not_reach_ready(self):
        with patch("hardware.e310.iio.fmcomms2_source_fc32", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(TransferError):
                E310(load_config().hardware)

    def test_failing_native_operation_reports_its_stage(self):
        source = Mock()
        source.set_filter_params.side_effect = RuntimeError("filter failure")
        reports = []
        with patch("hardware.e310.iio.fmcomms2_source_fc32", return_value=source):
            with self.assertRaises(TransferError):
                E310(load_config().hardware, progress=lambda stage, status: reports.append((stage, status)))
        self.assertEqual(reports[-1], ("e310.rx.filter", "STARTED"))
        self.assertIn(("e310.rx.open", "COMPLETED"), reports)

    def test_cancel_before_native_call_does_not_open_device(self):
        def progress(stage, status):
            raise TransferError("PROCESSING_ABORTED", "cancelled")

        with patch("hardware.e310.iio.fmcomms2_source_fc32") as constructor:
            with self.assertRaises(TransferError) as error:
                E310(load_config().hardware, progress=progress)
        self.assertEqual(error.exception.code, "PROCESSING_ABORTED")
        constructor.assert_not_called()


class DeviceAttributesTests(unittest.TestCase):
    def library(self):
        library = Mock()
        library.iio_create_context_from_uri.return_value = 100
        library.iio_context_set_timeout.return_value = 0
        library.iio_context_find_device.return_value = 200

        def version(major, minor, tag):
            major._obj.value = 0
            minor._obj.value = 26

        library.iio_library_get_version.side_effect = version
        return library

    def test_exact_legacy_library_is_loaded_without_external_discovery(self):
        library = self.library()
        reports = []
        with patch("hardware.e310.ct.CDLL", return_value=library) as load, \
             patch("subprocess.Popen", side_effect=AssertionError("External library search is forbidden")):
            attributes = DeviceAttributes("ip:192.168.1.10",
                                          progress=lambda stage, status: reports.append((stage, status)))
            attributes.close()
        load.assert_called_once_with("libiio.so.0", use_errno=True)
        self.assertEqual(attributes.library_name, "libiio.so.0")
        self.assertEqual(attributes.library_version, "0.26")
        library.iio_create_context_from_uri.assert_called_once_with(b"ip:192.168.1.10")
        library.iio_context_destroy.assert_called_once_with(100)
        self.assertIn(("e310.readback.library_load", "COMPLETED"), reports)
        self.assertIn(("e310.readback.context_create", "STARTED"), reports)
        self.assertIn(("e310.readback.device_find", "COMPLETED"), reports)

    def test_failed_open_does_not_destroy_a_null_context(self):
        library = self.library()
        library.iio_create_context_from_uri.return_value = None
        with patch("hardware.e310.ct.CDLL", return_value=library):
            with self.assertRaises(TransferError) as error:
                DeviceAttributes("ip:192.168.1.10")
        self.assertEqual(error.exception.code, "DEVICE_UNAVAILABLE")
        library.iio_context_destroy.assert_not_called()

    def test_failed_timeout_configuration_releases_created_context(self):
        library = self.library()
        library.iio_context_set_timeout.return_value = -22
        with patch("hardware.e310.ct.CDLL", return_value=library):
            with self.assertRaises(TransferError) as error:
                DeviceAttributes("ip:192.168.1.10")
        self.assertEqual(error.exception.code, "DEVICE_UNSUPPORTED")
        library.iio_context_destroy.assert_called_once_with(100)

    def test_unavailable_compatible_library_is_reported(self):
        with patch("hardware.e310.ct.CDLL", side_effect=OSError("missing library")):
            with self.assertRaises(TransferError) as error:
                DeviceAttributes("ip:192.168.1.10")
        self.assertEqual(error.exception.code, "DEVICE_UNSUPPORTED")


if __name__ == "__main__":
    unittest.main()
