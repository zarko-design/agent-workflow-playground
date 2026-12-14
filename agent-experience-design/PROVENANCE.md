# Evidence provenance and public export

This is a review-ready export of an isolated task-registry experiment. Preparing this package did not integrate the tool into a production workflow.

## What is original, normalized, or new

| Material | Provenance |
| --- | --- |
| Root `taskctl.py` | Contextual-help implementation exported from the experiment |
| `baseline/taskctl.py` | Preserved implementation before the help change |
| Tests, demo and bundled examples | Experiment code with internal actor names replaced by generic roles and a neutral demo directory prefix; protocol logic unchanged |
| `baseline/README.md`, `evaluation/reference-readme.md` | Archived documentation supplied to both conditions, with internal references removed and export framing updated |
| `evaluation/help/` | Captured old/new help; the machine-specific example location is replaced by `<package-root>` |
| `evaluation/help-change.diff` | Comparison of the two preserved CLI files, with portable file headers |
| `evaluation/prompts/`, `evaluation/fixtures/` | Observed task materials with neutral actor/task identifiers and portable locations/placeholders |
| `evaluation/observed-results.json`, CSV and ledgers | Sanitized historical observations extracted from recorded public tool calls/results and checked against the saved observer records |
| `evaluation/protocol-trial.json` | Separate historical natural-behavior, prescribed-error and reviewer-checker-error observations |
| `evaluation/reports/`, `evaluation/lifecycle-ledger.json` | Actual submission/review reports and accepted-operation sequences; role labels, task/candidate identifiers and artifact locations normalized |
| README, case study, contribution table, architecture and guides | New AI-assisted portfolio documentation based on the project records and human design instructions |
| `scripts/verify.py`, `verification/` | New export-verification harness and its results; these do not represent new live-agent trials |

The contextual-help change affects only help construction/presentation. The verification harness compares core syntax trees, argument schemas and unaffected help outputs, then reruns both suites. It also records SHA-256 hashes of the two CLI files so their versions can be distinguished.

## Removed from the public package

- Internal agent nicknames and conversation/session/tool-call identifiers.
- Original machine paths, usernames, project identifiers and local preview addresses.
- Runtime databases, historical work tokens, opaque submission/review IDs and session metadata.
- Full conversation transcripts, private reasoning, unrelated project files, and internal workflow files.

`TASK-EXAMPLE`, `M-042`, `coordinator`, `implementer`, and `reviewer` are illustrative identifiers or generic roles. Future CLI runs generate their own local paths, tokens and record IDs; no historical credentials or runtime records are bundled.

## Evidence boundaries

The public examples translate the original task into a neutral document-review scenario. The text, prompts, fixtures, and report excerpts reflect that translation. The historical action counts and workflow outcomes are preserved. Both final comparison artifacts matched before normalization, so one normalized decision table is supplied. Reproduction checks validate that table against the revised brief and cross-check the CSV/JSON/ledger totals.

`CURRENT-CANDIDATE` in each lifecycle record identifies that condition's single submitted, reviewed and accepted candidate, without disclosing its original ID. Read-only calls and rejections do not appear in accepted-operation history.

The public export provides inspectable summaries, task inputs, prompts, help snapshots, code, tests and an output artifact. It deliberately does not provide the full raw logs required to independently recount every historical action. Historical model settings are recorded as observed; availability in another host is not guaranteed.

The demo and inline report examples are explicitly synthetic. Passing software checks do not convert their illustrative evidence into gameplay QA or into evidence of autonomous agent behavior.
