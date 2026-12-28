# Say-Again implementation plan: reliable local MVP

> **Historical snapshot.** This document describes earlier revisions. See the [current guides](README.md) for setup and supported behavior. Raw evidence files are excluded from this checkout.

Updated: 20 December 2026. Status: implemented across the paired evaluator and SUT branches. See the [acceptance report](implementation-acceptance-2026-12-20.md) for exact revisions, tests, repeated real local calls and remaining limitations. The baseline descriptions below remain historical acceptance inputs.

Sources: [repository review](say-again-repository-review.md), [six-run evidence report](say-again-local-run-evidence-2026-12-20.md), and archived recordings and logs. Source revisions remain evaluator `bf50a93` and SUT `81b9ece`.

## Objective and observed baseline

Make repeated local evaluations complete with inspectable evidence and trustworthy task assessments. Keep the current Ollama, Piper, Whisper, and direct WebSocket stack, fictional data, and one active call. Deliver the five focused changes below, followed by one bounded six-case acceptance batch.

The baseline demonstrates that infrastructure already works: all six attempts exchanged real audio, five reached the judge, and three returned validated judgments. It also exposed one clear false positive, one caller-output failure with no application report, and two rejected judge outputs. The first caller request's year was misrecognized in all six attempts. All 26 WAV files decoded and contained non-silent audio.

This milestone assesses **conversational completion against the local mock assistant**. There is no appointment backend, and the live judge still consumes SUT-supplied response text. Independent post-run audio transcription is useful diagnostic evidence, but is not a calibrated measure of audible quality.

| Order | Change | Evidence driving the priority |
| --- | --- | --- |
| 1 | Durable run records and diagnosable model-output failures | Run 04 lost its report; runs 04–06 lack raw invalid model payloads |
| 2 | Judge references and deterministic appointment checks | Run 02 passed with the wrong year/time; runs 05–06 failed quote validation |
| 3 | Caller fidelity, correction behavior, and date/time speech handling | Run 02 dropped “:30”; run 01 accepted an incorrect year; all initial requests had year-recognition errors |
| 4 | Safe single-call SUT and bounded operations | Reproduced review defects; this sequential batch did not exercise concurrency or timeout recovery |
| 5 | Reproducible preparation and an application-owned acceptance batch | Real execution is proven; manual collection must become repeatable tooling |

## Implementation completion

| Step | Delivered | Verification |
| --- | --- | --- |
| 1 | Schema-2 atomic lifecycle reports, stable turn IDs, raw model audits, bounded single repair and stage deadlines | Failure injection, interruption, isolation, partial audio and real child-process cleanup regressions |
| 2 | Bot-only judge references, typed appointment facts, independent date/time checks and separate LLM/effective outcomes | Frozen historical wrong/corrected transcripts, live judge replays, conservative parser regressions |
| 3 | Caller fidelity, spoken German dates/times, Whisper small and grounded follow-up actions | Frozen audio comparison, caller-policy regressions and two complete six-call batches |
| 4 | Single-session reservation and terminable inference worker; history reset after completed calls | Busy/history protection, responsive event loop, disconnect and actual worker timeout tests |
| 5 | Frozen/pinned builds, explicit preparation, serial batch and offline audio-check commands, local runbook | Locked native suites, Docker builds and real local acceptance evidence |

Live runs exposed an additional caller failure: the 7B model repeatedly claimed `15 Uhr` differed from `15:00`. Prompt changes alone did not reliably remove it. Step 3 therefore uses a hybrid caller: a local policy constrains factual correction/confirmation/stop actions for typed appointments; initial requests, unstructured goals and genuine questions retain model-generated speech. Dynamic output constraints are also validated locally. This controls caller fidelity and never forces a judge outcome. Unsupported wording stays unknown and can produce a partial assessment. Intermediate failed and interrupted candidates are retained in the acceptance archive.

All implementation work packages are complete. Human listening and broader calibration of semantic misunderstanding KPIs remain limitations, explicitly documented in the acceptance report; no calibrated audible-quality claim is made.

## 1. Preserve every run and diagnose invalid model output

**Problem:** Run 04 exchanged two audio turns before an invalid caller response aborted it without `evaluation.json`. Runs 05 and 06 produced `evaluation_error` reports whose fallback `partial` status is easy to mistake for a judge assessment. The rejected model payloads were not saved.

**Implementation**

- Treat `--output-dir` as the results root. Allocate a unique timestamp-plus-random-ID child directory before scenario loading or client construction; print its absolute path. Keep each run's report, logs and audio together.
- Introduce one versioned report model/writer for all outcomes and bump `schema_version`. Record run ID, lifecycle status, failure stage/message, termination reason and configuration. Use `null` for task assessment until a valid judgment exists; never substitute `partial` for an unavailable assessment.
- Checkpoint atomically at stage/turn boundaries. Record generated and sent caller turns before awaiting a response. Give turns stable IDs and retain audio references, original caller text, SUT-recognized caller text, and SUT response text separately.
- Finalize the latest progress on ordinary errors, timeout and Ctrl+C, with a nonzero exit code for execution/evaluation failure. An assessed task failure is still a successfully executed evaluation. Invalid scenario input should produce a startup-stage error record when the output directory is writable.
- Save each caller/judge request and raw model response **before parsing/validation**, including prompt version, model identity, token limit, finish reason/truncation information when available, validation error and attempt number. Keep model content in run artifacts; exclude credentials and authorization headers. Mark unavailable provider metadata explicitly.
- Tighten the caller output schema: continuing turns require nonempty speech; a finished turn requires an explicit `done: true`. Reject missing required fields, blank text, and contradictory states. An invalid reply must never silently become `done`.
- Permit at most **one schema-repair request** per caller/judge request within the remaining deadline. Save both attempts and the repair instruction. Never resend audio or restart a whole call as part of this repair. If repair fails, produce a diagnostic final report. Do not increase token limits without evidence of truncation.
- Measure actual conversation elapsed time with a monotonic clock through completion/failure. Save judge time and total process time separately; count only completed exchanges as iterations.
- Persist scenario snapshot, prompt versions, selected model/voice/STT settings, image/model identities where available, generation settings and available repository revisions. Mark unknown SUT settings as unknown.

An unwritable output root must yield a clear stderr message and nonzero exit; it cannot promise a report. An abrupt process kill can leave a `running` checkpoint, which must remain visibly unfinished.

**Primary files:** [runner.py](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/runner.py), [models.py](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py), [cli.py](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/cli.py), [Ollama transport](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/ollama_client.py), and both evaluator agents.

**Acceptance checks**

- Replay run 04's observed conversation, then inject `{utterance: null, done: false}`. The invalid payload and error are preserved. A successful one-time repair continues the same call; a second invalid response ends it with a final report retaining both completed exchanges and four WAV references.
- Replay the judge failures from runs 05–06: the final report uses `evaluation_error` and an unassessed task value if repair fails. Raw rejected outputs remain available. Historical invalid payloads were not captured, so construct explicit invalid fixtures rather than claiming to replay unknown bytes.
- Inject disconnect, TTS error, invalid YAML and timeout before the first reply. Each writable run directory gets an appropriate record; timeout duration reflects the actual wait, even with zero exchanges.
- Run a shorter case after a longer case under the same root. Artifacts remain isolated and earlier files are unchanged.

## 2. Make judge evidence precise and prevent false appointment success

**Problem:** Run 02 was judged completed despite a confirmation of **2007 at 13:00** for a request of **2027 at 13:30**. Quote membership was valid, but the conclusion was wrong. Runs 05–06 also show that asking a small model to reproduce exact quotations is fragile.

**Implementation**

- Change judge output from copied quotations to references to stable transcript turn IDs. Resolve display quotations locally. Reject unknown IDs, caller-only completion evidence and duplicate references to a single misunderstood turn. Identical wording on distinct actual turns may count separately.
- Publish a new judge prompt version and update the response/report contract. Keep categorical results; defer numeric scoring.
- Add an optional typed appointment section to scenarios: doctor, original date/time and requested date/time. Populate both existing appointment examples. It is the evaluator/caller's source of truth; **do not expose the scenario or expected answers to the SUT**. Free-text goals continue to work, with slot checking explicitly marked unavailable where no structured expectations exist.
- For the two supported German appointment scenarios, implement narrowly scoped date/time extraction from cited **bot confirmation turns**. Normalize supported German month/date/time forms into comparable values. An unsupported or ambiguous form is unknown; never fill missing values from scenario expectations or caller statements.
- Store the LLM's assessment separately from deterministic slot-check results and the effective assessment. A contradictory explicit year/date/time must block effective `completed`, even when the LLM claims success. Missing/ambiguous required confirmation details also cannot establish completed appointment success; record the reason and preserve the original judge response.
- Check final confirmation evidence in context: an early wrong year corrected later must not permanently fail a conversation. A caller saying the right date cannot substitute for the bot confirming it. Require a bot confirmation for `completed`.
- Tell the judge to compare the original goal with the final confirmed outcome, and to distinguish misunderstanding from a normal request for genuinely missing information. Apply step 1's bounded repair only to schema/reference defects, not to steer an inconvenient valid assessment into passing.

These checks establish agreement of conversational facts, not execution of a booking operation. Bounded date/time parsing is sufficient here; building a general German language parser is outside scope.

**Primary files:** [scenario models](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/models.py), [scenario loader](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/scenario.py), both scenario YAMLs, [judge agent](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/judge_agent.py), [prompt loader](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/prompts.py), and report assembly.

**Acceptance checks**

- Freeze run 02's transcript as a regression fixture. Even with a mocked LLM assessment of `completed`, the effective outcome cannot be completed; the report identifies wrong year and target time.
- Freeze run 06's corrected transcript as a positive fixture. Its final bot confirmation can satisfy the requested new date/time despite the earlier error. Valid turn references resolve to the original text without requiring the model to copy it.
- Separately test wrong year, wrong minute, missing year, ambiguous time, caller-only evidence, and unknown/duplicate IDs. Test both supported German date/time spellings and conservative rejection of unsupported ones.
- Live-judge replay of the small fixture set produces valid references and no false success on contradictory confirmation details. Preserve first-attempt and repaired outcomes separately.

## 3. Preserve caller intent and fix date/time speech handling

**Problem:** Run 02's caller initially rounded 13:30 to 13:00, run 01 accepted wrong details, and all six initial requests suffered year-recognition errors. Run 06 shows that a short correction can recover the conversation. The recordings do not establish whether the underlying date error belongs to TTS, STT or their interaction.

**Implementation**

- Give the caller the typed appointment facts from step 2. Update its versioned prompt to preserve those facts, challenge incorrect confirmations, and end only after the requested outcome is confirmed. Changes in grammar/persona must not change the appointment.
- Reuse the bounded date/time checks to validate supported explicit appointment facts in generated utterances before synthesis. Distinguish references to the original appointment from the requested replacement; do not reject legitimate old-time references or short corrections for omitting unrelated details. The first request must preserve the requested new date/time. Use at most the one permitted repair for violations, then record `caller_error` rather than sending a knowingly altered request.
- Remove the phrase-based completion shortcut, including `alles klar`. Keep explicit `caller_done`, `turn_limit`, `timeout`, `remote_disconnect` and `error` end reasons. A caller end signal is not proof of success; the separate assessment still applies.
- Reuse the six archived initial caller WAVs as a fixed diagnostic corpus. First inspect/listen to the date/time portions and document the expected spoken facts. Compare speech recognition with the text actually synthesized, **not automatically with the scenario**: run 02's original audio was generated from a caller request of 13:00, which was itself wrong.
- Run a bounded local comparison: six original numeric utterances versus six equivalent German spoken-out date/time versions using the same voice and Whisper `base`. Save original conversational text and actual TTS input as separate fields. If needed, compare just one larger local recognizer on the same twelve clips. This caps the initial comparison at 24 transcriptions; it is not a broad model search.
- Implement the smallest change supported by that comparison: deterministic date/time normalization for TTS and/or a configurable STT model. Preserve semantic values through normalization; never rewrite recognized speech to the scenario's expected answer. Keep original recordings and baseline results unchanged.
- Retain an opt-in post-run WAV check/transcription command, adapted from the evidence tooling, with duration/signal measurements and explicitly named recognizer configuration. Do not treat agreement with the same Whisper model as independent ground truth or human listening.

**Primary files:** [caller agent](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/agents/caller_agent.py), caller prompt, [speech synthesis](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/sayagain/speech.py), [SUT transcription](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py), scenario/report models, and focused audio diagnostic tooling.

**Acceptance checks**

- A generated first request that changes 13:30 to 13:00 is rejected before audio transmission. Valid references to the old 10:00 appointment remain allowed.
- In a scripted conversation containing run 01's wrong-year confirmation, the caller corrects the year or continues; it does not mark the wrong appointment complete. Run 06's short correction remains a valid turn.
- “Alles klar. Ich prüfe die Verfügbarkeit.” does not invoke a local completion shortcut. Reaching the turn cap records `turn_limit` rather than implying task success.
- Date/time normalization preserves canonical values and logs both text forms. The chosen speech configuration preserves the tested year and target-time facts in all six candidate initial requests under the diagnostic check, with listening notes for the critical details. If it does not, retain the failure evidence and investigate; do not declare the problem fixed or silently inject expected facts into STT.

## 4. Keep single-call execution safe and waits bounded

**Problem:** The review reproduced shared-history resets on new connections and identified blocking inference/unbounded subprocess waits. The real batch was sequential and had no timeout or out-of-memory event; it does not validate these failure paths.

**Implementation**

- Explicitly support one active evaluator connection. Acquire the reservation before touching history; reject a second connection with a documented busy response without clearing/appending active state.
- Keep model resources loaded between sequential calls. Reset conversation history only for an accepted new session after earlier processing has finished.
- Move blocking `process_audio` off the WebSocket event loop while keeping inference serialized. If the client disconnects mid-inference, retain the reservation until the worker finishes. Mark a stuck worker unavailable and require recovery before accepting another call.
- Add FFmpeg subprocess timeouts, finite model-request deadlines aligned with remaining budget, and WebSocket open/response/close limits. Record the stage that exceeded its limit and bound shutdown grace.
- Do not equate cancelling a thread's await with stopping inference. If bounded cleanup cannot be achieved in-process, isolate that operation in a terminable subprocess. Keep draining work visible; never allow it to overlap a fresh session's mutable state.

**Primary files:** [SUT server](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/server.py), [SUT pipeline](https://github.com/emilian-m/say-again-sut-mvp/blob/81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed/sayagain_ws_sut/audio_pipeline.py), both audio codec modules and evaluator Ollama transport.

**Acceptance checks**

- Call B is rejected while A has history; A's history survives. Call C starts empty after A finishes.
- A deliberately slow fake pipeline leaves the event loop responsive to the busy check. Disconnecting A does not admit a new call while A's worker is still running.
- Hung FFmpeg and slow model responses produce bounded stage-specific failures and step 1's final reports. Verify subprocess cleanup rather than only testing an async sleep timeout.

## 5. Turn the proven baseline into reproducible acceptance tooling

**What is already proven:** Both application images built, real audio flowed in all six attempts, and three attempts completed the judge path. No new transport, native Ollama installation, or mandatory memory increase is needed to reproduce this baseline.

**Implementation**

- Keep the existing Compose topology. Make builds use a frozen dependency workflow from each repository's `uv.lock`, failing on stale locks. Pin chosen runtime versions and record resolved image/model/voice identities.
- Add a bounded preparation command for FFmpeg/libopus, model availability, voice loading and output writability. Download/cache and warm models explicitly before measured runs. Readiness polling must use cached state rather than generate responses repeatedly; clear any warmup conversation history.
- Add a small opt-in serial batch command for the two scenarios with configurable repeat count, finite budgets, unique run directories, progress and an aggregate summary. Preserve every attempt and count first-attempt validity, schema repairs, final validity, task outcomes and deterministic contradictions separately. Do not retry whole failed calls to improve the apparent success rate.
- Capture application-owned artifacts directly, replacing the temporary external collector's need to reconstruct missing transcripts. Keep fast regression tests offline; real-model execution is an explicit integration check.
- Update the local runbook and wire documented configuration overrides, including caller voice, through Compose. Include prepare/start/batch/inspect/stop commands and worker recovery.

The measured Mac is an M4 Pro with 48 GiB RAM. The six-run baseline worked with Docker's existing approximately **7.75 GiB** allocation, with no observed memory failures. Keep that as the tested starting point. Increase resources or consider native Ollama only if measured pressure/performance requires it; the prior suggested 12–16 GiB allocation is no longer a prerequisite. This small batch does not establish capacity for larger models or parallel calls.

**Primary files:** [Compose](https://github.com/emilian-m/say-again-mvp/blob/bf50a937fd295c623137af78baf5190a11cd984c/docker-compose.yml), both Dockerfiles/READMEs, evaluator CLI, and preparation/batch/audio-check tooling.

**Final acceptance gate**

1. Pass both repositories' existing suites and the targeted regressions above. Preserve archived baseline evidence unchanged.
2. Replay the frozen wrong-confirmation and corrected-confirmation fixtures. Obtain no effective false positive on wrong date/time and a valid assessment on the corrected case.
3. Run **six new sequential evaluations**, three per existing scenario in the original alternating order. Use the existing Qwen model initially, the selected tested speech configuration, finite budgets, and versioned prompts. Record every configuration change from the baseline.
4. Require six isolated final reports with all observed turns/audio references retained, and six valid final judgments within the bounded repair/deadline policy. A legitimately failed task is acceptable; invalid model output without a usable final assessment blocks milestone sign-off. Report first-pass failures even when repaired.
5. Require no completed task contradicted by the explicit bot-confirmed date/time. Inspect at least one real caller correction and matching final bot confirmation; include an additional bounded scripted case if natural generation does not exercise correction. Check the key speech details against saved audio and disclose remaining ASR/text limitations.
6. Save a before/after evidence note beside this plan: run IDs, raw artifacts, model/prompt/speech settings, repair counts, outcome differences, wall times and residual failures. Do not keep rerunning until a favorable six-call sample appears.

## Delivery boundary

Use one reviewable change per numbered item. Item 1 establishes the shared report/turn-ID contract; item 2 adds appointment facts and checks; item 3 reuses those for caller/speech fixes. Item 4 preserves single-call safety, and item 5 is the final integration gate. Source work belongs in the two Say-Again repositories.

This revision adds caller schema handling, raw invalid-output capture, bounded repair, caller fidelity, deterministic date/time checks, and a small speech diagnosis to the original plan. It replaces the unverified-runtime assumption with the measured baseline and removes a mandatory Docker memory increase. Observed correctness failures now precede the concurrency safeguards that remain untested in real calls.

Defer Twilio, Foundry, live evaluator-side STT, a real appointment backend, numeric scoring, noise injection, streaming/barge-in, parallel calls, dashboards and large evaluation suites. Keep the small offline audio check in scope because it directly supports diagnosis of the observed date errors. Passing this milestone establishes an inspectable local conversational evaluation loop, not real appointment execution or calibrated voice quality.
