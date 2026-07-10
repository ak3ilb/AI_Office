---
name: planning-meeting
description: Structured planning round that yields design.md + task_plan.json.
---

# Planning Meeting

A structured, ordered exchange — not free-form chat.

## Rounds
1. **TechLead** states the task, constraints, and acceptance criteria.
2. **Architect** proposes the design and the exact files to change (cited).
3. **QA** states how each acceptance criterion will be verified.
4. **Scribe** writes `design.md` and `task_plan.json` to shared state.

Each speaker gets a fixed input context and must return its JSON output schema.
The Scribe drops anything not grounded in the transcript.
