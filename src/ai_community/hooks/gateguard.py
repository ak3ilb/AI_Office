"""GateGuard — fact-forcing pre-mutation gate (ported from ECC).

The first mutating action (write/patch/delete/shell) a Developer takes in a task
is DENIED until concrete facts are present in state.gateguard_facts:
  - importers: files that import/reference the target (from grep)
  - affected_apis: public functions/classes affected
  - user_instruction: the task quoted verbatim

The point is not self-evaluation ("are you sure?") but forcing tool-driven
investigation, which measurably improves output quality.
"""

from __future__ import annotations

from typing import Iterable

from ..errors import HookDenied
from ..tools.context import ToolContext

REQUIRED_FACTS = ("importers", "affected_apis", "user_instruction")


def facts_present(ctx: ToolContext) -> bool:
    facts = ctx.state.gateguard_facts
    return all(facts.get(k) for k in REQUIRED_FACTS)


def missing_facts(ctx: ToolContext) -> Iterable[str]:
    facts = ctx.state.gateguard_facts
    return [k for k in REQUIRED_FACTS if not facts.get(k)]


def check(ctx: ToolContext) -> None:
    """Deny the first mutation until facts are gathered."""
    if ctx.state.first_mutation_done:
        return
    if facts_present(ctx):
        ctx.state.first_mutation_done = True
        return
    missing = ", ".join(missing_facts(ctx))
    raise HookDenied(
        "GateGuard: first change blocked until facts are gathered.",
        remediation=(
            "Provide these via state.gateguard_facts using real tool output: "
            f"{missing}. (grep for importers, list affected functions/classes, "
            "quote the user instruction verbatim.)"
        ),
    )


def submit_facts(
    ctx: ToolContext,
    importers: str = "",
    affected_apis: str = "",
    user_instruction: str = "",
) -> None:
    """Record the investigation facts, unblocking the first mutation."""
    if importers:
        ctx.state.gateguard_facts["importers"] = importers
    if affected_apis:
        ctx.state.gateguard_facts["affected_apis"] = affected_apis
    if user_instruction:
        ctx.state.gateguard_facts["user_instruction"] = user_instruction
