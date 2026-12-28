"""Install a pinned caller voice or verify a local demo pair."""

import argparse
import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from sayagain.locales import PROFILES

REVISION = "6992629d6fdfcf57cbf19cae34e747a532a390f6"
# ONNX Git LFS SHA-256, then SHA-256 of the Git blob-verified JSON sidecar.
SHA256 = {
    "en_US-norman-medium": (
        "b9739443232a80a59c7d18810dd856899bf16a7964725f5ab81ea49b1351cb71",
        "6c2db7f558a4a8deb9fe822583c1c5105f6c4e834dd0f9de8ad17a888ee9fe1d",
    ),
    "de_DE-thorsten-medium": (
        "fd270eb3d1ebf91d763f8a0f949b1b1bebdfefaea18c3aaf8577dd34536e064f",
        "e5bb7410dcbbcc0be6f4544f6bc66612b315ab5cb3099ec44bb46d860bc7cca9",
    ),
    "en_US-kristin-medium": (
        "5849957f929cbf720c258f8458692d6103fff2f0e3d3b19c8259474bb06a18d4",
        "5681426d4aead22195de70531eeeeddb46493cfaffc5764b2ea3db73428b651c",
    ),
    "de_DE-kerstin-medium": (
        "c56d70475fb99248a20e60dafbcd107475e60d7e01deec18ba65201d288d015d",
        "cf620f4fa16400f7e49d16b08fda3979d50f12d245870c0657e3b2e7ebf05081",
    ),
}


def _voice_files(directory, name):
    model = Path(directory) / (name + ".onnx")
    return model, model.with_suffix(".onnx.json")


def verified_model(directory, name):
    files = _voice_files(directory, name)
    for path, digest in zip(files, SHA256[name], strict=True):
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA-256 mismatch for {path.name}")
    return str(files[0])


def provision(locale, directory=Path("voices")):
    profile = PROFILES[locale]
    name = profile.caller
    code, speaker, quality = name.split("-")
    url = f"https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}"
    directory.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory) as tmp:
        files = _voice_files(tmp, name)
        for path in files:
            source = f"{url}/{profile.language}/{code}/{speaker}/{quality}/{path.name}"
            with urlopen(source, timeout=120) as response, path.open("wb") as target:
                shutil.copyfileobj(response, target)
        verified_model(tmp, name)
        for path in files:
            path.replace(directory / path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("locale", choices=PROFILES)
    provision(parser.parse_args().locale)
