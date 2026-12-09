#!/usr/bin/python3
"""Compatible image transfer entry point. @req REQ-37"""
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Compatibility exports use the same runtime; there is only one implementation.
from applications.runtime import app_start as main, supervise

if __name__ == "__main__":
    exit_code = main()
    raise SystemExit(exit_code)
