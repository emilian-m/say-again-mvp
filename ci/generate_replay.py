"""Build the offline player from the sanitized feasibility artifact only."""
from pathlib import Path
import shutil
import tempfile

from ci.measure import RESERVE
from replay.__main__ import render, timeline


def generate(directory):
    if not (directory / "evaluation.json").exists():
        print("No sanitized evaluation checkpoint. Skipping replay.")
        return
    page = render(timeline(directory, synthetic=True)).encode("utf-8")
    if shutil.disk_usage(directory).free - len(page) < RESERVE:
        raise SystemExit("Replay would exceed the disk reserve. Keeping diagnostics.")
    # Publish only a complete page and never replace an existing file.
    with tempfile.NamedTemporaryFile(dir=directory, prefix=".replay-") as pending:
        pending.write(page)
        pending.flush()
        (directory / "replay.html").hardlink_to(pending.name)


if __name__ == "__main__":
    try:
        generate(Path("/export"))
    except (OSError, ValueError, RecursionError):
        raise SystemExit("Cannot generate replay from sanitized evidence.") from None
