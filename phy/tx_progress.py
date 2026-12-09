"""@req REQ-40 @req REQ-42: bounded FIFO PDU-to-IQ progress accounting.

A consumed IQ frame proves software sink handoff, never RF acknowledgement.
The flowgraph observer and control thread share only this locked ledger.
"""
from collections import deque
from dataclasses import dataclass
from runtime_comm import new_lock

from errors import TransferError


@dataclass
class Submission:
    token: object
    idle: bool
    submitted: float
    end: int = 0


class TransmitLedger:
    def __init__(self, data_limit, idle_limit, lock=None):
        self.data_limit, self.idle_limit = data_limit, idle_limit
        self.lock = lock if lock is not None else new_lock()
        self.waiting, self.frames, self.completed = deque(), deque(), deque()
        self.data_pending = self.idle_pending = 0
        self.last_end = self.consumed = 0
        self.error = None
        self.submitted = self.finished = self.finished_idle = 0
        self.peak = self.peak_idle = 0
        self.max_delay = self.sum_delay = 0.0

    def _check(self):
        if self.error:
            raise TransferError('TX_PROGRESS_FAILURE', self.error)

    def available(self):
        with self.lock:
            self._check()
            return self.data_limit - self.data_pending

    def idle_available(self):
        with self.lock:
            self._check()
            return max(0, self.idle_limit - self.idle_pending - self.data_pending)

    def register(self, token, idle, now):
        with self.lock:
            self._check()
            if idle:
                if self.idle_pending + self.data_pending >= self.idle_limit:
                    return False
                self.idle_pending += 1
            else:
                if self.data_pending >= self.data_limit:
                    return False
                self.data_pending += 1
            self.waiting.append(Submission(token, idle, now))
            self.submitted += 1
            self.peak = max(self.peak, self.data_pending + self.idle_pending)
            self.peak_idle = max(self.peak_idle, self.idle_pending)
            return True

    def frame(self, start, length):
        """Called at each observed IQ length tag, not at PDU dequeue."""
        with self.lock:
            if self.error:
                return
            if not self.waiting or start != self.last_end or length <= 0:
                self.error = 'IQ frame tags do not match the accepted PDU FIFO'
                return
            item = self.waiting.popleft()
            item.end = start + length
            self.last_end = item.end
            self.frames.append(item)

    def advance(self, consumed, now):
        with self.lock:
            self._check()
            if consumed < self.consumed:
                raise TransferError('TX_PROGRESS_FAILURE', 'Sink sample counter went backwards')
            self.consumed = consumed
            while self.frames and self.frames[0].end <= consumed:
                item = self.frames.popleft()
                self.finished += 1
                delay = max(0.0, now - item.submitted)
                self.sum_delay += delay
                self.max_delay = max(self.max_delay, delay)
                if item.idle:
                    self.idle_pending -= 1
                    self.finished_idle += 1
                elif item.token is None:
                    self.data_pending -= 1
                else:
                    # Unread events still occupy credits: callers cannot grow
                    # the completion queue by repeatedly calling available().
                    self.completed.append((item.token, now))

    def take(self):
        with self.lock:
            self._check()
            items = list(self.completed)
            self.completed.clear()
            self.data_pending -= len(items)
            return items

    def snapshot(self):
        with self.lock:
            return {
                'tx_progress_scope': 'software_sink_consumed_iq_not_rf_ack',
                'tx_submitted_pdus': self.submitted,
                'tx_completed_pdus': self.finished,
                'tx_completed_idle_pdus': self.finished_idle,
                'tx_pending_pdus_at_finish': self.data_pending + self.idle_pending,
                'tx_peak_pending_pdus': self.peak,
                'tx_peak_idle_pdus': self.peak_idle,
                'tx_data_limit_pdus': self.data_limit,
                'tx_idle_limit_pdus': self.idle_limit,
                'tx_sink_consumed_samples': self.consumed,
                'tx_max_submit_to_sink_seconds': self.max_delay if self.finished else None,
                'tx_mean_submit_to_sink_seconds': self.sum_delay / self.finished if self.finished else None,
            }
