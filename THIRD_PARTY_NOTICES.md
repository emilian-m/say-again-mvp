# Third-party notices

## Project license

The project's original code is licensed under **GPL-3.0-or-later**; see the root
[`LICENSE`](LICENSE). Dependencies, models, datasets, and generated outputs
remain under their respective licenses and terms.

## Direct runtime software

| Component | License | Use |
|---|---|---|
| [Pydantic](https://github.com/pydantic/pydantic) | MIT | scenario and report models |
| [PyYAML](https://pyyaml.org/) | MIT | scenario YAML parsing |
| [Typer](https://github.com/fastapi/typer) | MIT | command-line interface |
| [Rich](https://github.com/Textualize/rich) | MIT | terminal report |
| [websockets](https://github.com/python-websockets/websockets) | BSD-3-Clause | SUT transport |
| [piper-tts / Piper engine](https://github.com/OHF-Voice/piper1-gpl) | GPL-3.0-or-later | caller speech synthesis |
| [FFmpeg](https://ffmpeg.org/) | license varies by build components | WAV/Ogg Opus conversion |

The GPL-3.0 license text is included in
[`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt). Distribution of a container or
other binary containing Piper must comply with the Piper engine's GPL terms,
including preservation of notices and the corresponding-source/source-offer
requirements. This project does not grant rights over a Piper voice model.

## Runtime services and model artifacts

| Artifact | Reported license/terms | Notes |
|---|---|---|
| [Ollama](https://github.com/ollama/ollama) container/runtime | MIT | starts as a separate container; review the exact image tag's notices when redistributing it |
| `qwen2.5:7b` Ollama model | [Apache-2.0](https://ollama.com/library/qwen2.5:7b-instruct/blobs/832dd9e00a68) | pulled into the `ollama_data` volume, not committed here |
| [de_DE-thorsten-medium](https://huggingface.co/rhasspy/piper-voices/tree/main/de/de_DE/thorsten/medium) Piper voice | dataset: CC0; model-weight rights not determined by Piper | downloaded for German evaluator builds; its official model card is retained in [`LICENSES/THORSTEN_MODEL_CARD.md`](LICENSES/THORSTEN_MODEL_CARD.md) |
| [Norman](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/norman/medium/MODEL_CARD) | Public domain, Bryce Beattie | English caller. [Voice credits](LICENSES/NORMAN_MODEL_CARD.md) |
| [Kristin](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/kristin/medium/MODEL_CARD) | Public domain, Bryce Beattie | English receptionist, supplied by the SUT |
| [Kerstin](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/de/de_DE/kerstin/medium/MODEL_CARD) | Direct dataset CC0, base dataset CC BY 4.0, model-weight rights unresolved | German receptionist, supplied by the SUT |

[Bryce Beattie’s releases](https://brycebeattie.com/files/tts/) identify Norman and Kristin as
public domain. Both use public-domain LibriVox recordings. The SUT retains the
Kerstin and Hi-Fi TTS reader 92 (Cori Samuel, NVIDIA dataset) attribution cards.
Verify weight rights before redistributing either German model or an image containing it.

The [Piper revision](https://huggingface.co/rhasspy/piper-voices/tree/6992629d6fdfcf57cbf19cae34e747a532a390f6)
and SHA-256 digests are in `sayagain/voices.py`. Caller model references match
Git LFS pointers. JSON files were verified against Git blob IDs
`64985a9c6620d5522c500dd42224be7998f83f39` (Norman) and
`b1cb33f3c82ff46c225e760037988d4133f3bfda` (Thorsten) before hashing.
Receptionist pins match the multilingual SUT.

Piper voice licensing is separate from the engine license. The model card
identifies the Thorsten Voice recordings as CC0 and says this voice was
fine-tuned from the CC0 `nl_BE-rdh-medium` base. The Piper project explicitly
does not license voice weights itself and advises legal review for commercial
redistribution. Preserve the model card with any redistributed voice copy.

## Distribution checklist

Before publishing a release or container image:

- retain the third-party notices and GPL text in the distribution;
- retain the applicable voice `MODEL_CARD`;
- document the exact dependency/image/model tags actually shipped;
- generate an SBOM if distributing binaries, because transitive OS and Python
  packages have additional licenses not fully enumerated here.

This file is a release inventory, not legal advice.
