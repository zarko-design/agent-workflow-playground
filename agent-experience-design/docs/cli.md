# CLI guide

This is an isolated Python 3.9+ / SQLite prototype. It uses only the standard library. It manages explicit task records; it does not run agents or edit game files.

## Try it safely

From the package root:

```sh
python3 -m unittest -v test_taskctl
python3 demo.py
python3 taskctl.py --help
python3 taskctl.py --db example.sqlite submit --help
python3 taskctl.py --db example.sqlite review --help
```

Tests and the 20-step demo create disposable registries. Help does not create a database. The demo uses **synthetic reports**, not evidence of completed game testing. It demonstrates stale-revision rejection, recovery, replacement submissions, and rejection of outdated approvals.

To create a real local task record:

```sh
python3 taskctl.py --db example.sqlite init
python3 taskctl.py --db example.sqlite create TASK-EXAMPLE --actor coordinator --owner implementer --reviewer reviewer --brief-file examples/brief-v1.json
python3 taskctl.py --db example.sqlite brief TASK-EXAMPLE
python3 taskctl.py --db example.sqlite start TASK-EXAMPLE --actor implementer --revision 1
```

Retain the returned `work_token`. Read the brief before doing work; use the revision actually read. Do not copy illustrative passing evidence into a real delivery.

## Commands

Every command below follows `python3 taskctl.py --db example.sqlite`. `--db` is always explicit. Only `init` creates a database; create its parent directory first.

| Command | Additional required arguments | Meaning |
| --- | --- | --- |
| `init` | None | Initialize an empty registry, or verify a compatible existing one |
| `list` | None | List tasks and assignments |
| `create TASK` | `--actor`, `--owner`, `--reviewer`, `--brief-file` | Create revision 1 in `ready`; creator becomes coordinator |
| `show TASK` | None | Current requirements, candidate and review |
| `brief TASK` | None | Structured handoff and before-work instructions |
| `history TASK` | None | Accepted-operation history, including reports |
| `start TASK` | `--actor`, `--revision` | Acknowledge `ready` or `changes_requested` work; return token |
| `resume TASK` | `--actor`, `--revision`, `--work-token` | Revalidate `in_progress` work and rotate token |
| `check TASK` | `--actor`, `--revision`, `--work-token` | Read-only validation during work |
| `submit TASK` | `--actor`, `--revision`, `--work-token`, `--report-file` | Record a candidate and enter `in_review` |
| `review TASK` | `--actor`, `--revision`, `--submission`, `--verdict`, `--report-file` | Review one exact current submission |
| `accept TASK` | `--actor`, `--revision`, `--submission` | Coordinator accepts the current, approved submission |
| `revise TASK` | `--actor`, `--revision`, `--reason`, `--brief-file` | Replace requirements and increment revision |
| `rework TASK` | `--actor`, `--revision`, `--reason` | Reset an active/reviewed attempt at the same revision |

For `revise`, `--revision` is the expected **old** revision. The tool returns the new revision. Revision changes invalidate prior acknowledgements, tokens and current candidates. Prior reports remain in history.

`resume` requires the latest token and returns its replacement. If a token is lost, the coordinator must use `rework` before a fresh `start`. `show` does not disclose it. QA pass leaves the task in review; only coordinator acceptance completes it. `done` is terminal. [State diagram](architecture.md).

## Brief JSON

[Example initial brief](../examples/brief-v1.json) and [revised brief](../examples/brief-v2.json).

| Field | Required | Value |
| --- | --- | --- |
| `problem`, `goal`, `deliverable` | Yes | Nonblank string |
| `scope` | Yes | At least one nonblank string |
| `preserve` | Yes | Array of nonblank strings; may be empty |
| `acceptance_criteria` | Yes | Nonempty array of exact `{id, description}` objects; nonblank strings, unique IDs |
| `constraints`, `inputs` | No | Arrays of nonblank strings; may be empty |

## Submission and review JSON

Both commands accept the same report structure through `--report-file`. The following is a **schema illustration**, valid for the bundled brief; its evidence is synthetic.

```json
{
  "summary": "Illustrative report for the bundled example task.",
  "checks": [
    {"criterion": "cue", "result": "pass", "evidence": "Example evidence for cue."},
    {"criterion": "lifecycle", "result": "pass", "evidence": "Example evidence for lifecycle."}
  ],
  "limitations": ["Illustrative only; no game was tested."],
  "artifacts": []
}
```

- Required: nonblank `summary`, `checks` array, and `limitations` array. `artifacts` is optional. Both string arrays may be empty; any entries must be nonblank strings.
- Each check has exactly `criterion`, `result`, and nonblank `evidence`. Results are `pass`, `fail`, or `not_run`. Criterion IDs must exist in the current brief and cannot repeat.
- Submission and `changes_requested` reviews may contain incomplete checks, including `[]`.
- `review --verdict pass` requires every current criterion, all marked `pass`, with evidence. The overall verdict is separate from each check result.
- Unknown fields, duplicate JSON keys, whitespace-only strings, and nonstandard NaN/Infinity constants are rejected.
- Artifact references are strings only. The CLI does not verify files, execute checks, or judge whether evidence is truthful.

The same explanation and a complete inline example are available in `submit --help` and `review --help`. [Example file](../examples/synthetic-report.json).

## Error and recovery contract

Ordinary commands emit one JSON response on stdout: `{ok, schema_version, operation, data}` on success; `{ok, schema_version, operation, error}` on failure. Exit codes are 0 and 2 respectively. Help is ordinary text.

A rejected request includes a stable error code, explanation, structured details and recovery steps. [Sanitized observed stale-revision response](../evaluation/fixtures/stale-revision-error.json).

| Error | Next action |
| --- | --- |
| `STALE_REVISION` | Read the current brief, reconcile changed requirements, then acknowledge the new work. Do not merely replace the revision number. |
| `INVALID_TRANSITION` | Inspect current status. Start ready/changes-requested work; resume only work in progress. |
| `WORK_VALIDATION_REQUIRED` | Use the latest token, or ask the coordinator to reset a lost attempt with `rework`. |
| `STALE_SUBMISSION` | A new requirements revision needs a fresh submission and review. |
| `OUTDATED_SUBMISSION` | Inspect the current candidate; an older candidate's approval cannot transfer. |
| `QA_APPROVAL_REQUIRED` | Obtain a passing review for this exact current submission. |
| `INCOMPLETE_QA_APPROVAL` | Complete the missing checks, or record `changes_requested`. |
| `WRONG_ACTOR` | Have the recorded participant perform the operation. |
| `DATABASE_BUSY` | Wait for the transaction to finish, refresh state, then retry. |

Rejected operations roll back without adding history events. Agent/tool-call transcripts, not the registry, supplied the rejected-attempt evidence in the study. Actor labels and tokens support coordination, not authentication or protection against direct database/file edits.
