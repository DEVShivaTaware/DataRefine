# -*- mode: python ; coding: utf-8 -*-
"""Build both Windows entry points from a single dependency graph."""
import sys
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata

here = Path(SPECPATH)
root = here.parent
sys.path.insert(0, str(here))
from icon import create_icon

icon = root / "build" / "DataRefine.ico"
icon.parent.mkdir(exist_ok=True, parents=True)
create_icon(icon)
gui = root / "src/datarefine/gui"
datas = [(str(icon), "datarefine/gui/resources"), (str(root / "LICENSE"), "."),
         (str(here / "NOTICE.txt"), ".")]
for pattern in ("qml/*.qml", "resources/charts/*.js", "resources/charts/index.html",
                "resources/charts/LICENSE", "resources/charts/NOTICE"):
    datas.extend((str(p), "datarefine/gui/" + p.parent.relative_to(gui).as_posix())
                 for p in gui.glob(pattern))
for name in ["datarefine", "PySide6", "PySide6-Essentials", "PySide6-Addons",
             "PySide6-WebEngine", "PySide6-Pdf", "shiboken6", "pillow", "psutil",
             *[line.split("==")[0] for line in (root / "requirements.txt").read_text().splitlines()
               if "==" in line]]:
    datas.extend(copy_metadata(name))

stages = ("acquire_dataset", "profile_dataset", "clean_dataset", "audit_dataset",
          "setup_database", "load_database", "run_analysis", "generate_visualizations")
a = Analysis(
    [str(here / "entry.py")], pathex=[str(root / "src"), str(root)],
    datas=datas, binaries=[],
    hiddenimports=["PySide6.QtQuick", "PySide6.QtQuickControls2", "PySide6.QtWebEngineCore",
                   "sqlalchemy.dialects.postgresql.psycopg2", "psutil",
                   *["scripts." + name for name in stages]],
    excludes=["pytest", "IPython", "notebook", "jupyterlab", "tkinter", "PyQt5", "PyQt6"],
    hooksconfig={"matplotlib": {"backends": ["Agg"]}},
)
a.datas = [item for item in a.datas if not item[0].endswith("direct_url.json")]
pyz = PYZ(a.pure)


def executable(name, console):
    return EXE(pyz, a.scripts, [], exclude_binaries=True, name=name,
               console=console, icon=str(icon), upx=False, strip=False)


bundle = COLLECT(executable("DataRefine", False), executable("DataRefineCLI", True),
                 a.binaries, a.datas, strip=False, upx=False, name="DataRefine")
