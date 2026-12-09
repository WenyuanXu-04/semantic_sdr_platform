"""One project diagnostic logger; business JSON is a separate output.

@req REQ-44
"""
import logging
import sys
import time

_NAME = "semantic_sdr"


class _ProcessStreamHandler(logging.StreamHandler):
    def __init__(self, stream, process_lock=None):
        super().__init__(stream)
        self.process_lock = process_lock

    def emit(self, record):
        if self.process_lock is None:
            super().emit(record)
        else:
            with self.process_lock:
                super().emit(record)


def configure(level="INFO", stream=None, process_lock=None):
    target = logging.getLogger(_NAME)
    try:
        close()
        handler = _ProcessStreamHandler(stream if stream is not None else sys.stderr, process_lock)
        formatter = logging.Formatter(
            "%(asctime)sZ %(levelname)s %(processName)s/%(threadName)s %(name)s: %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S")
        formatter.converter = time.gmtime
        handler.setFormatter(formatter)
        target.setLevel(level)
        target.addHandler(handler)
        target.propagate = False
    except (OSError, ValueError, TypeError) as error:
        from errors import TransferError
        for handler in target.handlers[:]:
            target.removeHandler(handler)
        raise TransferError("LOG_UNAVAILABLE", str(error)) from error


def get_logger(component):
    return logging.getLogger(f"{_NAME}.{component}")


def close():
    target = logging.getLogger(_NAME)
    for handler in target.handlers[:]:
        handler.flush()
        handler.close()
        target.removeHandler(handler)


def phase(name, timestamp=None):
    value = time.monotonic() if timestamp is None else timestamp
    get_logger("lifecycle").info("[PHASE] %s monotonic=%.9f", name, value)
