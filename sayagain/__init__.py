"""SayAgain voice AI evaluation framework."""

from importlib.metadata import version
from pathlib import Path
import tomllib


def _package_version() -> str:
    # A source checkout may shadow a different installed release.
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if project.is_file():
        with project.open("rb") as source:
            metadata = tomllib.load(source).get("project", {})
        if metadata.get("name") == "sayagain":
            return metadata["version"]
    return version("sayagain")


__version__ = _package_version()
