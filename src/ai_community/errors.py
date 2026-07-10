"""Exception hierarchy for the office.

These are deliberately distinct so the orchestrator can react differently:
a HookDenied is an expected control-flow event (force the agent to gather facts),
while a ToolError is a genuine misuse to surface to the agent.
"""

from __future__ import annotations


class AIOfficeError(Exception):
    """Base class for all office errors."""


class ConfigError(AIOfficeError):
    """Configuration is missing or invalid."""


class SandboxError(AIOfficeError):
    """A file operation tried to escape the workspace or touch a protected path."""


class ToolError(AIOfficeError):
    """A tool was called incorrectly (bad args, file exists, pattern not found)."""


class HookDenied(AIOfficeError):
    """A deterministic hook blocked an action.

    This is the core anti-hallucination mechanism: the action is denied and the
    ``remediation`` explains exactly what the agent must do before retrying.
    """

    def __init__(self, message: str, remediation: str = "") -> None:
        super().__init__(message)
        self.remediation = remediation


class RoleScopeError(AIOfficeError):
    """An agent attempted to use a tool outside its granted scope."""


class LLMError(AIOfficeError):
    """The LLM backend (Ollama) failed or is unavailable."""
