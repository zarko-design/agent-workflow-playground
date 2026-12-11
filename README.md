# Agent workflow playground

A small personal learning experiment exploring how an LLM can retrieve domain constraints through a tool and return a structured workshop plan.

This repository contains an AI-assisted reconstruction of an API exercise from December 2026, rather than the original local files. It is not a production application or an operational scheduling system.

## What the experiment explores

- Custom function calling using the OpenAI Responses API.
- The distinction between letting the model choose a tool and explicitly requiring one (this example requires it).
- Returning local workshop rules to the model using a function call output.
- Continuing the interaction using `previous_response_id`.
- Constraining the final output with a strict JSON schema.

## Workflow

1. The application requests a workshop concept called Introduction to Spreadsheet Basics.
2. The model requests the `get_workshop_rules` function.
3. The application returns illustrative local workshop rules.
4. The model generates a structured proposal with concept, agenda, difficulty, novelty, recovery, scheduling risks and a test plan.

The motivation is to explore how structured outputs could help compare level proposals consistently rather than relying on free-form text alone.

## Run locally

Requires Node.js, an OpenAI API key and an API model supporting function calling and structured outputs.

```sh
npm install
export OPENAI_API_KEY="your-key"
export OPENAI_MODEL="your-supported-model-id"
npm start
```

Never commit API keys. The model is configurable so the example does not depend on a particular model identifier.

## Limitations

This standalone reconstruction has not been live-tested against the API. The workshop rules are illustrative. Schema compliance is not proof that a workshop is feasible; human review and a pilot session would still be required. This example demonstrates a single tool-calling workflow, not autonomous multi-agent orchestration.
