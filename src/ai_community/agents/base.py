"""Agent factory: binds a contract + rules + tools + model into a callable agent."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..config import AppConfig
from ..llm.router import LLMRouter
from ..tools.toolbox import Toolbox
from .loader import AgentContract, load_contract, load_office_rules

_SYSTEM_TEMPLATE = """You are an agent in a local software-engineering office.
Follow the office rules and your role contract exactly. Only state facts that a
tool produced this session; never invent files, APIs, or sources.

=== OFFICE RULES ===
{rules}

=== YOUR ROLE CONTRACT ===
{contract}

Allowed tools for your role: {tools}
Current mode: {mode}
"""


@dataclass
class Agent:
    role: str
    contract: AgentContract
    system_prompt: str
    router: LLMRouter
    toolbox: Toolbox

    def run(self, prompt: str, json_format: bool = False, temperature: float = 0.2) -> str:
        return self.router.complete(
            role=self.role,
            prompt=prompt,
            system=self.system_prompt,
            json_format=json_format,
            temperature=temperature,
        )


def build_agent(
    role: str,
    config: AppConfig,
    router: LLMRouter,
    toolbox: Toolbox,
) -> Agent:
    role_cfg = config.office.roles.get(role)
    if role_cfg is None:
        raise ValueError(f"Unknown role: {role}")
    contract_path = Path(config.project_root) / role_cfg.contract
    contract = load_contract(contract_path)
    rules = load_office_rules(Path(config.project_root))
    system_prompt = _SYSTEM_TEMPLATE.format(
        rules=rules[:6000],
        contract=contract.body[:4000],
        tools=", ".join(role_cfg.tools),
        mode=config.office.mode,
    )
    return Agent(
        role=role,
        contract=contract,
        system_prompt=system_prompt,
        router=router,
        toolbox=toolbox,
    )
