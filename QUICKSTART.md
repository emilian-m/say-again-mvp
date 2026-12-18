# Quick start

## Recommended: Docker Compose

The evaluator and SUT are separate repositories. Clone them as sibling
directories:

```bash
mkdir say-again-demo
cd say-again-demo

git clone https://github.com/emilian-m/say-again-mvp.git
git clone https://github.com/emilian-m/say-again-sut-mvp.git
```

If you use forks, replace either URL with the corresponding fork URL while
keeping the two repositories as siblings.

Set the SUT repository path and run all Compose commands from the evaluator
repository:

```bash
cd say-again-mvp
export SUT_REPO_DIR=../say-again-sut-mvp
export OUTPUT_DIR=../evaluation-output

# Starts the shared Ollama container and the SUT container.
docker compose up -d --build sut

# Builds and runs the Say-Again evaluator container.
docker compose --profile evaluator up --build evaluator
```

The evaluator waits for Ollama and the SUT, runs the default scenario, prints
live utterances, evaluates the conversation, and exits. The three containers
share one Compose network; the SUT is accessed internally as `ws://sut:8765`.

Change the evaluator `command` in `docker-compose.yml` to select another
scenario. To use another host output path:

```bash
OUTPUT_DIR=/absolute/path/to/output \
  docker compose --profile evaluator up --build evaluator
```

The output directory contains:

- `evaluation.json` — final or partial evaluation metrics, transcript, and
  error/status;
- `turnNN_caller.wav` — the caller's generated audio;
- `turnNN_sut.wav` — the SUT's returned audio.

The JSON is versioned by `schema_version` and includes a `status`. Completed
reports include task completion evidence, iteration count, duration, and the
count/list of misunderstood SUT phrases. Timed-out reports retain completed
iteration/duration metrics plus the partial transcript and error.

Inspect output while or after the evaluator runs:

```bash
docker compose --profile evaluator logs -f evaluator
ls -lh ../evaluation-output
cat ../evaluation-output/evaluation.json
```

See [README.md](README.md) for logs, configuration, timeout, and shutdown
commands.

## Cleanup

Remove containers and the Compose network, preserving model caches and output:

```bash
docker compose --profile evaluator down
```

Add `--volumes` to remove the Ollama/Whisper model caches, and `--rmi local` to
remove locally built evaluator/SUT images. These flags may be combined for a
full project reset:

```bash
docker compose --profile evaluator down --volumes --rmi local
```

This does not delete files in `$OUTPUT_DIR`; remove them separately if desired.

## WebSocket protocol

The evaluator sends base64-encoded Ogg Opus audio:

```json
{"type":"audio.input","codec":"opus","audio_bytes":"<base64 Ogg Opus>"}
```

The SUT returns:

```json
{
  "type": "audio.output",
  "codec": "opus",
  "audio_bytes": "<base64 Ogg Opus>",
  "transcription": "What the SUT heard",
  "response": "What the SUT said",
  "sample_rate": 22050
}
```

Errors use:

```json
{"type":"audio.error","message":"Description","transcription":""}
```

The evaluator validates the response envelope and Opus signature. FFmpeg
converts internal Piper WAV audio to Opus for transport and decodes SUT Opus
back to WAV for host artifacts.

## Local services

Use the main README's local CLI instructions only when Ollama, the SUT, and the
Piper voice are available outside Docker. `OLLAMA_HOST` must be reachable
from the process running Say-Again.

## Troubleshooting

- No evaluator logs while running: enable `docker compose --profile evaluator logs -f evaluator`;
  progress logs include each utterance.
- No output yet: WAV files and logs indicate active progress; the final report
  appears after the conversation and judge finish.
- Model unavailable: inspect `docker compose logs ollama`.
- SUT errors: inspect `docker compose logs sut`.
- Port 8765 already allocated: stop an older local/Compose SUT or run
  `docker compose --profile evaluator down`. Current Compose runs no longer
  publish the SUT port on the host.
- Timeout: increase `CALL_TIMEOUT_SECONDS`; the default is 300 seconds (5 minutes) for the
  complete conversation.
