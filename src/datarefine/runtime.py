"""Resolve packaged workspaces and trusted worker entry points."""
import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))


def user_home() -> Path:
    """Keep frozen application state outside the distribution."""
    base = Path(os.environ["LOCALAPPDATA"]).resolve(strict=True)
    home = base / "DataRefine" / "LocalBuild"
    if home.resolve() != home:
        raise ValueError("Unexpected application storage path")
    return home


def workspace() -> Path:
    """Use the checkout for Python, or a local absolute workspace for Windows."""
    if not FROZEN:
        return Path(__file__).resolve().parents[2]
    home = user_home()
    pointer = home / "workspace.txt"
    value = os.environ.get("DATAREFINE_WORKSPACE")
    if not value and pointer.exists():
        if pointer.resolve() != pointer or pointer.stat().st_size > 4096:
            raise ValueError("Invalid workspace configuration")
        value = pointer.read_text(encoding="utf-8-sig").strip()
    root = Path(value) if value else home / "workspace"
    if (not root.is_absolute() or root.drive.startswith("\\") or ".." in root.parts
            or root.resolve() != root or not root.name
            or root.is_relative_to(Path(sys.executable).parent)):
        raise ValueError("Choose an absolute local workspace outside the build")
    if not value:
        for part in ("logs", "reports", "data/raw", "data/processed", "data/rejected"):
            directory = root / part
            if directory.resolve() != directory:
                raise ValueError("Invalid workspace directory")
            directory.mkdir(parents=True, exist_ok=True)
    if not root.is_dir():
        raise ValueError("Workspace unavailable")
    return root


def command(*args: str) -> list[str]:
    """Use the adjacent console bootloader for JSONL and worker execution."""
    if FROZEN:
        return [str(Path(sys.executable).with_name("DataRefineCLI.exe")), *args]
    return [sys.executable, "-P", "-s", "-u", "-m", "datarefine", *args]
