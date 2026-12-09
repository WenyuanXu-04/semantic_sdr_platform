"""@req REQ-22 @req REQ-23 @req REQ-24 @req REQ-25"""

from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import tempfile


class RecordError(OSError):
    code = "RECORD_UNAVAILABLE"


def source_identity():
    """Bind experiment evidence to the authored source, even without a Git repo."""
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    paths = [root / "errors.py", root / "runtime_comm.py"]
    for module in ("applications", "adapters", "link", "phy", "hardware", "configs", "metrics", "logger"):
        paths.extend((root / module).rglob("*.py"))
    for path in sorted(paths):
        digest.update(str(path.relative_to(root)).encode() + b"\0")
        digest.update(path.read_bytes())
    return {"version": "image_ofdm_v3_runtime", "source_sha256": digest.hexdigest()}



def make_result(config, mode, outcome, *, total_seconds, resource_release_confirmed,
                implementation=None):
    duration = outcome.get("transfer_seconds")
    valid_duration = (isinstance(duration, (int, float)) and not isinstance(duration, bool)
                      and math.isfinite(duration) and duration > 0)
    state = outcome.get("state", "FAILED")
    verified = outcome.get("sha256_verified") is True
    byte_count = outcome.get("image_bytes", 0)
    goodput = (byte_count * 8 / duration
               if state == "SUCCEEDED" and verified and valid_duration else None)
    return {
        "recorded_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": mode,
        "feedback_mode": config.link.feedback_mode,
        "feedback_scope": "in_process_only",
        "configuration": config.snapshot(),
        "implementation": implementation if implementation is not None else source_identity(),
        **outcome,
        "state": state,
        "total_seconds": total_seconds,
        "transfer_seconds": duration if valid_duration else None,
        "goodput_bits_per_second": goodput,
        "resource_release_confirmed": resource_release_confirmed,
        "record_state": "FINALIZED",
    }


def save_result(result, path):
    destination = Path(path)
    temporary = None
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                         prefix=destination.name + ".", suffix=".part",
                                         delete=False) as stream:
            temporary = stream.name
            json.dump(result, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        temporary = None
    except (OSError, TypeError, ValueError) as error:
        raise RecordError(str(error)) from error
    finally:
        if temporary is not None:
            Path(temporary).unlink(missing_ok=True)
