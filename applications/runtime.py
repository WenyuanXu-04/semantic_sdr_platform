"""Single application runtime: execution units, supervision and shutdown.

@req REQ-02 @req REQ-03 @req REQ-04 @req REQ-37 @req REQ-39
"""
from dataclasses import dataclass, field
import json
import multiprocessing as mp
import os
import queue
import signal
import sys
import threading
import time

from applications.cli import parse_args, prepare_run
from applications.session import ImageSession
from configs.runtime import ConfigurationError
from errors import TransferError
from logger import close as close_logging, configure, get_logger, phase
from metrics.results import RecordError, make_result, save_result, source_identity
from runtime_comm import FlowCompletion, SessionCommunication, SessionEvent, SignalNotifications

LOG = get_logger("runtime")


def _observe_flow_exit(flow, completion):
    try:
        flow.wait()
    except Exception as error:
        completion.finish(str(error))
    else:
        completion.finish()


def _transfer_worker(config, mode, cancel, events):
    completion = FlowCompletion()
    session = ImageSession(config, mode, cancel, events, completion)
    observer = None
    phase("INITIALIZATION")
    try:
        session.initialize()
        session.flow.start_session()
        if session.hardware is not None:
            session.hardware.start_session()
        observer = threading.Thread(target=_observe_flow_exit,
                                    args=(session.flow, completion), name="ofdm-runtime-wait", daemon=True)
        observer.start()
        session.begin_transfer()
        session.transfer()
    except BaseException as error:
        session.fail(error)
    finally:
        phase("STOPPING")
        # Measurement/reporting failures must never bypass owned-resource cleanup.
        try:
            try:
                outcome = session.summarize()
            except Exception as error:
                outcome = dict(session.outcome)
                outcome["measurement_error"] = str(error)
            events.put(("outcome", outcome))
        finally:
            try:
                session.close(observer)
                events.put(("closed", True))
            except BaseException as error:
                events.put(("closed", False, str(error)))
            phase("WORKER_END")


def _worker_entry(config, mode, cancel, events, log_lock, target):
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    # Native libraries write diagnostics to fd 1; keep parent stdout pure JSON.
    sys.stdout.flush()
    os.dup2(sys.stderr.fileno(), sys.stdout.fileno())
    configure(config.log_level, process_lock=log_lock)
    try:
        (target or _transfer_worker)(config, mode, cancel, events)
    finally:
        close_logging()


@dataclass
class SupervisionState:
    began: float
    ready_at: float = None
    shutdown_at: float = None
    outcome: dict = None
    context: dict = field(default_factory=dict)
    closed: bool = False
    forced: bool = False
    supervisor_error: tuple = None

    def accept(self, message):
        event = SessionEvent.decode(message)
        if event.kind == "context":
            self.context.update(event.values[0])
        elif event.kind == "initialization":
            stage, status, timestamp = event.values
            elapsed = max(0.0, timestamp - self.began)
            self.context.update(initialization_stage=stage, initialization_stage_status=status,
                                initialization_elapsed_seconds=elapsed)
            if status == "STARTED":
                LOG.info("[INIT +%.3fs] %s", elapsed, stage)
        elif event.kind == "ready":
            self.ready_at = event.values[0]
            LOG.info("[READY] feedback=local_loopback (in-process only)")
        elif event.kind == "transfer_started":
            self.context["transfer_started_monotonic"] = event.values[0]
        elif event.kind == "outcome" and self.outcome is None:
            self.outcome = event.values[0]
            self.shutdown_at = self.shutdown_at or time.monotonic()
        elif event.kind == "closed":
            self.closed = event.values[0]
            if not self.closed:
                self.context["cleanup_error"] = event.values[1]

    def check_deadlines(self, config, cancel, notifications):
        if self.outcome is not None or self.supervisor_error is not None:
            return
        now = time.monotonic()
        if notifications is not None and notifications.pending():
            app_request_stop(cancel)
        if cancel.is_set():
            self.supervisor_error = ("PROCESSING_ABORTED", "Transfer cancelled")
        elif self.ready_at is None and now - self.began >= config.session.initialization_timeout_seconds:
            self.supervisor_error = ("INITIALIZATION_TIMEOUT", "Initialization deadline exceeded")
        elif self.ready_at is not None and now - self.ready_at >= config.session.transfer_timeout_seconds:
            self.supervisor_error = ("TRANSFER_TIMEOUT", "Transfer deadline exceeded")
        if self.supervisor_error is not None:
            app_request_stop(cancel)
            self.shutdown_at = now

    def result(self, config, mode, released, implementation, exitcode):
        if self.outcome is None:
            code, detail = self.supervisor_error or ("SESSION_ABORTED", f"Worker exited with code {exitcode}")
            self.outcome = {**self.context, "state": "CANCELLED" if code == "PROCESSING_ABORTED" else "FAILED",
                            "error_code": code, "error": detail, "sha256_verified": False}
            start = self.context.get("transfer_started_monotonic")
            self.outcome["transfer_seconds"] = time.monotonic() - start if start else None
        self.outcome.pop("transfer_started_monotonic", None)
        for key in ("initialization_stage", "initialization_stage_status", "initialization_elapsed_seconds"):
            if key in self.context:
                self.outcome.setdefault(key, self.context[key])
        if self.supervisor_error and self.outcome["state"] != "SUCCEEDED":
            self.outcome["supervisor_error_code"], self.outcome["supervisor_error"] = self.supervisor_error
            if self.supervisor_error[0] in ("INITIALIZATION_TIMEOUT", "TRANSFER_TIMEOUT"):
                self.outcome.update(state="FAILED", error_code=self.supervisor_error[0], error=self.supervisor_error[1])
        if not released:
            self.outcome["cleanup_error_code"] = "RELEASE_FAILURE"
            self.outcome["cleanup_error"] = self.context.get("cleanup_error", "Worker release was not confirmed")
        return make_result(config, mode, self.outcome, total_seconds=time.monotonic() - self.began,
                           resource_release_confirmed=released, implementation=implementation)


def app_request_stop(cancel):
    """Request cooperative cancellation; never destroy resources here."""
    cancel.set()


def app_stop(process, communication, state, config, started):
    """The parent's single cleanup path; worker-local resources stay in the worker."""
    try:
        if started:
            if process.is_alive():
                state.forced = True
                process.kill()
            process.join(timeout=config.session.shutdown_timeout_seconds)
    finally:
        if communication is not None:
            communication.close()


def supervise(config, mode, cancel=None, worker_target=None, *, notifications=None):
    if mode not in ("loopback", "e310"):
        raise TransferError("UNSUPPORTED_MODE", mode)
    context = mp.get_context("spawn")
    communication = None
    implementation = source_identity()
    state = SupervisionState(time.monotonic())
    process = None
    started = False
    try:
        communication = SessionCommunication(context, cancel)
        configure(config.log_level, process_lock=communication.log_lock)
        process = context.Process(target=_worker_entry,
                                  args=(config, mode, communication.cancel, communication.events,
                                        communication.log_lock, worker_target), name="image-ofdm-session")
        process.start()
        started = True
        while True:
            state.check_deadlines(config, communication.cancel, notifications)
            try:
                state.accept(communication.events.get(timeout=config.session.poll_interval_seconds))
            except queue.Empty:
                pass
            if not process.is_alive():
                # Normal child exit flushes its feeder before we inspect the final record.
                while True:
                    try:
                        state.accept(communication.events.get_nowait())
                    except queue.Empty:
                        break
                break
            if state.shutdown_at is not None and time.monotonic() - state.shutdown_at >= config.session.shutdown_timeout_seconds:
                state.forced = True
                process.terminate()
                process.join(timeout=min(1.0, config.session.shutdown_timeout_seconds))
                break
    except Exception as error:
        state.supervisor_error = (getattr(error, "code", "SESSION_ABORTED"), str(error))
        if communication is not None:
            app_request_stop(communication.cancel)
    finally:
        app_stop(process, communication, state, config, started)
    exitcode = process.exitcode if started else None
    released = not started or (state.closed and not state.forced and exitcode == 0)
    return state.result(config, mode, released, implementation, exitcode)


def app_start(argv=None):
    args = parse_args(argv)
    try:
        config, result_path = prepare_run(args)
    except (ConfigurationError, TransferError) as error:
        print(json.dumps({"state": "FAILED", "error_code": error.code, "error": str(error)},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    try:
        with SignalNotifications() as notifications:
            result = supervise(config, args.mode, notifications=notifications)
        try:
            save_result(result, result_path)
        except RecordError as error:
            result.update(record_state="FAILED", record_error_code=error.code, record_error=str(error))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), flush=True)
        if result["record_state"] == "FAILED" or not result["resource_release_confirmed"]:
            return 1
        if result["state"] == "SUCCEEDED":
            return 0
        return 130 if result["state"] == "CANCELLED" else 1
    finally:
        close_logging()
