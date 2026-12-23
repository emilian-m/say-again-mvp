import argparse
from pathlib import Path

from . import load_registry


def main():
    parser = argparse.ArgumentParser(description="Export validated metric definitions as JSON")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = load_registry().model_dump_json(indent=2)
    args.output.write_text(payload + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
