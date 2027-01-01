<img src="assets/branding/say-again-logo.png" alt="Say-again" width="360" />

# Say-again

Say-again tests voice assistants by having an AI caller speak to them and recording what happened. It grew out of a failed attempt to make a doctor's appointment. A receptionist can sound convincing while confirming the wrong day or asking the caller to repeat information. Say-again lets you listen to the exchange, inspect the evidence and see how the evaluator reached its verdict.

This repository contains the caller, evaluator, replay player and dashboard. The [companion receptionist](https://github.com/emilian-m/say-again-sut-mvp) is the **system under test (SUT)**. Both run locally with fictional scenarios.

## Explore the interactive demo

### [▶ Try the live demo](https://emilian-m.github.io/say-again-mvp/)

Explore four recorded conversations between an AI caller
and an AI receptionist. Listen to their interactions,
inspect the evaluation results and discover where
voice assistants succeed or fail.

No installation, registration or API keys required.

The conversations use fictional data. Measured results
come from actual evaluation runs.

### Offline demo

Open a generated **`say-again-demo.html`** in a browser. The file works offline. To create one, follow the [scripted demo instructions](replay/README.md#build-the-interactive-demo). A [runner feasibility artifact](docs/runner-feasibility.md) can also include a measured replay.

1. Choose **Play conversation**. Select a transcript turn to jump to it, or use the timeline and playback speed controls.
2. Listen for the requested date and time. Compare them with the receptionist's final answer. Playback follows clip lengths, so use evaluation timestamps to inspect delays.
3. Choose **View results** or let playback finish. Check whether the call ran successfully and whether the caller achieved the goal. Open a metric and select a run to inspect its evidence.
4. Switch dashboard modes to see where each number came from. Choose **Back to replay** to listen again.

| Mode | What you see |
|---|---|
| Hybrid | Evidence from the measured call when available. Eligible metrics outside the measured set use separately labeled examples from 250 simulated calls. Applying run filters hides those examples. |
| Measured only | Only results supported by the evaluation report, such as task outcome, turn counts and timing. |
| Simulated only | The 250 fictional calls used to illustrate comparisons, incidents and other metrics. |

The dashboard never pools measured and simulated calls. A dash means unavailable. A **scripted** replay has synthesized speech and no evaluation. A **measured** replay can still say **Synthetic Conversation** because the participants are fictional. To explore simulated data alone, [run the dashboard](dashboard/README.md) without speech models.

## How a call works

```mermaid
flowchart TD
    Scenario[Scenario and expected facts] --> Caller
    subgraph Evaluator
        Caller[Caller policy and Ollama] --> Speech[Piper caller voice]
        Record[Turn IDs, audio and transcript] --> Judge[Ollama judge]
        Judge --> Check[Appointment checks]
        Check --> Report[Evaluation report]
    end
    subgraph SUT[Companion receptionist]
        Whisper[Whisper recognition] --> Bot[Ollama receptionist]
        Bot --> Reply[Piper receptionist voice]
    end
    Speech -->|Ogg Opus over WebSocket| Whisper
    Reply -->|Ogg Opus, reply text and recognition metadata| Record
    Record -->|Conversation history| Caller
    Scenario --> Judge
    Scenario --> Check
```

The caller follows a scenario and can correct a misunderstood appointment. The receptionist receives audio, while the expected facts stay with the evaluator. Both agents and the judge share a local Ollama service and use separate prompts.

The judge evaluates the transcript using the receptionist's returned text. It cites turn IDs so the evaluator can retrieve the actual replies. For appointment scenarios, a contradictory date or time makes the result **failed**. A completion claim without a matching cited confirmation becomes **partial**. An invalid judgment remains **unassessed**.

Each attempt gets its own directory under `results/`. Start with `evaluation.json`, then compare the cited turns with the WAV files, recognized speech and model traces. [Offline audio checks](docs/local-runbook.md#audio-checks) provide a second transcription without changing the verdict.

## Languages and limits

| Conversation locale | Caller | Receptionist | Whisper language |
|---|---|---|---|
| US English (`en-US`, Compose default) | Norman | Kristin | `en` |
| German (`de-DE`) | Thorsten | Kerstin | `de` |

The dashboard controls are in English. The standalone SUT and legacy scenarios without a locale default to German.

- The receptionist has no calendar or appointment database. Completion means conversational agreement.
- The SUT handles one turn-based call at a time. There is no telephone connection, streaming or interruption handling. Noise descriptions in local scenarios guide the caller prompt.
- English time ranges such as “from 2 PM to 3 PM” can be read as a move to 3 PM. Review those cases manually.
- The judge can make mistakes. Check the recording when spoken and written responses may differ.

## Quick local setup

Use a Bash shell, Git, a running Docker engine and Docker Compose v2 with `--wait` support. The first run downloads images, dependencies, voices and several gigabytes of model data. Review the [model and voice terms](THIRD_PARTY_NOTICES.md) first.

```bash
git clone https://github.com/emilian-m/say-again-mvp.git
git clone https://github.com/emilian-m/say-again-sut-mvp.git
cd say-again-mvp
export DEMO_LOCALE=en-US  # Set de-DE here for German.
docker compose --profile evaluator build sut evaluator
docker compose up -d --wait sut
docker compose --profile evaluator run --rm --no-deps evaluator prepare --sut-endpoint ws://sut:8765
docker compose --profile evaluator run --rm --no-deps evaluator run --sut-endpoint ws://sut:8765
docker compose stop sut ollama
```

The last evaluation command prints a report path. Container `/output` maps to host `./results` by default. This produces a measured report and audio. To listen in a browser, [render a local replay](replay/README.md). For different checkout paths, switching languages, batch runs or tests, see the [local runbook](docs/local-runbook.md).

**Privacy.** Transcript logging is off by default. Reports, recordings and exported HTML can still contain sensitive information. See [logging and retention](docs/local-runbook.md#logging-and-privacy).

[Documentation and historical reports](docs/README.md) · [Metric definitions](metric_registry/README.md) · [GPL-3.0-or-later](LICENSE) · [Third-party notices](THIRD_PARTY_NOTICES.md)
