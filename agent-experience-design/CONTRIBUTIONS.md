# Contributions and AI disclosure

This project was human-directed and AI-assisted. Design authorship, technical proposals, and code authorship are distinct.

| Area | Human designer | AI assistance / agent-authored work |
| --- | --- | --- |
| Problem and scope | Identified stale instructions as the primary problem. Kept the MVP focused on handoffs, persistent state, revision validation, and review status. Explicitly deferred integration. | Inspected the existing workflow and proposed a lightweight technical design. |
| Interaction requirements | Required validation before starting or resuming work, not only on submission. Required QA approval to reference one specific submission. Required structured, actionable errors. | Translated those requirements into CLI commands, states, work tokens, and error responses. |
| Experiment design | Defined success criteria. Requested natural behavior first, a separate deliberate-error test, autonomous recovery, independent QA, checkpoints, and measurement of coordination overhead. | Proposed a concrete specification scenario and coordinated its execution. |
| Help design | Formulated the hypothesis that information was unavailable at the moment of need rather than absent. Requested contextual help, validation rules, a linked example, and then an inline JSON example. | Drafted help text, checked it against the validator, and implemented the approved presentation change. |
| Comparative evaluation | Requested fresh agents for both versions, matched instructions/model settings where possible, no documentation coaching, preservation of the baseline, and explicit comparison metrics. | Configured the agents, verified effective model settings, extracted public tool-call evidence, and calculated results. |
| Implementation | Reviewed and approved scope and interaction designs. No claim of manually authoring the Python implementation. | Authored the CLI, tests, demo, task artifacts, and independent review scripts. |
| Interpretation and presentation | Set the questions and constraints for reviewing evidence; requested transparent attribution and a sanitized portfolio package. | Assisted with analysis, documentation, diagrams, and preparation of this review draft. |

The coordinator, implementer, and reviewer are AI roles. The human designer is outside that agent hierarchy and directs consequential scope decisions. Generic role labels replace internal nicknames in this public material.

The reported outcomes do not establish unattended reliability, production impact, or a universal improvement. The public case study keeps the mixed result and an observed reviewer mistake rather than presenting a flawless automation narrative.
