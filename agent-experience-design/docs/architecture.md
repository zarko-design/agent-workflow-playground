# Architecture and enforcement boundaries

The observed workflow uses **centralized coordination with specialized worker roles**. A human designer directs a coordinator agent. That agent delegates to an implementer and an independent reviewer, collects results, revises tasks, and accepts reviewed submissions. Implementer-to-reviewer messaging was not used in these trials.

The CLI is a persistent task protocol, not an orchestrator. It does not launch agents, deliver messages, or automatically retry failed work. Those actions occurred through the host's agent tools and coordinator instructions.

```mermaid
flowchart TD
    H[Human designer] -->|scope, constraints, evaluation criteria| C[Coordinator agent]
    C -->|task assignment and continuation| I[Implementer agent]
    I -->|result or blocker| C
    C -->|specific submission to review| Q[Independent reviewer agent]
    Q -->|verdict and findings| C
    C -->|create, revise, rework, accept| T[Task CLI]
    I -->|read, start, resume, submit| T
    Q -->|read and review| T
    T -->|structured state or actionable error| C
    T -->|structured state or actionable error| I
    T -->|structured state or actionable error| Q
    T <--> D[(SQLite task registry)]
    I -->|writes| F[Shared JSON artifacts]
    F -->|independently inspected| Q
```

[Standalone Mermaid source](architecture.mmd).

## State and records

SQLite stores tasks, current requirements, revision acknowledgements, work tokens, immutable submission reports, immutable review reports, and accepted-operation history. Each write and its validation execute within a transaction. The owner/reviewer/coordinator fields are role metadata, not authenticated identities.

```mermaid
stateDiagram-v2
    [*] --> ready: create
    ready --> in_progress: start
    in_progress --> in_progress: resume / rotate token
    in_progress --> in_review: submit
    in_review --> in_review: QA pass on exact submission
    in_review --> done: coordinator accept
    in_review --> changes_requested: QA requests changes
    in_progress --> changes_requested: revise or rework
    in_review --> changes_requested: revise or rework
    changes_requested --> in_progress: start
    done --> [*]
```

`revise` also works on `ready` and `changes_requested`: it increments the requirements revision, invalidates the work acknowledgement and candidate, and keeps `ready` tasks ready. `rework` resets an active/reviewed attempt without incrementing the revision. Read-only commands and rejection paths are omitted from the diagram.

## What is enforced, instructed, or proposed

| Boundary | Implemented through the CLI | Still instructional or outside scope |
| --- | --- | --- |
| Handoff | Structured brief with current revision and pre-work instructions | Agent must choose to read and understand it |
| Work acknowledgement | `start`/`resume` validate revision; tokens distinguish attempts | Tool cannot intercept arbitrary file edits or detect every pause |
| Delivery | Revision/token/status checks; immutable submission report ID | Artifact references are not snapshots or content hashes |
| QA | Review tied to current task, revision, and exact submission; passing checks required | Reviewer must genuinely inspect evidence; claims are not automatically executed |
| Acceptance | Current submission needs its own passing QA review | Human/coordinator still decides whether to accept |
| Storage | Transactions, persistence, rejected-operation rollback | No remote backup, tamper-proof audit, identity service, or access isolation |
| Coordination | None inside the CLI | Host agent tools and coordinator instructions handle delegation |

Agent conversation context is separate from registry state. The registry shares the explicit brief, statuses, and reports; it does not share private reasoning or synchronize every agent's memory. Shared artifact files are another information channel.

Repeated comparative trials, stronger artifact integrity, and workflow integration are possible next steps. They are not implemented capabilities of this prototype.
