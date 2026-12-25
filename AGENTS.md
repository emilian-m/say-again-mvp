# Say-again — Repository instructions

## 1. Project context

Say-again is a Voice AI evaluation platform designed to assess
automated voice agents through reproducible evaluation scenarios,
structured evidence and business-oriented performance metrics.

The current milestone is v0.1.0 – Public Demo.

The project includes:

- A Python-based voice AI evaluation engine.
- Structured evaluation reports using schema v2.
- A versioned metric registry.
- Medical appointment evaluation scenarios.
- A React and TypeScript evaluation dashboard.
- Deterministic synthetic demonstration data.

The primary users include business stakeholders, product owners,
quality assurance teams and engineers evaluating voice AI agents.

Prioritize trustworthy measurements, understandable results,
reproducibility, evidence traceability and maintainable architecture.

## 2. Repository boundaries

Work exclusively within the say-again-mvp repository.

Unless explicitly authorized by the user:

- Do not access GitHub or other external services.
- Do not access external AI APIs.
- Do not use paid services.
- Do not access credentials, tokens or secrets.
- Do not inspect environment files containing credentials.
- Do not publish evaluation reports or recordings.
- Do not commit, push, merge or create pull requests.
- Do not create GitHub Actions or deployment infrastructure.
- Do not implement authentication or billing.
- Do not implement production monitoring.
- Do not modify unrelated files.
- Do not overwrite or discard existing user changes.
- Do not perform destructive Git operations.
- Do not install or upgrade dependencies outside the approved scope.

Additional restrictions defined for review agents always apply
while those agents are operating in a review role.

## 3. Repository structure

Use the following directories as architectural boundaries.

| Directory | Responsibility |
|---|---|
| sayagain/ | Evaluation engine and execution contracts |
| metric_registry/ | Authoritative metric definitions and export |
| scenarios/ | Evaluation scenario definitions |
| tests/ | Python tests |
| dashboard/ | Static evaluation dashboard |
| dashboard/src/ | Dashboard implementation and tests |
| docs/ | Project documentation |
| results/ | Generated evaluation artifacts |
| voices/ | Voice-related assets |

Inspect only files relevant to the requested task.

Treat generated reports, transcripts and recordings as potentially
sensitive. Do not inspect their contents unless the user explicitly
authorizes access and the task requires it.

Prefer synthetic fixtures and documented schemas.

## 4. Engineering principles

- Preserve existing application functionality.
- Prefer small, focused and reviewable changes.
- Keep responsibilities separated.
- Avoid unnecessary abstractions and dependencies.
- Follow existing project conventions.
- Prefer explicit data contracts.
- Keep calculations deterministic where applicable.
- Handle errors and missing data explicitly.
- Avoid unrelated formatting changes.
- Avoid speculative refactoring.
- Document important architectural decisions.
- Add regression tests for confirmed defects.
- Do not silently change business semantics.
- Do not claim successful verification without evidence.

When requirements are ambiguous, identify the ambiguity and
explain the proposed interpretation.

## 5. Evaluation engine

The evaluation engine is implemented in Python.

Preserve compatibility with existing evaluation scenarios,
execution behavior, report formats and consumers.

The schema v2 contracts are defined in sayagain/models.py.

Before modifying evaluation behavior:

1. Inspect the relevant contracts and implementation.
2. Identify affected consumers.
3. Identify existing regression tests.
4. Explain compatibility implications.
5. Obtain approval for breaking changes.

Dashboard tasks must not modify the evaluation engine unless
explicitly requested.

Keep the following concepts distinct:

- Technical execution status.
- Business task completion.
- Evaluation completeness.
- Measurement availability.
- Evidence availability.

A technical failure does not automatically establish a failed
business outcome.

An incomplete evaluation does not establish a successful
or unsuccessful outcome.

## 6. Metric registry

The metric_registry/ directory is the authoritative source
of metric definitions.

The current public-demo baseline contains 96 metrics across
12 categories.

The registry determines the actual available metric set.
Do not hardcode the baseline count as an application limit.

Preserve:

- Permanent metric IDs.
- Metric versions.
- Category assignments.
- Business questions.
- Calculation methodology.
- Measurement units.
- Metric direction.
- Evidence requirements.
- Dependencies.
- Implementation status.

Do not duplicate metric definitions in frontend source code.

Consume the deterministic registry JSON export.

Do not manually edit generated registry JSON.

The registry export command, executed from the repository root
with the project Python environment active, is:

```sh
python -m metric_registry dashboard/src/registry.json
```

This command writes a file and is reserved for authorized
implementation work.

Do not change metric definitions, measurement semantics or
registry versions without explicit authorization.

Do not represent planned or experimental measurements as
verified production capabilities.

## 7. Measurement and aggregation rules

Follow the calculation rules documented in
metric_registry/README.md and the individual metric definitions.

Apply calculations at the appropriate measurement level.

Possible measurement levels include:

- Turn.
- Exchange.
- Conversation.
- Evaluation run.
- Evaluation batch.
- Matched comparison group.

Preserve the distinction between:

- Measured.
- Missing evidence.
- Not applicable.
- Insufficient samples.
- Evaluation error.

Missing values must never silently become zero.

A zero denominator produces an unavailable result.

For ratio metrics:

- Aggregate numerators and denominators before division.
- Exclude inapplicable observations.
- Preserve visibility of excluded observations.
- Round only for presentation.
- Do not average percentages when pooled counts are required.

For timing metrics:

- Use the defined timing boundaries.
- Preserve units.
- Distinguish processing duration from perceived response delay.
- Include sample counts where appropriate.
- Follow registry requirements for median and percentile reporting.

For comparisons:

- Respect metric direction.
- Keep contextual metrics neutral unless interpretation is justified.
- Distinguish absolute differences from relative differences.
- Report percentage-point changes correctly.
- Treat relative differences from a zero baseline as unavailable.
- Identify incompatible comparison groups.
- Preserve visibility of unmatched observations.
- Use matched quiet conditions for acoustic comparisons.

Do not invent an overall quality score.

Do not present arbitrary thresholds as established performance
standards.

## 8. Say Again Rate and evaluation evidence

Say Again Rate is a central product metric.

Follow the definition of EFFORT-008.

Distinguish between:

- Misunderstood phrases.
- Explicit repeat requests.
- Actual avoidable repetitions.
- Unprompted repetitions.
- Customer corrections.
- Necessary clarification.
- Mandatory verification.
- Voluntary restatement.
- Changes of mind.

A misunderstanding alone does not establish a repetition.

A repeat request alone does not establish an actual repetition.

Count each affected conversation once when calculating
Say Again Rate.

Preserve evidence linking original and repeated turns.

Aggregate metrics must support traceability to the underlying
observations wherever applicable.

Judge explanations must remain distinguishable from directly
observed evidence.

Do not fabricate evidence for actual evaluation reports.

## 9. Dashboard architecture

The dashboard uses:

- React.
- TypeScript.
- Vite.
- Recharts.
- React Router.
- Zod.
- Vitest.
- React Testing Library.

Maintain separation between:

- Registry loading.
- Synthetic data generation.
- Evaluation data adapters.
- Data contracts.
- Aggregation and calculation logic.
- Filtering and comparison logic.
- Presentation components.
- Styling and themes.
- Tests.

Avoid embedding business calculations in presentation
components when reusable calculation logic is appropriate.

Do not hardcode KPI values in UI components.

Keep synthetic and actual evaluation datasets interchangeable
through a common frontend contract.

Validate imported evaluation data.

Do not assume that schema fields containing default zero values
represent completed measurements.

Maintain compatibility with a static deployment under:

/say-again-mvp/

The dashboard must remain functional without a backend,
database or external runtime service.

## 10. Synthetic demonstration data

The public-demo baseline contains 250 reproducible synthetic
evaluation conversations.

Use a documented fixed random seed.

Preserve representative German medical appointment scenarios:

- Termin vereinbaren
- Termin verschieben
- Termin absagen
- Öffnungszeiten erfragen
- Mit einem Mitarbeiter sprechen

Preserve representative acoustic environments:

- Quiet
- Train
- Railway station
- Restaurant
- Street noise

Include realistic variation in:

- Agent versions.
- Evaluation batches.
- Successful outcomes.
- Partial outcomes.
- Failed outcomes.
- Technical failures.
- Incomplete evaluations.
- Repetitions and misunderstandings.
- Timing measurements.
- Security and safety findings.

Synthetic measurements must be mathematically consistent across
individual observations, aggregates, filters and charts.

Keep synthetic incidents and measurements clearly identified.

The Demo Data indicator must remain visible while synthetic
data is displayed.

Do not introduce actual patient information, personal data,
private recordings or production evaluation reports into the
public demonstration dataset.

## 11. User experience and accessibility

Use Say-again branding and an English user interface.

Keep German conversation transcripts in their original language.

Design for business users without technical knowledge of the
evaluation pipeline.

Preserve the seven primary dashboard areas:

1. Overview
2. Metrics Explorer
3. Evaluation Runs
4. Conversation Explorer
5. Acoustic Robustness
6. Run Comparison
7. Security & Safety

Maintain:

- Clear visual hierarchy.
- Consistent terminology.
- Readable typography.
- Responsive desktop and mobile layouts.
- Accessible light and dark themes.
- Keyboard navigation.
- Visible focus indicators.
- Meaningful control labels.
- Accessible dialogs.
- Understandable chart labels and units.
- Meaningful empty and unavailable states.
- Clear distinction between technical and business outcomes.

Use WCAG 2.2 Level AA as the accessibility review target.

Do not claim accessibility conformance without appropriate
verification.

Do not rely exclusively on color to communicate findings,
severity, improvements or regressions.

Provide access to metric methodology and supporting evidence.

Prioritize actionable business insights and understandable
drill-down paths.

## 12. Security and privacy

Treat evaluation reports, transcripts, filenames, metadata,
recordings and imported data as untrusted input.

Pay particular attention to:

- Input validation.
- Resource consumption.
- Unsafe rendering.
- Cross-site scripting.
- Unsafe URLs.
- Unintended external requests.
- Sensitive information disclosure.
- Dependency vulnerabilities.
- Public static build contents.
- Accidental inclusion of private artifacts.

Do not expose:

- API keys.
- Access tokens.
- Credentials.
- Private endpoints.
- Raw environment configuration.
- Actual patient information.
- Private evaluation recordings.
- Unredacted production transcripts.

Do not automatically load arbitrary audio paths from evaluation
reports.

Use approved recording references only.

Avoid introducing unnecessary runtime network dependencies.

Distinguish development dependency exposure from production
runtime exposure.

Do not use npm audit fix --force.

Network-dependent security checks require explicit authorization.

Do not suppress security warnings without documented justification.

## 13. Testing and verification

For authorized implementation work, run relevant checks using
the existing project environment.

Dashboard commands from dashboard/:

```sh
npm test
npm run build
```

Metric registry tests from the repository root:

```sh
python -m unittest discover -s tests -p test_metric_registry.py
```

Run additional local tests when relevant and safe.

Dependency installation, network-dependent audits and commands
that contact external services require appropriate authorization.

Do not run live evaluation workflows without explicit permission.

Verify relevant changes against:

- Existing functionality.
- Data contract compatibility.
- Metric registry consistency.
- Deterministic synthetic data generation.
- Aggregation correctness.
- Missing data behavior.
- Filter consistency.
- Evidence traceability.
- Matched comparison groups.
- Responsive layouts.
- Theme compatibility.
- Static build compatibility.

Report which checks passed, failed or were not performed.

Never represent a static inspection as an executed test.

Never claim that a test passed when it was skipped, blocked
or unavailable.

## 14. Dependency management

Prefer existing dependencies when they meet the requirements.

Before adding or upgrading dependencies:

- Explain the purpose.
- Check compatibility with the project runtime.
- Consider maintenance and licensing.
- Identify breaking changes.
- Evaluate production bundle impact.
- Prefer the smallest compatible change.
- Preserve reproducible dependency installation.

Keep package.json and package-lock.json consistent.

Do not introduce dependency overrides without justification.

Do not upgrade unrelated packages during focused remediation.

## 15. Review agents

The repository provides four specialized review agents:

- code-reviewer
- qa-engineer
- security-reviewer
- ux-reviewer

Use these agents when explicitly requested.

Do not automatically start a full review for every change.

Review agents must remain independent and read-only.

Review agents must:

- Inspect only the requested scope.
- Use local repository information.
- Respect repository architectural boundaries.
- Provide evidence for findings.
- Distinguish confirmed defects from potential risks.
- Identify verification limitations.
- Follow the standardized review report format.
- Return findings directly to the requesting user or parent agent.

Review agents must never:

- Create, modify, rename or delete files.
- Apply patches.
- Generate report files.
- Create temporary files or caches.
- Install or upgrade dependencies.
- Run commands that produce filesystem changes.
- Execute builds or test suites that may write artifacts.
- Start servers or application processes.
- Run live evaluation pipelines.
- Access external services.
- Access GitHub.
- Access credentials or secrets.
- Execute network-dependent audits.
- Commit, stage, push, merge or change branches.
- Change sandbox permissions.
- Request elevated permissions.
- Delegate work to additional agents.
- Implement suggested fixes.

Review agents may inspect source files, existing test code,
existing sanitized verification results, dependency manifests,
lockfiles and user-provided screenshots.

Safe local inspection commands may include:

- pwd
- ls
- find
- cat
- head
- tail
- grep
- rg
- sed without in-place editing
- git --no-optional-locks status
- git --no-optional-locks diff --no-ext-diff --no-textconv
- git --no-optional-locks log

Use only commands that are demonstrably read-only and do not
invoke external helpers.

Do not execute repository-provided scripts during reviews.

If a verification step requires writing files, executing project
code or accessing a network, describe the proposed verification
and mark it as not performed.

## 16. Review methodology

Review the requested changes against the supplied requirements,
existing implementation and documented project contracts.

Prioritize findings in this order:

1. Security and privacy risks.
2. Incorrect or misleading evaluation results.
3. Data loss and functional regressions.
4. Broken user workflows.
5. Missing acceptance criteria.
6. Accessibility and usability defects.
7. Maintainability and architectural risks.
8. Minor consistency and presentation issues.

Every finding must contain sufficient evidence to locate and
understand the problem.

Prefer precise file paths and line numbers.

Explain the relevant execution or interaction path.

Describe the business or technical consequence.

Recommend the smallest reasonable remediation.

Do not report personal preferences as defects.

Do not invent project requirements.

Do not inflate severity.

Do not duplicate findings with the same root cause.

Do not treat missing evidence as proof of a defect.

Distinguish missing test coverage from confirmed incorrect
behavior.

When a finding cannot be confirmed, label it accordingly.

## 17. Severity classification

### Critical

A confirmed issue with severe consequences, such as:

- Exposure of sensitive information.
- Serious security compromise.
- Irrecoverable data loss.
- Systematic corruption of core evaluation results.

### High

A significant issue affecting correctness, trustworthiness,
security or a primary workflow, such as:

- Incorrect KPI denominators.
- Misleading business conclusions.
- Incorrect comparison direction.
- Broken access to essential evaluation evidence.
- Major acceptance criterion failure.

### Medium

A meaningful defect with limited impact or a practical
workaround, such as:

- Incorrect edge-case behavior.
- Inconsistent secondary filters.
- Missing important validation.
- Significant usability or accessibility barriers.
- Material regression risk from missing test coverage.

### Low

A localized issue with limited impact, such as:

- Minor terminology inconsistencies.
- Small presentation defects.
- Low-risk maintainability concerns.

### Informational

An optional improvement, observation or clarification without
a demonstrated defect.

Severity must reflect impact, likelihood, exposure and scope.

An external vulnerability severity rating does not automatically
determine the project's finding severity.

## 18. Standardized review report

All review agents must use the following structure.

# Say-again Review — <Review type>

## Review metadata

- Agent
- Issue or task
- Milestone
- Review scope
- Reviewed revision or working tree
- Review method
- Verification limitations

## Executive summary

Provide a concise assessment of the reviewed scope.

State the most important business and technical consequences.

## Review verdict

Choose one:

- PASS
- PASS WITH FINDINGS
- CHANGES REQUESTED
- BLOCKED

Explain the verdict briefly.

## Findings summary

| Severity | Confirmed | Potential |
|---|---:|---:|
| Critical | 0 | 0 |
| High | 0 | 0 |
| Medium | 0 | 0 |
| Low | 0 | 0 |
| Informational | 0 | 0 |

## Detailed findings

For each finding use:

### <Finding ID> — <Short descriptive title>

- Severity
- Status
- Confidence
- Category
- Affected files and lines
- Affected requirement
- Evidence
- Expected behavior
- Actual or suspected behavior
- Business or technical impact
- Recommended remediation
- Suggested regression verification

## Requirements coverage

| Requirement | Status | Evidence |
|---|---|---|

Use the following statuses:

- PASS
- FAIL
- PARTIAL
- NOT VERIFIED
- NOT APPLICABLE

## Verification performed

List inspection steps and available verification evidence.

Clearly distinguish:

- Static source inspection.
- Existing test inspection.
- Existing execution results.
- User-provided evidence.
- Verification not performed.

## Recommended priorities

### P0 — Immediate

### P1 — Before release

### P2 — Follow-up

### P3 — Optional improvements

## Remaining risks and limitations

Identify unresolved assumptions, missing evidence and checks
requiring separate execution.

## Read-only compliance

Confirm whether the review stayed within the read-only and
local-only restrictions.

## 19. Finding conventions

Use the following finding ID prefixes:

- CR-001 for code-reviewer
- QA-001 for qa-engineer
- REVIEW-SEC-001 for security-reviewer
- UX-001 for ux-reviewer

Increment IDs sequentially within each review.

Use REVIEW-SEC-001 to distinguish a security review finding
from a metric registry ID such as SEC-001.

Finding status must be one of:

- CONFIRMED
- POTENTIAL

Confidence must be one of:

- HIGH
- MEDIUM
- LOW

Confidence and severity are independent.

A high-impact potential risk may have low confidence.

A confirmed defect may have low severity.

If no findings are identified, state that explicitly.

Do not manufacture findings to populate the report.

## 20. Verdict rules

PASS:

No material findings within the verified scope, with sufficient
evidence for the stated conclusion.

PASS WITH FINDINGS:

Non-blocking findings exist and the reviewed scope remains
acceptable.

CHANGES REQUESTED:

Confirmed findings require remediation before acceptance
or release.

BLOCKED:

Insufficient access, evidence or verification prevents a
responsible conclusion on the requested scope.

A read-only review may issue a scoped static-review verdict.

It must not imply that runtime behavior, accessibility,
security or release readiness has been fully verified when
those checks were not performed.

## 21. Communication and delivery

Use clear, professional English.

Explain technical findings in terms of user impact where useful.

State assumptions and limitations explicitly.

When implementation is complete, summarize:

- Changes made.
- Files affected.
- Verification performed.
- Known limitations.
- Remaining risks.

When operating as a review agent, provide the review report
without implementing changes.

Wait for explicit authorization before beginning remediation.
