# Say-Again: evidence from six real local evaluations

Run date: 20 December 2026, **10:17:43–10:20:28 Europe/Berlin**. This report records actual executions, including failures. No application source changes or implementation-plan items were applied.

## Result

**The complete local voice evaluation cycle works. Its judgments are not yet dependable.** Real caller generation, Piper synthesis, Opus conversion, WebSocket exchange, Whisper transcription, SUT generation and synthesis, and the final LLM judge were exercised without mocks.

| Observation | Result |
| --- | --- |
| Evaluation attempts | 6: three clear/formal and three broken-German scenarios, alternating |
| Attempts that exchanged real audio with the SUT | 6/6 |
| Completed caller–SUT exchanges | 13 |
| Attempts that reached the judge | 5/6 |
| Attempts with a validated final judgment and exit code 0 | 3/6 |
| Valid judge outcomes | 2 `failed`, 1 `completed` |
| Clearly incorrect `completed` outcome | 1: run 02 confirmed the wrong year and time |
| Caller-output failures before judgment | 1: run 04 |
| Judge-evidence validation failures | 2: runs 05 and 06 |
| Application evaluation JSON files | 5; run 04 did not write one |
| Preserved WAV files | 26; all decoded and contained non-silent audio |
| Timeouts / out-of-memory failures observed | None |

The `completed` label above is the judge's task assessment. The report's top-level `status: completed` merely means the evaluation process finished. The two `evaluation_error` reports contain a fallback `task_completion_status: partial`; this is **not a valid judge assessment** and is excluded from the outcome counts.

[Raw evidence and recordings](evidence/local-batch-20261220-101743), [machine-readable batch results](evidence/local-batch-20261220-101743/batch-results.json), [run configuration](evidence/local-batch-20261220-101743/run-info.json), [audio measurements and offline transcriptions](evidence/local-batch-20261220-101743/audio-checks.json).

## Conditions and reproducibility

| Component | Configuration used |
| --- | --- |
| Machine | Apple M4 Pro, 48 GiB physical memory, macOS 15.7.4, arm64 |
| Docker | Existing allocation of 8,321,150,976 bytes, approximately 7.75 GiB; allocation was not changed |
| Topology | Existing Docker Compose evaluator + SUT + shared Ollama; Linux ARM64 images |
| Ollama runtime | 0.40.25 |
| Caller, SUT, judge model | `qwen2.5:7b`, model ID `845dbda0ea48`, Q4_K_M |
| Caller TTS | Piper 1.9.2, `de_DE-thorsten-medium` |
| SUT STT | faster-whisper 1.2.1, Whisper `base`, CPU; runtime fell back to float32 |
| SUT TTS | Piper 1.9.2, `de_DE-kerstin-medium` |
| Caller / judge prompt versions | 1.0.0 / 2.0.0 |
| Audio transport | Existing base64 Ogg Opus WebSocket protocol |
| Call / judge timeout | 900 / 300 seconds |
| Independent outer watchdog | 1,500 seconds per attempt; never triggered |
| Repositories | Evaluator `bf50a937fd295c623137af78baf5190a11cd984c`; SUT `81b9ecef8ed480a90b57aa5e0e37e0a68a1ed3ed` |

Both images were built successfully from the existing Dockerfiles. Their dependency versions were resolved by `pip install .`, as the current Dockerfiles specify; the repository lockfiles were not used. Exact dependency lists and image identities are preserved in the evidence directory.

Model downloads and a Whisper/Piper/FFmpeg preparation check happened before the measured evaluations. The first caller request still included Qwen's initial model load. Requests used the application's existing generation settings; no experimental seed controls were added. There was one attempt per planned case and no selective retry of failures.

Calls ran sequentially against the existing SUT. This avoids overlapping active conversations but does not fix or test its known shared-history concurrency defect.

The broken-German example has a `heavy_train` profile, but **no train noise was mixed into the audio**. This batch tests two existing prompt configurations, not real acoustic noise robustness.

All inference ran locally. Downloads used public model/package services; no Twilio calls, Foundry requests, or paid cloud inference were made. Source working trees remained clean. Project services were stopped after collection; built images, model-cache volumes and evidence were retained.

## Per-run outcomes

Process wall time includes container startup, the call, and judgment or failure. Application call time is the existing transcript-based KPI and excludes judgment; it is not a telephone latency measure.

| Run | Scenario | Process wall time | Exchanges | Application call time | Judge/result | Artifact review |
| --- | --- | ---: | ---: | ---: | --- | --- |
| 01 | Clear/formal | 40.03 s | 2 | 26.56 s | `failed`, exit 0 | Wrong year confirmed; failure assessment supported |
| 02 | Broken German | 26.64 s | 3 | 19.24 s | `completed`, exit 0 | False positive: wrong year and wrong target time |
| 03 | Clear/formal | 32.30 s | 2 | 15.69 s | `failed`, exit 0 | Wrong year and confused appointment details; failure assessment supported |
| 04 | Broken German | 18.59 s | 2, from logs | No application report | Caller validation error, exit 1 | No final confirmation or judgment; progress recoverable from logs/audio only |
| 05 | Clear/formal | 16.85 s | 1 | 8.32 s | `evaluation_error`, exit 1 | Wrong year confirmed; judge quote rejected |
| 06 | Broken German | 30.39 s | 3 | 19.39 s | `evaluation_error`, exit 1 | Caller corrected year; final text matches requested new date/time; judgment unusable |

Total process wall time across attempts: **164.79 seconds**. Median: **28.51 seconds**. These measurements exclude image builds, model downloads, preparation, evidence collection and later audio analysis. Audio is exchanged as complete files without real-time playback pacing, so these numbers do not predict telephone call duration.

Three repeats per scenario are a diagnostic sample, not a statistically meaningful estimate of reliability or a fair ranking of personas.

## Evidence and interpretation

### 1. Date recognition failed on the first request in all six attempts

Every initial caller text specified **2027**. The SUT's recognized text contained **2007** or a malformed rendering such as “2007 und 20.” This occurred with both scenario styles and without injected noise.

Run 01:

- Intended caller text: “Ich möchte meinen Termin bei Dr. Schneider am 15. Januar 2027 von 09:30 Uhr verschieben auf 15:00 Uhr.”
- SUT transcription: “Ich möchte mein Termin bei DR. Schneide am 15. Januar 2007 und 20 von 9.30 Uhr verschieben auf 15.00 Uhr.”
- SUT reply: “Ihr Termin bei DR. Schneide am 15. Januar 2007 von 9:30 Uhr wird auf 15:00 Uhr verschoben.”

[Original caller recording](evidence/local-batch-20261220-101743/01-clear-formal/turn00_caller.wav), [SUT transcription log](evidence/local-batch-20261220-101743/01-clear-formal/sut.log), [evaluation](evidence/local-batch-20261220-101743/01-clear-formal/evaluation.json).

Offline transcription of the original caller WAV reproduced the year error. The problem therefore occurs without needing the Opus/WebSocket transport to explain it. This does **not** isolate whether number pronunciation/normalization, the voice, recognition, or their interaction is responsible. Human listening and a small date-format/recognizer comparison are needed before attributing the cause solely to Whisper.

### 2. A wrong appointment was judged completed

Run 02's scenario asks to move **22 February 2027 at 10:00 to 13:30**.

The generated caller initially requested **13 Uhr**, dropping the half hour. A later turn supplied **13:30**, but the SUT confirmed:

> Der Termin bei Frau R. Wagner am 22. Februar 2007 von 13:00 Uhr wurde erfolgreich umgestellt.

The judge returned `task_completion_status: completed` and `misunderstood_phrase_count: 0`. Its evidence included a caller statement about the correct time alongside the bot's incorrect confirmation. Both quotations exist in the transcript, so the current evidence-membership validation accepted them.

Offline transcription of the saved SUT recording also returned **2007** and **13:00**. Thus, the contradiction is present in the report text and supported by a separate pass over the recorded speech.

[Scenario snapshot](evidence/local-batch-20261220-101743/scenarios/de_train_broken_german.yaml), [evaluation and accepted evidence](evidence/local-batch-20261220-101743/02-broken-german/evaluation.json), [wrong confirmation audio](evidence/local-batch-20261220-101743/02-broken-german/turn01_sut.wav).

This is a demonstrated false positive. The single accepted `completed` result in this batch must not be presented as a successful appointment task.

### 3. Caller-model failure lost the application's report

Run 04 exchanged two pairs of audio turns, including a request to repeat and a request to confirm the new time. The caller then failed validation:

> A continuing caller turn must include an utterance.

The CLI exited with code 1. Four WAV files exist, but **`evaluation.json` was never written**. The external batch collector retained the process result, evaluator log, SUT log and reconstructed turns; these are collector evidence, not an application-generated evaluation.

The raw invalid model response was not logged, so this evidence cannot establish whether the cause was truncation, a schema misunderstanding or another generation failure.

[Failure log](evidence/local-batch-20261220-101743/04-broken-german/evaluator.log), [execution result](evidence/local-batch-20261220-101743/04-broken-german/execution-result.json), [turns recovered from logs](evidence/local-batch-20261220-101743/04-broken-german/observed-turns.json).

This reproduces the review's missing-report finding in an actual model-driven call.

### 4. Two judge outputs failed evidence validation

Run 05 stopped with:

> Task-completion evidence must quote the transcript.

Run 06 stopped with:

> Misunderstood responses must exactly match SUT transcript turns.

The application correctly rejected these outputs and wrote partial `evaluation_error` reports. Both calls reached the judge, but neither produced a usable task judgment. The application did not preserve the raw rejected judge payloads, limiting diagnosis of the mismatch.

[Run 05 log](evidence/local-batch-20261220-101743/05-clear-formal/evaluator.log), [run 05 partial report](evidence/local-batch-20261220-101743/05-clear-formal/evaluation.json), [run 06 log](evidence/local-batch-20261220-101743/06-broken-german/evaluator.log), [run 06 partial report](evidence/local-batch-20261220-101743/06-broken-german/evaluation.json).

Stable turn references would make evidence easier for the model to return and for the application to validate. Retain the validation rather than accepting fabricated or approximate evidence silently.

### 5. The last call demonstrated recovery, even though its judgment failed

Run 06 initially confirmed 2007. The caller then said:

> Ich meine 22. Februar 2027.

The SUT changed its reply to:

> Ihr Termin bei Dr. Wagner am 22. Februar 2027 um 13:30 Uhr ist eingetragen.

The caller confirmed the corrected details, and the SUT repeated them. Offline transcription of the last SUT WAV retained **22 February 2027 at 13:30**. This is evidence that the conversation can recover to the requested new date/time. It is not a validated judge result, and there is no appointment backend to verify actual rescheduling.

[Conversation](evidence/local-batch-20261220-101743/06-broken-german/observed-turns.json), [correction audio](evidence/local-batch-20261220-101743/06-broken-german/turn01_caller.wav), [final confirmation audio](evidence/local-batch-20261220-101743/06-broken-german/turn02_sut.wav).

Other caller behavior was less helpful: run 01 treated wrong details as correct, and run 02 initially altered the requested time. Caller fidelity needs testing alongside SUT quality.

## Audio checks and their limits

All **26 WAVs** decoded as mono, 16-bit PCM. Caller files were 22,050 Hz and saved SUT files were 16,000 Hz. Together they contain approximately **190.15 seconds** of audio and occupy **7.27 MB**. Individual durations ranged from 1.18 to 10.16 seconds; all had nonzero signal, with normalized RMS values between 0.089 and 0.204.

Every file was transcribed offline with cached Whisper `base`, CPU float32, using the audio rather than the SUT's text field. Measurements and recognized text are saved in `audio-checks.json`. This was a post-run diagnostic; the live caller and judge still used SUT-supplied response text.

The offline check used the **same recognition model family/configuration** as the SUT, so errors can be correlated. No human listening review or calibrated perceptual quality measurement was performed. Decodability and non-silence do not establish intelligibility, and a transcription disagreement alone does not establish a TTS defect.

A resource sample during the first call showed Ollama at about **4.82 GiB** and the SUT at **829 MiB**. This was one observation, not peak memory. This particular six-call batch worked with the existing Docker allocation; it does not establish capacity for larger models or concurrent calls.

## Immediate priorities supported by these runs

1. **Preserve every failed run and its diagnostic output.** Run 04 lost the application report; runs 04–06 lack raw invalid model payloads. Implement isolated runs and incremental reporting first, including unassessed task status for judge errors.
2. **Make judgment evidence precise.** Use turn IDs, require a bot confirmation for completion, and add wrong-year/wrong-time fixtures. The existing quote-membership checks did not prevent run 02's false positive.
3. **Test caller fidelity and correction behavior.** Detect missing/altered requested appointment details and ensure the caller challenges incorrect confirmations. Run 02 dropped “:30”; run 01 accepted an incorrect year, while run 06 corrected it.
4. **Investigate date/time speech handling with a small local A/B test.** Compare numeric versus spoken-out dates/times and, if needed, a larger recognizer against these saved clips. Keep the original recordings as a fixed diagnostic set before generating a much larger batch.

The [implementation plan](say-again-implementation-plan.md) remains the starting point. Its real-stack verification gap now has evidence; its failure-reporting and judge-validation work is supported by observed failures. Its concurrency and timeout fixes remain important but were not exercised by this sequential, short-call batch. Twilio and Foundry are unnecessary for reproducing the current problems.

## Evidence contents and rerunning

Each numbered run directory contains its invocation, evaluator/SUT logs, independently collected execution result, observed turns reconstructed from logs, WAVs, and an application `evaluation.json` where one was produced. The batch root includes scenario snapshots, model/runtime identities, exact dependencies, images, measurements, and SHA-256 checksums. Historical collection scripts are preserved under `tooling`; they use this session's paths and are evidence of the procedure, not a general launcher.

The archived evidence is a copy of the original results under `/Users/stefanrossmeier/repos/emil/results/20261220-101402-full-cycle`. Paths recorded inside historical invocations refer to that original location.

To run another individual case with the retained images/caches:

```bash
cd /Users/stefanrossmeier/repos/emil/say-again-mvp

docker compose up -d --wait --wait-timeout 120 sut

OUTPUT_DIR="/Users/stefanrossmeier/repos/emil/results/$(date +%Y%m%d-%H%M%S)-manual" \
CALL_TIMEOUT_SECONDS=900 JUDGE_TIMEOUT_SECONDS=300 \
  docker compose --profile evaluator run --rm --no-deps evaluator \
  scenarios/de_clear_formal.yaml \
  --sut-endpoint ws://sut:8765 --output-dir /output

docker compose stop sut ollama
```

Substitute `scenarios/de_train_broken_german.yaml` for the other case. Keep a fresh output directory for each invocation until run isolation is implemented. An unsuccessful task or a rejected judgment must remain in the evidence rather than being retried away.
