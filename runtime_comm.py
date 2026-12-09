"""Bounded communication and synchronization primitives, without business policy.

@req REQ-03 @req REQ-04 @req REQ-17 @req REQ-40
The application owns process endpoints; modules can accept injected primitives.
"""
from collections import deque
from dataclasses import dataclass
import os
import queue
import signal
import threading
import time

from errors import TransferError


def new_lock():
    return threading.Lock()


class PacketInbox:
    """Nonblocking producers, bounded immutable payloads, first fault retained."""
    def __init__(self, capacity):
        if capacity <= 0:
            raise ValueError("Inbox capacity must be positive")
        self.capacity = capacity
        self._items = deque()
        self._condition = threading.Condition()
        self._closed = False
        self._fault = None

    def fail(self, code, detail):
        with self._condition:
            if self._fault is None:
                self._fault = (code, detail)
            self._condition.notify_all()

    def offer(self, packet):
        packet = bytes(packet)
        with self._condition:
            if self._closed:
                return False
            if len(self._items) >= self.capacity:
                self._fault = self._fault or ("CAPACITY_EXCEEDED", "Receive PDU queue overflowed")
                self._condition.notify_all()
                return False
            self._items.append(packet)
            self._condition.notify()
            return True

    def fault_is(self, code):
        with self._condition:
            return self._fault is not None and self._fault[0] == code

    def qsize(self):
        with self._condition:
            return len(self._items)

    def drain(self, maximum=1024):
        with self._condition:
            if self._fault:
                raise TransferError(*self._fault)
            return [self._items.popleft() for _ in range(min(maximum, len(self._items)))]

    def receive(self, timeout=None):
        with self._condition:
            available = self._condition.wait_for(
                lambda: self._items or self._closed or self._fault, timeout)
            if self._fault:
                raise TransferError(*self._fault)
            if self._items:
                return self._items.popleft()
            if self._closed:
                return None
            if not available:
                raise queue.Empty

    def close(self):
        with self._condition:
            self._closed = True
            self._items.clear()
            self._condition.notify_all()


class FlowCompletion:
    def __init__(self):
        self._ended = threading.Event()
        self._lock = new_lock()
        self._error = None

    def finish(self, error=None):
        with self._lock:
            self._error = error
            self._ended.set()

    def is_set(self):
        return self._ended.is_set()

    @property
    def error(self):
        with self._lock:
            return self._error


@dataclass(frozen=True)
class SessionEvent:
    """Control messages contain snapshots, never live module objects."""
    kind: str
    values: tuple

    @classmethod
    def decode(cls, message):
        if isinstance(message, cls):
            return message
        return cls(message[0], tuple(message[1:]))


class SessionCommunication:
    def __init__(self, context, cancel=None):
        self.cancel = cancel if cancel is not None else context.Event()
        self.events = context.Queue(maxsize=16)
        try:
            self.log_lock = context.RLock()
        except BaseException:
            self.events.close()
            self.events.join_thread()
            raise
        self._closed = False

    def close(self):
        if not self._closed:
            self._closed = True
            self.events.close()
            self.events.join_thread()


class SignalNotifications:
    """The asynchronous handler takes no Python or multiprocessing locks."""
    def __enter__(self):
        self.read_fd, self.write_fd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self.old_handlers = {}
        try:
            self.old_fd = signal.set_wakeup_fd(self.write_fd)
            for signum in (signal.SIGINT, signal.SIGTERM):
                self.old_handlers[signum] = signal.signal(signum, self._notify)
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    @staticmethod
    def _notify(_signum, _frame):
        # CPython writes the signal byte to the wakeup fd. No cleanup here.
        pass

    def pending(self):
        try:
            return bool(os.read(self.read_fd, 4096))
        except BlockingIOError:
            return False

    def __exit__(self, *_args):
        for signum, handler in self.old_handlers.items():
            signal.signal(signum, handler)
        if hasattr(self, "old_fd"):
            signal.set_wakeup_fd(self.old_fd)
        os.close(self.write_fd)
        os.close(self.read_fd)
