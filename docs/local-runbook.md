# Local runbook

Use the evaluator repository with the matching single-call SUT implementation. The local stack uses Ollama Qwen 2.5 7B, Piper voices, Whisper small, FFmpeg and the direct audio WebSocket protocol. No Twilio or hosted inference is involved.

## Prepare and run

Clone both projects as siblings, or set `SUT_REPO_DIR` to the SUT checkout. Run commands from the evaluator repository. Docker Desktop must be running; first preparation needs network access to download models and voices.

```bash
export DEMO_LOCALE=en-US  # Set de-DE for the German scenarios before building both images.
export SUT_REPO_DIR=../say-again-sut-mvp
export OUTPUT_DIR="$PWD/results"
export EVALUATOR_REVISION="$(git rev-parse HEAD)"
export SUT_REVISION="$(git -C "$SUT_REPO_DIR" rev-parse HEAD)"

docker compose --profile evaluator build sut evaluator
docker compose up -d --wait --wait-timeout 180 sut

docker compose --profile evaluator run --rm --no-deps evaluator \
  prepare --sut-endpoint ws://sut:8765

docker compose --profile evaluator run --rm --no-deps evaluator \
  run --sut-endpoint ws://sut:8765
```

Preparation checks real caller speech/codecs, warms Ollama and the SUT STT/TTS path, saves a preparation record, and clears warmup history. The TCP health check only establishes liveness. It never repeatedly calls models.

For six alternating English runs, use the following command. With a German build, substitute `scenarios/de_clear_formal.yaml scenarios/de_train_broken_german.yaml`.

```bash
docker compose --profile evaluator run --rm --no-deps evaluator \
  batch scenarios/en_clear_formal.yaml scenarios/en_train_hesitant_english.yaml \
  --repeats 3 --sut-endpoint ws://sut:8765
```

The batch alternates the scenarios, serially, and never retries a whole failed call. Every attempt has its own report, including errors. `batch.json` counts first-attempt model failures, repairs, valid final judgments and effective task results separately. An assessed failed task is a valid evaluation; a failed execution makes the batch CLI exit nonzero.

To inspect recorded audio with cached Whisper weights:

```bash
docker compose --profile evaluator run --rm --no-deps evaluator \
  audio-check /output/BATCH_DIRECTORY --model small
```

Replace `BATCH_DIRECTORY` with the printed batch name. This diagnostic decodes and transcribes files without altering live evaluation. It requires cached weights and does not download them implicitly. The Docker evaluator includes the audio extra; native users install it with `uv sync --locked --extra audio`. ASR transcription is not human listening or an independent quality ground truth.

## Output and schema migration

The CLI now has explicit `run`, `prepare`, `batch` and `audio-check` commands. The old `sayagain SCENARIO` invocation becomes `sayagain run SCENARIO`.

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

Only one active SUT session is supported. A second connection receives a busy error without resetting history. Inference runs in a reusable child process. Disconnect/timeout kills and reaps that process group before the reservation is released. The next accepted session creates a fresh worker when recovery is needed. A cleanup failure marks the worker unavailable; restart the SUT rather than starting overlapping inference:

```bash
docker compose restart sut
docker compose --profile evaluator run --rm --no-deps evaluator \
  prepare --sut-endpoint ws://sut:8765
```

Evaluator TTS and FFmpeg children are also cancellable and reaped. HTTP model requests use finite deadlines. Schema/fact validation permits one model repair, preserving both attempts, and never resends audio.

Stop this project while retaining caches/results:

```bash
docker compose stop sut ollama
```

Do not remove volumes unless you intend to download the models again. No cleanup command in this runbook affects unrelated Docker projects.

## Native development and regression tests

Install Python 3.11+, FFmpeg with libopus, uv, the Piper voices and reachable Ollama/SUT services. Frozen Docker builds first check lockfile freshness. Native development checks and tests use:

```bash
uv lock --check
uv sync --locked --extra test
uv run --locked --extra test python -m pytest
```

Run the same test commands in the SUT repository. Real model tests are explicit prepare/run/batch operations; routine unit tests use fakes and never download weights. The tests include real local WebSocket handlers, process termination, baseline wrong/corrected transcript fixtures and caller fact validation.

The historical baseline ran on an M4 Pro with 48 GiB and about 7.75 GiB allocated to Docker. Treat it as a tested starting point, not capacity proof. Inspect resource use before adding larger models or parallelism.

## Mac native editable-import troubleshooting

During validation on this Mac, Python skipped editable-install `.pth` files carrying the macOS `hidden` flag. This produced `ModuleNotFoundError` in console entry points even though dependencies were installed. `python -m pytest` from the repository root passed the locked suite; Docker runs were unaffected. Inspect with `ls -lO .venv/lib/python3.11/site-packages/*.pth`. Clearing those flags allowed console tests to pass, but a subsequent `uv` sync could recreate hidden files in this environment.

For a native fallback, run from the repository root:

```bash
uv run --locked python -m sayagain.cli --help
# In the SUT repository:
uv run --locked python -m sayagain_ws_sut.server --help
```

If fixing the local environment, synchronize the required extras first, then clear the flag on the generated files and use `uv run --no-sync` for that invocation:

```bash
uv sync --locked --extra test
chflags nohidden .venv/lib/python3.11/site-packages/*.pth
uv run --no-sync pytest
```

This is a diagnosed local filesystem/import issue, not a reason to change dependency versions or weaken application checks. Failed collection and sandbox socket-denial logs remain in the acceptance evidence alongside successful locked test runs.
