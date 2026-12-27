"""Windows native and console entry points, sharing one frozen module archive."""
import multiprocessing
import os
import sys
from pathlib import Path


def start() -> int:
    """Route only known CLI commands and packaged stage names."""
    multiprocessing.freeze_support()
    from datarefine.runtime import user_home

    home = user_home()
    home.mkdir(exist_ok=True, parents=True)
    os.environ["MPLCONFIGDIR"] = str(home / "matplotlib")
    args = sys.argv[1:]
    if args == ["--verify-desktop"]:
        from verify_desktop import verify

        return verify()
    if len(args) == 2 and args[0] == "--stage":
        from importlib import import_module

        from datarefine.pipeline_models import STAGES

        if args[1] not in {s.script for s in STAGES if s.script}:
            return 2
        name = Path(args[1]).stem
        sys.argv = [args[1]]
        return import_module("scripts." + name).main()
    from datarefine.cli import main

    return main(args or ["gui"])


if __name__ == "__main__":
    raise SystemExit(start())
