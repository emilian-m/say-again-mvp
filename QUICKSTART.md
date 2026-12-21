# Quick start

Clone both repositories into the same parent directory, then enter the evaluator checkout.

```bash
git clone https://github.com/emilian-m/say-again-mvp.git
git clone https://github.com/emilian-m/say-again-sut-mvp.git
cd say-again-mvp
```

See the [local runbook](docs/local-runbook.md). The current CLI uses explicit `run`, `prepare`, `batch` and `audio-check` commands; schema-2 output is isolated per attempt.

The direct WebSocket request remains:

```json
{"type":"audio.input","codec":"opus","audio_bytes":"<base64 Ogg Opus>"}
```

The SUT returns `audio.output` with `audio_bytes`, `response`, `transcription`, `sample_rate`, `metadata` and optional diagnostics. Failures use `audio.error`. `session.prepare` explicitly warms real models and replies with `session.ready`; liveness probes never run inference.

Only one active session is supported. Deploy the companion single-call SUT implementation with this evaluator. This is a private application protocol, not Twilio Media Streams.
