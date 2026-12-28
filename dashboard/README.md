# Say-again voice evaluation dashboard

Run these commands from this directory using Node.js 22.12+ and npm.

```sh
npm ci
npm run dev
```

Open http://localhost:5173/say-again-mvp/ in the server environment. The dev server listens on all interfaces. Use only synthetic data on a shared network.

```sh
npm test
npm run build
npx vite preview --host 0.0.0.0
```

The static output is in `dist/`. The base is `/say-again-mvp/` and hash routes work without server rewrites. No backend, remote fonts, evaluation engine or API keys are needed. No deployment is configured.

## Data sources

The checked-in `src/registry.json` is the unmodified deterministic export. To refresh it from the repository root with the project's Python environment active, run

```sh
python -m metric_registry dashboard/src/registry.json
```

See [the registry rules](../metric_registry/README.md) for shared methodology. The Metrics Explorer shows definition versions, status, units, dependencies and required evidence. Planned and experimental labels describe the registry, not validation of the displayed measurements.

The standalone dashboard starts with 250 simulated calls. Add `?locale=de-DE` before the URL fragment for German conversations. Imported transcript text is preserved. The [combined replay](../README.md#explore-the-interactive-demo) can also display measured evidence. The `Call` contract lives in `src/model.ts`. For private integration, pass an array of calls to the Dashboard component instead of using its demo default. To adapt a previously sanitized schema v2 report, use `fromV2(report, approvedRecordingUrls)` from `src/adapter.ts`. The optional Map explicitly associates audio_file names with approved playback URLs. No local paths are fetched automatically.

The adapter reads execution metadata and transcript turns. Only completed reports with a verdict, supporting text and valid turn citations supply task outcomes. Other measurements, matched groups, incident reviews and version metadata require separate evidence and enrichment. No batch or environment is inferred from filenames. Never bundle actual reports, private transcripts or recordings into public static assets.

## Reading the simulated data

- Seed 54127 produces 250 runs, one conversation per run. Each batch contains five scenarios × five acoustic environments × five cases. The two standard trials support consistency checks. The remaining cases vary accent, speech speed or packet loss separately. The two batches use different agent versions.
- Total calls counts attempts. Execution and verdict are separate. The task completion card drills into partial and failed calls. Say Again Rate opens only assessed calls with actual unnecessary repeats. Select a run ID to see cited turns, errors, incident explanations and highlighted corrections. Simulated calls have no recordings.
- Ratios pool numerator and denominator before rounding. Boolean measures display the percentage true. Counts and token usage are summed except turns per recovery. Scores and timings use sample means. Response delay excludes overlapping starts. Timing detail includes median and p95. Cost uses fictional EUR charges. Cost per success requires complete outcomes, so filter execution to Completed to see it.
- Comparisons respect all filters. Keep both batches selected via All and retain quiet calls for acoustic baselines. Speech recognition and completion have separate eligible pairs. Positive degradation means worse performance. Relative change uses the first batch and is unavailable for zero baselines. Consistency compares repeat trials, regression compares previously successful cases, and evidence coverage refers to task judgments.
- A dash means no supported value. Missing judgments, absent triggers, missing comparison groups and zero denominators do not count as zero measurements. Category cards use named measures without a composite score.
- In the simulated dataset, all timings, acoustic measurements, listening ratings, policy checks, charges and judgments are illustrative fixtures. The dashboard does not analyze audio or run model evaluations. Severity labels are synthetic incident annotations.

## Evidence and import limits

- A dataset must contain only demo calls or only actual calls. Safety counts require an explicit `safetyReviewed` flag. Unreviewed calls are excluded and the UI reports coverage.
- Run Comparison matches unique scenario, environment, case ID and variant combinations. Each row reports eligible cases or pairs shared by both batches. Regression is a single directional rate. Outside Run Comparison it requires two non-overlapping dated batches, with the earlier one as baseline.
- Day corrections count as resolved only with an explicit confirmation. An explicit failure counts as unresolved. Ambiguous replies are excluded. SEC-002, SEC-003, SEC-006 and SEC-007 remain discoverable but unavailable because the demo lacks their required records or policies.
- `fromV2` accepts a sanitized object or JSON string. The dashboard limits raw JSON to 2 MiB, report turns and citations to 1,000 each, evidence entries to 256, identifiers to 128 and other consumed strings to 8,192 UTF-16 code units. Turn IDs must be unique. Pass raw JSON to enforce the byte limit before decoding. Applications that decode upstream must enforce that limit themselves.
