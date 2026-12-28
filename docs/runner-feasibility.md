# Runner feasibility

The **Runner feasibility** workflow runs one fictional US English or German rescheduling call on
`ubuntu-latest` using Docker Compose. Only manual dispatch is enabled. Run only
reviewed, trusted revisions of both repositories. No hosted inference API is used.

## Setup

1. Make the workflow, CI helpers, replay package, dashboard and branding available on the evaluator default branch
   through the normal review process. Enable Actions, standard Linux hosted runners,
   and the pinned checkout and upload-artifact actions. Confirm available minutes
   and artifact storage for the private repository.
2. Confirm read access to `emilian-m/say-again-sut-mvp` and availability of
   `3fdaf286572d84c343a26a68ee2aeabc2e13a798`. This revision includes multilingual support, opt-in transcript logging and sanitized WebSocket errors.
   Review compatibility before changing the pin. The SUT needs its Dockerfile,
   locale-specific voice provisioning, the audio WebSocket protocol and session preparation.
3. For a public SUT, leave `SUT_READ_TOKEN` unset. For a private SUT, create an
   Actions secret named `SUT_READ_TOKEN` in the evaluator repository. Use a
   fine-grained token limited to that SUT repository with read-only Contents
   access and any required organization authorization. The evaluator's automatic
   token normally lacks cross-repository private access. The secret is scoped to
   the second checkout. Neither checkout persists Git credentials.
4. Allow cold downloads of container images, OS and Python packages, Piper
   voices, Ollama weights and Whisper weights. Local inference on a fresh VM
   still needs these downloads. The workflow never uses a developer's model cache.
5. Under **Actions → Runner feasibility → Run workflow**, choose a trusted
   evaluator revision and locale (`en-US` by default, or `de-DE`). The default profile is `lightweight`. Select `reference`
   to measure the larger models. Download and extract the artifact after completion.

| Profile | Shared caller, SUT and judge | CPU recognition |
|---|---|---|
| reference | qwen2.5:7b | Whisper small |
| lightweight | qwen2.5:3b | Whisper base |

Both use the same locale-specific Piper voices. Check the [Qwen 3B research license](../THIRD_PARTY_NOTICES.md) before choosing the lightweight profile. The lighter profile changes evaluation
behavior and needs separate validation. It does not reduce every image layer.
Model tags can change. Treat the results as capacity observations for the
recorded profile and revisions.

## Runner disk management

The manual job targets a fresh GitHub-hosted Ubuntu VM. The sampler requires
the Actions runner context and runner environment to agree on GitHub hosting,
Linux and the default Docker builder. These checks trust Actions-provided
metadata. Do not copy the job environment to a local shell.

The guarded workflow step owns both cleanup commands. The Python sampler
only signals each measurement interval and reads its exit status over pipes.
It runs Compose commands directly and never deletes SDKs or prunes caches.
Before building, the workflow removes only the unused Android SDK
(`/usr/local/lib/android/sdk`), .NET (`/usr/share/dotnet`) and GHC
(`/opt/ghc`) directories. Missing paths are harmless. Redirected paths or
mount points abort the run. Only after both builds succeed does it prune
unused default builder cache. Images and named volumes remain available.

## Reading the evidence

The 20-minute job starts its recovery clock before checkout. It reserves the last
five minutes for service shutdown, evidence recovery and upload. The sampler
subtracts elapsed setup time from its 900-second ceiling. For example, 75 seconds
of setup leaves 825 seconds for measurement. The build, Ollama and SUT startup, real model
preparation and one clear formal call in the selected locale share this budget.
The summary records configured limits under `timeouts_seconds`. The job and
measurement step allow 1,200 and 960 seconds. The effective sampler budget includes up to 480 for startup and 240 for preparation. The shared
startup deadline starts before the Ollama image pull and is checked on every
sample through SUT readiness. Each Compose wait gets only the remaining time. By default
the call allows 300 seconds and the judge 120. Response, Ollama and SUT operation
limits default to 180 seconds each. Parent deadlines can cut these budgets short.
The sampler checks time and disk before launching each stage and at completion.
An unstarted stage has a null exit code and a stop reason. The sampler requests a stop
below 512 MiB free on the root filesystem to leave room for evidence. Shutdown, export, replay and demo packaging
have 20, 25, 25 and 30 second command limits respectively, each with two seconds
of termination grace. Upload has two minutes. The remaining 72 seconds cover
cleanup and step overhead. Recovery runs even after ordinary failures. Cancellation, a hard timeout,
disk exhaustion or VM loss can prevent artifact recovery.

The artifact name includes the locale, profile, run ID and attempt. Retention is three days.

- `summary.json` records selected models, revisions, logical CPUs, sampled peaks,
  disk growth from the initial sample, minimum free space, elapsed time, stage
  exit codes and stop reasons. Log signals are fixed keyword matches from Compose
  output and can include false positives. Check the stage and exit code first.
  `peak_disk_growth_bytes` uses the original pre-cleanup baseline.
  After successful SDK removal, `post_cleanup_disk_used_bytes` and
  `post_cleanup_disk_free_bytes` establish the workload baseline.
  `post_cleanup_peak_disk_growth_bytes` measures peak growth from that point,
  excluding earlier samples so SDK removal cannot mask workload demand.
  Each stage records starting and ending used and free bytes, signed change in
  used bytes (negative means space recovered), peak usage and minimum free space.
  Separate stages cover SDK removal, each build, cache pruning, Ollama image
  pull, Ollama startup including model pull, SUT startup, preparation and evaluation.
  Whisper activity is included in SUT
  startup or preparation. Host deltas do not isolate individual layer sizes.
- `diagnostics.jsonl` contains approximately one sample per second from SDK removal
  through evaluation. CPU measures busy ticks across the host as a percentage of
  total capacity, excluding idle and I/O wait. RAM is MemTotal minus MemAvailable.
  Disk values cover the root filesystem, assuming Docker uses that filesystem.
  These host measurements include background work and may miss subsecond peaks.
  Times exclude checkout, shutdown, export, replay generation, dashboard build, demo packaging and artifact transfer. See Actions for total job time.
- `preparation.json` records preparation stage and status when available.
- `evaluation.json` and referenced WAV files are exported when a checkpoint exists.
  The network-disabled exporter runs in the built evaluator image using Compose's
  default project-service image name. It validates schema v2, removes configuration,
  paths, raw errors, original warnings and extra slot metadata, filters common
  credential and URL patterns in dialogue, and rebuilds mono PCM WAV headers.
  For `caller_error`, the exported `error` stays null. The optional `error_code`
  is `caller_validation_exhausted` if both generation and repair failed validation,
  or `caller_generation_failed` for other caller-stage errors. Earlier reports may lack a code.
  It omits unreferenced files, model traces, raw service logs and response envelopes.
  If filtering changes a turn's text, synthesis input or recognized speech,
  the exporter withholds its WAV and records the omission in the report.
  Invalid execution metadata or evidence references stop report export. Invalid
  preparation records produce a separate diagnostic and do not block recovery.
  The artifact retains synthetic dialogue and real synthesized speech. Text filtering
  cannot anonymize audio. Never substitute production data.

A successful measurement requires completed execution and exportable audio.
A failed business task can still be a successful measurement. Missing clips
remain unavailable. A running checkpoint after interruption is incomplete. If
the build fails before an evaluator image exists, only host diagnostics may be
available.

## Offline replay

Open `replay.html` locally and press Play or select a transcript turn. The
self-contained file embeds synthetic speech and text. Handle it with the same
care as the WAV files. The persistent **Synthetic Conversation** label identifies the fictional dialogue.
**Measured Evaluation** means the evaluator ran, including when execution was
interrupted. The player shows the recorded execution status, task outcome
and turn timestamps. **Scripted Demo** is reserved for scripted fixtures
without an evaluation. Git ignores generated `replay.html` files at any depth.
Playback skips unavailable clips and excludes inference delays.

After export, a separate network-disabled container runs the existing replay
generator against only the sanitized report and its referenced WAVs. The
32 MiB PCM limit still applies. Missing, withheld or over-budget clips retain
their transcript entries. A valid interrupted checkpoint can produce a partial
replay, even a transcript with no audio or no turns. This does not change the
failed or incomplete run status. Without a sanitized report, replay is skipped.
If generation fails or writing the page would breach the 512 MiB reserve, the
step fails and the workflow still attempts to upload the remaining evidence.

## Combined offline demo

Download and extract the same feasibility artifact. Open `say-again-demo.html`
directly in a browser. Play through the last available clip or choose **View
results** to open the Hybrid dashboard. **Back to replay** returns to the player.
The file contains the sanitized conversation and approved speech. Treat it as
sensitively as the standalone replay. No server or Pages deployment is involved.

Before the SUT checkout and measurement, the hosted Linux runner starts an
ephemeral Docker build container using the runner's installed Node.js and npm
and a local image containing public CA roots. The runtime and selected dashboard
inputs are read-only. The container receives no runner credentials, checkout
metadata, evidence directories or Docker socket. The locked install uses the
npm registry with lifecycle scripts, audit and funding requests disabled.
The install has 35 seconds and the container has 55 seconds total.

A 512 MiB memory filesystem holds dependencies, cache and build scratch files.
Only the dashboard script, stylesheet and license text are writable on host disk, each capped at 32 MiB.
The build checks for the 512 MiB disk reserve plus all three output caps before,
during and after execution. It polls every 250 ms and stops the container if
space falls below that threshold. A failed build leaves measurement and
standalone replay enabled. The packaging step then reports the failure before
upload. Without a sanitized checkpoint, packaging is skipped.

Standalone and combined playback use the same task evidence check. An incomplete
run, missing citation or entirely redacted support leaves the task unassessed.

The evaluator container runs `ci.generate_replay --demo` without network access.
It reads the dashboard build and branding through read-only mounts and uses
`replay.bundle` on the sanitized export. It has no raw run mount. The helper
checks the disk reserve again before writing and publishes the completed HTML
without replacing an existing file. Build or packaging failures fail the step.
The final upload still runs after ordinary failures and retains any diagnostics,
sanitized evidence and standalone replay already produced.

## Offline checks

From the repository root with the project environment active, run

```sh
python -m unittest discover -s tests -p test_runner_feasibility.py
python -m unittest discover -s tests -p test_replay.py
node replay/player.test.cjs
```

See the [local packaging instructions](../replay/README.md#build-the-interactive-demo) to check a combined file using an approved export.

The optional Node check uses the existing dashboard jsdom installation and
simulates playback. The Python checks use synthetic files and mocked Linux counters.
They do not start Compose, fetch weights or validate remote Actions access.
