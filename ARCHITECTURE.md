# Architecture

The evaluator owns expected scenario facts, caller generation, turn IDs, deadlines, raw-output traces and run reports. Ollama caller and judge prompts are independent. `appointments.py` checks only explicit supported German date/time facts; it never feeds expected values to the SUT or repairs recognized speech using the expected answer.

A run directory is created before scenario parsing. `RunArtifacts` checkpoints schema-2 state atomically at stage/turn boundaries. HTTP requests are cancellable, evaluator TTS runs in a child process, and FFmpeg processes have bounded waits and process-group cleanup. One schema repair is permitted per caller/judge request and is recorded separately from the original output. Cancellation is not treated as an assessed partial task outcome.

The companion SUT reserves one WebSocket session before touching its history. A persistent child process owns the Whisper/Ollama/Piper pipeline. The parent event loop stays responsive to busy/disconnect events. Disconnect or worker timeout kills/reaps the worker group before another session may start. Models are reused for normal sequential calls, with history reset per accepted session. Metadata and raw SUT responses preserve recognized caller text for diagnosis.

Compose owns evaluator, SUT and a shared local Ollama. `prepare` explicitly warms speech/model paths and validates codecs. TCP liveness does not imply model readiness. `batch` executes serially and retains failed attempts. Docker checks lockfile freshness before frozen installation.

The live conversation uses the SUT's supplied response text, not an independently recognized audio transcript. Optional post-run audio checks do not change this trust boundary and same-model ASR agreement is not perceptual ground truth. The local SUT simulates conversation and does not modify a real appointment system. Noise profiles are prompt context; streaming, barge-in, Twilio and Foundry are outside this milestone.
