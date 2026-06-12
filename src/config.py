"""Config loader — reads config.yaml and provides typed access."""
import os
import yaml
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Dict, Optional

BASE_DIR = Path(__file__).parent.parent


def load_config(path: str = None) -> dict:
    config_path = path or BASE_DIR / "config" / "config.yaml"
    with open(config_path, "r") as f:
        cfg = yaml.safe_load(f)
    _validate(cfg)
    return cfg


def _validate(cfg: dict):
    personal = cfg.get("personal", {})
    # Only check top-level string fields (skip nested dicts like location)
    unfilled = [
        k for k, v in personal.items()
        if isinstance(v, str) and v.strip() == "<FILL_IN>"
    ]
    if unfilled:
        raise ValueError(
            f"Please fill in these fields in config/config.yaml first: "
            f"{', '.join(['personal.' + k for k in unfilled])}"
        )
    portals = cfg.get("portals", {})
    for portal, info in portals.items():
        if not info.get("enabled", True):
            continue  # skip disabled portals entirely
        if info.get("auth_method") == "otp":
            continue  # OTP portals don't need a password in config
        if info.get("username", "") == "<FILL_IN>":
            raise ValueError(
                f"Please fill in portals.{portal}.username in config/config.yaml"
            )


def get_enabled_profiles(cfg: dict) -> List[str]:
    return [
        name for name, data in cfg.get("profiles", {}).items()
        if data.get("enabled", True)
    ]


def get_enabled_portals(cfg: dict) -> List[str]:
    return [
        name for name, data in cfg.get("portals", {}).items()
        if data.get("enabled", True)
    ]


def resolve_resume_path(cfg: dict, profile_name: str) -> Path:
    rel = cfg["profiles"][profile_name]["resume_path"]
    p = BASE_DIR / rel
    if not p.exists():
        raise FileNotFoundError(
            f"Resume not found for profile '{profile_name}': {p}\n"
            f"Accepted formats: PDF, DOCX. Drop it into the resumes/ folder."
        )
    return p
