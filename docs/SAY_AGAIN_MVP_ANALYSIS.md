# Say-Again MVP technical analysis

**Scope.** Static review of the local [evaluator](say-again-mvp/) and [reference system under test (SUT)](say-again-sut-mvp/). This report distinguishes the current source contracts from the files already in [results](say-again-mvp/results/). No applications, models, services or tests were run.

## Executive summary

The evaluator now writes **schema v2** reports in separate run directories. It retains caller speech normalization, SUT recognition text when supplied, turn IDs, appointment checks, timing, configuration and model attempt statistics. A filesystem dashboard can use these records for run history, evidence navigation and batch comparisons.

The existing results directory contains a **legacy schema v1** numerical report and three WAV pairs. No saved v2 run was available to verify the current writer against a real conversation. The legacy scores do not represent the current evaluator.

### Integration issues to check first

| Finding | Effect |
|---|---|
| [Compose](say-again-mvp/docker-compose.yml#L24) passes `--operation-timeout` to the [SUT entry point](say-again-sut-mvp/Dockerfile). The [local argument parser](say-again-sut-mvp/sayagain_ws_sut/server.py#L163) does not declare this option. | With the default sibling build context, argument parsing is expected to stop the server before it listens. |
| [Preparation](say-again-mvp/sayagain/tooling.py#L53) sends `session.prepare` and expects `session.ready`. The [local server](say-again-sut-mvp/sayagain_ws_sut/server.py#L28) dispatches only `audio.input`. | The local server would return an unknown-message error. A successful socket health check cannot establish model readiness. |
| The [runner](say-again-mvp/sayagain/runner.py#L139) accepts optional SUT metadata. The [local response](say-again-sut-mvp/sayagain_ws_sut/server.py#L110) omits it. | SUT model identity and revision can be missing even if the audio exchange succeeds. |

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
| [CLI](say-again-mvp/sayagain/cli.py) and [tooling](say-again-mvp/sayagain/tooling.py) | Run one scenario, prepare dependencies, repeat scenarios in batches and check recorded audio. |
| [Scenario loader](say-again-mvp/sayagain/scenario.py), [models](say-again-mvp/sayagain/models.py) and [guardrails](say-again-mvp/sayagain/guardrails.py) | Validate YAML, caller profiles, optional appointment expectations and WebSocket configuration. |
| [Caller](say-again-mvp/sayagain/agents/caller_agent.py), [follow-up policy](say-again-mvp/sayagain/caller_policy.py) and [appointment logic](say-again-mvp/sayagain/appointments.py#L172) | Constrain generated dialogue using scenario facts and transcript history. |
| [Speech normalization](say-again-mvp/sayagain/speech_text.py), [Piper](say-again-mvp/sayagain/speech.py) and [codec](say-again-mvp/sayagain/audio_codec.py) | Prepare spoken German text, synthesize WAV and convert between WAV and Ogg Opus. |
| [Runner](say-again-mvp/sayagain/runner.py) and [artifacts](say-again-mvp/sayagain/artifacts.py) | Manage deadlines, turn state, WebSocket exchanges, checkpoints and terminal reports. |
| [Structured client](say-again-mvp/sayagain/ollama_client.py) and [judge](say-again-mvp/sayagain/agents/judge_agent.py) | Record model attempts, validate outputs and cite bot turns. [Active prompts](say-again-mvp/sayagain/prompts.py) are caller 3.0.0 and judge 3.1.0. |
| [SUT server](say-again-sut-mvp/sayagain_ws_sut/server.py) and [pipeline](say-again-sut-mvp/sayagain_ws_sut/audio_pipeline.py#L180) | Decode audio, transcribe with faster-whisper, generate a reply with rolling Ollama history, synthesize with Piper and return encoded audio and text. |

**Concurrent calls.** The server shares a global pipeline and clears its history on a new connection. Synchronous audio processing runs inside the async handler. Parallel clients could affect one another's context and block message handling.

**Transport scope.** The [scenario model](say-again-mvp/sayagain/models.py#L38) supports WebSocket audio only. The [registered evaluator scripts](say-again-mvp/pyproject.toml#L29) expose only `sayagain`. The [Twilio TODO](say-again-mvp/TODO.twilio.md) describes a gateway that is absent from the current checkout. No telephony service or call events are available to the dashboard.

## 2. Evaluation pipeline

Both example scenarios include a doctor, original appointment and requested date and time. The [schema](say-again-mvp/sayagain/models.py#L49) requires local times with minute precision.

| Scenario | Language | Noise setting | Maximum exchanges |
|---|---|---|---:|
| [de_clear_formal.yaml](say-again-mvp/scenarios/de_clear_formal.yaml) | hochdeutsch | none | 12 |
| [de_train_broken_german.yaml](say-again-mvp/scenarios/de_train_broken_german.yaml) | broken_german | heavy_train | 14 |

The noise setting is scenario metadata. The inspected synthesis and encoding path does not mix train noise into the WAV. The two examples also vary language, so a score difference cannot isolate an acoustic effect.

1. [Create a run](say-again-mvp/sayagain/runner.py#L179), record runtime configuration, validate the scenario, apply the endpoint override and save a scenario snapshot.
2. [Connect and generate a caller turn](say-again-mvp/sayagain/runner.py#L54). Append the generated utterance before synthesis so a later failure can retain it.
3. Normalize the speech input, synthesize and save a caller WAV, encode Opus and send the request. Change the caller state to sent.
4. Save the raw response, [validate its type, codec, text and Opus header](say-again-mvp/sayagain/runner.py#L38), attach recognition text to the caller, append the bot event and decode the reply WAV.
5. Continue until the caller finishes or the turn limit is reached. Ending before the first turn raises an error.
6. [Judge the transcript and apply appointment checks](say-again-mvp/sayagain/runner.py#L225). Save both the original and effective outcome.

[Conversation deadlines](say-again-mvp/sayagain/runner.py#L54) default to 300 seconds overall and 120 seconds per response. The judge has a separate 120-second default. The [Ollama client](say-again-mvp/sayagain/ollama_client.py#L67) uses a 180-second request default bounded by remaining time.

## 3. Implemented evaluation metrics

The [v2 model](say-again-mvp/sayagain/models.py#L120), [runner](say-again-mvp/sayagain/runner.py#L236) and [checkpoint logic](say-again-mvp/sayagain/artifacts.py#L77) define these fields.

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

The [judge rubric](say-again-mvp/sayagain/prompts/judge-v3.1.0.txt) requires the correct year and time including minutes. It counts repeated requests for supplied information, misunderstandings and wrong confirmations. [Validation](say-again-mvp/sayagain/agents/judge_agent.py) requires unique existing bot IDs within each list. Completion requires exactly one cited confirmation. Misunderstanding IDs are converted to text in the report, so repeated replies may require consulting judge attempt records.

The [slot check](say-again-mvp/sayagain/appointments.py#L109) examines the latest bot turn with relevant date or time facts. A match requires an affirmative, cited, unambiguous confirmation of the requested date and time. Contradictions force failure. For structured appointments, a completed judgment without a match becomes partial. A match alone does not upgrade a lower judgment. Missing expectations yield unavailable. Insufficient confirmation yields unknown.

This checks the conversation against requested date and time. It does not verify a calendar transaction or independently validate doctor identity.

### Model and batch statistics

[Model statistics](say-again-mvp/sayagain/artifacts.py#L82) count attempt files as requests, first-attempt failures, second attempts as repairs and failed second attempts as unrepaired requests. A repair count is not a count of successful corrections.

[Batch summaries](say-again-mvp/sayagain/tooling.py#L130) include valid judgments, execution failures, first-attempt failures, schema repairs, contradictions and effective completions. No current metric produces a numerical overall, safety or noise score.

## 4. Artifacts and formats

The [CLI](say-again-mvp/sayagain/cli.py#L26) uses `results/` as the default output root. Each run gets a UTC-based ID with a random suffix. This is the writer's layout, with optional and stage-dependent files shown.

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
| [evaluation.json](say-again-mvp/sayagain/artifacts.py#L49) | Atomically replaced UTF-8 JSON checkpoint with schema version 2, run identity, UTC bounds, execution status, stage, termination reason, error, prompt versions, scenario name, configuration, statistics, metrics, transcript and warnings. |
| [scenario.json](say-again-mvp/sayagain/runner.py#L215) | Scenario snapshot with sanitized endpoint. Configuration is embedded in the report. |
| run.log | Timestamped evaluator text log. No structured event history is written. |
| [models/*.json](say-again-mvp/sayagain/ollama_client.py#L37) | Caller and judge attempt records, model responses, validation and transport outcomes, and repair instructions when applicable. |
| [Turn files](say-again-mvp/sayagain/runner.py#L109) | Zero-based caller WAV before transport, JSON wrapper containing the raw SUT response string, and decoded SUT WAV. Missing files are possible after early failures. |
| [preparation-*.json](say-again-mvp/sayagain/tooling.py#L20) | Readiness status, stage and available dependency results or error. |
| [batch.json](say-again-mvp/sayagain/tooling.py#L90) | Separate schema v1 batch contract with planned runs, individual outcomes and summary counts. |
| [audio-checks.json](say-again-mvp/sayagain/tooling.py#L148) | Optional output at the directory passed to audio-check. Per-file sample rate, channels, duration, RMS when available and local Whisper transcription. No human listening assessment. |

**Legacy handling.** The existing [root evaluation.json](say-again-mvp/results/evaluation.json) contains overall_score, dimensions, transcript and warnings. It has six events and three historical scores of 100 for input and noise robustness, task completion, and safety and policy. Preserve these as historical values. Dispatch by artifact type, schema and fields before aggregating.

## 5. Timestamps and events

[TurnEvent](say-again-mvp/sayagain/models.py#L72) includes id, speaker, text, timestamp_ms, state, audio_file, tts_input_text and sut_transcription. IDs such as t001 and t002 identify individual events. Audio filenames use a separate zero-based exchange index.

| Boundary | Meaning |
|---|---|
| [Call origin](say-again-mvp/sayagain/runner.py#L56) | Monotonic clock before connection. |
| [Caller timestamp](say-again-mvp/sayagain/runner.py#L85) | After caller generation and before TTS, encoding and sending. The transition from generated to sent does not update the timestamp. |
| [Bot timestamp](say-again-mvp/sayagain/runner.py#L128) | After receipt, raw-response persistence and validation, before reply decoding and WAV persistence. |
| [Run timestamps](say-again-mvp/sayagain/artifacts.py#L49) | UTC started_at and ended_at for historical ordering. Relative turn times use the conversation origin. |

**Timing interpretation.** Bot time minus paired caller time measures caller generation completion through validated reply. It includes local TTS and encoding, transport, SUT work and persistence. Label it accordingly. It cannot isolate server latency or time to first audible response. The next caller timestamp minus the preceding bot timestamp includes reply decoding and subsequent caller preparation.

[Execution statuses](say-again-mvp/sayagain/runner.py#L256) include running, completed, interrupted, caller_error, execution_error, evaluation_error, timeout and evaluation_timeout. Stage indicates the latest operation. Termination reasons include caller_done, turn_limit, timeout, interrupted and error. A judgment failure can retain the earlier conversation termination reason. A stale running checkpoint alone cannot establish that a process is still active.

## 6. Endpoints and message contracts

| Interface | Configured address or operation |
|---|---|
| [Local SUT](say-again-sut-mvp/sayagain_ws_sut/server.py#L163) | ws://127.0.0.1:8765 |
| [Compose SUT](say-again-mvp/docker-compose.yml#L56) | ws://sut:8765 |
| [Evaluator Ollama](say-again-mvp/sayagain/ollama_client.py#L73) | POST http://127.0.0.1:11434/api/chat |
| [Preparation](say-again-mvp/sayagain/tooling.py#L48) | POST /api/generate on configured Ollama, then SUT readiness request |
| [SUT Ollama](say-again-sut-mvp/sayagain_ws_sut/audio_pipeline.py#L81) | SDK list, pull and chat against http://localhost:11434 by default |

The [audio handler](say-again-sut-mvp/sayagain_ws_sut/server.py#L28) uses JSON with Base64 Ogg Opus. Illustrative messages follow, one per line.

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
