"""Command-line configuration adapter; no process or device lifecycle.

@req REQ-01 @req REQ-04 @req REQ-37
"""
import argparse
from pathlib import Path
from configs.runtime import ROOT, load_config
from errors import TransferError


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Image transfer using official GNU Radio OFDM, without GRC")
    parser.add_argument("--mode", choices=("loopback", "e310"), required=True)
    parser.add_argument("--input", help="Image path; defaults to application configuration")
    parser.add_argument("--output", help="Received image path")
    parser.add_argument("--result", help="Result JSON path; defaults to OUTPUT.transfer.json")
    parser.add_argument("--phy-config", default=str(ROOT / "configs/qpsk_ofdm.yaml"))
    parser.add_argument("--hardware-config", default=str(ROOT / "configs/e310.yaml"))
    parser.add_argument("--app-config", help="Application settings; overrides legacy combined settings")
    parser.add_argument("--link-config", help="Link settings; overrides legacy combined settings")
    parser.add_argument("--uri", help="Override E310 IIO URI")
    parser.add_argument("--timeout", type=float, help="Transfer timeout in seconds")
    return parser.parse_args(argv)


def prepare_run(args):
    config = load_config(args.phy_config, args.hardware_config, input_path=args.input,
                         output_path=args.output, uri=args.uri, timeout=args.timeout,
                         app_path=args.app_config, link_path=args.link_config)
    result_path = Path(args.result or (config.output_path + ".transfer.json")).expanduser().resolve()
    if result_path in (Path(config.input_path), Path(config.output_path)):
        raise TransferError("OUTPUT_UNAVAILABLE", "Result path must differ from both image paths")
    return config, result_path
