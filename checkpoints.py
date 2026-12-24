"""Named checkpoint paths and validation for Blender."""
from __future__ import annotations

import re
from pathlib import Path

from bridge import folder


CHECKPOINT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


def validate_name(name: str) -> str:
    if not isinstance(name, str) or not CHECKPOINT_RE.fullmatch(name):
        raise ValueError("Checkpoint name must be 1-64 letters, digits, dots, underscores or hyphens")
    return name


def checkpoint_dir(host: str) -> Path:
    directory = folder(host) / "checkpoints"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def checkpoint_path(host: str, name: str) -> Path:
    if host != "blender":
        raise ValueError("Unknown host; only Blender is supported")
    return checkpoint_dir(host) / (validate_name(name) + ".blend")


def list_checkpoints(host: str) -> list[str]:
    if host != "blender":
        raise ValueError("Unknown host; only Blender is supported")
    return sorted(p.stem for p in checkpoint_dir(host).glob("*.blend") if p.is_file())
