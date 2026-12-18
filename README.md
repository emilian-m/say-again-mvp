# Say-Again Voice Evaluator

Say-Again evaluates a WebSocket voice agent with a local scenario-driven caller:

```text
Scenario YAML -> Ollama caller -> Piper TTS -> Opus WebSocket SUT
    -> Ollama judge -> score and transcript
```

## Why this project exists

Say-Again started with an unsuccessful attempt to make a doctor's appointment:
the automated voice assistant did not understand the request, so the call could
not accomplish its goal. This project was created to benchmark how well voice
AI assistants handle real phone conversations and complete callers' tasks.

The included SUT repository completes the mirrored path:

```text
Opus -> faster-whisper STT -> Ollama reply -> Piper TTS -> Opus
```

The default stack is entirely local. It runs three separate containers on one
Compose network: `evaluator`, `sut`, and a shared `ollama` service.
The Ollama caller and judge prompts use MAJOR.MINOR.PATCH versions in their
filenames and are included with the Python package.

The text-generating agents are deliberately separate:

- `sayagain/agents/caller_agent.py` generates caller turns with
  `prompts/caller-vMAJOR.MINOR.PATCH.txt`;
- `sayagain/agents/judge_agent.py` evaluates completed calls with
  `prompts/judge-vMAJOR.MINOR.PATCH.txt`.
- `sayagain/speech.py` is Piper-only speech synthesis and contains no LLM agent logic.

They do not share conversational state. Their active versions are recorded as
`caller_prompt_version` and `judge_prompt_version` in `evaluation.json`.

Before either agent receives scenario data, the named
`ScenarioInputGuardrail` validates it for instruction override, prompt
exposure, privileged-role impersonation, and safety-bypass attempts. A
guardrail violation aborts the run before Ollama is called.

## Docker Compose

Run all commands from the root of this Say-Again MVP repository. The evaluator
is included here; the Compose MVP also requires the companion
`say-again-sut-mvp` repository, which provides the SUT service. Clone that
repository into the sibling directory `../say-again-sut-mvp`, or set
`SUT_REPO_DIR` to the location of an existing clone:

```bash
export SUT_REPO_DIR=../say-again-sut-mvp

docker compose up -d --build sut
docker compose --profile evaluator up --build evaluator
```

The first command starts Ollama, pulls the selected model, builds the SUT, and
waits for both dependencies to become healthy. The second command builds and
runs the one-shot evaluator. The evaluator uses `scenarios/de_clear_formal.yaml`
by default.

If a newer Docker Buildx version reports `additional privileges requested:
pass "--allow=fs.read=.."`, it is because the SUT repository is outside the
Compose project directory. Compose/Buildx 0.39.x currently requires disabling Bake's filesystem-entitlement
check for these commands:

```bash
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose up -d --build sut
BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose --profile evaluator up --build evaluator
```

`COMPOSE_BAKE=false` is not sufficient in Compose 5.8.x. The Buildx variable
disables this check for the invoked build; use a trusted `SUT_REPO_DIR`.

Do not prefix only the build command with `sudo` after exporting local variables:
`sudo` may discard `SUT_REPO_DIR` and `OUTPUT_DIR`. Prefer a configured Docker
group and run Compose as the normal user. If `sudo` is required, pass the
variables explicitly, for example:

```bash
sudo env SUT_REPO_DIR="$SUT_REPO_DIR" OUTPUT_DIR="$OUTPUT_DIR" \
  BUILDX_BAKE_ENTITLEMENTS_FS=0 docker compose up -d --build sut
```

The repositories can be stored anywhere; `SUT_REPO_DIR` is only a build-context
path. Container networking is independent of source locations. The evaluator
connects to `ws://sut:8765`, and both applications use `http://ollama:11434`.

Configuration:

| Variable | Default | Purpose |
|---|---:|---|
| `SUT_REPO_DIR` | `../say-again-sut-mvp` | SUT Docker build context |
| `OLLAMA_MODEL` | `qwen2.5:7b` | Shared caller, judge, and SUT model |
| `CALL_TIMEOUT_SECONDS` | `300` | Total wall-clock deadline for the conversation |
| `PIPER_VOICE` | image voice path | Caller voice override |
| `OUTPUT_DIR` | `./results` | Host or local output directory for WAVs and JSON |

To keep a persistent override, put `SUT_REPO_DIR=/absolute/path/to/say-again-sut-mvp`
in this repository's `.env` file. `.env` is ignored by Git.

The caller uses the male `de_DE-thorsten-medium` voice by default. The SUT uses
the female `de_DE-kerstin-medium` voice downloaded into the SUT image.

## Logs, output, and stopping

The evaluator and SUT emit `Client said:` and `SUT said:` entries:

```bash
docker compose --profile evaluator logs -f evaluator
docker compose logs -f sut
```

By default, all evaluation output is written to `./results` on the host:

- `evaluation.json` — versioned evaluation report;
- `turnNN_caller.wav` — caller audio;
- `turnNN_sut.wav` — SUT audio.

WebSocket transport uses Ogg Opus. FFmpeg converts internal Piper WAV to Opus
before sending and decodes SUT Opus back to WAV for host audio artifacts.

Set `OUTPUT_DIR` to another path before starting Compose. For local CLI use,
pass `--output-dir PATH` or set the same `OUTPUT_DIR` variable.

Compose bind mounts are captured when the container is created. After changing
`OUTPUT_DIR`, recreate the one-shot evaluator:

```bash
OUTPUT_DIR=/absolute/path/to/evaluation-output \
  docker compose --profile evaluator up --build --force-recreate evaluator
```

Do not use `docker compose restart evaluator` for a changed bind mount; it
keeps the container's old mount configuration. The evaluator logs
`Output directory: /output` inside the container; the host path is shown by
`docker compose --profile evaluator config`.

`evaluation.json` has this stable top-level format:

```json
{
  "schema_version": 1,
  "status": "completed",
  "caller_prompt_version": "1.0.0",
  "judge_prompt_version": "2.0.0",
  "scenario_name": "de_clear_formal_reschedule",
  "metrics": {
    "task_completion_status": "completed",
    "task_completion_evidence": [
      "bot: Der Termin ist um 15:00 Uhr festgelegt."
    ],
    "iteration_count": 4,
    "duration_ms": 48200.0,
    "misunderstood_phrase_count": 1,
    "misunderstood_responses": [
      "Bitte wiederholen Sie den gewünschten Termin."
    ]
  },
  "transcript": {
    "turns": [
      {
        "speaker": "caller",
        "text": "Utterance",
        "timestamp_ms": 1234.5
      }
    ]
  },
  "warnings": []
}
```

`iteration_count` and `duration_ms` are computed locally. Task completion and
misunderstood responses are judge-assessed and validated against exact
transcript text. The file is replaced atomically. A conversation timeout uses
`status: "timeout"`; a judge timeout uses `"evaluation_timeout"`; and invalid
judge output uses `"evaluation_error"`. Partial reports preserve iteration and
duration metrics but set misunderstood-phrase count/responses to `null`.

Stop the evaluator with `Ctrl+C`, or from another terminal:

```bash
docker compose --profile evaluator stop evaluator
```

Stop and remove all three containers:

```bash
docker compose --profile evaluator down
```

## Docker cleanup

Run cleanup from this repository's directory. Remove the project containers and
network while keeping downloaded models and audio output:

```bash
docker compose --profile evaluator down
```

Also remove images built from the local evaluator and SUT repositories:

```bash
docker compose --profile evaluator down --rmi local
```

Remove the named Ollama and Whisper cache volumes as well. This forces model
downloads on the next run but does not delete the host `$OUTPUT_DIR` files:

```bash
docker compose --profile evaluator down --volumes
```

For a complete project-only reset (containers, network, local build images,
and named model/cache volumes):

```bash
docker compose --profile evaluator down --volumes --rmi local
```

Delete host evaluation JSON/WAV files separately only when intended. For the
default output path:

```bash
rm -f ./results/evaluation.json \
  ./results/turn*_caller.wav \
  ./results/turn*_sut.wav
```

Use the corresponding explicit path if `OUTPUT_DIR` was changed.

Avoid `docker system prune` for this project; it can delete unrelated Docker
resources.

## Local CLI

For non-Docker use, provide FFmpeg with `libopus`, local Ollama, the Piper
voice, and a running SUT:

```bash
uv sync
uv run python -m piper_tts.download_voices \
  --download-dir voices de_DE-thorsten-medium
uv run sayagain scenarios/de_clear_formal.yaml \
  --sut-endpoint ws://127.0.0.1:8765 \
  --output-dir ./results
```

CLI options are also available through `OLLAMA_HOST`, `OLLAMA_MODEL`,
`PIPER_VOICE`, and `OUTPUT_DIR`. The WebSocket protocol is documented in
[QUICKSTART.md](QUICKSTART.md).

## Current evaluation scope

The MVP reports:

1. `task_completion_status`: `completed`, `partial`, or `failed`, with exact
   transcript evidence.
2. `iteration_count`: completed caller-to-SUT exchanges.
3. `duration_ms`: elapsed call time from recorded turn timestamps.
4. `misunderstood_phrase_count` and exact SUT `misunderstood_responses`.

`max_turns` limits the conversation. `CALL_TIMEOUT_SECONDS` is the enforced
wall-clock limit. Scenario language and noise profiles remain caller prompt
context; real noise injection is not implemented.

## Future evaluation work

Useful follow-up metrics, intentionally not part of this MVP:

- STT agreement/error rate between the generated caller phrase and SUT
  transcription;
- p50/maximum response latency per turn;
- clarification and repetition counts;
- successful/unsuccessful conversation termination;
- unsupported claims or invented actions;
- real injected noise profiles and ASR robustness;
- barge-in, interruption, and turn-taking behavior;
- model/provider comparison across repeated scenario runs;
- persisted run-level trends and aggregate reports.

## Tests

```bash
uv run --with pytest pytest
```

## License and attribution

This project's original code is licensed under GPL-3.0-or-later; see
[LICENSE](LICENSE). Dependencies, models, and voice data retain their own
licenses. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) before
publishing container images for the complete release checklist and model
attributions.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the component boundaries and
security/trust model.
