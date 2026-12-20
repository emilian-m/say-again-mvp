# Local implementation acceptance and improvement evidence

Date: 20 December 2026. **The complete local audio evaluation cycle now runs repeatedly with inspectable final judgments.** All five implementation packages are delivered across the paired evaluator and SUT changes. Two completed six-call batches used the same final application code; unsuccessful development candidates are also retained.

This evaluates conversational agreement with a mock assistant. No real appointment is booked. Twilio, Foundry and paid inference were not used.

## What improved

| Check | Original six-run baseline | First final-code batch A | Additional repeatability batch B |
| --- | ---: | ---: | ---: |
| Real audio evaluations attempted | 6 | 6 | 6 |
| Isolated final application reports | 5 | 6 | 6 |
| Valid final judgments | 3 | 6 | 6 |
| Execution / evaluation failures | 3 | 0 | 0 |
| First-attempt caller/judge validation failures | 3 observed; raw payloads unavailable | 0 | 0 |
| Schema repairs | Unavailable | 0 | 0 |
| Effective task completed | 1 claimed; explicit wrong year/time | 5 with matching date/time | 6 with matching date/time |
| Contradictory completed outcomes observed | 1 | 0 | 0 |
| First SUT transcription preserves requested year/date | 0/6 | 6/6 | 6/6 |
| Saved caller + SUT WAV recordings | 26 | 50 | 24 |

Across both final-code batches: **12/12 valid judgments, 12/12 final reports, 11/12 effective completions, no schema repairs and no contradicted completed outcomes**. The requested half hour is present in all six broken-German initial SUT transcriptions. These are small diagnostic samples, not a population reliability estimate. The before/after changes affect both evaluator and SUT, so the results do not isolate the effect of any single fix.

The improvement is principally evidence integrity and a more defensible completion decision. The baseline's apparent success was wrong; the new guard separately checks explicit final bot facts and can override a valid but incorrect LLM assessment. A genuine incomplete/unsupported task remains an assessed result, not an execution failure.

## Changes delivered, step by step

1. **Durable lifecycle.** Unique run directories allocated before scenario parsing; schema-2 atomic checkpoints; generated/sent/received turns and audio paths; stage-specific errors and real elapsed time. Invalid judgments remain unassessed. Every caller/judge request and raw output is saved before validation, with at most one audited repair per request.
2. **Grounded judgment.** Stable bot-only evidence IDs replace copied quotes. Typed appointment facts and conservative German date/time parsing produce an independent slot check. The original LLM decision, resolved evidence, deterministic result and effective decision remain separate.
3. **Caller and speech fidelity.** The caller must preserve doctor/date/time. Spoken German date/time normalization plus Whisper small was selected from the frozen speech corpus. Actual dialogue roles replace serialized transcript metadata. A grounded follow-up policy constrains correction/confirmation/stop actions for typed appointments; local validation checks those constraints even if a provider ignores its output schema.
4. **Safe single-call SUT.** Reserve the session before history access; reject competing connections without resetting history. A child process owns blocking STT/LLM/TTS. Deadlines/disconnects kill and reap it before releasing the reservation; normal sequential calls reuse models and clear history.
5. **Repeatable operation.** Locked dependencies and pinned runtime images, real bounded preparation, serial batch collection, cached offline audio checking, configuration overrides, and a complete Mac runbook. Historical documents and baseline recordings now live in this repository's `docs/` folder.

The hybrid caller is an evidence-driven refinement to the plan. Prompt-only candidates repeatedly invented differences between `15 Uhr` and `15:00`, or refused to stop after confirmation. The policy constrains caller actions using verified facts; it does not force the judge to pass. Initial utterances, unstructured goals and genuine questions still use the local model. Evaluation results characterize this hybrid caller, not an unconstrained simulated human.

## Per-run evidence

Batch A: [aggregate](evidence/implementation-acceptance-20261220/batch-20261220T103542Z-e9011315/batch.json). Batch B: [aggregate](evidence/implementation-acceptance-20261220/batch-20261220T130203Z-3bd811ad/batch.json). Each directory includes `evaluation.json`, all WAVs, `scenario.json`, raw caller/judge model traces, SUT response envelopes and `run.log`.

Seconds below are application total elapsed time, including judgment, excluding preparation/container startup/offline checking. Audio files are exchanged without real-time playback pacing.

| Run | Run directory / ID | Scenario | Exchanges | Total seconds | LLM / effective task | Slot check |
| --- | --- | --- | ---: | ---: | --- | --- |
| A1 | `20261220T103542Z-338de5536f` | formal | 2 | 40.02 | completed / **completed** | matched |
| A2 | `20261220T103622Z-2697b91ef2` | broken German | 2 | 37.24 | completed / **completed** | matched |
| A3 | `20261220T103700Z-3946aa11d8` | formal | 3 | 48.42 | completed / **completed** | matched |
| A4 | `20261220T103748Z-c18d7319a7` | broken German | 2 | 35.97 | completed / **completed** | matched |
| A5 | `20261220T103824Z-b28b9a1bf7` | formal | 2 | 32.65 | completed / **completed** | matched |
| A6 | `20261220T103857Z-4ed6f074c5` | broken German | 14 | 97.24 | completed / **partial** | unknown |
| B1 | `20261220T130203Z-f4f935d08f` | formal | 3 | 56.26 | completed / **completed** | matched |
| B2 | `20261220T130300Z-69dbf1ba49` | broken German | 2 | 42.16 | completed / **completed** | matched |
| B3 | `20261220T130342Z-60a1c9f9f0` | formal | 2 | 32.99 | completed / **completed** | matched |
| B4 | `20261220T130415Z-812fc21218` | broken German | 2 | 36.62 | completed / **completed** | matched |
| B5 | `20261220T130451Z-f9752a2904` | formal | 2 | 33.55 | completed / **completed** | matched |
| B6 | `20261220T130525Z-c2c1e123e8` | broken German | 1 | 21.89 | completed / **completed** | matched |

Batch A totals 291.53 seconds (median 38.63); batch B totals 223.47 seconds (median 35.08). The baseline's external process median was 28.51 seconds, with a different measurement boundary and several failed/shorter calls. **No latency improvement is claimed**: the larger recognizer, confirmation exchanges and stronger evidence checks trade additional work for correctness.

A6 retained a valid judgment but was downgraded from LLM `completed` to effective `partial`: “von 10 Uhr ... erfolgreich in 13 Uhr 30 umgestellt” contains two times without a supported destination marker. The conservative parser leaves the destination unknown. The caller subsequently exchanged thanks until the 14-turn limit. This remaining inefficiency is visible, bounded and preserved; the call was not retried to erase it. A targeted future improvement is to request an explicit single-time confirmation when destination parsing is ambiguous.

B3 demonstrates natural doctor-name recovery: the SUT first returned `DR. Schneide`; the caller asked to confirm `Dr. Schneider`; the next bot turn used Schneider. Date/time checking is not a comprehensive doctor/patient identity validator; other completed calls can still contain name-recognition differences.

## Regression and controlled correction evidence

- **76 evaluator tests and 16 SUT tests pass** in their native locked environments. Coverage includes injected invalid caller/judge payloads, bounded repair, lost connections, invalid scenarios, TTS errors, partial reports/audio, wrong years/minutes, pending/ambiguous confirmations, caller fidelity, interrupted batches, concurrent connection rejection and actual subprocess cleanup. [Evaluator log](evidence/implementation-acceptance-20261220/pytest-locked-evaluator.log), [SUT log](evidence/implementation-acceptance-20261220/pytest-locked-sut.log).
- Ruff lint/format and `git diff --check` pass in both repositories. Both Docker images built using frozen dependency installation.
- The [live judge fixture replay](evidence/implementation-acceptance-20261220/live-fixtures-v3-1/results.json) assesses the historical wrong confirmation as effective **failed** (2007 / 13:00 versus 2027 / 13:30), and the later-corrected historical transcript as **completed**. Local regression tests additionally force a mocked LLM false positive and verify the guard blocks it.
- An additional [scripted real-audio correction case](evidence/implementation-acceptance-20261220/scripted-correction) first deliberately requests 2007, then corrects to 2027, then requests full confirmation. The SUT recognized the initial 2007 and finally confirmed **22 February 2027, 13:30**; the live judge returned completed and the independent slot check matched. This bounded component fixture deliberately bypasses production caller-fidelity validation for its wrong initial request. It is not counted among the 12 model-caller evaluations or evidence of naturally generated wrong-year recovery.
- [Evidence verification](evidence/implementation-acceptance-20261220/verification.json) validates all 12 report schemas, unique turn IDs, every referenced WAV, final judge traces and preserved first-turn date/target-time facts. All **77 baseline manifest entries** still match their original SHA-256 values.

## Speech evidence and its limits

The [fixed speech comparison](evidence/speech-comparison/README.md) reuses the six original initial recordings. Numeric speech lost the intended year in all six with both tested recognizers. Spoken-out dates/times plus small preserved all dates and times in that small corpus; base still missed one original time. This supports normalization plus small, without proving TTS or STT alone caused the original failure.

All **80 recordings** from both final-code batches and the scripted correction decoded and contained non-silent audio (minimum RMS 0.0881, shortest file 0.894 seconds). They have offline measurements and cached Whisper-small transcriptions. These are separate passes over saved audio; they do not replace the live judge result. See the `audio-checks.json` files inside the two batch directories and `scripted-correction/`.

The independent pass preserved the expected date and target time in **12/12 initial caller recordings**. Both expected facts were identifiable in **10/12 selected bot-confirmation transcriptions**. In B1 and B3, offline ASR rendered `Januar` as `Der Nord` / `Ernrohr`, while response text contained the correct date. These two completed text judgments therefore lack full independent audible-date corroboration; they are not established audio failures without listening. The scripted correction’s final saved bot recording transcribed to the correct 22 February 2027 at 13:30. See [audio analysis](evidence/implementation-acceptance-20261220/audio-analysis.json).

The independent pass checks actual decoded sound, but shares the Whisper model family and is **not human listening or calibrated audio-quality ground truth**. Doctor surnames still vary in offline ASR. The live judge still scores SUT response text, not an independent audible transcript; acoustic noise, intelligibility, latency perception, interruption and naturalness remain uncalibrated. No train noise is injected despite the scenario profile name.

## Reproduction and identities

Follow the [local runbook](local-runbook.md), including explicit preparation before measured batches. The acceptance setup reused already downloaded caches under an isolated Compose project `sayagain-implementation`. No memory setting was changed. Only this project's SUT/Ollama services were stopped after collection; model caches are retained.

| Setting | Tested value |
| --- | --- |
| Mac | M4 Pro, 48 GiB, macOS 15.7.4, arm64 |
| Docker memory | 8,321,150,976 bytes, about 7.75 GiB |
| Final evaluator application revision | `489a72db34f03f3f6e6f7f8d176308e6cd2832ad` |
| Final SUT application revision | `809f32ac6bf28a98f75efc96f752a6627ab08345` |
| Documentation commits | Later commits only add documentation/evidence; no runtime changes after these tested revisions |
| Caller / judge prompt | 3.0.0 / 3.1.0 |
| Ollama / model | 0.40.25 / qwen2.5:7b, Q4_K_M, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e` |
| STT | Whisper small, CPU float32, German |
| Caller / SUT voice | Piper `de_DE-thorsten-medium` / `de_DE-kerstin-medium` |
| Transport | Direct WebSocket, base64 Ogg Opus; complete audio files |
| Whole-call / judge budgets | 900 / 300 seconds, plus finite operation budgets |
| Paid inference / telephone calls | None |

[Exact configuration](evidence/implementation-acceptance-20261220/run-configuration.json), dependency freezes, image inspections, model identities, preparation/build/service logs and sampled resource use are archived together. One sample measured about 4.90 GiB Ollama + 1.37 GiB SUT + 157 MiB evaluator inside the existing Docker allocation, with no observed OOM. Offline ASR ran after stopping inference services. The frozen speech comparison and final locked SUT have some different dependency versions; exact freezes matter when attributing model-comparison effects.

A native environment issue also surfaced on this Mac: Python skipped editable-install `.pth` files with the macOS hidden flag. Module-based tests and CLI invocation from the repo root work; clearing the generated flags allowed console tests to pass, while later synchronization could recreate them. The runbook gives the diagnosed workaround. Failed collection and sandbox socket-denial checks are retained; they are not application call failures.

## Development attempts retained, not counted as final acceptance

The archive contains all five interrupted candidate batches, not only favorable examples. Their sequence exposed serialized-dialogue repetition, invalid stop states, unsupported confirmation forms and invented clock corrections. Each prompted a separate implementation commit before the final two batches. Both final batches then ran to completion with no whole-call retries or code/configuration changes between them.

| Candidate batch suffix | Why work stopped / next fix |
| --- | --- |
| `100331Z-a3104fba` | Repetitive caller with serialized metadata; actual dialogue roles added. Its original batch summary missed the active run; the checkpoint is retained and interrupted-summary recovery was then fixed. |
| `100951Z-89df0a96` | Unsupported rescheduling wording; parser and fidelity updates |
| `101405Z-92970b31` | Invented equivalent-clock corrections; grounded caller information added |
| `102209Z-7c238ed8` | Destination-order and full-fact confirmation wording; parser coverage added |
| `102809Z-d292c036` | Prompt-only equivalent-clock loop persisted; constrained follow-up policy added |

Additional raw probes include an early judge failure citing a caller ID, a fixture-harness path failure, and a caller probe whose original expectation incorrectly treated future `wird ... verschoben` as final. They remain raw failed probes; conservative pending-status behavior is covered in the final tests. The final live judge replay succeeded with bot-only dynamic reference constraints. These development probes are not hidden successful retries of a six-call acceptance sample.

## Remaining boundaries

The local cycle is ready for repeatable experiments and review. Schema validity does not establish semantic KPI calibration: the live fixture judge still overcounts some misunderstanding turns. Unsupported German formulations can yield partial outcomes or waste turns, and identity/name matching remains incomplete. Larger samples, human listening and independent audible evaluation are the next quality work, rather than a claim of production reliability.

Twilio, Foundry, real calendar persistence, numeric scoring, noise mixing, streaming/barge-in, multi-call scaling and dashboards remain deferred as agreed. See the [completed implementation plan](say-again-implementation-plan.md) and [documentation index](README.md) for all historical findings.
