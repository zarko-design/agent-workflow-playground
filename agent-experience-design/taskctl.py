#!/usr/bin/env python3
"""Isolated, stdlib-only task protocol. No game edits or agent dispatch."""
import argparse
import json
import os
import re
import sqlite3
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

VERSION = 1
APPLICATION_ID = 0x4D4F4348
STATES = ("ready", "in_progress", "in_review", "changes_requested", "done")
READ_OPERATIONS = {"show", "brief", "history", "list", "check"}
OPERATIONS = READ_OPERATIONS | {
    "create", "start", "resume", "submit", "review", "accept", "revise", "rework"
}
SCHEMA = [
    """CREATE TABLE tasks (
        id TEXT PRIMARY KEY, revision INTEGER NOT NULL CHECK(revision > 0),
        status TEXT NOT NULL CHECK(status IN
            ('ready','in_progress','in_review','changes_requested','done')),
        owner TEXT NOT NULL, reviewer TEXT NOT NULL, coordinator TEXT NOT NULL,
        brief_json TEXT NOT NULL, acknowledged_revision INTEGER, work_token TEXT,
        current_submission_id TEXT, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
        CHECK(owner <> reviewer))""",
    """CREATE TABLE submissions (
        id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
        revision INTEGER NOT NULL, owner TEXT NOT NULL, report_json TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
    """CREATE TABLE reviews (
        id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
        submission_id TEXT NOT NULL UNIQUE REFERENCES submissions(id),
        revision INTEGER NOT NULL, reviewer TEXT NOT NULL,
        verdict TEXT NOT NULL CHECK(verdict IN ('pass','changes_requested')),
        report_json TEXT NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE events (
        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT NOT NULL REFERENCES tasks(id), revision INTEGER NOT NULL,
        actor TEXT NOT NULL, action TEXT NOT NULL, details_json TEXT NOT NULL,
        created_at TEXT NOT NULL)""",
]


class ProtocolError(Exception):
    def __init__(self, code, message, details=None, recovery=None):
        super().__init__(message)
        self.payload = {
            "code": code, "message": message, "details": details or {},
            "recovery": recovery or ["Read the current task with show and correct the request."],
        }


def fail(code, message, details=None, recovery=None):
    raise ProtocolError(code, message, details, recovery)


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def identifier(prefix):
    return prefix + "_" + uuid.uuid4().hex


def text(value, field):
    if not isinstance(value, str) or not value.strip():
        fail("INVALID_ARGUMENT", field + " must be a non-empty string.", {"field": field})
    return value.strip()


def string_list(value, field, nonempty=False):
    if not isinstance(value, list) or (nonempty and not value):
        fail("INVALID_ARGUMENT", field + " must be an array" +
             (" containing at least one item." if nonempty else "."), {"field": field})
    return [text(item, field) for item in value]


def validate_brief(value):
    required = {"problem", "goal", "scope", "preserve", "acceptance_criteria", "deliverable"}
    optional = {"constraints", "inputs"}
    if not isinstance(value, dict) or required - value.keys() or value.keys() - required - optional:
        fail("INVALID_BRIEF", "Brief fields do not match the handoff schema.", {
            "required_fields": sorted(required), "optional_fields": sorted(optional),
        }, ["Use the example brief, fill every required field, and remove unknown fields."])
    result = {key: text(value[key], key) for key in ("problem", "goal", "deliverable")}
    for key in ("scope", "preserve", "constraints", "inputs"):
        result[key] = string_list(value.get(key, []), key, nonempty=key == "scope")
    criteria = value["acceptance_criteria"]
    if not isinstance(criteria, list) or not criteria:
        fail("INVALID_BRIEF", "At least one acceptance criterion is required.")
    result["acceptance_criteria"] = []
    seen = set()
    for criterion in criteria:
        if not isinstance(criterion, dict) or set(criterion) != {"id", "description"}:
            fail("INVALID_BRIEF", "Each criterion needs only id and description.")
        key = text(criterion["id"], "criterion.id")
        if key in seen:
            fail("INVALID_BRIEF", "Criterion IDs must be unique.", {"criterion_id": key})
        seen.add(key)
        result["acceptance_criteria"].append({
            "id": key, "description": text(criterion["description"], "criterion.description")
        })
    return result


def validate_report(value, brief, require_pass=False):
    required = {"summary", "checks", "limitations"}
    if not isinstance(value, dict) or required - value.keys() or value.keys() - required - {"artifacts"}:
        fail("INVALID_REPORT", "Report needs summary, checks, limitations; artifacts is optional.")
    result = {"summary": text(value["summary"], "summary"),
              "limitations": string_list(value["limitations"], "limitations"),
              "artifacts": string_list(value.get("artifacts", []), "artifacts"), "checks": []}
    if not isinstance(value["checks"], list):
        fail("INVALID_REPORT", "checks must be an array.")
    expected = {item["id"] for item in brief["acceptance_criteria"]}
    found = {}
    for check in value["checks"]:
        if not isinstance(check, dict) or set(check) != {"criterion", "result", "evidence"}:
            fail("INVALID_REPORT", "Each check needs criterion, result, and evidence.")
        key = text(check["criterion"], "criterion")
        outcome = check["result"]
        if key not in expected or key in found or outcome not in ("pass", "fail", "not_run"):
            fail("INVALID_REPORT", "Unknown/duplicate criterion or invalid check result.",
                 {"criterion": key, "expected_criteria": sorted(expected)})
        found[key] = outcome
        result["checks"].append({"criterion": key, "result": outcome,
                                 "evidence": text(check["evidence"], "evidence")})
    if require_pass:
        missing = sorted(expected - found.keys())
        unsuccessful = sorted(key for key, outcome in found.items() if outcome != "pass")
        if missing or unsuccessful:
            fail("INCOMPLETE_QA_APPROVAL", "A pass needs evidence and a passing result for every criterion.",
                 {"missing_criteria": missing, "nonpassing_criteria": unsuccessful},
                 ["Perform the outstanding checks, or record changes_requested with the findings.",
                  "Do not label unperformed checks as passing."])
    return result


class Registry:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.is_file():
            fail("DATABASE_NOT_FOUND", "No registry exists at this path.", {"database": str(self.path)},
                 ["Run init with an explicit isolated database path, then retry."])
        self.db = sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True,
                                  timeout=3, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        try:
            self.db.execute("PRAGMA foreign_keys=ON")
            app_id = self.db.execute("PRAGMA application_id").fetchone()[0]
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            tables = {row[0] for row in self.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if app_id != APPLICATION_ID or version != VERSION or not {
                "tasks", "submissions", "reviews", "events"
            }.issubset(tables):
                fail("INVALID_DATABASE", "This is not a compatible task registry.",
                     {"database": str(self.path), "schema_version": version},
                     ["Select a database created by this MVP. Existing databases are never migrated or overwritten."])
        except Exception:
            self.db.close()
            raise

    @contextmanager
    def transaction(self, read_only=False):
        self.db.execute("BEGIN" if read_only else "BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

    def task(self, p):
        task_id = text(p.get("task_id"), "task_id")
        task = self.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not task:
            fail("TASK_NOT_FOUND", "Task does not exist.", {"task_id": task_id},
                 ["Run list and check the task ID; do not recreate an unknown task automatically."])
        return dict(task)

    def authorize(self, p, task, role):
        actor = text(p.get("actor"), "actor")
        if actor != task[role]:
            fail("WRONG_ACTOR", "The recorded " + role + " must perform this operation.",
                 {"actor": actor, "required_actor": task[role], "task_id": task["id"]},
                 ["Ask the recorded participant to perform the operation. Do not impersonate that participant."])

    def revision(self, p, task):
        rev = p.get("revision")
        if isinstance(rev, bool) or not isinstance(rev, int) or rev < 1:
            fail("INVALID_ARGUMENT", "revision must be a positive integer.")
        if rev != task["revision"]:
            fail("STALE_REVISION", "The supplied revision is not the current task revision.",
                 {"task_id": task["id"], "supplied_revision": rev,
                  "current_revision": task["revision"], "status": task["status"]},
                 ["Stop work and read the current brief with brief or show.",
                  "Reconcile the changed requirements; do not retry by changing only the revision number.",
                  "The owner must start the revised work before editing or submitting; reviewers must inspect the current submission."])

    def status(self, task, operation, allowed):
        if task["status"] not in allowed:
            fail("INVALID_TRANSITION", "Operation is not permitted in the current task status.",
                 {"task_id": task["id"], "operation": operation,
                  "current_status": task["status"], "allowed_statuses": list(allowed)},
                 ["Read show to see the current task and review state.",
                  "Resume only in_progress work. Start ready or changes_requested work.",
                  "For an in_review replacement, ask the coordinator to use rework; done is terminal."])

    def work(self, p, task, operation):
        self.revision(p, task)
        self.authorize(p, task, "owner")
        self.status(task, operation, ("in_progress",))
        if (task["acknowledged_revision"] != task["revision"] or not task["work_token"] or
                p.get("work_token") != task["work_token"]):
            fail("WORK_VALIDATION_REQUIRED", "A current start/resume work token is required.",
                 {"task_id": task["id"], "current_revision": task["revision"]},
                 ["Use the token returned by the latest successful start or resume for this task.",
                  "If the token is unavailable, ask the coordinator to reset in-progress work with rework.",
                  "Never reuse a token from an earlier attempt or another task."])

    def candidate(self, p, task):
        submission_id = text(p.get("submission_id"), "submission_id")
        row = self.db.execute("SELECT * FROM submissions WHERE id=?", (submission_id,)).fetchone()
        if not row:
            fail("SUBMISSION_NOT_FOUND", "Submission does not exist.", {"submission_id": submission_id},
                 ["Read show/history and use the exact current submission ID."])
        if row["task_id"] != task["id"]:
            fail("SUBMISSION_TASK_MISMATCH", "Submission belongs to another task.",
                 {"task_id": task["id"], "submission_id": submission_id})
        if row["revision"] != task["revision"]:
            fail("STALE_SUBMISSION", "Submission was produced for superseded requirements.",
                 {"submission_id": submission_id, "submission_revision": row["revision"],
                  "current_revision": task["revision"]},
                 ["Have the owner implement and submit the current revision, then review that new submission."])
        if task["current_submission_id"] != submission_id:
            fail("OUTDATED_SUBMISSION", "This submission is no longer the current review candidate.",
                 {"submission_id": submission_id, "current_submission_id": task["current_submission_id"],
                  "current_revision": task["revision"]},
                 ["Read show to identify the current candidate; if none exists, wait for a fresh submission.",
                  "Review the new submission independently. An earlier approval cannot be carried forward."])
        return dict(row)

    def event(self, task_id, rev, actor, action, details):
        self.db.execute("INSERT INTO events(task_id,revision,actor,action,details_json,created_at) VALUES(?,?,?,?,?,?)",
                        (task_id, rev, actor, action, json.dumps(details), timestamp()))

    def update(self, task_id, **fields):
        fields["updated_at"] = timestamp()
        # Field names are internal constants, never supplied as SQL by callers.
        self.db.execute("UPDATE tasks SET " + ",".join(key + "=?" for key in fields) + " WHERE id=?",
                        (*fields.values(), task_id))

    def view(self, task_id):
        task = self.task({"task_id": task_id})
        task["brief"] = json.loads(task.pop("brief_json"))
        task.pop("work_token")  # Only start/resume returns operational work tokens.
        task["current_submission"] = None
        task["review_status"] = "not_submitted"
        if task["current_submission_id"]:
            sub = dict(self.db.execute("SELECT * FROM submissions WHERE id=?", (task["current_submission_id"],)).fetchone())
            sub["report"] = json.loads(sub.pop("report_json"))
            review = self.db.execute("SELECT * FROM reviews WHERE submission_id=?", (sub["id"],)).fetchone()
            sub["review"] = None
            if review:
                sub["review"] = dict(review)
                sub["review"]["report"] = json.loads(sub["review"].pop("report_json"))
            task["current_submission"] = sub
            task["review_status"] = review["verdict"] if review else "pending"
        return task

    def execute(self, operation, p):
        if operation == "list":
            return [dict(row) for row in self.db.execute(
                "SELECT id,revision,status,owner,reviewer,current_submission_id FROM tasks ORDER BY created_at,id")]
        if operation == "create":
            task_id = text(p.get("task_id"), "task_id")
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", task_id):
                fail("INVALID_ARGUMENT", "Task ID must be 1–80 letters, digits, dots, underscores or hyphens.")
            owner, reviewer, actor = [text(p.get(k), k) for k in ("owner", "reviewer", "actor")]
            if owner == reviewer:
                fail("REVIEWER_MUST_DIFFER", "Owner and reviewer must be different recorded participants.")
            brief = validate_brief(p.get("brief"))
            if self.db.execute("SELECT 1 FROM tasks WHERE id=?", (task_id,)).fetchone():
                fail("TASK_EXISTS", "Task ID already exists.", {"task_id": task_id},
                     ["Read the existing task with show. Use revise for authorized requirement changes."])
            now = timestamp()
            self.db.execute("INSERT INTO tasks(id,revision,status,owner,reviewer,coordinator,brief_json,created_at,updated_at) VALUES(?,1,'ready',?,?,?,?,?,?)",
                            (task_id, owner, reviewer, actor, json.dumps(brief), now, now))
            self.event(task_id, 1, actor, "created", {"brief": brief, "owner": owner, "reviewer": reviewer})
            return self.view(task_id)

        task = self.task(p)
        task_id = task["id"]
        if operation == "show":
            return self.view(task_id)
        if operation == "brief":
            return {"task_id": task_id, "revision": task["revision"], "status": task["status"],
                    "owner": task["owner"], "reviewer": task["reviewer"],
                    "coordinator": task["coordinator"], "requirements": json.loads(task["brief_json"]),
                    "before_work": ["Read these requirements before start or resume.",
                                    "Use start for ready/changes_requested, resume for in_progress.",
                                    "Supply this exact revision; stop and refresh on any validation error."]}
        if operation == "history":
            result = []
            for row in self.db.execute("SELECT * FROM events WHERE task_id=? ORDER BY sequence", (task_id,)):
                item = dict(row)
                item["details"] = json.loads(item.pop("details_json"))
                result.append(item)
            return result

        if operation in ("check", "resume", "submit"):
            self.work(p, task, operation)
            if operation in ("check", "resume"):
                token = task["work_token"]
                if operation == "resume":
                    token = identifier("work")
                    self.update(task_id, work_token=token)
                    self.event(task_id, task["revision"], p["actor"], "resumed", {})
                return {"task_id": task_id, "revision": task["revision"], "status": "in_progress",
                        "validated": True, "work_token": token}
            report = validate_report(p.get("report"), json.loads(task["brief_json"]))
            sub_id = identifier("submission")
            self.db.execute("INSERT INTO submissions VALUES(?,?,?,?,?,?)",
                            (sub_id, task_id, task["revision"], p["actor"], json.dumps(report), timestamp()))
            self.update(task_id, status="in_review", current_submission_id=sub_id, work_token=None)
            self.event(task_id, task["revision"], p["actor"], "submitted", {"submission_id": sub_id, "report": report})
            return self.view(task_id)

        self.revision(p, task)
        if operation == "start":
            self.authorize(p, task, "owner")
            self.status(task, operation, ("ready", "changes_requested"))
            token = identifier("work")
            self.update(task_id, status="in_progress", acknowledged_revision=task["revision"],
                        work_token=token, current_submission_id=None)
            self.event(task_id, task["revision"], p["actor"], "started", {})
            return {"task": self.view(task_id), "validated": True, "work_token": token}
        if operation in ("revise", "rework"):
            self.authorize(p, task, "coordinator")
            allowed = ("ready", "in_progress", "in_review", "changes_requested") if operation == "revise" else ("in_progress", "in_review")
            self.status(task, operation, allowed)
            reason = text(p.get("reason"), "reason")
            revision = task["revision"] + (operation == "revise")
            fields = {"revision": revision, "status": "ready" if task["status"] == "ready" else "changes_requested",
                      "acknowledged_revision": None, "work_token": None, "current_submission_id": None}
            details = {"reason": reason, "invalidated_submission_id": task["current_submission_id"]}
            if operation == "revise":
                brief = validate_brief(p.get("brief"))
                fields["brief_json"] = json.dumps(brief)
                details["brief"] = brief
            self.update(task_id, **fields)
            self.event(task_id, revision, p["actor"], operation, details)
            return self.view(task_id)
        if operation in ("review", "accept"):
            self.authorize(p, task, "reviewer" if operation == "review" else "coordinator")
            sub = self.candidate(p, task)
            self.status(task, operation, ("in_review",))
            existing = self.db.execute("SELECT * FROM reviews WHERE submission_id=?", (sub["id"],)).fetchone()
            if operation == "review":
                if existing:
                    fail("REVIEW_ALREADY_RECORDED", "A verdict already exists for this immutable submission.",
                         {"submission_id": sub["id"], "review_id": existing["id"]},
                         ["Read the recorded verdict. For corrected work or a replacement review, ask the coordinator for rework and a fresh submission."])
                verdict = p.get("verdict")
                if verdict not in ("pass", "changes_requested"):
                    fail("INVALID_ARGUMENT", "verdict must be pass or changes_requested.")
                report = validate_report(p.get("report"), json.loads(task["brief_json"]), verdict == "pass")
                review_id = identifier("review")
                self.db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?,?,?)",
                                (review_id, task_id, sub["id"], task["revision"], p["actor"], verdict,
                                 json.dumps(report), timestamp()))
                self.update(task_id, status="in_review" if verdict == "pass" else "changes_requested")
                self.event(task_id, task["revision"], p["actor"], "reviewed",
                           {"review_id": review_id, "submission_id": sub["id"], "verdict": verdict, "report": report})
            else:
                if not existing or existing["verdict"] != "pass" or existing["revision"] != task["revision"]:
                    fail("QA_APPROVAL_REQUIRED", "The current submission has no valid passing review.",
                         {"task_id": task_id, "submission_id": sub["id"], "revision": task["revision"]},
                         ["Ask the designated reviewer to review this exact submission against the current brief.",
                          "An approval for another submission, even at the same revision, is insufficient."])
                self.update(task_id, status="done")
                self.event(task_id, task["revision"], p["actor"], "accepted",
                           {"submission_id": sub["id"], "review_id": existing["id"]})
            return self.view(task_id)
        fail("INVALID_ARGUMENT", "Unknown operation.", {"operation": operation})


def initialize(path):
    target = Path(path).resolve()
    if target.exists():
        registry = Registry(target)
        registry.db.close()
        return {"database": str(target), "already_initialized": True}
    # Explicit init is the only operation allowed to create a database.
    fd = os.open(str(target), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    db = sqlite3.connect(str(target), isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        for statement in SCHEMA:
            db.execute(statement)
        db.execute("PRAGMA application_id=" + str(APPLICATION_ID))
        db.execute("PRAGMA user_version=" + str(VERSION))
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
    return {"database": str(target), "already_initialized": False}


def error_response(exc, operation):
    return {"ok": False, "schema_version": VERSION, "operation": operation, "error": exc.payload}


def run(database, operation, **params):
    """Public API shared by CLI, tests and demo; rejected operations roll back."""
    registry = None
    try:
        if operation == "init":
            data = initialize(database)
        elif operation in OPERATIONS:
            registry = Registry(database)
            with registry.transaction(operation in READ_OPERATIONS):
                data = registry.execute(operation, params)
        else:
            fail("INVALID_ARGUMENT", "Unknown operation.", {"operation": operation})
        return {"ok": True, "schema_version": VERSION, "operation": operation, "data": data}
    except ProtocolError as exc:
        return error_response(exc, operation)
    except sqlite3.Error as exc:
        busy = "locked" in str(exc).lower() or "busy" in str(exc).lower()
        return error_response(ProtocolError(
            "DATABASE_BUSY" if busy else "DATABASE_ERROR", str(exc), {"database": str(database)},
            ["No operation was accepted. Retry after the current transaction finishes; refresh task state first."] if busy else
            ["No operation was accepted. Check that this is the intended registry and inspect the database error; do not overwrite it."]), operation)
    except OSError as exc:
        return error_response(ProtocolError("IO_ERROR", str(exc), {"database": str(database)},
                                           ["Check the path and access permissions. Create the parent directory before init."]), operation)
    finally:
        if registry:
            registry.db.close()


class Parser(argparse.ArgumentParser):
    def error(self, message):
        fail("INVALID_ARGUMENT", message, recovery=["Run --help or COMMAND --help, then correct the arguments."])


def report_help(operation):
    """Contextual documentation only; validation remains in validate_report."""
    if operation == "submit":
        rules = """SUBMISSION RULES
  The task must be in_progress, with a current revision and work token.
  Checks may be incomplete, including an empty checks array.
  Individual results may be pass, fail, or not_run.
  Success creates a submission ID and enters in_review, not QA approval."""
    else:
        rules = """REVIEW RULES
  The task must be in_review; the revision and submission must be current.
  A submission can have only one recorded review.

  verdict=pass:
    Include every current acceptance criterion exactly once.
    Every check needs result=pass and non-empty evidence.
    The task remains in_review until the coordinator accepts it.

  verdict=changes_requested:
    Checks may be incomplete or include fail/not_run.
    The task enters changes_requested.

  The overall --verdict is separate from each check's result."""
    example_path = Path(__file__).resolve().parent / "examples" / "synthetic-report.json"
    return rules + """

REPORT FORMAT
  --report-file must contain one UTF-8 JSON object.

  Required fields:
    summary       Non-empty string describing the submission or review.
    checks        Array of check objects; see below.
    limitations   Array of non-empty strings. Use [] if none.

  Optional fields:
    artifacts     Array of non-empty reference strings, such as file paths.
                  May be omitted or []. Referenced files are not validated.

  Each checks entry must contain exactly:
    criterion     A current acceptance_criteria[].id from the task brief.
    result        Exactly one of: "pass", "fail", "not_run".
    evidence      Non-empty string describing the check or why it was not run.

  Validation:
    No other top-level fields or check fields are allowed.
    Criterion IDs must belong to the current task; do not repeat an ID.
    Whitespace-only strings are not valid non-empty strings.
    Duplicate JSON keys and NaN/Infinity values are rejected.
    Required fields must be present even when their arrays are empty.

INLINE JSON EXAMPLE
  Valid for the bundled example task with criteria "cue" and "lifecycle".
  For your task, replace the IDs and evidence with its actual findings.
  A QA pass must cover ALL of your task's current criteria.

{
  "summary": "Illustrative report for the bundled example task.",
  "checks": [
    {"criterion": "cue", "result": "pass", "evidence": "Example evidence for cue."},
    {"criterion": "lifecycle", "result": "pass", "evidence": "Example evidence for lifecycle."}
  ],
  "limitations": ["Illustrative only; no game was tested."],
  "artifacts": []
}

EXAMPLE FILE
  """ + str(example_path) + "\n  Synthetic illustration only, not completed QA for your task."


def parser():
    p = Parser(description=__doc__)
    p.add_argument("--db", required=True, help="Explicit registry path; no default or automatic creation")
    sub = p.add_subparsers(dest="operation", required=True)
    for op in ["init", "list", "create", "show", "brief", "history", "start", "resume", "check", "submit", "review", "accept", "revise", "rework"]:
        contextual = op in {"submit", "review"}
        presentation = {}
        argument_help = {}
        if contextual:
            presentation = {
                "description": "Submit a report for review." if op == "submit" else "Record a review of one specific submission.",
                "epilog": report_help(op),
                "formatter_class": argparse.RawDescriptionHelpFormatter,
            }
            argument_help = {
                "task_id": "Task to submit or review.",
                "actor": "The task's recorded owner." if op == "submit" else "The task's recorded reviewer.",
                "revision": "The requirements revision you read and checked.",
                "work_token": "Your latest token from start or resume.",
                "report_file": "Path to a UTF-8 JSON report; see REPORT FORMAT below.",
                "submission": "The exact current submission being reviewed.",
                "verdict": "Overall decision, separate from each check's result.",
            }
        cmd = sub.add_parser(op, **presentation)
        if op not in ("init", "list"):
            cmd.add_argument("task_id", help=argument_help.get("task_id"))
        if op not in READ_OPERATIONS | {"init"} or op == "check":
            cmd.add_argument("--actor", required=True, help=argument_help.get("actor"))
        if op in {"start", "resume", "check", "submit", "review", "accept", "revise", "rework"}:
            cmd.add_argument("--revision", type=int, required=True, help=argument_help.get("revision"))
        if op in {"resume", "check", "submit"}:
            cmd.add_argument("--work-token", required=True, help=argument_help.get("work_token"))
        if op in {"create", "revise"}:
            cmd.add_argument("--brief-file", required=True)
        if op == "create":
            cmd.add_argument("--owner", required=True)
            cmd.add_argument("--reviewer", required=True)
        if op in {"revise", "rework"}:
            cmd.add_argument("--reason", required=True)
        if op in {"submit", "review"}:
            cmd.add_argument("--report-file", required=True, help=argument_help.get("report_file"))
        if op in {"review", "accept"}:
            cmd.add_argument("--submission", dest="submission_id", required=True, help=argument_help.get("submission"))
        if op == "review":
            cmd.add_argument("--verdict", choices=("pass", "changes_requested"), required=True, help=argument_help.get("verdict"))
    return p


def load_json(path):
    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate JSON key: " + key)
            result[key] = value
        return result
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique_pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError("Invalid JSON constant: " + value)))
    except (ValueError, OSError) as exc:
        fail("INVALID_JSON_FILE", "Cannot read a valid JSON document.", {"path": str(path), "reason": str(exc)},
             ["Correct the UTF-8 JSON file, remove duplicate keys/nonstandard constants, and retry."])


def main(argv=None):
    operation = None
    try:
        args = vars(parser().parse_args(argv))
        operation, database = args.pop("operation"), args.pop("db")
        for field in ("brief", "report"):
            if field + "_file" in args:
                args[field] = load_json(args.pop(field + "_file"))
        result = run(database, operation, **args)
    except ProtocolError as exc:
        result = error_response(exc, operation)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
