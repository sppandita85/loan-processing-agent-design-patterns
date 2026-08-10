"""Wires the StateGraph.

    START -> planner -> executor -> validator -> arbitration -> END

Four nodes, four edges, no branches and no cycles. Every application takes exactly the same
route, which is the point: this graph is a teaching model of the
Planner / Executor / Validator / Arbitration pattern, and a straight line makes the division
of labour between the four agents obvious.

Two things this graph deliberately does NOT have:

  * No conditional edges. A failed validation does not loop back to re-run the Executor - it
    simply forces NEEDS_REVIEW in arbitration, and a human takes it from there.
  * No checkpointer. Screening is fast and deterministic, so caching buys nothing, and a
    served checkpoint would replay the append-reducer `agent_path` and report a doubled path.

The graph ENDS at arbitration. The officer's Approve / Override / Reject decision is handled
by the Streamlit layer and written to Postgres - it is not a node. See CLAUDE.md.
"""
from __future__ import annotations

from langgraph.graph import END, START, StateGraph

from graph.nodes.arbitration import arbitration
from graph.nodes.executor import executor
from graph.nodes.planner import planner
from graph.nodes.validator import validator
from graph.state import ScreeningState


def build_graph():
    graph = StateGraph(ScreeningState)

    graph.add_node("planner", planner)
    graph.add_node("executor", executor)
    graph.add_node("validator", validator)
    graph.add_node("arbitration", arbitration)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "executor")
    graph.add_edge("executor", "validator")
    graph.add_edge("validator", "arbitration")
    graph.add_edge("arbitration", END)

    return graph.compile()
