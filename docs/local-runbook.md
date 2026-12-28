# Local runbook

Start with the [first-call commands](../README.md#quick-local-setup). Run Compose commands from the evaluator checkout. The default stack uses Qwen 2.5 7B, Whisper small, Piper and FFmpeg. Compose builds the actual [SUT checkout](https://github.com/emilian-m/say-again-sut-mvp).

## Configuration before building

For a different checkout path or output location, set the first two variables as needed. Set the revision variables before building to record the checked-out commits in the run metadata. Uncommitted changes are outside those identifiers.

```bash
export SUT_REPO_DIR=../say-again-sut-mvp
export OUTPUT_DIR="$PWD/results"
export EVALUATOR_REVISION="$(git rev-parse HEAD)"
export SUT_REVISION="$(git -C "$SUT_REPO_DIR" rev-parse HEAD)"
```

To switch languages, set `DEMO_LOCALE` to `en-US` or `de-DE`, rebuild both images and rerun `docker compose up -d --wait --force-recreate sut`. Repeat preparation. Each image provisions only its selected voice and checks the model and sidecar SHA-256 digests.

The CLI chooses the clear scenario for the selected locale. An explicit scenario path selects its own locale. Match the caller voice and SUT to that scenario. English appointment checks support named months, US month/day/year or ISO dates and AM/PM or unambiguous 24-hour times.

For a lighter run, set `OLLAMA_MODEL=qwen2.5:3b` and `WHISPER_MODEL=base` in the exported environment before startup. The [3B license](../THIRD_PARTY_NOTICES.md) restricts use to noncommercial research or evaluation without separate permission. Record the model choices when comparing results.

## Preparation and batches

Run batches before stopping the stack. The TCP health check establishes liveness. The `prepare` command checks caller speech and codecs, warms Ollama and the receptionist’s speech pipeline, saves a preparation record and clears warmup history.

For six alternating English runs, use the following command. With a German build, substitute `scenarios/de_clear_formal.yaml scenarios/de_train_broken_german.yaml`.

```bash
docker compose --profile evaluator run --rm --no-deps evaluator \
  batch scenarios/en_clear_formal.yaml scenarios/en_train_hesitant_english.yaml \
  --repeats 3 --sut-endpoint ws://sut:8765
```

The batch alternates scenarios one call at a time. Failed calls are retained without a retry. Every attempt has its own report, including errors. `batch.json` counts first-attempt model failures, repairs, valid final judgments and effective task results separately. An assessed failed task is a valid evaluation; a failed execution makes the batch CLI exit nonzero.

## Audio checks

Use the cached Whisper model from preparation. Replace `small` with `base` for the lightweight configuration.

```bash
docker compose --profile evaluator run --rm --no-deps evaluator \
  audio-check /output/BATCH_DIRECTORY --model small
```

Replace `BATCH_DIRECTORY` with the printed batch name. Recognition uses each scenario snapshot. Add `--locale en-US` for English clips without a snapshot. This diagnostic decodes and transcribes files without altering live evaluation. It requires cached weights and does not download them implicitly. The Docker evaluator includes the audio extra; native users install it with `uv sync --locked --extra audio`. ASR transcription is not human listening or an independent quality ground truth.

## Reading the evidence

For older scripts, replace `sayagain SCENARIO` with `sayagain run SCENARIO`.

`--output-dir` is a root, not a filename-reuse directory. A run creates a timestamp/random-ID child containing:

- `evaluation.json` (schema 2), scenario snapshot and `run.log`;
- stable transcript IDs, generated/sent/received state, actual TTS input and SUT-recognized caller text;
- caller/SUT WAVs and raw SUT response envelopes;
- `models/*.json`: requests, exact raw responses, finish reason if available, validation errors and the sole permitted repair attempt.

Execution `status` and effective `metrics.task_completion_status` are separate. A missing/invalid judgment is `null`, including judge timeout/error. `llm_task_completion_status` preserves the model's valid assessment; `slot_check` preserves independent expected/observed date/time facts. Contradictions block effective completion. Resolved evidence quotes come from referenced bot turn IDs, not copied model quotations. These facts describe conversation, not an actual calendar update.

An output-root write failure is reported on stderr. A hard process kill can leave a visibly `running` checkpoint; it must not be interpreted as a completed run.

## Controls and recovery

| Setting | Default | Purpose |
| --- | --- | --- |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Caller, judge and SUT model |
| `WHISPER_MODEL` | `small` | Tested recognizer for normalized date/time speech |
| `OLLAMA_TIMEOUT_SECONDS` | 180 | HTTP timeout per evaluator Ollama operation, capped by the remaining call or judge deadline |
| `CALL_TIMEOUT_SECONDS` | 300 | Complete measured conversation deadline |
| `JUDGE_TIMEOUT_SECONDS` | 120 | Separate judgment deadline, including repair |
| `RESPONSE_TIMEOUT_SECONDS` | 180 | Maximum wait for a SUT response, capped by remaining call time |
| `SUT_OPERATION_TIMEOUT_SECONDS` | 180 | Child-worker operation budget |
| `DEMO_LOCALE` | `en-US` | Build and run locale for both images. Use `de-DE` for German. |
| `PIPER_VOICE` | Norman or Thorsten | Caller voice path inside the container |
| `SUT_PIPER_VOICE` | Kristin or Kerstin | Optional matching receptionist voice path inside the SUT container. |

Custom voice paths must exist inside the container; add a read-only volume for external voice files. Merely exporting a host path does not mount it.

The SUT accepts one call at a time. If worker cleanup fails, restart it and prepare again.

```bash
docker compose restart sut
docker compose --profile evaluator run --rm --no-deps evaluator \
  prepare --sut-endpoint ws://sut:8765
```

Stopping services retains volumes and results. Removing model volumes requires fresh downloads.

## Logging and privacy

The evaluator omits dialogue from console logs and `run.log` by default. To log both sides at INFO for one fictional call, use

```bash
docker compose --profile evaluator run --rm --no-deps -e SAYAGAIN_LOG_TRANSCRIPTS=1 evaluator run --sut-endpoint ws://sut:8765
```

Only `1` enables transcript logging. Unset the variable to restore the default. The [SUT has its own setting](https://github.com/emilian-m/say-again-sut-mvp#logging-and-privacy).

Restrict access to reports, raw responses, model traces, audio, exported HTML and captured logs. Review before sharing and delete when no longer needed. Git ignore rules do not protect tracked files or CI uploads.

## Native development and regression tests

For development, install Python 3.11+, uv and FFmpeg with libopus. The unit suite can run without live inference services. A native evaluation also needs the caller voice and reachable Ollama and SUT services.

```bash
uv lock --check
uv sync --locked --extra test
uv run --locked --extra test python -m pytest
```

The tests exercise local WebSocket handlers, subprocess cleanup and appointment checks. Speech tests use installed voices when present. For native caller provisioning, run `uv run --locked python -m sayagain.voices en-US` or substitute `de-DE`. See [SUT setup](https://github.com/emilian-m/say-again-sut-mvp#native-server) for the receptionist.

If a native entry point cannot import the package on macOS, try `uv run --locked python -m sayagain.cli --help` from the repository root. The [acceptance report](implementation-acceptance-2026-12-20.md) records a historical editable-install issue.
