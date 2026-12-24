"""Optional farm branding, loaded from an untracked branding.yaml in the data root."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from ruamel.yaml import YAML


@dataclass(frozen=True)
class Branding:
    name: str = ""
    logo: str = ""          # path relative to data root, served at /branding/logo
    font: str = ""          # path relative to data root, embedded in receipts only
    address: str = ""
    phone: str = ""
    payment: str = ""
    tagline: str = ""
    primary: str = "#2b2b2b"
    accent: str = "#c05621"

    @property
    def enabled(self) -> bool:
        return bool(self.name or self.logo)

    @property
    def contact(self) -> str:
        return " · ".join(x for x in (self.address, self.phone) if x)


def load(root: Path, cfg) -> Branding:
    p = root / cfg.branding_file
    if not p.is_file():
        return Branding()
    data = YAML(typ="safe").load(p.read_text(encoding="utf-8-sig")) or {}
    if not isinstance(data, dict):
        return Branding()
    return Branding(**{k: str(data[k]) for k in Branding.__dataclass_fields__ if k in data and data[k] is not None})
