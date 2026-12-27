"""Collect available license texts and verify the local PyInstaller distribution."""

import hashlib
import json
import shutil
import sys
from importlib import metadata
from pathlib import Path

import pefile
from dotenv import dotenv_values
from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).resolve().parents[1]
BUNDLE = ROOT / "dist/DataRefine"
INTERNAL = BUNDLE / "_internal"
EXE = BUNDLE / "DataRefine.exe"


def require(ok: bool, reason: str) -> None:
    """Fail without reporting file contents."""
    if not ok:
        raise RuntimeError(reason)


def archive(path: Path, subsystem: int) -> set[str]:
    """Check x64 bootloader type, icon and embedded Python inventory."""
    with pefile.PE(str(path), fast_load=True) as pe:
        require(pe.FILE_HEADER.Machine == 0x8664, "Expected x64")
        require(pe.OPTIONAL_HEADER.Subsystem == subsystem, "Wrong executable type")
        pe.parse_data_directories(
            directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]]
        )
        require(any(e.id == 14 for e in pe.DIRECTORY_ENTRY_RESOURCE.entries), "No icon")
    reader = CArchiveReader(str(path))
    name = next(k for k in reader.toc if k.endswith(".pyz"))
    return set(reader.open_embedded_archive(name).toc)


def notices(modules: set[str]) -> None:
    """Include installed Python license files outside the import search path."""
    target = BUNDLE / "Notices"
    target.mkdir(exist_ok=True)
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", target / "Python.txt")
    shutil.copyfile(ROOT / "windows/NOTICE.txt", target / "NOTICE.txt")
    shutil.copyfile(ROOT / "LICENSE", target / "DataRefine.txt")
    packages = metadata.packages_distributions()
    names = {pkg for name in modules for pkg in packages.get(name, [])}
    index = []
    for name in sorted(names | {"pyinstaller", "PySide6-WebEngine", "PySide6-Pdf"}):
        dist = metadata.distribution(name)
        index.append(f"{name} {dist.version}")
        for file in dist.files or []:
            if not file.parts[0].endswith(".dist-info") or not file.name.lower().startswith(
                ("license", "copying", "notice", "authors")
            ):
                continue
            require(".." not in file.parts and not file.is_absolute(), "Invalid license")
            dest = target / str(file)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(file), dest)
    (target / "packages.txt").write_text("\n".join(index) + "\n", encoding="utf8")


def check() -> dict:
    """Inspect names and scan file bytes for configured password and key literals."""
    require(BUNDLE.resolve() == BUNDLE, "Invalid build directory")
    modules = archive(EXE, 2)
    require(modules == archive(BUNDLE / "DataRefineCLI.exe", 3), "Archive mismatch")
    require("datarefine.gui.application" in modules, "Missing GUI")
    require(len([k for k in modules if k.startswith("scripts.")]) >= 8, "Missing stages")
    notices(modules)
    gui = ROOT / "src/datarefine/gui"
    for src in [*gui.glob("qml/*.qml"), *gui.glob("resources/charts/*")]:
        if src.is_file():
            dest = INTERNAL / "datarefine/gui" / src.relative_to(gui)
            require(src.read_bytes() == dest.read_bytes(), "Asset mismatch")
    values = dotenv_values(ROOT / ".env", interpolate=False)
    secrets = [
        value.encode() for key, value in values.items()
        if value and ("PASSWORD" in key or "HMAC" in key)
    ]
    files = [f for f in BUNDLE.rglob("*") if f.is_file()]
    names = {f.name.lower() for f in files}
    for name in ("qwindows.dll", "qtwebengineprocess.exe", "icudtl.dat",
                 "qtwebenginequickplugin.dll", "qtwebengine_resources.pak"):
        require(name in names, "Missing runtime file " + name)
    for path in files:
        relative = path.relative_to(BUNDLE)
        require(not {part.lower() for part in relative.parts}.intersection(
            {"logs", "reports", "postgres_data", "raw", "processed", "rejected", ".git"}
        ), "Private folder")
        require(not path.name.lower().startswith((".env", "online_retail", "cleaned_retail"))
                and path.suffix.lower() not in {".log", ".xlsx", ".dump", ".sql"},
                "Unexpected private file")
        if secrets:
            with path.open("rb") as stream:
                tail = b""
                while block := stream.read(4 * 1024 * 1024):
                    data = tail + block
                    require(not any(v in data for v in secrets), "Sensitive literal")
                    tail = data[-max(map(len, secrets)):]
    return {
        "files": len(files),
        "bytes": sum(f.stat().st_size for f in files),
        "exe_bytes": EXE.stat().st_size,
        "exe_sha256": hashlib.sha256(EXE.read_bytes()).hexdigest(),
        "configured_values_checked": len(secrets),
    }


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
