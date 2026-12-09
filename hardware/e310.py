"""@req REQ-18 @req REQ-19 @req REQ-20 @req REQ-21

Use the installed public gr-iio APIs. Final shared AD9361 configuration is
read back through libiio's public C API; python-libiio is not required.
"""

import ctypes as ct
import math
import os

from gnuradio import iio

from errors import TransferError


IIO_SONAME = "libiio.so.0"


def _reported_call(progress, stage, function, *args):
    if progress is not None:
        progress(stage, "STARTED")
    value = function(*args)
    if progress is not None:
        progress(stage, "COMPLETED")
    return value


class DeviceAttributes:
    def __init__(self, uri, progress=None):
        self.progress = progress
        self.context = None
        self.library_name = IIO_SONAME
        # This installation's libgnuradio-iio NEEDED entry is libiio.so.0.
        # Our C signatures are the corresponding legacy ABI. find_library()
        # can select the co-installed .so.1 and invokes ldconfig/linker helpers.
        # Loading the exact SONAME also reuses an already-loaded legacy library.
        try:
            self.lib = self._call("e310.readback.library_load", lambda: ct.CDLL(IIO_SONAME, use_errno=True))
        except OSError as error:
            raise TransferError("DEVICE_UNSUPPORTED", f"Cannot load {IIO_SONAME}: {error}") from error
        self._call("e310.readback.symbols_bind", self._bind)
        major, minor, tag = ct.c_uint(), ct.c_uint(), ct.create_string_buffer(8)
        self._call("e310.readback.library_version", self.lib.iio_library_get_version,
                   ct.byref(major), ct.byref(minor), tag)
        self.library_version = f"{major.value}.{minor.value}"
        try:
            self.context = self._call("e310.readback.context_create", self.lib.iio_create_context_from_uri,
                                      uri.encode())
            if not self.context:
                number = ct.get_errno()
                reason = os.strerror(number) if number else "no error detail returned"
                raise TransferError("DEVICE_UNAVAILABLE", f"Unable to open E310 IIO context: {reason}")
            result = self._call("e310.readback.context_timeout", self.lib.iio_context_set_timeout,
                                self.context, 2000)
            if result < 0:
                raise TransferError("DEVICE_UNSUPPORTED", f"IIO context rejected timeout: {result}")
            self.device = self._call("e310.readback.device_find", self.lib.iio_context_find_device,
                                     self.context, b"ad9361-phy")
            if not self.device:
                raise TransferError("DEVICE_UNSUPPORTED", "IIO device ad9361-phy is missing")
        except BaseException:
            self.close()
            raise

    def _call(self, stage, function, *args):
        return _reported_call(self.progress, stage, function, *args)

    def _bind(self):
        declarations = {
            "iio_library_get_version": (None, [ct.POINTER(ct.c_uint), ct.POINTER(ct.c_uint), ct.c_char_p]),
            "iio_create_context_from_uri": (ct.c_void_p, [ct.c_char_p]),
            "iio_context_set_timeout": (ct.c_int, [ct.c_void_p, ct.c_uint]),
            "iio_context_destroy": (None, [ct.c_void_p]),
            "iio_context_find_device": (ct.c_void_p, [ct.c_void_p, ct.c_char_p]),
            "iio_device_find_channel": (ct.c_void_p, [ct.c_void_p, ct.c_char_p, ct.c_bool]),
            "iio_channel_attr_read": (ct.c_ssize_t, [ct.c_void_p, ct.c_char_p, ct.c_void_p, ct.c_size_t]),
            "iio_channel_attr_write": (ct.c_ssize_t, [ct.c_void_p, ct.c_char_p, ct.c_char_p]),
        }
        try:
            for name, (result, arguments) in declarations.items():
                function = getattr(self.lib, name)
                function.restype, function.argtypes = result, arguments
        except AttributeError as error:
            raise TransferError("DEVICE_UNSUPPORTED", f"{IIO_SONAME} lacks the required C API: {error}") from error

    def channel(self, name, output=False):
        channel = self.lib.iio_device_find_channel(self.device, name.encode(), output)
        if not channel:
            raise TransferError("DEVICE_UNSUPPORTED", f"Missing IIO channel {name}")
        return channel

    def read(self, channel, attribute):
        buffer = ct.create_string_buffer(256)
        result = self.lib.iio_channel_attr_read(channel, attribute.encode(), buffer, len(buffer))
        if result < 0:
            raise TransferError("CONFIGURATION_INCONSISTENT", f"Cannot read {attribute}: {result}")
        return buffer.value.decode().strip()

    def write(self, channel, attribute, value):
        result = self.lib.iio_channel_attr_write(channel, attribute.encode(), str(value).encode())
        if result < 0:
            raise TransferError("CONFIGURATION_REJECTED", f"Cannot set {attribute}: {result}")

    def close(self):
        if self.context:
            self._call("e310.readback.context.close", self.lib.iio_context_destroy, self.context)
            self.context = None


class E310:
    def __init__(self, config, progress=None):
        self.state = "INITIALIZING"
        self.progress = progress
        self.source = self.sink = None
        self.readback = {}
        # Official gr-iio templates use [RX1 I, RX1 Q, RX2 I, RX2 Q]
        # (and equivalently TX). Physical TX1/RX1 use gain/attenuation index 0.
        enabled_channels = [True, True, False, False]
        try:
            self.source = self._call("e310.rx.open", iio.fmcomms2_source_fc32,
                                     config.uri, enabled_channels, config.buffer_samples)
            self._call("e310.rx.stream_mode", self.source.set_len_tag_key, "")
            self._call("e310.rx.frequency", self.source.set_frequency, config.center_frequency_hz)
            self._call("e310.rx.sample_rate", self.source.set_samplerate, config.sample_rate_hz)
            self._call("e310.rx.quadrature", self.source.set_quadrature, config.quadrature_correction)
            self._call("e310.rx.rf_dc", self.source.set_rfdc, config.rf_dc_correction)
            self._call("e310.rx.baseband_dc", self.source.set_bbdc, config.baseband_dc_correction)
            self._call("e310.rx.filter", self.source.set_filter_params, config.filter_source, "",
                       config.filter_passband_hz, config.filter_stopband_hz)
            self.sink = self._call("e310.tx.open", iio.fmcomms2_sink_fc32,
                                   config.uri, enabled_channels, config.buffer_samples, False)
            # Continuous IIO buffer, not OFDM-sized tagged bursts.
            self._call("e310.tx.stream_mode", self.sink.set_len_tag_key, "")
            self._call("e310.tx.bandwidth", self.sink.set_bandwidth, config.rf_bandwidth_hz)
            self._call("e310.tx.frequency", self.sink.set_frequency, config.center_frequency_hz)
            self._call("e310.tx.sample_rate", self.sink.set_samplerate, config.sample_rate_hz)
            self._call("e310.tx.attenuation", self.sink.set_attenuation,
                       config.tx_channel, config.tx_attenuation_db)
            self._call("e310.tx.filter", self.sink.set_filter_params, config.filter_source, "",
                       config.filter_passband_hz, config.filter_stopband_hz)
            # Both filter settings affect the shared AD9361. Apply final RX gain last.
            self._call("e310.rx.final_gain_mode", self.source.set_gain_mode,
                       config.rx_channel, config.rx_gain_mode)
            if config.rx_gain_mode == "manual":
                self._call("e310.rx.final_manual_gain", self.source.set_gain,
                           config.rx_channel, config.rx_manual_gain_db)
            self._confirm(config)
            self.state = "READY"
        except Exception as error:
            self.source = self.sink = None
            self.state = "FAILED"
            if isinstance(error, TransferError):
                raise
            raise TransferError("CONFIGURATION_REJECTED", str(error)) from error

    def _call(self, stage, function, *args):
        return _reported_call(self.progress, stage, function, *args)

    def _confirm(self, config):
        attributes = self._call("e310.readback.open", DeviceAttributes, config.uri, self.progress)
        try:
            self.readback["libiio_soname"] = attributes.library_name
            self.readback["libiio_version"] = attributes.library_version
            rx = self._call("e310.readback.rx_channel", attributes.channel, "voltage0", False)
            tx = self._call("e310.readback.tx_channel", attributes.channel, "voltage0", True)
            # gr-iio's RX source exposes no bandwidth setter. Use the public attribute.
            self._call("e310.readback.set_rx_bandwidth", attributes.write,
                       rx, "rf_bandwidth", config.rf_bandwidth_hz)
            self._call("e310.readback.set_tx_bandwidth", attributes.write,
                       tx, "rf_bandwidth", config.rf_bandwidth_hz)
            # Final bandwidth write can affect gain state; confirm/apply requested RX mode.
            self._call("e310.readback.set_rx_gain_mode", attributes.write,
                       rx, "gain_control_mode", config.rx_gain_mode)
            if config.rx_gain_mode == "manual":
                self._call("e310.readback.set_rx_manual_gain", attributes.write,
                           rx, "hardwaregain", config.rx_manual_gain_db)
            checks = {
                "rx_frequency_hz": (self._call("e310.readback.rx_lo", attributes.channel, "altvoltage0", True), "frequency", config.center_frequency_hz),
                "tx_frequency_hz": (self._call("e310.readback.tx_lo", attributes.channel, "altvoltage1", True), "frequency", config.center_frequency_hz),
                "rx_sample_rate_hz": (rx, "sampling_frequency", config.sample_rate_hz),
                "tx_sample_rate_hz": (tx, "sampling_frequency", config.sample_rate_hz),
                "rx_bandwidth_hz": (rx, "rf_bandwidth", config.rf_bandwidth_hz),
                "tx_bandwidth_hz": (tx, "rf_bandwidth", config.rf_bandwidth_hz),
                "tx_hardware_gain_db": (tx, "hardwaregain", -config.tx_attenuation_db),
            }
            if config.rx_gain_mode == "manual":
                checks["rx_manual_gain_db"] = (rx, "hardwaregain", config.rx_manual_gain_db)
            for key, (channel, attribute, expected) in checks.items():
                raw = self._call("e310.readback." + key, attributes.read, channel, attribute)
                actual = float(raw.split()[0])
                self.readback[key] = actual
                if not math.isclose(actual, expected, rel_tol=0, abs_tol=0.01):
                    raise TransferError("CONFIGURATION_INCONSISTENT", f"{key}: requested {expected}, read {actual}")
            self.readback["rx_gain_mode"] = self._call("e310.readback.rx_gain_mode", attributes.read,
                                                       rx, "gain_control_mode")
            if self.readback["rx_gain_mode"] != config.rx_gain_mode:
                raise TransferError("CONFIGURATION_INCONSISTENT", "Final RX gain mode differs")
        finally:
            self._call("e310.readback.close", attributes.close)

    def start_session(self):
        if self.state != "READY":
            raise TransferError("DEVICE_UNAVAILABLE", "Device is not ready")
        self.state = "RUNNING"

    def close(self):
        # Flowgraph.stop()/wait() must precede releasing the public block references.
        self.source = self.sink = None
        self.state = "STOPPED"
