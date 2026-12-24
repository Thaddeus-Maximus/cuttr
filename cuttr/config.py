"""Settings from `cuttr.yaml`, with shipped cut definitions as defaults."""
from __future__ import annotations

from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path

from ruamel.yaml import YAML

CONFIG_NAME = "cuttr.yaml"

DEFAULTS = {
    "sheets_dir": "sheets",        # one <id>.md per animal
    "index_dir": ".cuttr",         # disposable SQLite index
    "unit": "lb",
    "yield_basis": "hanging",      # hanging or carcass weight
    "default_species": "hog",
    "id_digits": 3,
    "statuses": {"drafted": "Drafted", "sent": "Sent to butcher",
                 "received": "Received meat back"},
    "received_status": "received",
    "inventory_file": "inventory.yaml",
    "cart_file": "cart.yaml",
    "orders_dir": "orders",
    "admin_user": "admin",
    "admin_password": "admin",
    "attachment_dir": "attachments",
    "pricing_file": "pricing.yaml",
    "patches_dir": "patches",
    "branding_file": "branding.yaml",
    "branding_dir": "branding",
}


def shipped_species() -> dict:
    """The definitions bundled with the package (cuttr/defaults.yaml)."""
    text = resources.files("cuttr").joinpath("defaults.yaml").read_text(encoding="utf-8")
    return YAML(typ="safe").load(text) or {}


def _merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass
class Config:
    raw: dict
    species: dict = field(default_factory=dict)

    def __getitem__(self, key):
        return self.raw[key]

    @property
    def sheets_dir(self) -> str:
        return str(self.raw["sheets_dir"])

    @property
    def index_dir(self) -> str:
        return str(self.raw["index_dir"])

    @property
    def unit(self) -> str:
        return str(self.raw["unit"])

    @property
    def id_digits(self) -> int:
        return int(self.raw["id_digits"])

    @property
    def statuses(self) -> list[tuple[str, str]]:
        raw = self.raw["statuses"]
        if isinstance(raw, dict):
            return [(str(k), str(v)) for k, v in raw.items()]
        return [(str(x), str(x).replace("-", " ").capitalize()) for x in raw]

    def status_label(self, key: str) -> str:
        return dict(self.statuses).get(key, key)

    @property
    def received_status(self) -> str:
        return str(self.raw["received_status"])

    @property
    def inventory_file(self) -> str:
        return str(self.raw["inventory_file"])

    @property
    def cart_file(self) -> str:
        return str(self.raw["cart_file"])

    @property
    def orders_dir(self) -> str:
        return str(self.raw["orders_dir"])

    @property
    def admin_user(self) -> str:
        return str(self.raw["admin_user"])

    @property
    def admin_password(self) -> str:
        return str(self.raw["admin_password"])

    @property
    def attachment_dir(self) -> str:
        return str(self.raw["attachment_dir"])

    @property
    def pricing_file(self) -> str:
        return str(self.raw["pricing_file"])

    @property
    def patches_dir(self) -> str:
        return str(self.raw["patches_dir"])

    @property
    def branding_file(self) -> str:
        return str(self.raw["branding_file"])

    @property
    def branding_dir(self) -> str:
        return str(self.raw["branding_dir"])

    @property
    def yield_basis(self) -> str:
        return str(self.raw["yield_basis"])


def load(root: Path) -> Config:
    path = root / CONFIG_NAME
    data: dict = {}
    if path.exists():
        loaded = YAML(typ="safe").load(path.read_text(encoding="utf-8-sig"))
        if isinstance(loaded, dict):
            data = loaded
    raw = {**DEFAULTS, **{k: v for k, v in data.items() if k != "species"}}
    species = shipped_species()
    for name, over in (data.get("species") or {}).items():
        species[str(name)] = _merge(species.get(str(name)) or {}, over or {})
    return Config(raw=raw, species=species)
