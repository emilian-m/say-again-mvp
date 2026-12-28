# Third-party notices

## Project license

The project's original code is licensed under **GPL-3.0-or-later**; see the root
[`LICENSE`](LICENSE). Dependencies, models, datasets, and generated outputs
remain under their respective licenses and terms.

## Direct runtime software

| Component | License | Use |
|---|---|---|
| [Pydantic 2.14.4](https://github.com/pydantic/pydantic) | MIT | scenario and report models |
| [PyYAML 6.0.4](https://pyyaml.org/) | MIT | scenario YAML parsing |
| [Typer 0.29.3](https://github.com/fastapi/typer) | MIT | command-line interface |
| [Rich 15.0.0](https://github.com/Textualize/rich) | MIT | terminal report |
| [websockets 17.4](https://github.com/python-websockets/websockets) | BSD-3-Clause | SUT transport |
| [piper-tts 1.9.2 / Piper engine](https://pypi.org/project/piper-tts/1.9.2/) | GPL-3.0-or-later | caller speech synthesis |
| [faster-whisper 1.2.1](https://github.com/SYSTRAN/faster-whisper) | MIT | Optional offline speech recognition (`audio` extra) |
| [FFmpeg](https://ffmpeg.org/legal.html) | license varies by build components | WAV/Ogg Opus conversion |

Python package versions follow [uv.lock](uv.lock) and the licenses supplied with
the packages. Preserve Piper’s bundled g2pW Apache-2.0 notice as well.
FFmpeg comes from Debian without a package version pin. Check the installed
build and linked codecs before redistributing an image.

The GPL-3.0 license text is included in
[`LICENSES/GPL-3.0.txt`](LICENSES/GPL-3.0.txt). Distribution of a container or
other binary containing Piper must comply with the Piper engine's GPL terms,
including preservation of notices and the corresponding-source/source-offer
requirements. This project does not grant rights over a Piper voice model.

## Runtime services and model weights

The demo uses mutable Ollama tags and Whisper model names. The entries
below identify the published license layers and conversion cards checked
for those selectors. The configuration does not pin the resolved model
digests or Hugging Face revisions.

| Artifact | Reported license/terms | Notes |
|---|---|---|
| [Ollama 0.40.25](https://raw.githubusercontent.com/ollama/ollama/v0.40.25/LICENSE) runtime (demo Compose) | MIT | starts as a separate container; review the exact image tag's notices when redistributing it |
| [`qwen2.5:7b`](https://ollama.com/library/qwen2.5:7b/blobs/832dd9e00a68) | [Apache-2.0](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/blob/main/LICENSE) | Reference profile |
| [`qwen2.5:3b`](https://ollama.com/library/qwen2.5:3b/blobs/b5c0e5cf74cf) | [Qwen Research License](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct/blob/main/LICENSE) | Lightweight profile. Noncommercial research or evaluation only. Commercial use requires a separate license from Alibaba Cloud. |
| [`Systran/faster-whisper-small`](https://huggingface.co/Systran/faster-whisper-small) | MIT | Reference profile, multilingual CTranslate2 conversion |
| [`Systran/faster-whisper-base`](https://huggingface.co/Systran/faster-whisper-base) | MIT | Lightweight profile, multilingual CTranslate2 conversion |

When redistributing Qwen 3B materials or derivatives, include the agreement,
mark modified files and supply the prescribed attribution in a `Notice` file
(section 3). Section 4(b) also requires attribution when using the model
or its outputs to develop or improve an AI model made available to others.

Ollama pulls the selected language model into its volume. The SUT caches
the selected speech recognition weights on first use. See also the
[original OpenAI Whisper license](https://github.com/openai/whisper/blob/main/LICENSE).
Record the resolved model digests and retain the terms for the actual files
shipped. Runtime licenses alone do not cover the weights.

## Piper voice weights

The evaluator builds with one caller voice and the SUT builds with one
receptionist voice. Each build selects the locale and verifies SHA-256
digests for its ONNX file and JSON configuration. Both use the same pinned
[Rhasspy voice revision](https://huggingface.co/rhasspy/piper-voices/tree/6992629d6fdfcf57cbf19cae34e747a532a390f6).

| Locale and role | Pinned model card | Source and rights |
|---|---|---|
| en-US caller | [en_US-norman-medium](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/norman/medium/MODEL_CARD) | Bryce Beattie lists the voice as public domain. LibriVox recordings, public domain. |
| en-US receptionist | [en_US-kristin-medium](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/kristin/medium/MODEL_CARD) | Bryce Beattie lists the voice as public domain. LibriVox recordings, public domain. |
| de-DE caller | [de_DE-thorsten-medium](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/de/de_DE/thorsten/medium/MODEL_CARD) | Thorsten Voice dataset and Flemish `nl_BE-rdh-medium` base dataset, CC0. Weight rights unresolved. |
| de-DE receptionist | [de_DE-kerstin-medium](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/de/de_DE/kerstin/medium/MODEL_CARD) | Direct dataset CC0. Base dataset CC BY 4.0. Weight rights unresolved. |

[Bryce Beattie’s voice releases](https://brycebeattie.com/files/tts/) are
the source for the English voice designations. The Kerstin card names no
individual model author. Kerstin was fine-tuned from
[hifi_tts_92](https://huggingface.co/rhasspy/piper-voices/raw/6992629d6fdfcf57cbf19cae34e747a532a390f6/en/en_US/hifi_tts_92/medium/MODEL_CARD), trained on
Cori Samuel’s recordings as reader 92 of the [Hi-Fi Multi-Speaker English
TTS Dataset](https://www.openslr.org/109/), NVIDIA Corporation,
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Unresolved German weight rights.** Dataset terms and the engine GPL do
not establish permission to redistribute or commercially use the Thorsten
or Kerstin weights. Verify terms or obtain permission before distributing
either ONNX file or a German image containing it. Preserve the voice and
base model cards and applicable attribution.

See [Norman credits](LICENSES/NORMAN_MODEL_CARD.md) and the
[Thorsten card](LICENSES/THORSTEN_MODEL_CARD.md). [Voice pins](sayagain/voices.py)
match the Git LFS model pointers. Caller sidecars were verified against Git
blob IDs `64985a9c6620d5522c500dd42224be7998f83f39` (Norman) and
`b1cb33f3c82ff46c225e760037988d4133f3bfda` (Thorsten) before hashing.

## Frontend and bundled assets

The [dashboard lockfile](dashboard/package-lock.json) records the package
versions. The license entries below reflect the license files shipped with
those package versions. [Replay packaging](replay/bundle.py) embeds dashboard JavaScript,
CSS, two PNGs, call data and audio in the standalone HTML.

| Direct runtime packages | License |
|---|---|
| [React, react-dom and react-is](https://github.com/facebook/react/blob/main/LICENSE) 19.3.1 | MIT |
| [react-router-dom](https://github.com/remix-run/react-router) 7.18.8 | MIT |
| [Recharts](https://github.com/recharts/recharts) 3.11.3 | MIT |
| [Zod](https://github.com/colinhacks/zod) 4.6.6 | MIT |
| [lucide-react](https://lucide.dev/license) 0.525.0 | ISC, with MIT portions from Feather (Cole Bemis). Preserve both credits and terms. |

Both production builds collect license texts from the packages Vite includes
in the JavaScript chunks. Distribute `dashboard/dist/third-party-licenses.txt`
with the hosted dashboard. The combined offline HTML embeds those notices
under **Third-party licenses** below the results. The standalone replay
without the dashboard does not bundle these packages.

The [build step](dashboard/src/licenses.mjs) includes transitive license
texts, including the combined MIT, ISC and BSD-3-Clause terms in
`victory-vendor/LICENSE.txt` when bundled. It also covers Vite’s runtime
helpers, the Feather portions of Lucide and the additional Lodash notice
when es-toolkit is bundled. Development tools include TypeScript (Apache-2.0),
Vite, Vitest, Testing Library, jsdom, Prettier and type definitions (MIT).

### Project branding

The project maintainer confirmed that `assets/branding/say-again-logo.png`
was generated specifically for Say-again. The second asset,
`assets/branding/say-again-character.png`, is a pixel-identical 652 × 652
crop of that logo starting at (0, 24) from the top left. It has no separate
artwork source. No independent third-party redistribution issue was identified
for either file. This provenance statement makes no determination of copyright
ownership and grants no separate rights to reuse the brand.

## Generated output

Synthesized speech, transcriptions, dialogue, judge responses and reports
are outputs. The software license alone does not determine rights in those
outputs. Review model terms, input permissions, personal data and voice
rights before sharing. A replay also contains software and artwork whose
notices and permissions still apply independently.

## Distribution checklist

Before publishing a release or container image:

- retain the third-party notices and GPL text in the distribution;
- retain the applicable voice `MODEL_CARD`;
- document the exact dependency/image/model tags actually shipped;
- generate an SBOM if distributing binaries, because transitive OS and Python
  packages have additional licenses not fully enumerated here.

This file is a release inventory, not legal advice.
