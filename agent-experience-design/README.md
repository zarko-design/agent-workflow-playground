# Designing task handoffs for AI agents

When requirements change mid-task, an agent can deliver something that looks complete but answers the old brief. I designed an agent-facing CLI that makes the current revision explicit, guides agents through recovery, and ties QA approval to a specific submission report.

**My role.** I defined the interaction rules and directed the evaluation. I required agents to acknowledge the current brief before starting or resuming work, tied approval to an exact submission, and asked for errors that explain what happened and how to recover. When agents searched the source for the report format, I proposed putting the rules and a working JSON example directly in command help. AI agents proposed technical options, wrote the Python implementation and tests, and ran the trials under my direction. [Contribution breakdown](CONTRIBUTIONS.md)

## What happens when the brief changes?

In this anonymized exercise, revision 1 showed “Start review!” when submissions opened. Revision 2 checked whether the documents were ready and showed “Add documents!” when they were missing.

In a deliberate recovery test, the coordinator asked an implementer already familiar with the CLI to submit against revision 1. The tool returned `STALE_REVISION`, identified revision 2, and told the agent to reread the brief and reconcile its work before retrying. The agent read the new brief, started revision 2, regenerated and checked the decision table, and submitted it. A separate reviewer agent approved that submission, and the coordinator accepted it. The agent recovered without another coordinator message. [Recovery trial](evaluation/protocol-trial.json)

The CLI checks revisions when agents use it. Agents can still edit files outside the workflow, and approval applies to the submission report. Referenced files can change after approval. [Architecture](docs/architecture.md)

## What changed when help included an example?

| Before | After |
| --- | --- |
| `submit --help` listed `--report-file REPORT_FILE`. | It explains the required JSON fields and validation rules, and includes a complete example. The `review` command also gained review-specific guidance. |

In a separate comparison with one fresh implementer/reviewer pair per version, both pairs completed the task without errors. Source inspections went from **1 to 0**, help calls from **8 to 11**, and registry calls from **10 to 13**. The contextual-help pair stayed out of the source and made more calls overall. This single comparison leaves open whether the pattern repeats or saves time. [Before and after help](evaluation/help-change.diff) · [Evaluation and limits](evaluation/methodology.md)

## Explore and run

[Case study](CASE_STUDY.md) · [CLI guide](docs/cli.md) · [Evidence provenance](PROVENANCE.md)

The prototype uses Python 3.9+ and SQLite through the standard library. The local demo and tests require no API key or agent service.

```sh
python3 demo.py
python3 scripts/verify.py
```

The verification command runs 39 software tests per version, checks both synthetic demos, and writes local verification logs. The historical agent trials are documented in the evaluation.
