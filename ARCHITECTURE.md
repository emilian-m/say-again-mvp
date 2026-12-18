# Architecture

## Runtime

```text
Host filesystem                      Docker Compose network
----------------                     -----------------------
scenario YAML ───────────────┐
./results <─────────────────┤       evaluator
                            │          |
                            │  Ollama caller + Piper TTS
                            │          | Ogg Opus WebSocket audio
                            │          v
SUT_REPO_DIR (build only) ────────> sut
                                     |
                              Whisper -> Ollama -> Piper
                                     ^
                                     |
                                  ollama
```

Docker Compose is defined in this Say-Again MVP repository. The SUT
implementation remains in the companion `say-again-sut-mvp` repository;
`SUT_REPO_DIR` controls where its image is built and does not affect service
discovery. All services attach to the same project network and communicate by
service name.

## Evaluator components

### Agent boundaries

- `agents/caller_agent.py` is the caller text agent. It owns caller response
  models, completion logic, and `caller-vMAJOR.MINOR.PATCH.txt`.
- `agents/judge_agent.py` is the judge text agent. It owns judge response
  models, transcript-evidence validation, and
  `judge-vMAJOR.MINOR.PATCH.txt`.
- `ollama_client.py` is transport only; it contains no caller or judge policy.

Both prompt files are immutable versioned releases. Their active versions are
written to each evaluation report.

`guardrails.py` defines the explicitly named `ScenarioInputGuardrail`.
`scenario.py` runs it after Pydantic schema validation and rejects prompt
override, prompt-extraction, privileged-role impersonation, and safety-bypass
phrases before either agent is constructed.

- `scenario.py` loads strict YAML data and flags common prompt-injection text.
- `speech.py` synthesizes caller speech with the local Piper voice and contains
  no LLM agent logic.
- `runner.py` connects to the SUT, enforces the total call timeout, exchanges
  Ogg Opus audio, logs each utterance, writes WAV turn artifacts, and persists a versioned
  `evaluation.json`.
- `cli.py` exposes one `sayagain` command and prints the final report.

The SUT does not receive or read the scenario. It receives only audio messages
plus their protocol metadata.

## Trust and data boundaries

Scenario and transcript text are untrusted model input. Both caller and judge
prompts delimit this data and instruct the model not to treat it as commands.
The judge must return exact transcript quotes, which are validated locally.

WebSocket responses are parsed as strict JSON objects, and returned audio is
validated as Ogg Opus. The SUT port is internal to the Compose network
and is not published on the host, which avoids host-port conflicts.

Conversation audio and transcripts contain potentially sensitive information.
Docker writes audio and `evaluation.json` to the configurable host output
directory (default `./results`); files are not encrypted or automatically
deleted.

## Resource controls

- Caller replies are capped at 100 generated tokens.
- SUT replies are capped at 80 generated tokens.
- SUT chat history retains at most four exchanges.
- The full evaluator conversation has a 300-second (5-minute) default deadline.
- Turn count is controlled by the scenario's `max_turns`.

## Current limitations

- CPU-only model execution is supported and may be slow.
- The scenario's noise profile is prompt context; no real noise is mixed into WAV files.
- The MVP judges task completion and misunderstood SUT responses; iteration
  count and duration are deterministic local metrics.
- Streaming, barge-in, STT similarity, and latency scoring are not implemented.
- Model downloading requires network access on first start.
- The test suite does not validate every Docker, GPU, or model-runtime combination.
