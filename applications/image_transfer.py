#!/usr/bin/python3
"""@req REQ-01 @req REQ-02 @req REQ-03 @req REQ-04 @req REQ-37 @req REQ-39

Run with /usr/bin/python3 -m applications.image_transfer --mode loopback|e310.
GNU Radio runs in a supervised child; native initialization and shutdown may
block, so their deadlines must be enforced outside the flowgraph process.
"""

import argparse
import gc
import hashlib
import json
import multiprocessing as mp
from pathlib import Path
import queue
import signal
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from adapters.image import deliver_business, load_business, prepare_output
from configs.runtime import ConfigurationError, ROOT, load_config
from link.protocol import PacketCodec, Receiver, Sender, TransferError
from metrics.results import RecordError, make_result, save_result, source_identity


def _transfer_worker(config, mode, cancel, events):
    # The parent owns Ctrl+C and requests cooperative cancellation over Event.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    flow = None
    started = first_data = finished = None
    sender = receiver = None
    outcome = {"state": "FAILED", "error_code": None, "error": None,
               "sha256_verified": False, "input_path": config.input_path,
               "output_path": config.output_path, "session_id": None}

    def progress(stage, status):
        # Stop scheduling new native operations after cancellation; still allow
        # cleanup operations to release already acquired native resources.
        if status == "STARTED" and cancel.is_set() and not stage.endswith(".close"):
            raise TransferError("PROCESSING_ABORTED", "Initialization cancelled")
        events.put(("initialization", stage, status, time.monotonic()))

    try:
        progress("business.image.read", "STARTED")
        data, image_info = load_business("image", config.input_path, config.link.max_image_bytes)
        prepare_output(config.input_path, config.output_path)
        progress("business.image.read", "COMPLETED")
        codec = PacketCodec(config.link.reference_packet_bytes, config.link.max_image_bytes)
        sender = Sender(codec, data, config.link.retry_holdoff_seconds,
                        config.link.max_attempts_per_chunk)
        # Only the session identity crosses the control boundary. File size,
        # digest and image content are learned from actual received packets.
        receiver = Receiver(codec, expected_session=sender.session)
        outcome.update(session_id=sender.session.hex(), image_bytes=len(data),
                       expected_sha256=sender.digest.hex(), image=image_info)
        events.put(("context", dict(outcome)))
        if cancel.is_set():
            raise TransferError("PROCESSING_ABORTED", "Cancelled before initialization")
        progress("dependencies.phy_import", "STARTED")
        from phy.ofdm import ImageFlowgraph
        from gnuradio import gr
        progress("dependencies.phy_import", "COMPLETED")
        progress("phy.graph.create", "STARTED")
        flow = ImageFlowgraph(config, mode, progress=progress)
        progress("phy.graph.create", "COMPLETED")
        outcome["gnuradio_version"] = gr.version()
        outcome["hardware_readback"] = flow.hardware.readback if flow.hardware else None
        flow.start_session()
        started = time.monotonic()
        events.put(("ready", started))
        warmup = config.session.warmup_packets
        last_feedback = started
        while True:
            if cancel.is_set():
                receiver.cancel()
                raise TransferError("PROCESSING_ABORTED", "Transfer cancelled")
            now = time.monotonic()
            if now - started >= config.session.transfer_timeout_seconds:
                raise TransferError("TRANSFER_TIMEOUT", "Image transfer deadline exceeded")
            if flow.ended.is_set():
                raise TransferError("DATA_PATH_FAILURE" if mode == "e310" else "STREAM_FAILURE",
                                    flow.wait_error or "GNU Radio runtime ended before image completion")
            # All business state changes stay in this single control domain.
            for packet in flow.drain():
                receiver.accept(packet)
                if receiver.complete_data is not None:
                    if cancel.is_set():
                        receiver.cancel()
                        raise TransferError("PROCESSING_ABORTED", "Cancelled before delivery")
                    info = deliver_business("image", receiver.complete_data, config.output_path, cancel)
                    finished = time.monotonic()
                    sender.feedback(receiver.feedback(delivered=True))
                    outcome.update(state="SUCCEEDED", sha256_verified=True,
                                   received_sha256=hashlib.sha256(receiver.complete_data).hexdigest(),
                                   received_image=info)
                    break
            if sender.complete:
                break
            if now - last_feedback >= config.link.feedback_interval_seconds:
                value = receiver.feedback()
                if value is not None:
                    sender.feedback(value)
                last_feedback = now
            # No unbounded publisher thread: stream consumption returns credits.
            # Idle packets fill holdoff/warmup periods to keep the IQ path active.
            for _ in range(flow.available()):
                if warmup:
                    packet = codec.idle
                    warmup -= 1
                else:
                    packet = sender.next_packet(time.monotonic())
                    if first_data is None:
                        first_data = time.monotonic()
                        events.put(("transfer_started", first_data))
                if packet is None or not flow.admit(packet):
                    break
            cancel.wait(config.session.poll_interval_seconds)
    except BaseException as error:
        if cancel.is_set():
            if sender is not None:
                sender.cancel()
            if receiver is not None:
                receiver.cancel()
        outcome.update(state="CANCELLED" if cancel.is_set() else "FAILED",
                       error_code=getattr(error, "code", "SESSION_ABORTED"), error=str(error))
    finally:
        if first_data is not None:
            outcome["transfer_seconds"] = (finished or time.monotonic()) - first_data
        else:
            outcome["transfer_seconds"] = None
        if sender is not None:
            outcome.update(initial_packets=sender.initial_packets, retry_packets=sender.retry_packets,
                           idle_packets=sender.idle_packets, fragment_count=sender.count)
        if receiver is not None:
            outcome.update(received_fragments=len(receiver.chunks), bad_packets=receiver.bad_packets,
                           duplicate_packets=receiver.duplicates, foreign_packets=receiver.foreign_packets)
        if flow is not None:
            outcome["tx_iq_samples"] = int(flow.scale.nitems_written(0))
        # Report the actual business result before shutdown. A blocked driver
        # cannot erase this evidence; the supervisor separately reports cleanup.
        events.put(("outcome", outcome))
        try:
            if flow is not None:
                flow.shutdown()
                flow = None
                gc.collect()
            events.put(("closed", True))
        except BaseException as error:
            events.put(("closed", False, str(error)))


def _remember_initialization(message, context, began):
    stage, status, timestamp = message[1:]
    elapsed = max(0.0, timestamp - began)
    context.update(initialization_stage=stage, initialization_stage_status=status,
                   initialization_elapsed_seconds=elapsed)
    if status == "STARTED":
        print(f"[INIT +{elapsed:.3f}s] {stage}", flush=True)


def supervise(config, mode, cancel=None, worker_target=None):
    """One terminal business result, with independent bounded cleanup evidence."""
    if mode not in ("loopback", "e310"):
        raise TransferError("UNSUPPORTED_MODE", mode)
    context = mp.get_context("spawn")
    implementation = source_identity()
    cancel = cancel if cancel is not None else context.Event()
    events = context.Queue(maxsize=16)
    process = context.Process(target=worker_target or _transfer_worker,
                              args=(config, mode, cancel, events), name="image-ofdm-session")
    began = time.monotonic()
    ready_at = None
    shutdown_at = None
    outcome = None
    last_context = {}
    closed = False
    forced = False
    supervisor_error = None
    process.start()
    try:
        while True:
            now = time.monotonic()
            if outcome is None and supervisor_error is None:
                if cancel.is_set():
                    supervisor_error = ("PROCESSING_ABORTED", "Transfer cancelled")
                elif ready_at is None and now - began >= config.session.initialization_timeout_seconds:
                    supervisor_error = ("INITIALIZATION_TIMEOUT", "Initialization deadline exceeded")
                elif ready_at is not None and now - ready_at >= config.session.transfer_timeout_seconds:
                    supervisor_error = ("TRANSFER_TIMEOUT", "Transfer deadline exceeded")
                if supervisor_error is not None:
                    cancel.set()
                    shutdown_at = now
            try:
                message = events.get(timeout=config.session.poll_interval_seconds)
                kind = message[0]
                if kind == "context":
                    last_context.update(message[1])
                elif kind == "initialization":
                    _remember_initialization(message, last_context, began)
                elif kind == "ready":
                    ready_at = message[1]
                    print(f"[READY] mode={mode}; feedback=local_loopback (in-process only)", flush=True)
                elif kind == "transfer_started":
                    last_context["transfer_started_monotonic"] = message[1]
                elif kind == "outcome":
                    if outcome is None:
                        outcome = message[1]
                        shutdown_at = shutdown_at or time.monotonic()
                elif kind == "closed":
                    closed = message[1]
                    if not closed:
                        last_context["cleanup_error"] = message[2]
            except queue.Empty:
                pass
            if not process.is_alive():
                # The child's Queue feeder is flushed before a normal exit.
                # Drain queued final messages before deriving the terminal result.
                while True:
                    try:
                        message = events.get_nowait()
                    except queue.Empty:
                        break
                    if message[0] == "outcome" and outcome is None:
                        outcome = message[1]
                    elif message[0] == "initialization":
                        _remember_initialization(message, last_context, began)
                    elif message[0] == "context":
                        last_context.update(message[1])
                    elif message[0] == "closed":
                        closed = message[1]
                        if not closed:
                            last_context["cleanup_error"] = message[2]
                break
            if shutdown_at is not None and time.monotonic() - shutdown_at >= config.session.shutdown_timeout_seconds:
                forced = True
                process.terminate()
                process.join(timeout=min(1.0, config.session.shutdown_timeout_seconds))
                if process.is_alive():
                    process.kill()
                break
    finally:
        if process.is_alive():
            forced = True
            process.kill()
        process.join(timeout=config.session.shutdown_timeout_seconds)
        events.close()
        events.join_thread()
    released = closed and not forced and process.exitcode == 0
    if outcome is None:
        code, detail = supervisor_error or ("SESSION_ABORTED", f"Worker exited with code {process.exitcode}")
        outcome = {**last_context, "state": "CANCELLED" if code == "PROCESSING_ABORTED" else "FAILED",
                   "error_code": code, "error": detail, "sha256_verified": False}
        start = last_context.get("transfer_started_monotonic")
        outcome["transfer_seconds"] = time.monotonic() - start if start else None
    outcome.pop("transfer_started_monotonic", None)
    for key in ("initialization_stage", "initialization_stage_status", "initialization_elapsed_seconds"):
        if key in last_context:
            outcome.setdefault(key, last_context[key])
    # A successful atomic commit wins a concurrent late cancellation. Never
    # claim cancellation after a verified result has actually been delivered.
    if supervisor_error and outcome["state"] != "SUCCEEDED":
        outcome["supervisor_error_code"], outcome["supervisor_error"] = supervisor_error
        if supervisor_error[0] in ("INITIALIZATION_TIMEOUT", "TRANSFER_TIMEOUT"):
            # Event is also used to abort a timed-out worker. Its cooperative
            # CANCELLED response must not relabel the deadline as user cancellation.
            outcome.update(state="FAILED", error_code=supervisor_error[0], error=supervisor_error[1])
    if not released:
        outcome["cleanup_error_code"] = "RELEASE_FAILURE"
        outcome["cleanup_error"] = last_context.get("cleanup_error", "Worker release was not confirmed")
    return make_result(config, mode, outcome, total_seconds=time.monotonic() - began,
                       resource_release_confirmed=released, implementation=implementation)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Image transfer using official GNU Radio OFDM, without GRC")
    parser.add_argument("--mode", choices=("loopback", "e310"), required=True)
    parser.add_argument("--input", help="Image path; defaults to image_example input")
    parser.add_argument("--output", help="Received image path; defaults to image_example output")
    parser.add_argument("--result", help="Result JSON path; defaults to OUTPUT.transfer.json")
    parser.add_argument("--phy-config", default=str(ROOT / "configs/qpsk_ofdm.yaml"))
    parser.add_argument("--hardware-config", default=str(ROOT / "configs/e310.yaml"))
    parser.add_argument("--uri", help="Override E310 IIO URI")
    parser.add_argument("--timeout", type=float, help="Transfer timeout in seconds")
    args = parser.parse_args(argv)
    try:
        config = load_config(args.phy_config, args.hardware_config, input_path=args.input,
                             output_path=args.output, uri=args.uri, timeout=args.timeout)
        result_path = Path(args.result or (config.output_path + ".transfer.json")).expanduser().resolve()
        if result_path in (Path(config.input_path), Path(config.output_path)):
            raise TransferError("OUTPUT_UNAVAILABLE", "Result path must differ from both image paths")
    except (ConfigurationError, TransferError) as error:
        print(json.dumps({"state": "FAILED", "error_code": error.code, "error": str(error)},
                         ensure_ascii=False), file=sys.stderr)
        return 2
    cancel = mp.get_context("spawn").Event()
    old_handlers = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        old_handlers[signum] = signal.signal(signum, lambda _signum, _frame: cancel.set())
    try:
        result = supervise(config, args.mode, cancel)
        try:
            save_result(result, result_path)
        except RecordError as error:
            result.update(record_state="FAILED", record_error_code=error.code, record_error=str(error))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), flush=True)
        if result["record_state"] == "FAILED" or not result["resource_release_confirmed"]:
            return 1
        return 0 if result["state"] == "SUCCEEDED" else (130 if result["state"] == "CANCELLED" else 1)
    finally:
        for signum, handler in old_handlers.items():
            signal.signal(signum, handler)


if __name__ == "__main__":
    raise SystemExit(main())
