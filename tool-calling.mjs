import OpenAI from "openai";

const client = new OpenAI();
const model = process.env.OPENAI_MODEL;
if (!model) throw new Error("Set OPENAI_MODEL to a Responses API model supporting function calling and structured outputs.");

// Illustrative rules for this standalone reconstruction, not a real organization's policies.
const workshopRules = {
  format: ["short introduction", "guided exercise", "questions"],
  constraints: ["finish within 60 minutes", "reserve time for questions"],
  difficulty: "1–5"
};

const tools = [{
  type: "function",
  name: "get_workshop_rules",
  description: "Retrieve the local rules and design constraints for a workshop plan.",
  parameters: { type: "object", properties: {}, required: [], additionalProperties: false },
  strict: true
}];

const schema = {
  type: "object",
  properties: {
    concept: { type: "string" },
    agenda: { type: "array", items: { type: "string" } },
    difficulty: { type: "integer" },
    novelty: { type: "string" },
    recovery: { type: "string" },
    scheduling_risk: { type: "string" },
    test_plan: { type: "array", items: { type: "string" } }
  },
  required: ["concept", "agenda", "difficulty", "novelty", "recovery", "scheduling_risk", "test_plan"],
  additionalProperties: false
};

const first = await client.responses.create({
  model,
  input: "Propose a feasible workshop called Introduction to Spreadsheet Basics. Retrieve the workshop rules before proposing a level.",
  tools,
  tool_choice: { type: "function", name: "get_workshop_rules" }
});

const calls = first.output.filter(item => item.type === "function_call");
if (!calls.length) throw new Error("No function call returned.");
const outputs = calls.map(call => {
  if (call.name !== "get_workshop_rules") throw new Error("Unexpected tool: " + call.name);
  JSON.parse(call.arguments);
  return { type: "function_call_output", call_id: call.call_id, output: JSON.stringify(workshopRules) };
});

const second = await client.responses.create({
  model,
  previous_response_id: first.id,
  input: outputs,
  text: { format: { type: "json_schema", name: "level_proposal", strict: true, schema } }
});

if (second.status !== "completed" || !second.output_text) {
  throw new Error("No completed structured proposal: " + second.status);
}
const proposal = JSON.parse(second.output_text);
if (proposal.difficulty < 1 || proposal.difficulty > 5) throw new Error("Difficulty outside expected range");
console.log(JSON.stringify(proposal, null, 2));
