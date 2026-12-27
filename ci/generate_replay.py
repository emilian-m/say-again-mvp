"""Publish standalone replay or the combined demo from sanitized evidence only."""
import argparse
from pathlib import Path
import shutil
import tempfile

from ci.measure import RESERVE
from replay.__main__ import render, timeline
from replay.bundle import bundle


def generate(directory, *, demo=False):
    filename = "say-again-demo.html" if demo else "replay.html"
    if not (directory / "evaluation.json").exists():
        print(f"No sanitized evaluation checkpoint. Skipping {filename}.")
        return
    page = (bundle(directory) if demo else render(timeline(directory, synthetic=True))).encode("utf-8")
    if shutil.disk_usage(directory).free - len(page) < RESERVE:
        raise SystemExit(f"{filename} would exceed the disk reserve. Keeping diagnostics.")
    # Publish only a complete page and never replace an existing file.
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".replay-") as pending:
        pending.write(page)
        pending.flush()
        (directory / filename).hardlink_to(pending.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Include the offline dashboard")
    args = parser.parse_args()
    try:
        generate(Path("/export"), demo=args.demo)
    except (OSError, ValueError, RecursionError):
        raise SystemExit("Cannot generate offline HTML from sanitized evidence.") from None
