# Say-again metric registry • Issue #4

Read CATALOG.md for the customer view. The 12 YAML files are the definition source. IDs are permanent. Version changes track meaning, denominator or evidence changes. This draft proposes methods and has no calibrated pass thresholds. Experimental means a potential schema v2 mapping identified by static review, still requiring verification. Planned includes derivable measures without a confirmed implementation. No result is implied by a definition.

## Measurement rules

- Evaluate the entity named in the calculation. Default to one call for counts, boolean outcomes and conversational scores. Report cohort ratios as 100 × numerator / denominator, with both counts and excluded cases. Pool counts before rounding. For word and character errors, pool edits and reference lengths. A zero denominator yields null. No absent value counts as zero or a pass.
- Record measurement status separately as measured, missing_evidence, not_applicable, insufficient_samples or evaluation_error. Skip inapplicable cases. Preserve failures and unknowns in coverage. Separate technical execution from task outcome. For ratio metrics using dependencies, resolve the named input at its original grain before aggregation.
- Require all named evidence and dependencies. Evidence names are logical inputs. Verify field paths in the repository. Use stable run and turn IDs. Keep legacy scores and batch summaries separate from v2 evaluation records. Never publish raw reports, private text or audio by default.
- For EFFORT exclude mandatory checks, voluntary restatement, changes of mind and necessary clarification of genuinely missing information from avoidable repeats. Link source and repeat turn IDs. One repeat may have several causes. Count it once. Counts alone cannot establish Say Again Rate.
- For transcript judgments use a versioned rubric with cited turns. For positive conversational behaviors, 1 means clearly violated, 3 inconsistent or incomplete, 5 consistently met, 2 and 4 intermediate. Rate consistency higher for fewer contradictions. Use human review to calibrate. Text cannot establish acoustic tone. Report score distributions and sample counts.
- Normalize reference and hypothesis identically with a versioned language profile. Mark TTS text comparisons as estimates unless actual speech has been independently checked. Report empty references separately. Use a single aligned clock for timing. Report median, p95 and sample size for valid durations. Never label processing time as perceived delay.
- Compare matched scenarios with only the named condition changed. Keep evaluator versions stable. Report unmatched runs. Negative degradation means improvement. For a cost comparison fix the currency, pricing date and cost boundary. Policy checks measure only the tested rules.

## Offline export

From the repository root with Pydantic 2 and PyYAML installed, run
`python -m metric_registry metrics.json`. Validation precedes writing.
The UTF-8 object contains the registry version and categories sorted by code,
each with its title and metrics sorted by permanent ID. The export contains
definitions only. Keep the shared rules with the catalog when distributing it.
Run `python -m unittest discover -s tests -p test_metric_registry.py` for offline checks.

## Experimental candidates in schema v2

Paths below start at `EvalReport` in `sayagain/models.py:126–157`.
These are unverified candidates. Default zeroes need independent evidence
that the stage ran. No mapping is available yet.

| ID | Candidate and source | Evidence still needed |
|---|---|---|
| TASK-001 | `metrics.task_completion_status`, tests/test_appointments.py:126–129 | Check goal and cited dialogue, partial verdicts and absent judgments after slot checks. |
| TASK-003 | `metrics.slot_check`, tests/test_appointments.py:128,232 | Verify per-field allowed values, final confirmations and complete dialogue before treating absence as failure. |
| EFFORT-001 | `metrics.misunderstood_phrase_count`, sayagain/runner.py:244 | Verify judged turn IDs cover incorrect acknowledgments and distinguish missing judgments. |
| EFFORT-009 | `metrics.iteration_count`, sayagain/artifacts.py:78–80 | Counts bot turns. Verify complete pairs against transcript states, including interrupted calls. |
| PERF-001 | `metrics.duration_ms`, sayagain/runner.py:174 | Verify simulation boundaries and interrupted runs. |
| PERF-002 | `metrics.judge_duration_ms`, sayagain/runner.py:234 | Verify judge start and completion, including failure paths. |
| PERF-003 | `metrics.total_duration_ms`, sayagain/artifacts.py:81 | Require a terminal checkpoint including scoring. Intermediate snapshots also set this field. |
| REL-003 | `model_statistics.repairs`, sayagain/artifacts.py:82–95 | Only second attempts are counted. Verify all attempts grouped by logical request before summing retries. |
