# Designing task handoffs that stay current

## Context

I was directing a prototype through an AI coordinator, implementer, and reviewer. Requirements changed through conversation, but instructions alone did not provide a durable answer to a basic question: **which version of the task is this delivery actually answering?**

I wanted to improve the existing working process without replacing it with a larger orchestration platform. I treated the task tool as an interface used by agents: its inputs, state, errors, documentation, and recovery paths all affect the quality of the handoff.

My contribution was design direction, scope, interaction requirements, and evaluation criteria. AI agents assisted with technical proposals and authored the implementation and tests. [Full attribution](CONTRIBUTIONS.md).

## Defining the smallest useful intervention

I narrowed the first version to structured handoffs, persistent task state, revision validation, and review status. I added two requirements that shaped the interaction:

1. Validate the revision before starting or resuming work, not only when submitting it.
2. Bind QA approval to one specific submission, because several submissions may exist under the same requirements revision.

The AI-assisted technical design used a small Python CLI and SQLite. An agent acknowledges a revision through `start` or `resume`; a work token connects later operations to that acknowledged attempt. A revised brief invalidates the earlier acknowledgement. Submissions and reviews have distinct identities, and the coordinator can accept only the current, specifically approved submission.

This added a checkable contract without adding an agent scheduler or replacing human direction. The registry still cannot prevent an agent from editing a file outside the protocol. [Architecture and boundaries](docs/architecture.md).

## Designing the recovery interaction before building it

Before implementation, I asked to review a realistic interaction, including a failed validation and recovery. In the anonymized scenario, an initial brief showed “Start review!” when submissions opened. The revised brief required the documents to be ready first.

The error needed to tell the agent what failed, what the current state was, and what it could do next. `STALE_REVISION` therefore includes the supplied revision, current revision, task status, and recovery instructions. It explicitly warns against changing only the revision number while retaining outdated work.

The prototype was tested in isolation before any live-agent trial. The 39-test suite covers persistent state, stale revisions, invalid transitions, submission-specific approvals, concurrency, and rollback. These are software tests, not evidence that agents will always follow the protocol.

## Observing natural behavior before prescribing a failure

I asked to observe how the agent behaved without coaching its response to a requirement change. The coordinator paused the implementer after the initial start, changed the brief, and sent a neutral continuation.

The implementer refreshed the brief, recognized revision 2, and submitted matching work. An independent reviewer checked the exact submission. There was no stale attempt to recover from: this was prevention, not a demonstrated response to an error.

We then used a separate task to deliberately prescribe one stale submission. The tool rejected it. The implementer read the current brief, started the new revision, created and checked a new artifact, and submitted it without further coordinator intervention. Recovery used three registry calls and one generation/check command after the rejection.

That distinction matters. The rejected call was injected by design, and the agent already knew the tool. The result supports recovery in that context; it does not establish first-use reliability.

The subsequent reviewer also made a spontaneous mistake: it assumed an incorrect historical cue value in its own checker. An assertion failed. It inspected the retained files, corrected the assumption, and reran the check before approval. That was a reviewer-test error, separate from the prescribed stale submission and from the deliverable's correctness. [Protocol-trial record](evaluation/protocol-trial.json).

## Reframing the documentation problem

During the initial trial, agents read implementation code to learn the report format. The first interpretation was that documentation was missing. Inspection showed that the README already described the main fields, allowed results, and QA requirements. The agents had not opened it in those initial runs.

I reframed the hypothesis: **the information may exist but be unavailable at the moment the agent needs it.** Command help listed `--report-file` without explaining the JSON inside the file or directing the agent to the relevant example. The initial handoff also had not pointed to the README.

I requested contextual help for `submit` and `review`, covering required fields, allowed values, validation rules, and a concrete example. After reviewing the proposal, I added a short valid JSON example directly in help. The implementation changed presentation only. Protocol functions and argument contracts remained unchanged, and both versions passed the same tests.

## A fresh-agent comparison

I asked for fresh agents on both sides so the comparison would not reward familiarity from the earlier trial. Two implementer/reviewer pairs used the same effective model label, `gpt-6.2-sol`, and reasoning effort, `high`, with no inherited conversation history.

Both conditions received the same initial task, the same controlled requirement change, and matched role instructions. Prompts supplied the tool and task locations but did not suggest where to look for help. The same README and examples were available in both conditions. Only contextual help differed. There were no deliberately injected failures in this comparison.

| Metric: implementer + reviewer | Baseline | Contextual help |
| --- | ---: | ---: |
| Help invocations | 8 | 11 |
| Source-content inspections | 1 | 0 |
| README content queries | 4 | 1 |
| Example-file reads | 1 | 0 |
| Registry operations | 10 | 13 |
| Errors / retries after errors | 0 / 0 | 0 / 0 |
| Clarification requests | 0 | 0 |
| Independent QA and acceptance | Passed | Passed |

The original decision tables matched byte for byte. The public fixture translates the scenario into document review. The implementer with contextual help did not inspect the source or open the example file. However, the updated-help pair made more help and registry calls. The three additional help calls concerned unchanged `show`/`brief` commands; each condition used `submit` and `review` help once each.

I would not describe this as a speed improvement. It is a small observation consistent with reduced need to leave the command interface, alongside evidence that total interaction did not decrease. [Methodology and counts](evaluation/methodology.md).

## Limits and next decisions

There was one sample per role and condition. Agent behavior is stochastic, paths and generated identifiers differed, and isolation was instructed rather than security-enforced. No production workflow was changed. We did not establish time savings, reduced token cost, or fewer errors at scale.

The next useful question would be whether the same pattern holds across repeated tasks and more complex reports. Another question is whether brief-level guidance would reduce unrelated help calls. Those are proposed follow-ups, not implemented or evaluated outcomes in this project.

This exercise changed what I chose to evaluate: not whether an agent could eventually complete a task, but which information it needed, where it looked, what the tool could enforce, and how it behaved when its understanding no longer matched the current requirements.
