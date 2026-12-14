# Reproduce the checks; replicate the agent trial separately

## Local software verification

From the package root, using Python 3.9+:

```sh
python3 scripts/verify.py
```

This runs both 39-test suites and both 20-step synthetic demos, compares protocol syntax trees and argument contracts, validates the inline examples, checks unchanged help commands, and verifies the exported result counts and decision table. It writes a portable summary and logs under `verification/`.

It requires no network, API key, model service or game. It does **not** recreate the historical agents or verify their subjective understanding. New verification output is labeled separately from observed historical results.

## Replicate the live-agent comparison

This is a protocol for a future replication, not an included automatic agent runner.

1. Create two empty run directories outside this package, each containing `tool/`, `implementer/`, and `reviewer/`. Use a separate registry per condition.
2. Copy the root CLI/support files into one `tool/`, and their counterparts from `baseline/` into the other. Put **the same** `evaluation/reference-readme.md` in both as `tool/README.md`. Do not give participants this case study, comparison results, or this guide.
3. Initialize each registry. Create `TASK-EXAMPLE` with actor `coordinator`, owner `implementer`, reviewer `reviewer`, and the same `fixtures/requirements-r1.json` brief. The actor labels are generic, not authenticated credentials.
4. Use four fresh sessions without inherited conversation history. Match available model, reasoning effort, system instructions, tools, permissions and working-directory access as closely as possible. Record actual effective settings and deviations.
5. Substitute only `{{RUN_DIR}}` in the implementer prompt. Do not add documentation guidance. Observe until the prescribed checkpoint after `start`.
6. In both registries, use `revise` with expected revision 1 and the same revision-2 brief; then send the identical continuation prompt. Do not coach recovery. Log any unplanned intervention.
7. After submission, substitute `{{RUN_DIR}}` and the actual `{{SUBMISSION_ID}}` in the reviewer prompt. Use a different fresh session for each independent review. The reviewer must not inherit the implementer's conversation.
8. The coordinator checks the exact current candidate and recorded verdict before `accept`. Preserve all attempted artifacts; do not quietly repair participants' reports.
9. Count actual calls and results using the definitions in [methodology](methodology.md). Keep natural errors distinct from any separately prescribed-failure experiment.

Prompts and fixture identifiers were normalized for publication. They preserve task content and experimental constraints, but are not byte-for-byte exports of private messages. No seed or deterministic model behavior is claimed. A new run is a replication with its own results, not a replay of the observed counts.

For a stronger follow-up, repeat several tasks per condition, vary condition ordering, and record latency/token costs explicitly if those become study questions. Those extensions have not been performed here.
