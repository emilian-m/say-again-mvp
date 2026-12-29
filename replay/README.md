# Conversation replay

Run commands from the evaluator root with Python 3.11+ and uv. Use a new output path each time. HTML embeds speech and text, so protect it like the input report.

## Replay a local evaluation

Replace `RUN_ID` with the directory name under `results/` containing `evaluation.json`.

```sh
uv run --locked python -m replay results/RUN_ID --output replay.html
```

Open `replay.html` in a browser. Select a turn to seek. This player works without a dashboard. Playback follows clip durations, excluding inference delays. Captions prefer the text sent to synthesis. The transcript keeps original text and delivery state, including unsent turns.

The player accepts schema 2 reports and local mono PCM16 WAV files at 8–48 kHz. Limits are 500 turns, a 4 MiB report and 32 MiB of PCM. Use direct filenames with letters, digits, underscores or hyphens and a `.wav` extension. Symlinks and remote paths are excluded. Turns with missing or unusable audio remain visible.

## Build the interactive demo

The scripted path needs both sibling repositories, Node.js 22.12+, npm and uv. It synthesizes fictional dialogue and uses simulated dashboard data. No Ollama service or evaluation is required. The first setup downloads dependencies and the two selected voices. Review [voice terms](../THIRD_PARTY_NOTICES.md) before provisioning.

```bash
export DEMO_LOCALE=en-US  # Or de-DE
uv run --locked python -m sayagain.voices "$DEMO_LOCALE"
(cd ../say-again-sut-mvp && uv run --locked python -m sayagain_ws_sut.provision_voice "$DEMO_LOCALE")
uv run --locked python -m replay.demo
(cd dashboard && npm ci && ./node_modules/.bin/vite build --config vite.offline.ts)
uv run --locked python -m replay.bundle .artifacts/replay-demo --output .artifacts/say-again-demo.html
```

Open `.artifacts/say-again-demo.html` and follow the [walkthrough](../README.md#explore-the-interactive-demo). Docker builds store voices inside images. The native generator looks in `voices/` and the SUT checkout, checks both model and sidecar digests and performs no downloads. Skip provisioning if those files are already available. Use `--sut-voices DIRECTORY` for a custom receptionist directory and `--output-dir DIRECTORY` for another fixture. Update the bundle input accordingly.

For measured results, replace the fixture directory in the final command with a sanitized [feasibility export](../docs/runner-feasibility.md#combined-offline-demo). The packager expects approved audio and a sanitized report. It does not sanitize arbitrary local runs. A scripted fixture never supplies a measured judgment.

## Checks

```sh
uv run --locked python -m unittest discover -s tests -p test_replay.py
node replay/player.test.cjs
```

The Node check uses the dashboard's installed jsdom with simulated media. For a listening check, seek across turns, change speed and verify that captions and speaker highlighting match each clip.

## Four-conversation public demo

Use the separate generator from the evaluator root with the existing offline
dashboard build in `.artifacts/offline/` (dashboard.js, dashboard.css and
third-party-licenses.txt). No service or network connection is needed.

```sh
python -m replay.public_demo .artifacts/public-input --output .artifacts/public-demo
```

Supply one subdirectory per card in `.artifacts/public-input/`. Its name must
match the schema 2 report's `scenario_name`.

| Directory | Conversation |
| --- | --- |
| `en_demo_direct` | Straightforward change |
| `en_demo_surname` | Difficult surname |
| `en_demo_correction` | Time correction |
| `en_train_hesitant_english_reschedule` | Hesitant English |

Each directory contains an approved, sanitized `evaluation.json` and its
local WAV clips. Use the same input contract as `replay.bundle`. Measured
exports have `run_directory` set to `.`, empty configuration and clips starting
at `turn00_caller.wav` and `turn00_sut.wav`. For scripted development fixtures
use `{"scripted_demo": true, "locale": "en-US"}` as configuration and start
at turn 01. Keep fixture provenance intact. The selector labels scripted calls
and their simulated results separately.

Each card needs a distinct, nonblank run ID. For raw measured calls, place
one run directory per scenario under the same four names, for example
`.artifacts/public-raw/en_demo_direct/20270115T090000Z-0123456789/evaluation.json`
with its WAV files alongside it. Run the following instead of the command above.

```sh
python -m replay.public_demo .artifacts/public-raw --from-raw --output .artifacts/public-demo
```

This mode applies the feasibility sanitizer in temporary directories, requiring
each report to match its card. Missing or withheld audio, incomplete execution
and scripted inputs stop publication. The CI allowlist stays unchanged.
Without `--from-raw`, inputs must already be sanitized. Use only approved
fictional calls and review speech and text before publishing. Automated
redaction cannot identify all private information.

Choose an unused output path. Open `index.html` locally or serve the entire
generated directory from a GitHub Pages project subdirectory. Keep all five
files together. Choose a card, select **View results** and use **Measured only**
to isolate recorded measurements in the existing dashboard. **All conversations**
returns to the selector from either view.

Run `python -m unittest tests.test_public_demo tests.test_replay` for offline
regression checks with temporary fixture reports and WAV clips.
