import copy
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from taskctl import APPLICATION_ID, run

HERE = Path(__file__).resolve().parent
BRIEF = {
    "problem": "The document review opportunity is unclear.",
    "goal": "Show Start review while submissions are open.",
    "scope": ["Contextual cue only"],
    "preserve": ["Existing settings, records, layouts and timing"],
    "acceptance_criteria": [
        {"id": "cue", "description": "Display the cue required by this revision."},
        {"id": "lifecycle", "description": "No cue during pause or retry."},
    ],
    "deliverable": "Implementation report and QA findings",
}
REPORT = {
    "summary": "Synthetic protocol-test report, not a gameplay test.",
    "artifacts": [],
    "checks": [
        {"criterion": "cue", "result": "pass", "evidence": "Synthetic test evidence for cue."},
        {"criterion": "lifecycle", "result": "pass", "evidence": "Synthetic test evidence for lifecycle."},
    ],
    "limitations": ["No actual game or agent was exercised."],
}


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "registry.sqlite"
        self.success("init")
        self.create()

    def success(self, op, **p):
        result = run(self.db, op, **p)
        self.assertTrue(result["ok"], result)
        return result["data"]

    def failure(self, code, op, **p):
        result = run(self.db, op, **p)
        self.assertFalse(result["ok"], result)
        self.assertEqual(result["error"]["code"], code, result)
        self.assertIsInstance(result["error"]["details"], dict)
        self.assertTrue(result["error"]["message"])
        self.assertTrue(result["error"]["recovery"])
        self.assertTrue(all(isinstance(s, str) and s for s in result["error"]["recovery"]))
        return result["error"]

    def create(self, task_id="M-042"):
        return self.success("create", task_id=task_id, actor="coordinator", owner="implementer", reviewer="reviewer", brief=copy.deepcopy(BRIEF))

    def start(self, revision=1, task_id="M-042"):
        return self.success("start", task_id=task_id, actor="implementer", revision=revision)["work_token"]

    def submit(self, token, revision=1, task_id="M-042"):
        result = self.success("submit", task_id=task_id, actor="implementer", revision=revision,
                              work_token=token, report=copy.deepcopy(REPORT))
        return result["current_submission_id"]

    def approve(self, submission_id, revision=1, task_id="M-042"):
        return self.success("review", task_id=task_id, actor="reviewer", revision=revision,
                            submission_id=submission_id, verdict="pass", report=copy.deepcopy(REPORT))

    def revise(self, revision=1):
        brief = copy.deepcopy(BRIEF)
        brief["goal"] = "Show Start review only with documents ready; otherwise Add documents."
        return self.success("revise", task_id="M-042", actor="coordinator", revision=revision,
                            brief=brief, reason="User clarified document-readiness rule.")

    def test_persistent_state_and_structured_handoff(self):
        shown = self.success("show", task_id="M-042")
        self.assertEqual((shown["revision"], shown["status"], shown["review_status"]), (1, "ready", "not_submitted"))
        handoff = self.success("brief", task_id="M-042")
        self.assertEqual(handoff["requirements"]["goal"], BRIEF["goal"])
        self.assertEqual(handoff["owner"], "implementer")
        self.assertIn("before_work", handoff)
        self.assertEqual(len(self.success("list")), 1)

    def test_happy_path_start_resume_submission_review_accept(self):
        token = self.start()
        self.success("check", task_id="M-042", actor="implementer", revision=1, work_token=token)
        token = self.success("resume", task_id="M-042", actor="implementer", revision=1, work_token=token)["work_token"]
        sub = self.submit(token)
        task = self.approve(sub)
        self.assertEqual((task["status"], task["review_status"]), ("in_review", "pass"))
        task = self.success("accept", task_id="M-042", actor="coordinator", revision=1, submission_id=sub)
        self.assertEqual(task["status"], "done")

    def test_resume_rotates_token_and_rejects_old_attempt(self):
        old = self.start()
        new = self.success("resume", task_id="M-042", actor="implementer", revision=1, work_token=old)["work_token"]
        self.assertNotEqual(old, new)
        for op in ("check", "resume", "submit"):
            with self.subTest(operation=op):
                self.failure("WORK_VALIDATION_REQUIRED", op, task_id="M-042", actor="implementer", revision=1,
                             work_token=old, report=REPORT)
        self.submit(new)

    def test_revision_checked_before_start(self):
        self.revise()
        self.failure("STALE_REVISION", "start", task_id="M-042", actor="implementer", revision=1)
        self.start(2)

    def test_revision_checked_before_resume_check_and_submit(self):
        token = self.start()
        self.revise()
        for op in ("resume", "check", "submit"):
            with self.subTest(operation=op):
                error = self.failure("STALE_REVISION", op, task_id="M-042", actor="implementer", revision=1,
                                     work_token=token, report=REPORT)
                self.assertEqual(error["details"]["current_revision"], 2)

    def test_changing_only_revision_does_not_acknowledge_new_brief(self):
        token = self.start()
        self.revise()
        self.failure("INVALID_TRANSITION", "submit", task_id="M-042", actor="implementer", revision=2,
                     work_token=token, report=REPORT)
        current = self.start(2)
        self.failure("WORK_VALIDATION_REQUIRED", "submit", task_id="M-042", actor="implementer", revision=2,
                     work_token=token, report=REPORT)
        self.submit(current, 2)

    def test_rejections_do_not_mutate_state_or_history(self):
        before = self.success("show", task_id="M-042")
        history = self.success("history", task_id="M-042")
        self.failure("STALE_REVISION", "start", task_id="M-042", actor="implementer", revision=9)
        self.assertEqual(self.success("show", task_id="M-042"), before)
        self.assertEqual(self.success("history", task_id="M-042"), history)

    def test_invalid_start_resume_submit_transitions(self):
        for op in ("resume", "submit"):
            with self.subTest(operation=op):
                self.failure("INVALID_TRANSITION", op, task_id="M-042", actor="implementer", revision=1,
                             work_token="none", report=REPORT)
        token = self.start()
        self.failure("INVALID_TRANSITION", "start", task_id="M-042", actor="implementer", revision=1)
        self.submit(token)
        for op in ("start", "resume", "submit"):
            with self.subTest(after_submission=op):
                self.failure("INVALID_TRANSITION", op, task_id="M-042", actor="implementer", revision=1,
                             work_token=token, report=REPORT)

    def test_review_rejection_allows_new_submission_same_revision(self):
        first = self.submit(self.start())
        report = copy.deepcopy(REPORT)
        report["checks"][0]["result"] = "fail"
        task = self.success("review", task_id="M-042", actor="reviewer", revision=1,
                            submission_id=first, verdict="changes_requested", report=report)
        self.assertEqual(task["status"], "changes_requested")
        second = self.submit(self.start())
        self.assertNotEqual(first, second)
        self.approve(second)
        self.success("accept", task_id="M-042", actor="coordinator", revision=1, submission_id=second)

    def replacement_after_approval(self):
        first = self.submit(self.start())
        self.approve(first)
        self.success("rework", task_id="M-042", actor="coordinator", revision=1, reason="Replace implementation without changing requirements.")
        second = self.submit(self.start())
        return first, second

    def test_outdated_qa_approval_cannot_accept_new_submission(self):
        first, second = self.replacement_after_approval()
        self.failure("OUTDATED_SUBMISSION", "accept", task_id="M-042", actor="coordinator", revision=1, submission_id=first)
        self.failure("QA_APPROVAL_REQUIRED", "accept", task_id="M-042", actor="coordinator", revision=1, submission_id=second)
        self.assertEqual(self.success("show", task_id="M-042")["review_status"], "pending")
        self.approve(second)
        self.success("accept", task_id="M-042", actor="coordinator", revision=1, submission_id=second)

    def test_outdated_review_rejected_even_with_current_revision(self):
        first, second = self.replacement_after_approval()
        error = self.failure("OUTDATED_SUBMISSION", "review", task_id="M-042", actor="reviewer", revision=1,
                             submission_id=first, verdict="pass", report=REPORT)
        self.assertEqual(error["details"]["current_submission_id"], second)

    def test_requirement_revision_invalidates_existing_approval(self):
        first = self.submit(self.start())
        self.approve(first)
        self.revise()
        self.failure("STALE_REVISION", "accept", task_id="M-042", actor="coordinator", revision=1, submission_id=first)
        self.failure("STALE_SUBMISSION", "accept", task_id="M-042", actor="coordinator", revision=2, submission_id=first)
        second = self.submit(self.start(2), 2)
        self.failure("QA_APPROVAL_REQUIRED", "accept", task_id="M-042", actor="coordinator", revision=2, submission_id=second)

    def test_revision_checked_before_qa_review(self):
        sub = self.submit(self.start())
        self.revise()
        self.failure("STALE_REVISION", "review", task_id="M-042", actor="reviewer", revision=1,
                     submission_id=sub, verdict="pass", report=REPORT)
        self.failure("STALE_SUBMISSION", "review", task_id="M-042", actor="reviewer", revision=2,
                     submission_id=sub, verdict="pass", report=REPORT)

    def test_accept_requires_current_qa_pass(self):
        sub = self.submit(self.start())
        self.failure("QA_APPROVAL_REQUIRED", "accept", task_id="M-042", actor="coordinator", revision=1, submission_id=sub)

    def test_review_pass_requires_all_criteria_pass_and_evidence(self):
        sub = self.submit(self.start())
        for variant in ("missing", "failed", "not_run", "empty_evidence"):
            with self.subTest(variant=variant):
                report = copy.deepcopy(REPORT)
                if variant == "missing": report["checks"].pop()
                elif variant == "empty_evidence": report["checks"][0]["evidence"] = ""
                else: report["checks"][0]["result"] = "fail" if variant == "failed" else "not_run"
                code = "INVALID_ARGUMENT" if variant == "empty_evidence" else "INCOMPLETE_QA_APPROVAL"
                self.failure(code, "review", task_id="M-042", actor="reviewer", revision=1,
                             submission_id=sub, verdict="pass", report=report)
        self.assertEqual(self.success("show", task_id="M-042")["review_status"], "pending")

    def test_actor_checks_for_owner_reviewer_and_coordinator(self):
        self.failure("WRONG_ACTOR", "start", task_id="M-042", actor="reviewer", revision=1)
        sub = self.submit(self.start())
        self.failure("WRONG_ACTOR", "review", task_id="M-042", actor="implementer", revision=1,
                     submission_id=sub, verdict="pass", report=REPORT)
        self.failure("WRONG_ACTOR", "accept", task_id="M-042", actor="reviewer", revision=1, submission_id=sub)
        self.failure("WRONG_ACTOR", "revise", task_id="M-042", actor="implementer", revision=1,
                     brief=BRIEF, reason="unauthorized")

    def test_owner_cannot_be_own_reviewer(self):
        self.failure("REVIEWER_MUST_DIFFER", "create", task_id="bad", actor="coordinator", owner="implementer", reviewer="implementer", brief=BRIEF)

    def test_submission_cannot_cross_task_boundary(self):
        first = self.submit(self.start())
        self.create("M-043")
        self.submit(self.start(task_id="M-043"), task_id="M-043")
        self.failure("SUBMISSION_TASK_MISMATCH", "review", task_id="M-043", actor="reviewer", revision=1,
                     submission_id=first, verdict="pass", report=REPORT)

    def test_duplicate_reviews_do_not_overwrite_evidence(self):
        sub = self.submit(self.start())
        self.approve(sub)
        self.failure("REVIEW_ALREADY_RECORDED", "review", task_id="M-042", actor="reviewer", revision=1,
                     submission_id=sub, verdict="changes_requested", report=REPORT)

    def test_done_is_terminal(self):
        sub = self.submit(self.start())
        self.approve(sub)
        self.success("accept", task_id="M-042", actor="coordinator", revision=1, submission_id=sub)
        for op, actor in [("start", "implementer"), ("rework", "coordinator"), ("revise", "coordinator"), ("accept", "coordinator")]:
            with self.subTest(operation=op):
                self.failure("INVALID_TRANSITION", op, task_id="M-042", actor=actor, revision=1,
                             reason="test", brief=BRIEF, submission_id=sub)

    def test_lost_token_recovery_requires_coordinator_rework(self):
        old = self.start()
        self.success("rework", task_id="M-042", actor="coordinator", revision=1, reason="Owner lost token; reset acknowledged attempt.")
        new = self.start()
        self.failure("WORK_VALIDATION_REQUIRED", "resume", task_id="M-042", actor="implementer", revision=1, work_token=old)
        self.submit(new)

    def test_submission_and_review_records_remain_immutable_in_history(self):
        first, second = self.replacement_after_approval()
        events = self.success("history", task_id="M-042")
        submitted = [e["details"]["submission_id"] for e in events if e["action"] == "submitted"]
        self.assertEqual(submitted, [first, second])
        reviewed = [e for e in events if e["action"] == "reviewed"]
        self.assertEqual(reviewed[0]["details"]["submission_id"], first)
        self.assertEqual(reviewed[0]["details"]["verdict"], "pass")

    def test_invalid_briefs_and_reports(self):
        broken = copy.deepcopy(BRIEF)
        broken["acceptance_criteria"].append(broken["acceptance_criteria"][0])
        self.failure("INVALID_BRIEF", "create", task_id="bad", actor="coordinator", owner="implementer", reviewer="reviewer", brief=broken)
        token = self.start()
        for report in [{}, {**REPORT, "checks": [{"criterion": "unknown", "result": "pass", "evidence": "x"}]}]:
            with self.subTest(report=report):
                self.failure("INVALID_REPORT", "submit", task_id="M-042", actor="implementer", revision=1, work_token=token, report=report)

    def test_duplicate_task_id_does_not_replace_existing_task(self):
        self.failure("TASK_EXISTS", "create", task_id="M-042", actor="coordinator", owner="other", reviewer="reviewer", brief=BRIEF)
        self.assertEqual(self.success("show", task_id="M-042")["owner"], "implementer")

    def test_unknown_task_and_submission_errors(self):
        self.failure("TASK_NOT_FOUND", "show", task_id="missing")
        self.submit(self.start())
        self.failure("SUBMISSION_NOT_FOUND", "review", task_id="M-042", actor="reviewer", revision=1,
                     submission_id="missing", verdict="pass", report=REPORT)

    def test_simultaneous_starts_have_one_winner(self):
        def attempt(_): return run(self.db, "start", task_id="M-042", actor="implementer", revision=1)
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(attempt, range(6)))
        self.assertEqual(sum(r["ok"] for r in results), 1)
        self.assertEqual({r["error"]["code"] for r in results if not r["ok"]}, {"INVALID_TRANSITION"})

    def test_simultaneous_revisions_reject_lost_update(self):
        def attempt(_): return run(self.db, "revise", task_id="M-042", actor="coordinator", revision=1, brief=BRIEF, reason="Revision race")
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(attempt, range(4)))
        self.assertEqual(sum(r["ok"] for r in results), 1)
        self.assertEqual({r["error"]["code"] for r in results if not r["ok"]}, {"STALE_REVISION"})

    def test_database_transaction_rolls_back_partial_operation(self):
        with sqlite3.connect(str(self.db)) as conn:
            conn.execute("CREATE TRIGGER reject_event BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT, 'injected event failure'); END")
        self.failure("DATABASE_ERROR", "start", task_id="M-042", actor="implementer", revision=1)
        shown = self.success("show", task_id="M-042")
        self.assertEqual(shown["status"], "ready")
        self.assertIsNone(shown["acknowledged_revision"])
        self.assertEqual(len(self.success("history", task_id="M-042")), 1)

    def test_database_busy_has_actionable_error(self):
        with sqlite3.connect(str(self.db), isolation_level=None) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try: self.failure("DATABASE_BUSY", "start", task_id="M-042", actor="implementer", revision=1)
            finally: conn.rollback()

    def test_missing_database_not_implicitly_created(self):
        target = Path(self.temp.name) / "missing.sqlite"
        response = run(target, "list")
        self.assertEqual(response["error"]["code"], "DATABASE_NOT_FOUND")
        self.assertFalse(target.exists())

    def test_init_is_idempotent_and_preserves_tasks(self):
        self.assertTrue(self.success("init")["already_initialized"])
        self.assertEqual(len(self.success("list")), 1)

    def test_init_refuses_foreign_database_without_modifying_it(self):
        path = Path(self.temp.name) / "foreign.sqlite"
        with sqlite3.connect(str(path)) as conn: conn.execute("CREATE TABLE unrelated(value TEXT)")
        before = hashlib.sha256(path.read_bytes()).hexdigest()
        result = run(path, "init")
        self.assertEqual(result["error"]["code"], "INVALID_DATABASE")
        self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)

    def test_schema_version_and_corruption_errors(self):
        with sqlite3.connect(str(self.db)) as conn: conn.execute("PRAGMA user_version=99")
        self.failure("INVALID_DATABASE", "show", task_id="M-042")
        bad = Path(self.temp.name) / "broken.sqlite"
        bad.write_text("not sqlite")
        self.assertEqual(run(bad, "list")["error"]["code"], "DATABASE_ERROR")


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "registry.sqlite"
        self.brief = self.root / "brief.json"
        self.report = self.root / "report.json"
        self.brief.write_text(json.dumps(BRIEF))
        self.report.write_text(json.dumps(REPORT))

    def cli(self, *args, expected=0):
        completed = subprocess.run([sys.executable, str(HERE / "taskctl.py"), "--db", str(self.db), *args],
                                   capture_output=True, text=True)
        self.assertEqual(completed.returncode, expected, completed.stdout + completed.stderr)
        self.assertEqual(completed.stderr, "")
        parsed = json.loads(completed.stdout)
        self.assertEqual(parsed["ok"], expected == 0)
        if expected:
            self.assertTrue(parsed["error"]["recovery"])
        return parsed

    def create(self):
        self.cli("init")
        self.cli("create", "M-042", "--actor", "coordinator", "--owner", "implementer", "--reviewer", "reviewer", "--brief-file", str(self.brief))

    def test_cli_roundtrip_persists_across_processes(self):
        self.create()
        token = self.cli("start", "M-042", "--actor", "implementer", "--revision", "1")["data"]["work_token"]
        token = self.cli("resume", "M-042", "--actor", "implementer", "--revision", "1", "--work-token", token)["data"]["work_token"]
        sub = self.cli("submit", "M-042", "--actor", "implementer", "--revision", "1", "--work-token", token,
                       "--report-file", str(self.report))["data"]["current_submission_id"]
        self.cli("review", "M-042", "--actor", "reviewer", "--revision", "1", "--submission", sub,
                 "--verdict", "pass", "--report-file", str(self.report))
        self.cli("accept", "M-042", "--actor", "coordinator", "--revision", "1", "--submission", sub)
        self.assertEqual(self.cli("show", "M-042")["data"]["status"], "done")

    def test_cli_stale_start_and_resume_are_structured(self):
        self.create()
        token = self.cli("start", "M-042", "--actor", "implementer", "--revision", "1")["data"]["work_token"]
        self.cli("revise", "M-042", "--actor", "coordinator", "--revision", "1", "--reason", "Changed brief", "--brief-file", str(self.brief))
        for op in ("start", "resume"):
            args = [op, "M-042", "--actor", "implementer", "--revision", "1"]
            if op == "resume": args += ["--work-token", token]
            with self.subTest(operation=op):
                result = self.cli(*args, expected=2)
                self.assertEqual(result["error"]["code"], "STALE_REVISION")

    def test_cli_argument_errors_are_json(self):
        for args in [("unknown",), ("start", "M-042"), ("start", "M-042", "--actor", "implementer", "--revision", "abc")]:
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args, expected=2)["error"]["code"], "INVALID_ARGUMENT")

    def test_cli_invalid_json_files_are_actionable(self):
        self.cli("init")
        for content in ['{"goal":', '{"goal":"one","goal":"two"}', '{"goal":NaN}']:
            with self.subTest(content=content):
                self.brief.write_text(content)
                response = self.cli("create", "M-042", "--actor", "coordinator", "--owner", "implementer", "--reviewer", "reviewer", "--brief-file", str(self.brief), expected=2)
                self.assertEqual(response["error"]["code"], "INVALID_JSON_FILE")
                self.assertEqual(self.cli("list")["data"], [])

    def test_cli_database_path_required(self):
        p = subprocess.run([sys.executable, str(HERE / "taskctl.py"), "list"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["error"]["code"], "INVALID_ARGUMENT")
        self.assertEqual(p.stderr, "")

    def test_demonstration_replays_failures_and_recovery(self):
        completed = subprocess.run([sys.executable, str(HERE / "demo.py")], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        result = json.loads(completed.stdout)
        self.assertTrue(result["synthetic_demo"])
        self.assertTrue(result["database_disposed"])
        self.assertFalse(result["game_modified"])
        self.assertEqual(result["final_status"], "done")
        errors = [step["result"]["error"]["code"] for step in result["steps"] if not step["result"]["ok"]]
        self.assertEqual(errors, ["STALE_REVISION", "STALE_REVISION", "OUTDATED_SUBMISSION", "OUTDATED_SUBMISSION", "QA_APPROVAL_REQUIRED"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
