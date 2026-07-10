"""Optional LangGraph builder.

The default runtime uses the deterministic sequential Coordinator (works with
zero extra dependencies). If ``langgraph`` is installed, ``build_langgraph``
returns an equivalent StateGraph for those who want checkpointing/visualization.
This is intentionally optional so the office runs on a stock Python install.
"""

from __future__ import annotations

from typing import Optional


def langgraph_available() -> bool:
    try:
        import langgraph  # noqa: F401

        return True
    except ImportError:
        return False


def build_langgraph(office) -> Optional[object]:  # pragma: no cover - optional dep
    if not langgraph_available():
        return None
    from langgraph.graph import END, StateGraph

    from . import nodes

    graph = StateGraph(dict)

    def _research(s):
        nodes.research_node(office, s.get("task", ""))
        return s

    def _architect(s):
        nodes.architect_node(office, s.get("task", ""))
        return s

    def _plan(s):
        nodes.techlead_plan_node(office, s.get("task", ""))
        return s

    graph.add_node("research", _research)
    graph.add_node("architect", _architect)
    graph.add_node("plan", _plan)
    graph.set_entry_point("research")
    graph.add_edge("research", "architect")
    graph.add_edge("architect", "plan")
    graph.add_edge("plan", END)
    return graph.compile()
