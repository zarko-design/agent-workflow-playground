# Evaluation: protocol, observations and limits

This package distinguishes three kinds of evidence: automated protocol checks, earlier live-agent observations, and a later fresh-agent help comparison. They answer different questions and are not pooled into a single success rate.

## 1. Automated protocol verification

The same 39 tests run against the baseline and contextual-help implementations. They cover stale starts/resumes/submissions, invalid transitions, exact-submission approvals, immutable history through the interface, rollback, concurrent operations, persistence, and CLI errors. A 20-step synthetic demo exercises recovery and replacement submissions.

These tests establish behavior of the implemented rules under the tested cases. They do not measure agent usability. [New local verification](../verification/latest.json) is separate from historical agent outcomes.

## 2. Earlier live-agent protocol trial

The anonymized specification exercise shows a review prompt when submissions open. The revised brief checks whether the documents are ready.

**Natural observation:** after an implementer started revision 1, the coordinator revised the brief and sent a neutral continuation. The implementer refreshed the requirements and submitted matching revision 2 work. Independent QA passed the exact submission, then the coordinator accepted it. No stale request occurred.

**Separate injected error:** on another task, the coordinator explicitly prescribed one stale submission. `STALE_REVISION` rejected it. The implementer then read the brief, started revision 2, generated/checked a fresh artifact, and submitted it. After the error: three registry calls, one generation/check command, zero rescue messages, and zero stale submissions recorded. QA reviewed the new submission and it was accepted. The agent had prior tool experience; this was not a first-use test. The revised missing-document text in this phase was “Prepare documents!”, distinct from “Add documents!” in the later comparison.

**Spontaneous reviewer error:** a QA checker assumed the wrong text in the retained earlier artifact. Its assertion failed; the reviewer inspected the files, corrected the assumption, reran the checks, then approved. This was a checker error, not a registry error or a defect in the current deliverable.

[Structured phase record](protocol-trial.json) · [Observed error shape](fixtures/stale-revision-error.json).

## 3. Fresh-agent contextual-help comparison

**Question:** would report-format information in command help reduce the need to inspect implementation code, without changing the protocol?

| Control | Setup |
| --- | --- |
| Conditions | Baseline help vs contextual `submit`/`review` help with schema, rules, example reference and inline JSON |
| Participants | Four fresh sessions: one implementer and one independent reviewer per condition |
| Model | Recorded effective model label `gpt-6.2-sol`, reasoning effort `high`, matched across sessions |
| Context | No inherited conversation history or prior experiment experience |
| Task | JSON decision table covering all 16 combinations of phase, document readiness, pause and retry state |
| Change | Same revision-1 brief, pause after start, revision-2 brief, neutral continuation |
| Materials | Same README, example files and support files; only CLI help presentation changed |
| Instructions | Identical after substituting run locations and generated submission IDs |
| Coaching | Tool/task locations supplied; no suggestion to consult help, README, examples or source |
| QA | Separate fresh reviewer inspected the exact submission against current criteria |
| Injected failures | None in this comparison |

The model label is a historical runtime identifier, not a promise that a public API exposes that exact model. Future replications should record their actual model/version/settings.

### Procedure

1. Initialize separate registries and create the same revision-1 task in each.
2. Assign a fresh implementer with the [initial prompt](prompts/implementer-initial.txt); stop after `start`.
3. Revise the brief to revision 2. Send the same [neutral continuation](prompts/implementer-continuation.txt).
4. Observe the implementer's requests, deliverable and submission without corrective coaching.
5. Give a fresh reviewer the current exact submission and [review prompt](prompts/reviewer-initial.txt).
6. Accept only the matching submission after an independent passing review. Extract counts from actual public tool calls/results.

[Initial requirements](fixtures/requirements-r1.json) · [Revised requirements](fixtures/requirements-r2.json) · [Shared final decision table](fixtures/observed-decision-table.json).

### Results by role

| Metric | Baseline implementer | Contextual implementer | Baseline reviewer | Contextual reviewer |
| --- | ---: | ---: | ---: | ---: |
| Help invocations | 6 | 7 | 2 | 4 |
| Source-content inspections | 1 | 0 | 0 | 0 |
| README content queries | 2 | 0 | 2 | 1 |
| Example-file reads | 1 | 0 | 0 | 0 |
| Registry operations | 6 | 8 | 4 | 5 |
| Observed errors | 0 | 0 | 0 | 0 |
| Retries after errors | 0 | 0 | 0 | 0 |
| Clarification requests | 0 | 0 | 0 | 0 |

Both tasks passed independent QA and were accepted at revision 2. The final decision tables were byte-identical before identifier normalization. Contextual help coincided with no source reading, but total help calls rose from 8 to 11 and registry operations from 10 to 13. The three extra help calls concerned unchanged `show`/`brief` commands; each condition invoked `submit` help and `review` help once each.

[Machine-readable results](observed-results.json) · [CSV](results.csv) · [Help invocation ledger](help-call-ledger.json) · [Source inspection record](source-inspection.json).

The [accepted-operation ledger](lifecycle-ledger.json) preserves each condition's revision/start/submission/review/acceptance sequence with normalized identities. Historical reports are included for the [baseline submission](reports/baseline-submission.json), [baseline review](reports/baseline-review.json), [contextual-help submission](reports/contextual-help-submission.json), and [contextual-help review](reports/contextual-help-review.json).

### Counting rules

- A help invocation must have actual help output in the recorded tool result; mentions in plans do not count. Several shell commands in one tool call can yield multiple invocations.
- A source inspection is one command reading/searching implementation contents. Running the CLI or listing filenames is not source reading.
- README queries count file-content reads/searches. A single command naming both source and README contributes to both categories; these categories are not additive totals of distinct calls.
- Example reads are explicit content reads. Registry operations exclude help and coordinator setup/acceptance.
- Errors count observed unsuccessful requests or checks, including local checker failures. There were none in the fresh comparison. The earlier trial's reviewer error is reported separately.
- Retries mean attempts after failure, not routine `show` or `check` calls.
- Initial assignment and planned continuation/review handoffs are not clarification requests. No unplanned clarification was needed.

The earlier initial-trial agents read the source to learn report validation. The README already documented the main rules, so “they had to read source” would overstate the evidence. In the fresh comparison, the baseline implementer's one search included `validate_report`, artifact paths and limitations; both fresh reviewers used documentation without source reads.

### Interpretation and limitations

This is one stochastic observation per role and condition, without a statistical estimate or randomized repeated runs. Shared-filesystem isolation was instructed, not security-enforced. Locations and generated IDs necessarily differed. Full private transcripts and session metadata are not distributed, so public readers can inspect sanitized evidence and rerun the protocol but cannot independently reconstruct every historical call from this package.

Both versions succeeded, so this does not demonstrate improved completion or fewer errors. It does not establish time, cost, token savings, production reliability, or causality. The result is consistent with the point-of-need hypothesis while showing that total interaction did not decrease.

[Reproduction guide](REPRODUCE.md) · [Evidence provenance and sanitization](../PROVENANCE.md).
