# Say-Again MVP technical analysis

> **Historical snapshot.** This document describes earlier revisions. See the [current guides](README.md) for setup and supported behavior. Raw evidence files are excluded from this checkout.

**Scope.** Static review of the local [evaluator](../README.md) and [reference system under test (SUT)](https://github.com/emilian-m/say-again-sut-mvp). This report distinguishes the current source contracts from the files already in results. No applications, models, services or tests were run.

## Executive summary

The evaluator now writes **schema v2** reports in separate run directories. It retains caller speech normalization, SUT recognition text when supplied, turn IDs, appointment checks, timing, configuration and model attempt statistics. A filesystem dashboard can use these records for run history, evidence navigation and batch comparisons.

The existing results directory contains a **legacy schema v1** numerical report and three WAV pairs. No saved v2 run was available to verify the current writer against a real conversation. The legacy scores do not represent the current evaluator.

### Integration issues to check first

| Finding | Effect |
|---|---|
| [Compose](../docker-compose.yml) passes `--operation-timeout` to the [SUT entry point](https://github.com/emilian-m/say-again-sut-mvp/blob/main/Dockerfile). The [local argument parser](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) does not declare this option. | With the default sibling build context, argument parsing is expected to stop the server before it listens. |
| [Preparation](../sayagain/tooling.py) sends `session.prepare` and expects `session.ready`. The [local server](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) dispatches only `audio.input`. | The local server would return an unknown-message error. A successful socket health check cannot establish model readiness. |
| The [runner](../sayagain/runner.py) accepts optional SUT metadata. The [local response](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) omits it. | SUT model identity and revision can be missing even if the audio exchange succeeds. |

These findings follow from the checked-out source. A different SUT selected through the build context or endpoint may implement a different contract.

## 1. Architecture and responsibilities

```mermaid
flowchart TD
    CLI[Evaluator CLI] --> Runner[Scenario runner]
    Runner --> Caller[Caller policy and Ollama]
    Caller --> Speech[German normalization and Piper]
    Speech --> WS[FFmpeg and WebSocket client]
    WS <-->|JSON and Base64 Ogg Opus| SUT[Reference SUT]
    SUT --> STT[Whisper] --> LLM[Ollama assistant] --> TTS[Piper] --> SUT
    WS --> Turns[Transcript and recordings]
    Turns --> Caller
    Turns --> Judge[Ollama judge]
    Judge --> Slots[Appointment checks]
    Slots --> Report[Run report]
    Runner --> Report
```

| Component | Responsibility |
|---|---|
| [CLI](../sayagain/cli.py) and [tooling](../sayagain/tooling.py) | Run one scenario, prepare dependencies, repeat scenarios in batches and check recorded audio. |
| [Scenario loader](../sayagain/scenario.py), [models](../sayagain/models.py) and [guardrails](../sayagain/guardrails.py) | Validate YAML, caller profiles, optional appointment expectations and WebSocket configuration. |
| [Caller](../sayagain/agents/caller_agent.py), [follow-up policy](../sayagain/caller_policy.py) and [appointment logic](../sayagain/appointments.py) | Constrain generated dialogue using scenario facts and transcript history. |
| [Speech normalization](../sayagain/speech_text.py), [Piper](../sayagain/speech.py) and [codec](../sayagain/audio_codec.py) | Prepare spoken German text, synthesize WAV and convert between WAV and Ogg Opus. |
| [Runner](../sayagain/runner.py) and [artifacts](../sayagain/artifacts.py) | Manage deadlines, turn state, WebSocket exchanges, checkpoints and terminal reports. |
| [Structured client](../sayagain/ollama_client.py) and [judge](../sayagain/agents/judge_agent.py) | Record model attempts, validate outputs and cite bot turns. [Active prompts](../sayagain/prompts.py) are caller 3.0.0 and judge 3.1.0. |
| [SUT server](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) and [pipeline](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/audio_pipeline.py) | Decode audio, transcribe with faster-whisper, generate a reply with rolling Ollama history, synthesize with Piper and return encoded audio and text. |

**Concurrent calls.** The server shares a global pipeline and clears its history on a new connection. Synchronous audio processing runs inside the async handler. Parallel clients could affect one another's context and block message handling.

**Transport scope.** The [scenario model](../sayagain/models.py) supports WebSocket audio only. The [registered evaluator scripts](../pyproject.toml) expose only `sayagain`. The Twilio TODO describes a gateway that is absent from the current checkout. No telephony service or call events are available to the dashboard.

## 2. Evaluation pipeline

Both example scenarios include a doctor, original appointment and requested date and time. The [schema](../sayagain/models.py) requires local times with minute precision.

| Scenario | Language | Noise setting | Maximum exchanges |
|---|---|---|---:|
| [de_clear_formal.yaml](../scenarios/de_clear_formal.yaml) | hochdeutsch | none | 12 |
| [de_train_broken_german.yaml](../scenarios/de_train_broken_german.yaml) | broken_german | heavy_train | 14 |

The noise setting is scenario metadata. The inspected synthesis and encoding path does not mix train noise into the WAV. The two examples also vary language, so a score difference cannot isolate an acoustic effect.

1. [Create a run](../sayagain/runner.py), record runtime configuration, validate the scenario, apply the endpoint override and save a scenario snapshot.
2. [Connect and generate a caller turn](../sayagain/runner.py). Append the generated utterance before synthesis so a later failure can retain it.
3. Normalize the speech input, synthesize and save a caller WAV, encode Opus and send the request. Change the caller state to sent.
4. Save the raw response, [validate its type, codec, text and Opus header](../sayagain/runner.py), attach recognition text to the caller, append the bot event and decode the reply WAV.
5. Continue until the caller finishes or the turn limit is reached. Ending before the first turn raises an error.
6. [Judge the transcript and apply appointment checks](../sayagain/runner.py). Save both the original and effective outcome.

[Conversation deadlines](../sayagain/runner.py) default to 300 seconds overall and 120 seconds per response. The judge has a separate 120-second default. The [Ollama client](../sayagain/ollama_client.py) uses a 180-second request default bounded by remaining time.

## 3. Implemented evaluation metrics

The [v2 model](../sayagain/models.py), [runner](../sayagain/runner.py) and [checkpoint logic](../sayagain/artifacts.py) define these fields.

| Field under metrics | Interpretation |
|---|---|
| llm_task_completion_status | Original judge outcome of completed, partial or failed. Nullable before judgment. |
| task_completion_status | Effective outcome after deterministic checks. Keep null separate from failed. |
| task_completion_turn_ids, task_completion_evidence | Cited bot ID and corresponding transcript text. |
| slot_check | Appointment comparison with status and, when available, expected and actual date/time, turn ID, contradictions or reason. |
| misunderstood_phrase_count, misunderstood_responses | Number and text of bot replies identified by the judge. Unknown until evaluated. |
| iteration_count | Number of recorded bot events. A bot can be recorded before its WAV is decoded successfully. |
| duration_ms | Conversation elapsed time including connection and processing through call cleanup. |
| judge_duration_ms | Elapsed judge invocation, including a failed attempt when measured. |
| total_duration_ms | Elapsed run time at the latest checkpoint. |

### Judgment and appointment rules

The [judge rubric](../sayagain/prompts/judge-v3.1.0.txt) requires the correct year and time including minutes. It counts repeated requests for supplied information, misunderstandings and wrong confirmations. [Validation](../sayagain/agents/judge_agent.py) requires unique existing bot IDs within each list. Completion requires exactly one cited confirmation. Misunderstanding IDs are converted to text in the report, so repeated replies may require consulting judge attempt records.

The [slot check](../sayagain/appointments.py) examines the latest bot turn with relevant date or time facts. A match requires an affirmative, cited, unambiguous confirmation of the requested date and time. Contradictions force failure. For structured appointments, a completed judgment without a match becomes partial. A match alone does not upgrade a lower judgment. Missing expectations yield unavailable. Insufficient confirmation yields unknown.

This checks the conversation against requested date and time. It does not verify a calendar transaction or independently validate doctor identity.

### Model and batch statistics

[Model statistics](../sayagain/artifacts.py) count attempt files as requests, first-attempt failures, second attempts as repairs and failed second attempts as unrepaired requests. A repair count is not a count of successful corrections.

[Batch summaries](../sayagain/tooling.py) include valid judgments, execution failures, first-attempt failures, schema repairs, contradictions and effective completions. No current metric produces a numerical overall, safety or noise score.

## 4. Artifacts and formats

The [CLI](../sayagain/cli.py) uses `results/` as the default output root. Each run gets a UTC-based ID with a random suffix. This is the writer's layout, with optional and stage-dependent files shown.

```text
results/
├── preparation-<id>.json
├── <run-id>/
│   ├── evaluation.json
│   ├── scenario.json
│   ├── run.log
│   ├── models/
│   │   └── <role>-<call>-<attempt>.json
│   ├── turn00_caller.wav
│   ├── turn00_sut-response.json
│   └── turn00_sut.wav
└── batch-<id>/
    ├── batch.json
    └── <run-id>/
        └── ...
```

| Artifact | Contents and use |
|---|---|
| [evaluation.json](../sayagain/artifacts.py) | Atomically replaced UTF-8 JSON checkpoint with schema version 2, run identity, UTC bounds, execution status, stage, termination reason, error, prompt versions, scenario name, configuration, statistics, metrics, transcript and warnings. |
| [scenario.json](../sayagain/runner.py) | Scenario snapshot with sanitized endpoint. Configuration is embedded in the report. |
| run.log | Timestamped evaluator text log. No structured event history is written. |
| [models/*.json](../sayagain/ollama_client.py) | Caller and judge attempt records, model responses, validation and transport outcomes, and repair instructions when applicable. |
| [Turn files](../sayagain/runner.py) | Zero-based caller WAV before transport, JSON wrapper containing the raw SUT response string, and decoded SUT WAV. Missing files are possible after early failures. |
| [preparation-*.json](../sayagain/tooling.py) | Readiness status, stage and available dependency results or error. |
| [batch.json](../sayagain/tooling.py) | Separate schema v1 batch contract with planned runs, individual outcomes and summary counts. |
| [audio-checks.json](../sayagain/tooling.py) | Optional output at the directory passed to audio-check. Per-file sample rate, channels, duration, RMS when available and local Whisper transcription. No human listening assessment. |

**Legacy handling.** The existing root evaluation.json contains overall_score, dimensions, transcript and warnings. It has six events and three historical scores of 100 for input and noise robustness, task completion, and safety and policy. Preserve these as historical values. Dispatch by artifact type, schema and fields before aggregating.

## 5. Timestamps and events

[TurnEvent](../sayagain/models.py) includes id, speaker, text, timestamp_ms, state, audio_file, tts_input_text and sut_transcription. IDs such as t001 and t002 identify individual events. Audio filenames use a separate zero-based exchange index.

| Boundary | Meaning |
|---|---|
| [Call origin](../sayagain/runner.py) | Monotonic clock before connection. |
| [Caller timestamp](../sayagain/runner.py) | After caller generation and before TTS, encoding and sending. The transition from generated to sent does not update the timestamp. |
| [Bot timestamp](../sayagain/runner.py) | After receipt, raw-response persistence and validation, before reply decoding and WAV persistence. |
| [Run timestamps](../sayagain/artifacts.py) | UTC started_at and ended_at for historical ordering. Relative turn times use the conversation origin. |

**Timing interpretation.** Bot time minus paired caller time measures caller generation completion through validated reply. It includes local TTS and encoding, transport, SUT work and persistence. Label it accordingly. It cannot isolate server latency or time to first audible response. The next caller timestamp minus the preceding bot timestamp includes reply decoding and subsequent caller preparation.

[Execution statuses](../sayagain/runner.py) include running, completed, interrupted, caller_error, execution_error, evaluation_error, timeout and evaluation_timeout. Stage indicates the latest operation. Termination reasons include caller_done, turn_limit, timeout, interrupted and error. A judgment failure can retain the earlier conversation termination reason. A stale running checkpoint alone cannot establish that a process is still active.

## 6. Endpoints and message contracts

| Interface | Configured address or operation |
|---|---|
| [Local SUT](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) | ws://127.0.0.1:8765 |
| [Compose SUT](../docker-compose.yml) | ws://sut:8765 |
| [Evaluator Ollama](../sayagain/ollama_client.py) | POST http://127.0.0.1:11434/api/chat |
| [Preparation](../sayagain/tooling.py) | POST /api/generate on configured Ollama, then SUT readiness request |
| [SUT Ollama](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/audio_pipeline.py) | SDK list, pull and chat against http://localhost:11434 by default |

The [audio handler](https://github.com/emilian-m/say-again-sut-mvp/blob/main/sayagain_ws_sut/server.py) uses JSON with Base64 Ogg Opus. Illustrative messages follow, one per line.

```jsonl
{"type":"audio.input","codec":"opus","audio_bytes":"<base64-ogg-opus>"}
{"type":"audio.output","codec":"opus","audio_bytes":"<base64-ogg-opus>","transcription":"Recognized caller text","response":"Generated reply","sample_rate":22050}
{"type":"audio.error","message":"Could not transcribe audio","transcription":""}
{"type":"error","message":"Expected valid JSON."}
```

Neither repository exposes an HTTP dashboard API for scenarios, evaluations, playback, analytics or progress subscriptions. The audio socket serves conversations. The Compose health check tests TCP connectivity.

## 7. Dashboard integration today

| View | Data and interpretation |
|---|---|
| History | Discover standalone and batch evaluation files recursively. Deduplicate v2 records by run_id. Use UTC bounds and keep unversioned or legacy history separate. |
| Run detail | Display status, stage, termination reason, warnings, errors and effective versus original judgment. Use the actual report directory to resolve relative files across container mounts. |
| Evidence | Follow task_completion_turn_ids and slot_check.turn_id to show cited replies beside expected and actual appointment values. |
| Conversation | Show generated text, normalized speech input, SUT transcription and bot reply. Use audio_file for playback and tolerate missing replies or WAVs. |
| Timing | Show conversation, judgment and total durations separately. Compute median and percentiles only over complete pairs with sample counts. |
| Recognition | Compare normalized caller TTS input with sut_transcription. Keep optional offline audio-check transcripts separate from the SUT's actual recognition. |
| Batch quality | Show effective completions per valid judgment, contradictions, execution failures and repair attempts. Compare planned and recorded counts for interrupted batches. |
| Progress | Poll the latest checkpoint for stage and state. A checkpoint replaces prior state and cannot reconstruct every transition. |

Preserve unknown values. Count only successfully judged runs in task completion rates. For misunderstanding rates, require a known count and positive iteration count. Raw response and model files can contain conversation content and audio. A dashboard should expose only the fields needed by its audience.

## 8. Evidence still needed for additional metrics

| Desired metric | Available today | Remaining evidence |
|---|---|---|
| Word and character error rates | Aligned TTS input and SUT recognition when supplied | Defined normalization, handling of missing hypotheses and a verified spoken reference for ground-truth accuracy |
| Recognition confidence and error cause | Audio and recognized text | Decoder confidence and structured stage errors |
| STT, LLM, TTS and codec latency | Aggregate conversation and judge times | Local start and finish measurements per operation, correlated by exchange |
| Network and first-audio delay | Generation and validated-reply timestamps | Send, receive, speech-end and first playable audio timestamps |
| Task correctness | Date and time check plus judge evidence | Independent booking record, doctor identity and actual transaction outcome |
| Recovery and clarification | Turn IDs and judged misunderstanding text | Persisted misunderstanding IDs in the summary, cause labels and links to recovery turns |
| Noise robustness | Scenario label and recordings | Controlled noise mix, measured levels and comparable baseline runs |
| Silence, interruption and overlap | Separate utterance WAVs | Synchronized speech activity, playback events and overlapping media support |
| Telephony reliability | No telephony transport | Call integration and persisted call IDs, sequence numbers, media timestamps, playback acknowledgments and disconnect reasons |
| Regression attribution | Run history, scenario snapshots, prompt versions and evaluator configuration | Verified SUT revision and model metadata, stable comparison groups and complete attempt coverage |
| Cost and utilization | Evaluator model attempt records | Consistent token accounting across components, applicable costs and resource telemetry |

For an initial word error estimate, divide substitutions, deletions and insertions combined by the reference word count. Define treatment of dates, times, abbreviations and empty references before comparing runs. Generated audio durations can be calculated from WAV frames and sample rate, but they do not measure conversational overlap.

## 9. Recommended next steps

1. **Align evaluator and SUT startup.** Verify the Compose arguments, readiness message and metadata contract together before relying on service health.
2. **Verify ingestion against a real v2 run.** Cover completed and failed runs, missing audio, batch directories and the existing legacy fixture. Keep schema v1 batch summaries separate from schema v1 evaluation reports.
3. **Build the read-only dashboard from current artifacts.** Prioritize outcome comparison, cited turns, recognition differences, audio playback and timing definitions.
4. **Instrument remaining boundaries.** Add correlated send, receive, stage and playback events. Measure durations on each process's own monotonic clock.
5. **Validate advanced claims independently.** Use verified speech references, controlled acoustic conditions, external booking evidence and isolated SUT sessions before reporting those metrics.
