# Call lifecycle and evidence

See the [architecture diagram](README.md#how-a-call-works) for the audio path and the [SUT protocol](https://github.com/emilian-m/say-again-sut-mvp#protocol) for message fields.

## Before the call

Compose starts a shared Ollama service and the SUT. The TCP health check establishes liveness. The evaluator's `prepare` command exercises real inference and codecs, then clears warmup history. Each `run` allocates a directory before parsing the scenario. [RunArtifacts](sayagain/artifacts.py) writes atomic schema 2 checkpoints at stage and turn boundaries.

## During the call

The [runner](sayagain/runner.py) assigns turn IDs, records delivery state and preserves the raw SUT responses. The [caller policy](sayagain/caller_policy.py) uses verified appointment facts to decide when to correct a mismatch or stop. Only the synthesized request crosses the WebSocket on an audio turn.

The SUT reserves a single session before resetting its history. A child process owns blocking recognition, generation and synthesis. Normal sequential calls reuse models. A disconnect during inference or a worker timeout triggers process-group cleanup before another call can start.

## After the call

The [judge](sayagain/agents/judge_agent.py) has its own deadline. Caller and judge requests each allow one recorded repair after validation failure. The [appointment checks](sayagain/appointments.py) compare explicit English or German date and time facts with the requested slot. Reports preserve the model verdict and the effective outcome separately.

The evaluator trusts the SUT's supplied response text for the conversation and judgment. Saved audio and optional offline recognition help identify differences between that text and what the caller would hear. [Replay packaging](replay/README.md) and [dashboard calculations](dashboard/README.md) consume evidence after the run.
