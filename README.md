<img src="assets/branding/say-again-logo.png" alt="Say-again" width="360" />

# Say-Again voice evaluator

Evaluate a local voice assistant with a scenario-driven caller, real synthesized speech, a direct Opus WebSocket connection, and a final LLM judgment.

```text
Scenario → Ollama caller → locale-specific date/time speech → Piper → Opus WebSocket
  → companion SUT (Whisper small → Ollama → Piper) → audio + recognized text
  → Ollama judge (turn references) → deterministic appointment checks → isolated run report
```

The project began with a failed attempt to make a doctor's appointment. It benchmarks conversational behavior with fictional scenarios; the companion SUT has no real appointment backend. Twilio and Foundry are follow-up integrations.

## Start here

Clone both repositories into the same parent directory, then enter the evaluator checkout.

```bash
git clone https://github.com/emilian-m/say-again-mvp.git
git clone https://github.com/emilian-m/say-again-sut-mvp.git
cd say-again-mvp
```

Follow the [local runbook](docs/local-runbook.md) for build, real-model preparation, one evaluation, a six-case serial batch, audio inspection and shutdown. It documents the explicit CLI commands and schema-2 output migration.

```bash
export SUT_REPO_DIR=../say-again-sut-mvp
docker compose --profile evaluator build sut evaluator
docker compose up -d --wait sut
docker compose --profile evaluator run --rm --no-deps evaluator prepare --sut-endpoint ws://sut:8765
docker compose --profile evaluator run --rm --no-deps evaluator run --sut-endpoint ws://sut:8765
```

Every attempt gets a unique directory. Reports retain partial turns, audio references, original and synthesized text, SUT transcription, raw model output, one bounded repair and failure stage. Invalid judgment is unassessed, never silently reported as task completion. English and German appointment scenarios have typed date/time facts; contradictions in final bot confirmation override an LLM false positive. Parsing is deliberately bounded and unsupported/ambiguous forms cannot establish completion.

Caller and judge have separate versioned prompts. For typed appointment scenarios, verified facts constrain follow-up actions: explicit mismatches produce a factual correction, and an established confirmation permits stopping. Initial requests and genuine questions still use model-generated speech; this hybrid caller avoids repeated invented time corrections. The SUT receives only audio/protocol metadata, never the evaluator's expected appointment facts. The SUT supports one call at a time and performs inference in a cancellable child process.

## Demo languages

| `DEMO_LOCALE` | Caller | Receptionist | Whisper | Scenarios in `scenarios/` |
|---|---|---|---|---|
| `en-US` (default) | Norman | Kristin | `en` | `en_clear_formal.yaml`, `en_train_hesitant_english.yaml` |
| `de-DE` | Thorsten | Kerstin | `de` | `de_clear_formal.yaml`, `de_train_broken_german.yaml` |

For German, run `export DEMO_LOCALE=de-DE` before the build and startup commands above.
Rebuild both images and recreate the SUT when changing locales. Each image provisions
only its selected voice and verifies SHA-256 for the ONNX and JSON files.
See [voice sources and licensing limits](THIRD_PARTY_NOTICES.md).

The CLI defaults to the clear scenario for the chosen locale. Explicit scenario
paths select their own locale. Legacy scenarios without a locale remain German.
Use one locale per batch with a matching SUT. English validation accepts explicit
US month/day/year, named months or ISO dates, and AM/PM or unambiguous 24-hour times.
**Known limitation:** English time ranges such as “from 2 PM to 3 PM” can be
interpreted as a move to 3 PM. Use a single explicit appointment time and
review range-based confirmations manually. Range handling is deferred.

The same cited confirmation, contradiction, repair and scoring rules apply in both languages.
Offline audio checks read each run's scenario snapshot to choose Whisper's language.
Use `audio-check DIRECTORY --locale en-US` for English clips without a snapshot.

For native use, `python -m sayagain.voices en-US` installs the pinned caller under
`voices/`. See [replay instructions](replay/README.md) for the two-voice scripted demo.
The standalone dashboard defaults to English. Add `?locale=de-DE` for German
synthetic conversations. Imported transcript text is preserved.

The manual feasibility workflow exposes the same locale choices and pins
the multilingual SUT merge `a7f4a292b1fa1e2326f6943baa3d64ad61913aa7`. Use that revision
for reproducible local runs. Compose builds the actual sibling checkout.

## Evidence and plan

- [Implementation acceptance and before/after results](docs/implementation-acceptance-2026-12-20.md)
- [Documentation index](docs/README.md)
- [Implementation plan](docs/say-again-implementation-plan.md)
- [Repository review](docs/say-again-repository-review.md)
- [Six-run baseline](docs/say-again-local-run-evidence-2026-12-20.md), including recordings and failures
- [Date/time speech comparison](docs/evidence/speech-comparison/README.md)

The baseline and generated speech diagnostics use fictional data. Raw model traces, audio and transcripts can be sensitive when adapting this tool to other data; they are retained locally under the chosen results root.

## Tests and license

```bash
uv sync --locked --extra test
uv run --locked --extra test python -m pytest
```

Original code is GPL-3.0-or-later. See [LICENSE](LICENSE) and [third-party notices](THIRD_PARTY_NOTICES.md) for dependencies and voice-model terms. Container runtime images and Python dependencies are pinned/locked; recorded model and voice identities still matter when comparing runs.
