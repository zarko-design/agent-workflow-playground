# Isolated task-registry MVP

Archived tool documentation supplied to both comparison conditions. No production workflow integration.
Python 3.9+ and the standard library are sufficient; there are no dependencies to install.

## Implemented scope

- Persistent task state and structured JSON handoffs.
- Revision validation before starting, resuming, checking, submitting, reviewing and accepting work.
- A revision-bound work token, rotated on resume and invalidated by revision/rework/submission.
- Immutable submission IDs, including multiple submissions at the same task revision.
- A QA verdict bound to one specific task, revision and submission.
- Validated status transitions, atomic transactions, and chronological event history.
- Structured errors with machine-readable codes, details and recovery steps.

There is no default database. `--db` is mandatory and only `init` can create one.
The tool writes to that explicit SQLite database and its SQLite sidecar files. It reads
provided brief/report JSON files but never reads or edits game files itself.

## Review and run

Run these commands from this prototype directory:

```sh
python3 -m unittest -v test_taskctl
python3 demo.py
python3 taskctl.py --help
```

The tests and demo create disposable databases in temporary directories. They invoke
the actual CLI as well as the shared Python API. No real agent is contacted. The demo's
reports are explicitly synthetic; their passing values are not gameplay evidence.

The public package separates historical evaluation results from newly reproduced CLI verification.

## Brief format

See `examples/brief-v1.json` and `examples/brief-v2.json`. Required fields:

- `problem`, `goal`, `deliverable`: non-empty strings.
- `scope`: non-empty array of strings.
- `preserve`: array of strings, permitted to be empty.
- `acceptance_criteria`: non-empty array of unique `{id, description}` entries.
- Optional `constraints` and `inputs`: string arrays.

Unknown fields, duplicate JSON keys and nonstandard JSON constants are rejected.
The tool does not add the existing team's policies automatically: integration is deferred.

Reports contain `summary`, `checks`, `limitations`, and optional `artifacts`. Each check
has `criterion`, `result` (`pass`, `fail`, or `not_run`) and non-empty `evidence`.
A passing QA report must include a pass and evidence for every current criterion.
An implementation submission or changes-requested review may report incomplete checks.
Artifact entries are references only; file existence/content is not validated in this MVP.

## Commands

All commands begin with `python3 taskctl.py --db EXPLICIT_DATABASE_PATH`.

| Command | Required arguments | Result |
| --- | --- | --- |
| `init` | None | Create a new registry; compatible existing registries remain untouched. |
| `create TASK` | `--actor`, `--owner`, `--reviewer`, `--brief-file` | Create revision 1, ready. Creator is recorded as coordinator. |
| `list` | None | List tasks, revisions, states and assignments. |
| `show TASK` | None | Current brief, state, submission and review. |
| `brief TASK` | None | Structured handoff with exact current revision and before-work instructions. |
| `history TASK` | None | Accepted operations and preserved submission/review reports. |
| `start TASK` | `--actor`, `--revision` | Acknowledge current requirements and obtain a fresh work token. |
| `resume TASK` | `--actor`, `--revision`, `--work-token` | Validate before resuming and rotate the work token. |
| `check TASK` | `--actor`, `--revision`, `--work-token` | Read-only validation during work. |
| `submit TASK` | `--actor`, `--revision`, `--work-token`, `--report-file` | Create a new immutable submission ID and enter review. |
| `review TASK` | `--actor`, `--revision`, `--submission`, `--verdict`, `--report-file` | Designated reviewer records pass or changes_requested for the current submission. |
| `accept TASK` | `--actor`, `--revision`, `--submission` | Coordinator completes exactly the current, QA-approved submission. |
| `revise TASK` | `--actor`, `--revision`, `--reason`, `--brief-file` | Coordinator replaces requirements, increments revision and invalidates prior work/review validity. |
| `rework TASK` | `--actor`, `--revision`, `--reason` | Coordinator resets an active/reviewed attempt without changing requirements. Fresh start/submission/review required. |

`--revision` always means the revision the caller actually read, not a request to silently
use the latest version. On `revise`, it is the expected **old** revision; the tool returns
the new one. A caller must read and reconcile changed requirements before retrying.

Tokens are returned by `start` and `resume`; keep the latest response in the agent's
working context. Older tokens fail after a resume. If the token is lost, the coordinator
can use `rework` and the owner can start a fresh attempt. `show` does not grant a token.

## State and review rules

```text
ready --start--> in_progress --submit--> in_review --pass + accept--> done
                    ^                       |
                    |                       +--QA changes_requested--+
                    +-----------start <------ changes_requested <----+
```

- `start`: only ready or changes_requested.
- `resume` / `check` / `submit`: only in_progress with current revision and token.
- QA pass leaves the task in_review; the coordinator still has to accept.
- A failed QA review enters changes_requested. Starting again clears the old candidate.
- `revise`: allowed before done. Increments the revision, clears acknowledgement/token/
  current candidate, and enters changes_requested (or stays ready if never started).
- `rework`: allowed in_progress or in_review. Clears the active attempt/candidate at the
  same revision. Used for replacement work, a withdrawn approval, or lost-token recovery.
- `done` is terminal in this MVP. A later change needs a new task.
- Old submissions and reviews remain in history, but cannot approve a newer candidate.
- A submission can have one immutable verdict. Rework requires a new submission and review.
- Owner and reviewer must be different recorded participants.

SQLite `BEGIN IMMEDIATE` serializes mutations. Revision/state checks and all associated
writes/events occur inside the same transaction. Rejected operations leave task state
and event history unchanged. A timed-out database lock returns DATABASE_BUSY.
No automatic retries silently adopt a new revision.

## Response contract

Every normal command returns one JSON object on stdout. Exit 0 means success; exit 2
means a structured failure. Argument/JSON-file errors use the same failure envelope.
`--help` is the ordinary human-readable argparse help, not a protocol response.

```json
{
  "ok": false,
  "schema_version": 1,
  "operation": "resume",
  "error": {
    "code": "STALE_REVISION",
    "message": "The supplied revision is not the current task revision.",
    "details": {
      "task_id": "M-042",
      "supplied_revision": 1,
      "current_revision": 2,
      "status": "changes_requested"
    },
    "recovery": [
      "Stop work and read the current brief with brief or show.",
      "Reconcile the changed requirements; do not retry by changing only the revision number.",
      "The owner must start the revised work before editing or submitting; reviewers must inspect the current submission."
    ]
  }
}
```

Key errors include STALE_REVISION, INVALID_TRANSITION, WORK_VALIDATION_REQUIRED,
STALE_SUBMISSION (earlier requirements), OUTDATED_SUBMISSION (superseded candidate),
QA_APPROVAL_REQUIRED, INCOMPLETE_QA_APPROVAL, WRONG_ACTOR and DATABASE_BUSY.
Every failure includes a code, message, details object and non-empty recovery steps.

## Enforcement boundaries

Enforced through this interface: persistent task state, structured fields, valid
transitions, revision/attempt checks, recorded participant matching, submission-specific
QA approval, required reported checks, atomic updates and preserved history.

Still instructional or out of scope:

- Agents must actually call start/resume before doing work; the tool cannot stop shell
  edits, interrupt an agent, detect a real pause, or undo code already written.
- Actor names and work tokens are coordination metadata, not security credentials.
  Agents sharing a filesystem can bypass the CLI or directly alter the database.
- QA evidence is reported, not independently executed or semantically verified by the tool.
- Submission IDs identify immutable **reports**. Referenced files are not snapshotted
  or hashed; a file changing after approval is not detected by this smaller MVP.
- No file locks, scheduler, messaging, identity service, human-approval automation,
  assignment changes, Git integration, or game/workflow modifications are included.
- The database is local durable state, not an off-device backup or tamper-proof audit log.

This reference describes the tool contract at the time of the comparison; it is not the public case-study narrative.
