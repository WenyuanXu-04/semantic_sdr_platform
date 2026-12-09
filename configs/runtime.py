"""@req REQ-29 @req REQ-30 @req REQ-31 @req REQ-32

Public compatibility facade: assemble validated, immutable module settings.
"""
from dataclasses import asdict, dataclass
from configs.common import ConfigurationError, ROOT, _read, _keys
from configs.application import SessionConfig, load_application
from configs.phy import PhyConfig, load_phy
from configs.link import LinkConfig, load_link
from configs.hardware import HardwareConfig, load_hardware

@dataclass(frozen=True)
class RunConfig:
    profile: str
    phy: PhyConfig
    link: LinkConfig
    session: SessionConfig
    hardware: HardwareConfig
    input_path: str
    output_path: str

    log_level: str = "INFO"

    def snapshot(self):
        return asdict(self)

def load_config(phy_path=ROOT / "configs/qpsk_ofdm.yaml",
                hardware_path=ROOT / "configs/e310.yaml", *, input_path=None,
                output_path=None, uri=None, timeout=None, app_path=None, link_path=None):
    raw = _read(phy_path)
    _keys(raw, ("profile", "phy", "link", "session", "image_example"), ("profile", "phy"))
    device = _read(hardware_path)
    _keys(device, ("hardware",), ("hardware",))
    application = _read(app_path or ROOT / "configs/application.yaml")
    # Explicit split assets win; otherwise retain complete legacy YAML sections.
    if app_path is None:
        application.update({key: raw[key] for key in ("session", "image_example") if key in raw})
    if link_path is None and "link" in raw:
        link_raw = raw["link"]
    else:
        link_asset = _read(link_path or ROOT / "configs/link.yaml")
        _keys(link_asset, ("link",), ("link",))
        link_raw = link_asset["link"]
    session, source, target, level = load_application(application, input_path, output_path, timeout)
    return RunConfig(raw["profile"], load_phy(raw["phy"], raw["profile"]),
                     load_link(link_raw), session, load_hardware(device["hardware"], uri),
                     source, target, level)
