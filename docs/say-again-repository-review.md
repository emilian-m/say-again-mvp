# Say-Again repository review

Reviewed: 20 December 2026.

## Overall assessment

**The repositories implement most of a local, turn-based voice evaluation prototype. They do not yet implement the complete Twilio-based system Emil described, and Foundry support is absent.** The current evaluation is useful for experimenting with conversational behavior, but it does not yet establish that a real telephone assistant can hear, speak, and actually complete an appointment operation reliably.

The implementation is more than scaffolding: caller generation, TTS, an audio WebSocket loop, a separate SUT audio pipeline, a final LLM judge, basic KPIs, and disk artifacts are connected in code. All **33 existing tests passed** in this review. However, the tests mock the model and speech operations; a complete call using real model weights, real audio conversion, and both deployed services was **not verified**.

Inspected revisions:

| Repository | Role | Commit |
| --- | --- | --- |
| `/Users/stefanrossmeier/repos/emil/say-again-mvp` | Evaluation CLI, scenarios, caller, judge, orchestration, Compose | `bf50a937fd295c623137af78baf5190a11cd984c` |
| `/Users/stefanrossmeier/repos/emil/say-again-sut-mvp` | Local voice assistant used as the system under test | `81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed` |

Both working trees were clean before and after the review. No implementation files were changed.

## Comparison with Emil's description

| Requested capability | Current state | Assessment |
| --- | --- | --- |
| Separate evaluator and SUT repositories | Present; evaluator Compose builds the sibling SUT | Implemented |
| Describe tasks such as booking or moving an appointment | YAML contains persona, free-text goal, language/noise profile, endpoint, and maximum turns | Implemented at prompt level; both supplied examples are rescheduling tasks |
| Local model generates caller requests | Ollama caller generates each next utterance from the scenario and conversation | Implemented; model execution was mocked in tests |
| Convert caller text to audio | Local Piper with German Thorsten voice | Implemented; real voice synthesis was not exercised |
| Send audio over WebSockets to the SUT | Base64 Ogg Opus in a custom JSON request/response protocol | Implemented and tested with mocked codec operations |
| SUT understands speech and answers by voice | FFmpeg decode → faster-whisper → Ollama → Piper → FFmpeg encode | Implemented; full audio/model pipeline was not exercised |
| Connect through Twilio | No Twilio transport, call creation, TwiML, callback handling, or Media Streams protocol | Missing |
| Finish the conversation automatically | Caller model can return `done`; additional phrase matching and a turn cap stop the loop | Partial; premature termination is reproducible |
| LLM judge scores quality | Active judge classifies completion and lists misunderstanding evidence | Partial; no active numeric quality score or configurable scoring rubric |
| Produce KPIs | Completion category/evidence, iteration count, duration, misunderstanding count/list | Implemented, with measurement and validation limitations |
| Save audio and judgment to disk | Per-turn caller/SUT WAVs and `evaluation.json` | Implemented, with overwrite and failure-reporting problems |
| Use Foundry models, TTS, and STT later | No Azure/Foundry clients, configuration, authentication, or tests | Missing; some interfaces provide useful starting points |

## What the current system does

```text
Scenario YAML
    ↓
Evaluator: Ollama caller generates the next sentence
    ↓
Evaluator: Piper generates WAV → FFmpeg encodes Ogg Opus
    ↓
Custom WebSocket audio.input message
    ↓
SUT: FFmpeg decodes WAV → faster-whisper transcribes German
    ↓
SUT: Ollama generates a reply using a short conversation history
    ↓
SUT: Piper generates WAV → FFmpeg encodes Ogg Opus
    ↓
Custom WebSocket audio.output message, including reply text
    ↓
Evaluator: saves audio and adds the supplied reply text to the transcript
    ↺ next caller turn, until done / turn limit / timeout
    ↓
Evaluator: Ollama judge evaluates the text transcript
    ↓
WAV artifacts + evaluation.json
```

The SUT receives audio and protocol metadata, without access to the evaluator's scenario. Caller and judge use separate prompts and do not share hidden conversational state. By default, however, caller, judge, and SUT all use the same `qwen2.5:7b` model through one Ollama service.

Evidence: [evaluation loop](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L94), [SUT pipeline](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L180), [Compose configuration](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/docker-compose.yml#L1).

Useful existing foundations include:

- Strict scenario/report models and safe YAML loading.
- Caller and judge structured-output schemas, separate versioned prompts, and saved prompt versions.
- Validation that judge quotations occur in the transcript, with exact full-turn matching for reported misunderstandings.
- Validation of incoming evaluator response envelopes, base64, and Ogg Opus signatures.
- Configurable maximum turns, a default 300-second conversation timeout, and a separate 120-second judge timeout.
- Atomic replacement of the final JSON report, plus partial reports for conversation timeouts and judge failures.
- Compose networking, persistent Ollama/Whisper caches, downloaded voices, and a configurable output directory.

These are implemented capabilities, rather than proof of a successful real-model deployment.

## Findings and limitations

### 1. Twilio is entirely missing, and the existing WebSocket protocol is incompatible

**Priority: required for the described telephone workflow.**

The evaluator opens a client connection directly to a SUT and sends an entire utterance as:

```json
{"type":"audio.input","codec":"opus","audio_bytes":"..."}
```

This is a private application protocol. Twilio Media Streams instead connects to a WebSocket server, uses events such as `start`, `media`, and `stop`, and transports raw, base64-encoded mono μ-law audio at 8 kHz. Bidirectional calls use `<Connect><Stream>`. Changing the WebSocket URL will not bridge these differences. [Twilio protocol documentation](https://www.twilio.com/docs/voice/media-streams/websocket-messages), [Media Streams overview](https://www.twilio.com/docs/voice/media-streams).

Missing pieces include call creation/routing, TwiML/webhooks, a publicly reachable secure WebSocket endpoint, Twilio signature verification, call/stream identifiers, audio conversion and buffering, utterance boundaries, playback completion, and hangup/error handling. A real telephone target also requires independent transcription of received speech; it will not supply this prototype's `response` text field.

Evidence: [only supported transport](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py#L8), [outbound evaluator connection](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L102), [SUT protocol handling](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/server.py#L59).

### 2. The evaluator judges supplied text, rather than what a listener actually hears

**Priority: high for trustworthy voice evaluation.**

The evaluator saves the returned audio, but builds the bot transcript from the SUT's `response` string. It does not transcribe that audio independently. A response with correct text and silent, unintelligible, or mismatched speech can therefore receive a good task-completion judgment if its audio decodes successfully.

Likewise, caller transcript entries contain the text intended for TTS. The SUT returns its Whisper `transcription`, but the evaluator discards it. There is no persisted comparison of intended caller text against what the SUT recognized.

Consequences:

- Speech recognition errors cannot be measured or reliably separated from reasoning errors.
- TTS intelligibility, incorrect pronunciation, dropped words, and text/audio disagreement are not scored.
- The current evaluator depends on an instrumented SUT that returns internal reply text; it cannot directly evaluate an arbitrary audio-only assistant.

Preserve intended text, SUT-recognized text when available, and an independent transcription of returned audio as separate fields. Derive the caller's next turn and the audible-conversation judgment from received speech, while retaining internal text for diagnosis.

Evidence: [text extraction and transcript capture](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L145), [required response text](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L215), [SUT response fields](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L220).

### 3. The SUT simulates appointment conversation; it does not manage appointments

**Priority: high if completion is meant to imply a real booking or change.**

The SUT has a general German telephone-assistant prompt, a speech pipeline, and a short chat history. There is no appointment store, availability lookup, booking/rescheduling tool, patient identification workflow, or backend state verification.

A model can verbally confirm a change without making one. The judge can only assess the conversation and cannot verify that the original appointment was removed or that the new appointment exists.

This is acceptable for a mock SUT, provided results are described as **conversational completion**. To test actual task execution cheaply, add a small deterministic in-memory or SQLite appointment backend with seeded fixtures and explicit tool calls. Keep backend assertions distinct from the LLM's conversational assessment.

Evidence: [SUT prompt](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L19), [reply generation](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L135), [judge inputs](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/judge_agent.py#L53).

### 4. There is no active numeric score or configurable evaluation rubric

**Priority: required if Emil expects a score alongside KPIs.**

The active judge returns:

- `task_completion_status`: `completed`, `partial`, or `failed`;
- `task_completion_evidence`;
- `misunderstood_responses`.

The remaining KPIs are calculated locally. There is no overall numeric score, per-dimension score, weighting, pass threshold, or scenario-specific assertion schema.

An older `judge-v1.0.0.txt` mentions 0–100 dimension scores, but the application loads **judge v2.0.0** and the current response/report models do not expose those scores. The old prompt is not a working scoring feature.

Evidence: [active prompt versions](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/prompts.py#L5), [judge output model](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/judge_agent.py#L18), [report metrics](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py#L98).

### 5. Conversation termination can stop before the task is complete

**Priority: high; reproduced without model calls.**

Before asking the caller model for another utterance, a heuristic treats several phrases in the last bot response as completion. These include the broad phrase `alles klar`, provided no question mark appears.

This response was treated as complete in a direct probe:

> Alles klar. Ich prüfe die Verfügbarkeit.

It acknowledges the request but does not confirm the requested appointment operation. Conversely, valid closing formulations outside the phrase list depend on the caller model recognizing completion.

The maximum-turn limit also ends a call without recording a distinct termination reason. A top-level report `status: completed` means evaluation finished; it must not be interpreted as task success.

Use explicit termination reasons such as goal confirmed, caller stopped, turn limit, timeout, transport failure, or remote hangup. Remove broad acknowledgment matching and evaluate completion against scenario requirements.

Evidence: [completion heuristic](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/caller_agent.py#L62), [turn limit](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L109).

### 6. Transport, codec, caller-model, and TTS failures can leave no failure report

**Priority: high; missing-report behavior reproduced.**

Around the conversation, `run_scenario` catches `ConversationTimeoutError` only. Other exceptions, including a SUT `audio.error`, disconnect, invalid response, failed TTS, or invalid caller output, escape to the CLI without writing a partial evaluation report.

Transcript capture is updated only after a complete response has been decoded and saved. A caller utterance already sent before a failure or timeout may therefore be absent from the partial transcript even though its WAV exists.

An earlier `evaluation.json` in the same directory can remain in place after a failed new run and appear to describe the latest attempt. Judge errors/timeouts are handled better: they do produce partial reports.

Persist each event as it happens and finalize a run manifest on every failure path. Distinguish unevaluated completion from an assessed `partial` result; currently timeout reports assign `partial` even when no task progress has been established.

Evidence: [conversation exception handling](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L249), [recording after successful response](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L156), [CLI failure path](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/cli.py#L62).

### 7. Runs overwrite artifacts and cannot be compared reliably

**Priority: high for repeated evaluation.**

Every run in the same output directory uses `evaluation.json`, `turn00_caller.wav`, `turn00_sut.wav`, and so on. There is no run ID or automatically created run directory. A shorter subsequent run leaves higher-numbered WAVs from an older run; simultaneous evaluators also contend for the same report and temporary filename.

The report records prompt versions and scenario name, but omits the full scenario snapshot/hash, repository revision, caller/judge/SUT model identifiers or digests, voice and STT configuration, generation settings, runtime environment, and cost/usage data.

Create a unique directory per run and save a configuration manifest. This is a small, high-value change before spending money on repeated Twilio or Foundry runs.

Evidence: [audio filenames](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L188), [JSON writing](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L312), [report model](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py#L107).

### 8. Judge evidence validation checks quotation membership, not correctness

**Priority: medium to high for meaningful scores.**

The existing quote checks are useful, but they do not establish that the quoted text proves completion. Completion evidence can be an empty list or a caller statement; the validator accepts both if the schema and substring checks pass. The judge prompt asks for one or two quotes, but the response schema does not enforce that count.

Direct probes confirmed:

- `completed` with an empty evidence list is accepted.
- One actual bot utterance repeated three times in `misunderstood_responses` is accepted and becomes a count of three.

Use turn IDs for evidence, enforce evidence requirements, and count distinct referenced turn occurrences. Identical wording on different actual turns should still be countable separately. Add deterministic checks for required dates/times and backend outcomes where possible.

Caller, SUT, and judge share a default model, so their errors may also be correlated. Separate prompts do not make their judgments independent. There is no human-labeled calibration set or repeated-run agreement measurement.

Evidence: [judge validation](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/judge_agent.py#L81), [misunderstanding count](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L302).

### 9. SUT history is global, despite documentation describing per-connection history

**Priority: high before overlapping calls or parallel evaluation.**

The server stores one global `AudioPipeline`, which owns one `_history` list. Every new WebSocket client clears that shared list. Multiple connections subsequently use the same history, allowing one call to erase or contaminate another call's conversation.

A direct probe confirmed that a new connection clears existing history even when it sends no audio.

The server also calls synchronous `pipeline.process_audio` directly inside its async connection handler. Whisper, Ollama requests, Piper, and FFmpeg block that event loop while processing. Multiple connections are consequently unsuitable for reliable concurrent use.

Keep conversation state per connection/session, share only model resources where appropriate, and execute blocking inference outside the event loop with explicit concurrency limits. A low-budget first version can simply enforce one active call.

Evidence: [global pipeline and reset](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/server.py#L24), [blocking processing](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/server.py#L103), [history ownership](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L70).

### 10. Timing KPIs and deadlines are incomplete

**Priority: medium; relevant to both quality and budget.**

`duration_ms` is the maximum timestamp of a completed transcript turn. It includes connection setup and caller generation/TTS before recorded responses, but excludes final completion detection and judging. On timeout it measures the last completed exchange, not elapsed time until timeout; it can report zero after a long wait if no exchange completed.

No latency percentiles, time to first audio, speech duration, silence duration, interruption response time, or stage-level timings are reported.

The conversation and judge use `asyncio.timeout`, but the evaluator's FFmpeg subprocess calls are synchronous and have no subprocess timeout. Blocking work can delay cancellation. Ollama and Piper work dispatched through `asyncio.to_thread` is not forcibly stopped by cancelling its await; the evaluator's HTTP request has its own 300-second timeout, so work and process shutdown may outlast the nominal judge/call deadline.

Record wall-clock elapsed duration and termination time separately from successful-turn timestamps. Add per-stage deadlines and cancellation-aware provider calls before relying on timeout settings as strict spending or resource limits.

Evidence: [duration calculation](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L375), [FFmpeg execution](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/audio_codec.py#L30), [Ollama timeout](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/ollama_client.py#L30), [judge thread execution](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/judge_agent.py#L44).

### 11. Noise, language variation, and real-time interaction are limited

**Priority: medium; important when interpreting robustness claims.**

The `heavy_train` noise profile is scenario/prompt context. The caller synthesizer explicitly ignores the scenario; no train noise is mixed into the waveform. Broken German can influence generated wording, but pronunciation and accent remain those of the selected Piper voice.

Caller output is prompted to be German; Whisper is explicitly set to German and the SUT prompt also requires German. The current schema offers standard or broken German, not general multilingual coverage.

The protocol exchanges complete utterance files sequentially. There is no continuous streaming, real-time playback pacing, voice activity detection, barge-in, overlapping speech, or interruption handling. Sending audio over a WebSocket alone does not test telephone turn-taking.

Evidence: [caller synthesis ignores scenario](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/speech.py#L30), [German transcription](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py#L120), [caller prompt](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/prompts/caller-v1.0.0.txt#L1).

### 12. Scenario coverage and experiment management are small

**Priority: medium; expand after the basic measurements are trustworthy.**

Both supplied YAML files describe moving a fictional existing appointment. The free-text goal can describe booking, but no booking example or dedicated booking test exists. There are no structured expected outcomes, seeded appointment fixtures, unavailable-slot cases, ambiguous dates, identity checks, corrections, cancellations, refusal cases, or escalation-to-human cases.

There is one CLI invocation per scenario and no suite runner, repeated trials, model/provider comparison matrix, aggregate reports, confidence intervals, trend storage, or CI quality gate. Caller and SUT generation are not configured as a reproducible experimental protocol; model identity and generation settings are not captured in results.

Evidence: [example scenarios](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/scenarios/de_clear_formal.yaml#L1), [scenario schema](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py#L53), [single-run CLI](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/cli.py#L23).

### 13. Deployment is plausible but has reproducibility and configuration gaps

**Priority: medium.**

- Both repositories have `uv.lock`, but Dockerfiles use `pip install .` and do not copy/use those lockfiles. Broad minimum dependency versions can therefore resolve differently between builds.
- Compose uses `ollama/ollama:latest`; model tags and downloaded voice artifacts are not pinned to immutable digests in deployment configuration.
- The SUT health check verifies a TCP listener, not successful STT/LLM/TTS inference. Whisper and voices are lazy-loaded, so the first evaluation can include downloads/model loading and fail after the service appears healthy.
- The default Compose setup has no GPU configuration or explicit CPU/memory limits. Local execution avoids hosted per-request charges but still requires sufficient RAM, compute, disk, and warmup time. No real-time performance was measured.
- README lists `PIPER_VOICE` as a configuration variable, but Compose does not pass a host `PIPER_VOICE` into the evaluator. The image's fixed environment value remains in use unless Compose is changed. Local CLI environment overrides do work.
- Example YAML endpoints are placeholders. Compose overrides them correctly; local runs need `--sut-endpoint`.
- The SUT README still uses older prototype/repository names in example paths.
- The SUT tracks generated `__pycache__/*.pyc` files and has no tracked `.gitignore` or `.dockerignore`. This adds noise and makes its Docker build context less controlled.

Evidence: [evaluator Dockerfile](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/Dockerfile#L6), [SUT Dockerfile](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/Dockerfile#L9), [Compose readiness and environment](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/docker-compose.yml#L23).

### 14. Basic input safeguards and local storage exist, with limited scope

The scenario loader rejects several English instruction-override patterns, and prompts delimit untrusted scenario/transcript data. These are basic safeguards rather than comprehensive prompt-injection validation. An evaluation suite also needs a deliberate way to test adversarial scenarios without confusing caller instructions with test payloads.

Audio/transcripts are saved as plain local files, and both processes log conversation text. There is no retention policy, redaction, or run cleanup. These matter if the prototype moves from fictional patients to real calls or cloud providers. No real patient data is necessary for the proposed evaluation work.

Evidence: [scenario guardrail](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/guardrails.py#L32), [audio persistence](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py#L188), [SUT conversation logging](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/server.py#L118).

## Foundry: readiness and missing work

Assumption: “Foundry” means Microsoft Foundry / Azure AI Foundry, including its Speech capabilities.

**Current support: none.** Neither repository contains Foundry/Azure provider implementations, authentication/configuration, deployment selection, speech clients, or provider integration tests.

There are useful extension points:

| Component | Existing boundary | Work needed |
| --- | --- | --- |
| Caller generation | `CallerPhraseAgent` protocol | Add a Foundry-backed implementation and provider selection |
| Judge | `JudgeAgent` protocol | Add Foundry-backed structured judgment and inject the chosen judge into orchestration |
| Caller TTS | `SpeechSynthesizer` protocol | Add Azure Speech synthesis with a common audio contract |
| SUT STT | `_speech_to_text` method | Extract an STT provider and implement Azure Speech recognition |
| SUT LLM | `_generate_response` method | Extract a model client while keeping session history outside provider resources |
| SUT TTS | `_text_to_speech` method | Extract a TTS provider and implement Azure Speech synthesis |
| Wiring | `run_scenario` constructs Ollama/Piper directly | Introduce a small provider/configuration factory, with local defaults |

Pointing `OLLAMA_HOST` at a Foundry URL will not work: the evaluator posts to `/api/chat` using Ollama-specific request/response fields and lacks cloud authentication. The SUT additionally uses Ollama's model-list and pull APIs.

Microsoft documents separate model and Speech integration paths. The selected model deployment/API, authentication, and structured-output capabilities need explicit handling; Speech needs its own supported configuration. This can remain a small set of provider adapters rather than adopting an agent framework. [Foundry SDK and endpoint overview](https://learn.microsoft.com/en-us/azure/foundry/how-to/develop/sdk-overview), [Speech → model → Speech example](https://learn.microsoft.com/en-us/azure/ai-services/speech-service/openai-speech).

Additional requirements for this second step:

- Configure caller, judge, SUT model, STT, and TTS independently so mixed local/cloud experiments are possible.
- Normalize sample rates/codecs and persist the actual selected voices/languages.
- Keep provider-specific structured-output handling behind the adapters.
- Add bounded retries for transient errors/rate limits, provider timeouts, usage capture, and per-run spending limits.
- Record deployment/model identities, provider settings, token/audio usage, and failures in each run manifest.
- Use fake provider tests for routine development, plus an explicitly enabled, tightly bounded live smoke test.

Foundry STT on the SUT alone would still leave the evaluator unable to judge received audio independently. That evaluator-side transcription is a separate capability.

## Budget-conscious order of work

This ordering is an engineering recommendation based on the code review, not a measured cost estimate. Exact hosted costs depend on the selected models, region, telephony destination, and call volume.

1. **Make local results dependable.** Add unique run directories, full failure reports, incremental transcript capture, explicit termination reasons, stricter judge evidence, and separate wall-clock duration. Fix or restrict SUT concurrency. Add regression tests for the reproduced issues.
2. **Make success measurable.** Add independent transcription of SUT audio, save SUT-recognized caller text, and build a tiny seeded appointment backend if actual booking correctness is in scope. Start with a handful of booking/rescheduling cases and human-check their judgments.
3. **Separate providers and configuration.** Retain Ollama/Piper/Whisper as defaults. Allow one component to change at a time; a stronger judge can be evaluated without moving the whole stack to cloud services.
4. **Build one minimal Twilio smoke path.** Establish call control, μ-law media transport, turn boundaries, playback/hangup handling, and a strict call-duration limit. Prove one short scenario before running a suite. Keep the direct local WebSocket path for inexpensive regression work.
5. **Add Foundry adapters and controlled comparisons.** Add model/TTS/STT adapters separately, record usage, and enforce limits on run count, turns, tokens, audio duration, and call duration. Compare a small fixed suite before expanding.
6. **Expand realism and reporting.** Add actual noise mixing, interruption tests, broader personas/languages, repeated trials, latency summaries, and aggregate trends only after basic outcomes are trustworthy.

Avoid spending the first budget on dashboards, broad scenario generation, or large hosted evaluation batches. The current measurement gaps can make more runs produce more misleading data.

## Verification performed

### Existing tests

Installed the declared runtime/test dependencies into a temporary Python 3.11.17 environment, without changing either repository. Dependencies were resolved from their declared version ranges rather than reproducing the `uv.lock` environments exactly. Key versions included Piper 1.9.2, Ollama 0.6.5, faster-whisper 1.2.1, librosa 0.11.0, websockets 17.4, Pydantic 2.14.4, and pytest 9.2.0.

| Check | Result | What it establishes |
| --- | --- | --- |
| Evaluator `pytest` suite | **19 passed** | Scenario validation, mocked caller/judge/TTS behavior, report writing, malformed responses, timeout handling, and a local WebSocket exchange |
| SUT `pytest` suite | **14 passed** | Configuration, reply parsing/fallbacks, model availability logic, and basic mocked/error cases |
| `docker compose --profile evaluator config --quiet` | **Passed** | Compose configuration parses successfully |
| Git working-tree status | **Clean in both repositories** | Review did not modify implementation files |

The evaluator's two socket-based tests initially hit the execution sandbox's loopback restriction. They passed when rerun with loopback access; this was an environment restriction, not a repository defect. Pytest also emitted a non-fatal warning about the unset asyncio fixture loop scope.

### Additional direct probes

The following behaviors were reproduced against the actual Python classes/functions, with no model requests:

| Probe | Observed result |
| --- | --- |
| Completion check on “Alles klar. Ich prüfe die Verfügbarkeit.” | Returned `True` |
| Judge result `completed` with empty completion evidence | Accepted |
| Same existing bot response supplied three times as misunderstanding evidence | Accepted; count became 3 |
| Simulated non-timeout SUT failure during `run_scenario` | No `evaluation.json` written |
| New SUT connection while shared history contains an earlier conversation | Existing history cleared |

### What remains unverified

- A complete conversation with real Ollama, Piper voices, Whisper weights, and FFmpeg conversion.
- Successful container image builds and a healthy deployed Compose stack.
- Real-time performance, memory use, output intelligibility, and judgment accuracy.
- Any real booking or rescheduling backend outcome.
- Any Twilio call or Foundry request; neither integration exists.

No model weights were downloaded, no telephone calls were placed, and no paid cloud inference was invoked. The evaluator WebSocket test uses a stub server and fake Opus payload with mocked conversion; it does not connect to the companion SUT. Several SUT “protocol” tests only assert properties of constructed dictionaries and never exercise `handle_client`, so passing tests do not establish deployment interoperability or concurrent-session correctness.
