"""Parse ``agents/<role>.md`` contracts (YAML frontmatter + Markdown body)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

import yaml

from ..errors import ConfigError


@dataclass
class AgentContract:
    name: str
    role: str
    model: str = "coding"
    tools: List[str] = field(default_factory=list)
    extends: Optional[str] = None
    body: str = ""


def _split_frontmatter(text: str) -> tuple:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    front = yaml.safe_load(parts[1]) or {}
    body = parts[2].strip()
    return front, body


def load_contract(path: Path) -> AgentContract:
    if not path.exists():
        raise ConfigError(f"Agent contract not found: {path}")
    front, body = _split_frontmatter(path.read_text(encoding="utf-8"))
    extends = front.get("extends")
    if extends in (None, "null", "None"):
        extends = None
    return AgentContract(
        name=front.get("name", path.stem),
        role=front.get("role", path.stem),
        model=front.get("model", "coding"),
        tools=list(front.get("tools", []) or []),
        extends=extends,
        body=body,
    )


def load_office_rules(project_root: Path) -> str:
    """Concatenate the office rules and AGENTS.md into a single guidance block."""
    chunks: List[str] = []
    agents_md = project_root / "AGENTS.md"
    if agents_md.exists():
        chunks.append("# Office Orchestration\n" + agents_md.read_text(encoding="utf-8"))

    rules_dir = project_root / "rules" / "office"
    if rules_dir.exists():
        for rule_file in sorted(rules_dir.glob("*.md")):
            chunks.append(rule_file.read_text(encoding="utf-8"))

    # If an ECC checkout is present, include its common rules (condensed).
    ecc_rules = project_root / "ecc" / "rules" / "common"
    if ecc_rules.exists():
        names = [p.name for p in sorted(ecc_rules.glob("*.md"))]
        if names:
            chunks.append("# ECC common rules present: " + ", ".join(names))

    return "\n\n---\n\n".join(chunks)
