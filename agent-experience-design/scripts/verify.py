#!/usr/bin/env python3
"""Verify the public export locally; never launches agents or uses the network."""
import argparse
import ast
import csv
import hashlib
import importlib.util
import itertools
import json
import os
import platform
import re
import sqlite3
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "verification"
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def execute(directory, *arguments):
    process = subprocess.run(
        [sys.executable, *arguments], cwd=directory, env=ENV,
        capture_output=True, text=True, timeout=120,
    )
    require(process.returncode == 0,
            "Command failed: " + " ".join(arguments) + "\n" + process.stdout + process.stderr)
    return process


def core_ast(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    tree.body = [node for node in tree.body if not (
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in {"parser", "report_help"}
    )]
    return ast.dump(tree, include_attributes=False)


def argument_contract(parser):
    """Ignore presentation while preserving parsing/validation contracts."""
    result = []
    for action in parser._actions:
        data = {
            "action": type(action).__name__, "dest": action.dest,
            "options": action.option_strings, "nargs": action.nargs,
            "required": action.required, "default": action.default,
            "const": action.const,
            "type": getattr(action.type, "__name__", None),
        }
        if isinstance(action, argparse._SubParsersAction):
            data["commands"] = {key: argument_contract(value)
                                for key, value in action.choices.items()}
        else:
            data["choices"] = action.choices
        result.append(data)
    return result


def cli_help(directory, command):
    return execute(directory, "taskctl.py", "--db", "unused.sqlite",
                   command, "--help").stdout


def verify_code():
    versions = {"baseline": ROOT / "baseline", "contextual_help": ROOT}
    results = {}
    for label, directory in versions.items():
        process = execute(directory, "-m", "unittest", "-v", "test_taskctl")
        log = (process.stdout + process.stderr).replace(str(ROOT), "<package-root>")
        (OUTPUT / (label + "-tests.txt")).write_text(log, encoding="utf-8")
        require(re.search(r"Ran 39 tests", log) and log.rstrip().endswith("OK"),
                label + ": expected 39 passing tests")
        demo = json.loads(execute(directory, "demo.py").stdout)
        require(demo["synthetic_demo"] and not demo["agents_contacted"]
                and not demo["game_modified"] and demo["database_disposed"],
                label + ": demo isolation contract")
        require(len(demo["steps"]) == 20 and demo["final_status"] == "done",
                label + ": demo completion")
        errors = Counter(step["result"]["error"]["code"] for step in demo["steps"]
                         if not step["result"]["ok"])
        require(errors == {"STALE_REVISION": 2, "OUTDATED_SUBMISSION": 2,
                           "QA_APPROVAL_REQUIRED": 1}, label + ": expected demo rejections")
        results[label] = {
            "tests_passed": 39, "test_log": label + "-tests.txt",
            "synthetic_demo_steps": 20, "demo_final_status": "done",
            "demo_expected_rejections": dict(errors), "demo_database_disposed": True,
            "cli_sha256": hashlib.sha256((directory / "taskctl.py").read_bytes()).hexdigest(),
        }

    old = load_module("baseline_registry", ROOT / "baseline/taskctl.py")
    new = load_module("contextual_registry", ROOT / "taskctl.py")
    require(core_ast(ROOT / "baseline/taskctl.py") == core_ast(ROOT / "taskctl.py"),
            "Non-help implementation changed")
    require(argument_contract(old.parser()) == argument_contract(new.parser()),
            "CLI argument contract changed")
    unchanged = ["init", "list", "create", "show", "brief", "history", "start",
                 "resume", "check", "accept", "revise", "rework"]
    for command in unchanged:
        require(cli_help(ROOT / "baseline", command) == cli_help(ROOT, command),
                command + ": help unexpectedly changed")

    example_checks = 0
    for command in ("submit", "review"):
        output = cli_help(ROOT, command)
        start = output.index("\n{\n") + 1
        report, _ = json.JSONDecoder().raw_decode(output[start:])
        for module in (old, new):
            for brief_name in ("brief-v1.json", "brief-v2.json"):
                brief = module.validate_brief(read_json(ROOT / "examples" / brief_name))
                module.validate_report(report, brief, require_pass=True)
                example_checks += 1
        require(str(ROOT / "examples/synthetic-report.json") in output,
                "Help must reference the bundled example")
        for label, directory in versions.items():
            actual = cli_help(directory, command).replace(str(directory), "<package-root>")
            filename = ("baseline" if label == "baseline" else "contextual-help") + "-" + command + ".txt"
            saved = (ROOT / "evaluation/help" / filename).read_text(encoding="utf-8")
            require(actual == saved, filename + ": help snapshot differs")

    return {
        "versions": results, "core_ast_identical_excluding_help_and_parser": True,
        "argument_contracts_identical": True, "unchanged_help_commands": unchanged,
        "inline_example_validation_combinations": example_checks,
        "help_snapshots_match_after_location_normalization": True,
    }


def verify_evidence():
    result = read_json(ROOT / "evaluation/observed-results.json")
    ledger = read_json(ROOT / "evaluation/help-call-ledger.json")
    with (ROOT / "evaluation/results.csv").open(encoding="utf-8", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    require(len(result["roles"]) == len(csv_rows) == 4, "Four role observations expected")
    counts = Counter((entry["condition"], entry["role"]) for entry in ledger)
    for role in result["roles"]:
        matched = [row for row in csv_rows if row["condition"] == role["condition"]
                   and row["role"] == role["role"]]
        require(len(matched) == 1, "CSV role missing or duplicated")
        for key, value in role.items():
            actual = int(matched[0][key]) if isinstance(value, int) else matched[0][key]
            require(actual == value, "CSV disagrees with JSON: " + key)
        require(counts[(role["condition"], role["role"])] == role["help_calls"],
                "Help ledger disagrees with role count")
    for condition, totals in result["condition_totals"].items():
        for key, total in totals.items():
            require(sum(role[key] for role in result["roles"]
                        if role["condition"] == condition) == total,
                    "Aggregate mismatch: " + condition + " " + key)
    require(len(ledger) == 19, "Expected 8 baseline + 11 contextual help calls")

    artifact = read_json(ROOT / "evaluation/fixtures/observed-decision-table.json")
    require(artifact["task_id"] == "TASK-EXAMPLE" and artifact["revision"] == 2,
            "Artifact metadata mismatch")
    expected = set(itertools.product(("open", "guarded"), (False, True), (False, True), (False, True)))
    observed = set()
    for row in artifact["rows"]:
        require(set(row) == {"phase", "documents_ready", "paused", "retrying", "message"},
                "Unexpected decision-table fields")
        require(all(type(row[key]) is bool for key in ("documents_ready", "paused", "retrying")),
                "Decision inputs must be boolean")
        key = (row["phase"], row["documents_ready"], row["paused"], row["retrying"])
        require(key not in observed, "Duplicate decision row")
        observed.add(key)
        cue = ""
        if row["phase"] == "open" and not row["paused"] and not row["retrying"]:
            cue = "Start review!" if row["documents_ready"] else "Add documents!"
        require(row["message"] == cue, "Decision-table cue violates revision 2")
    require(len(artifact["rows"]) == 16 and observed == expected, "Decision coverage incomplete")

    fixture = read_json(ROOT / "evaluation/fixtures/stale-revision-error.json")
    require(not fixture["ok"] and fixture["error"]["code"] == "STALE_REVISION",
            "Unexpected stale-error fixture")
    require(fixture["error"]["details"]["supplied_revision"] == 1
            and fixture["error"]["details"]["current_revision"] == 2
            and len(fixture["error"]["recovery"]) == 3, "Incomplete error fixture")
    module = load_module("report_verification_registry", ROOT / "taskctl.py")
    brief = module.validate_brief(read_json(ROOT / "evaluation/fixtures/requirements-r2.json"))
    reports = list((ROOT / "evaluation/reports").glob("*.json"))
    require(len(reports) == 4, "Four historical reports expected")
    for path in reports:
        report = read_json(path)
        module.validate_report(report, brief, require_pass=True)
        require(report["artifacts"] == ["evaluation/fixtures/observed-decision-table.json"],
                "Historical report must reference the normalized fixture")
    lifecycle = read_json(ROOT / "evaluation/lifecycle-ledger.json")
    require(len(lifecycle["conditions"]) == 2, "Two historical registries expected")
    for condition in lifecycle["conditions"]:
        require(condition["final_status"] == "done" and condition["requirements_revision"] == 2
                and condition["current_submission"] == condition["reviewed_submission"]
                and condition["review_verdict"] == "pass", "Exact-candidate acceptance mismatch")
        events = condition["accepted_events"]
        require(events[-1]["action"] == "accepted", "Missing terminal acceptance")
        reviews = [event for event in events if event["action"] == "reviewed"]
        require(len(reviews) == 1 and reviews[0]["verdict"] == "pass"
                and reviews[0]["submission"] == events[-1]["submission"],
                "Recorded review must match the accepted candidate")
    return {"csv_and_json_match": True, "help_ledger_entries": 19,
            "aggregate_counts_match": True, "observed_decision_rows_verified": 16,
            "historical_report_schemas_checked": 4, "historical_acceptance_sequences_checked": 2,
            "stale_error_fixture_checked": True,
            "historical_agents_rerun": False}


def verify_docs():
    links = 0
    for path in ROOT.rglob("*.md"):
        content = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.S)
        for target in re.findall(r"\]\(([^)]+)\)", content):
            if "://" in target or target.startswith("#"):
                continue
            target = target.split("#")[0]
            require((path.parent / target).is_file(),
                    "Broken relative link in " + str(path.relative_to(ROOT)) + ": " + target)
            links += 1
    diagram = (ROOT / "docs/architecture.mmd").read_text(encoding="utf-8").strip()
    require(diagram in (ROOT / "docs/architecture.md").read_text(encoding="utf-8"),
            "Standalone architecture diagram differs from embedded version")
    return {"relative_links_checked": links, "architecture_sources_match": True}


def main():
    OUTPUT.mkdir(exist_ok=True)
    summary = {
        "evidence_type": "local software/export verification, not a live-agent experiment",
        "verified_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "network_used": False, "agents_launched": False,
    }
    target = OUTPUT / "latest.json"
    # Make the summary target available to relative-link validation on first run.
    target.write_text(json.dumps(dict(summary, status="running"), indent=2) + "\n", encoding="utf-8")
    try:
        summary["software"] = verify_code()
        summary["exported_evidence"] = verify_evidence()
        summary["documentation"] = verify_docs()
        summary["status"] = "passed"
    except Exception as exc:
        summary["status"] = "failed"
        summary["error"] = str(exc).replace(str(ROOT), "<package-root>")
    target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
