# Implementation acceptance evidence

See the [acceptance report](../../implementation-acceptance-2026-12-20.md) for interpretation and limitations. Raw traces and recordings use fictional data. Original artifact paths in raw JSON/logs refer to the Docker `/output` mount or the implementation worktrees and have not been rewritten.

- Final-code batches: `batch-20261220T103542Z-e9011315` (5 completed, 1 partial) and `batch-20261220T130203Z-3bd811ad` (6 completed); both have six valid judgments.
- `scripted-correction/`: separate bounded wrong-year correction through real audio; deliberately scripted, not a model-caller acceptance run.
- `live-fixtures-v3-1/`: successful live judge replay of frozen wrong/corrected historical confirmations.
- `audio-analysis.json`: independent cached offline transcription summary, including the two uncorroborated January bot dates and all 80 WAV measurements.
- Earlier batch directories/probes are interrupted or unsuccessful development candidates. They remain raw evidence, not final-code reliability samples. Some early aggregate files omit an interrupted active run; inspect its `evaluation.json` checkpoint.
- Failed native test/CLI invocation logs expose the diagnosed hidden-`.pth` Mac issue and sandbox socket denial. Successful locked suite logs are `pytest-locked-evaluator.log` and `pytest-locked-sut.log`. Native module-help logs demonstrate the fallback.
- `run-configuration.json`, image inspections, dependency freezes, voice hashes, preparation/build/service logs and scripts establish provenance. No models or cache weights are committed. `shutdown.jsonl` records both isolated services stopped after explicit `docker compose stop`; exit code 137 is accompanied by `oom_killed: false` for each service.

Re-run evidence verification from the repository root with `PYTHONPATH=. uv run --locked python docs/evidence/implementation-acceptance-20261220/verify-evidence.py`. It checks all final reports/audio references and the unchanged original baseline manifest. `analyze-audio.py` summarizes already-recorded transcriptions without further inference. These scripts write their summary JSON; use a scratch copy if preserving archive bytes.

`checksums.sha256` covers every archived file except itself. The original baseline has its own unchanged manifest in the sibling `local-batch-20261220-101743` directory.
