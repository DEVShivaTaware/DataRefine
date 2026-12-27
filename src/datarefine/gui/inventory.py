"""Inspect a single managed lineage without following user paths."""

from pathlib import Path

from datarefine.acquisition import sha256_file
from datarefine.pipeline_publication import checked
from datarefine.tabular import check
from datarefine.tabular import library as lib
from datarefine.tabular import storage as db


def generation(home: Path, s: dict, key: str, verify: bool) -> dict:
    """Check ownership and exact inventory before counting or retiring files."""
    gen = db.token(s[key])
    folder = checked(home, gen)
    manifest = lib.get(folder, "manifest.json")
    files = manifest["files"]
    check(manifest["dataset"] == home.name and manifest["generation"] == gen)
    check(
        set(files)
        == {
            "source." + s["format"],
            "profile.json",
            "schema.json",
            "processed.json",
            "lineage.json",
            "chart.json",
            "audit.json",
            "database.json",
        }
    )
    check({p.name for p in folder.iterdir()} == set(files) | {"manifest.json"})
    if key == "active":
        check(
            lib.digest(manifest) == s["manifest"]
            and manifest["previous"] == s["previous"]
        )
    if key == "previous" and s["retired"]:
        check(manifest["previous"] == s["retired"])
    total = 0
    for file, digest in files.items():
        path = checked(folder, file)
        check(
            path.is_file()
            and path.stat().st_nlink == 1
            and path.stat().st_size <= 128 << 20
        )
        if verify:
            check(sha256_file(path) == digest)
        total += path.stat().st_size
    return {
        "bytes": total,
        "hash": files["source." + s["format"]],
        "source": checked(folder, "source." + s["format"]).stat().st_size,
        "processed": checked(folder, "processed.json").stat().st_size,
    }


def cleanup(home: Path, args: dict) -> dict:
    """Called only by the serialized library worker holding its exclusive lease."""
    s = lib.state(home)
    check(
        args.get("approved") is True
        and args.get("generation") == s["retired"]
        and s["retired"]
        and s["active"]
        and s["previous"]
        and not s["pending"]
        and not s["archived"]
    )
    for key in ("active", "previous", "retired"):
        generation(home, s, key, True)
    check(db.owned(home) and lib.state(home) == s)
    g = s["retired"]
    folder = checked(home, g)
    paths = [
        checked(folder, name)
        for name in (*lib.get(folder, "manifest.json")["files"], "manifest.json")
    ]
    db.drop(home, g)
    for path in paths:
        path.unlink()
    folder.rmdir()
    lib.write_state(home, dict(s, retired=""))
    return {"status": "Retired generation removed · active and previous retained"}
