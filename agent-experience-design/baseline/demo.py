#!/usr/bin/env python3
"""Replay the document-review protocol using only a disposable registry and fake reports."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def demonstrate():
    transcript = []
    with tempfile.TemporaryDirectory(prefix="task-registry-demo-") as directory:
        database = Path(directory) / "demo.sqlite"

        def invoke(action, operation, *args, expected_error=None):
            process = subprocess.run(
                [sys.executable, str(HERE / "taskctl.py"), "--db", str(database), operation, *args],
                capture_output=True, text=True,
            )
            response = json.loads(process.stdout)
            assert process.stderr == "", process.stderr
            assert process.returncode == (2 if expected_error else 0), response
            if expected_error:
                assert not response["ok"] and response["error"]["code"] == expected_error, response
                visible = response
            else:
                assert response["ok"], response
                data = response["data"]
                view = data.get("task", data) if isinstance(data, dict) else data
                if operation == "brief":
                    visible = {"ok": True, "handoff": data}
                elif isinstance(view, dict):
                    visible = {"ok": True, "state": {
                        key: view[key] for key in ("id", "task_id", "revision", "status", "review_status", "current_submission_id", "validated")
                        if key in view
                    }}
                else:
                    visible = {"ok": True, "data": view}
            transcript.append({"step": len(transcript) + 1, "action": action,
                               "operation": operation, "result": visible})
            return response.get("data")

        task = "M-042"
        report = str(HERE / "examples/synthetic-report.json")
        invoke("Create disposable registry", "init")
        invoke("Coordinator records the original handoff", "create", task, "--actor", "coordinator", "--owner", "implementer", "--reviewer", "reviewer",
               "--brief-file", str(HERE / "examples/brief-v1.json"))
        invoke("Implementer reads the structured handoff", "brief", task)
        token = invoke("Implementer validates before starting revision 1", "start", task, "--actor", "implementer", "--revision", "1")["work_token"]
        invoke("Coordinator records the clarified document requirement as revision 2", "revise", task, "--actor", "coordinator", "--revision", "1",
               "--reason", "The user clarified that the cue must reflect document readiness.", "--brief-file", str(HERE / "examples/brief-v2.json"))
        invoke("Stale resume is rejected before work can be acknowledged", "resume", task, "--actor", "implementer", "--revision", "1",
               "--work-token", token, expected_error="STALE_REVISION")
        invoke("Stale submission is also rejected", "submit", task, "--actor", "implementer", "--revision", "1",
               "--work-token", token, "--report-file", report, expected_error="STALE_REVISION")
        invoke("Implementer rereads the revised handoff", "brief", task)
        token = invoke("Implementer acknowledges revision 2 and starts again", "start", task, "--actor", "implementer", "--revision", "2")["work_token"]
        first = invoke("Implementer submits candidate A", "submit", task, "--actor", "implementer", "--revision", "2",
                       "--work-token", token, "--report-file", report)["current_submission_id"]
        invoke("QA approves candidate A specifically", "review", task, "--actor", "reviewer", "--revision", "2", "--submission", first,
               "--verdict", "pass", "--report-file", report)
        invoke("Coordinator requests a replacement without changing the requirements", "rework", task, "--actor", "coordinator", "--revision", "2",
               "--reason", "A replacement implementation needs a fresh submission and review.")
        token = invoke("Implementer starts the replacement attempt", "start", task, "--actor", "implementer", "--revision", "2")["work_token"]
        token = invoke("Implementer revalidates before resuming the same attempt", "resume", task, "--actor", "implementer", "--revision", "2",
                       "--work-token", token)["work_token"]
        second = invoke("Implementer submits candidate B at the same revision", "submit", task, "--actor", "implementer", "--revision", "2",
                        "--work-token", token, "--report-file", report)["current_submission_id"]
        assert first != second
        invoke("A late review of candidate A is rejected", "review", task, "--actor", "reviewer", "--revision", "2", "--submission", first,
               "--verdict", "pass", "--report-file", report, expected_error="OUTDATED_SUBMISSION")
        invoke("The old approved candidate cannot complete the task", "accept", task, "--actor", "coordinator", "--revision", "2",
               "--submission", first, expected_error="OUTDATED_SUBMISSION")
        invoke("Candidate A's approval cannot approve candidate B", "accept", task, "--actor", "coordinator", "--revision", "2",
               "--submission", second, expected_error="QA_APPROVAL_REQUIRED")
        invoke("QA reviews and approves candidate B", "review", task, "--actor", "reviewer", "--revision", "2", "--submission", second,
               "--verdict", "pass", "--report-file", report)
        final = invoke("Coordinator accepts exactly the reviewed candidate B", "accept", task, "--actor", "coordinator", "--revision", "2", "--submission", second)
        assert final["status"] == "done" and final["current_submission_id"] == second
    return {"synthetic_demo": True, "game_modified": False, "agents_contacted": False,
            "database_disposed": not database.exists(), "final_status": "done", "steps": transcript}


if __name__ == "__main__":
    print(json.dumps(demonstrate(), ensure_ascii=False, indent=2))
