from __future__ import annotations

from langgraph.graph import END, StateGraph

from app.agent.nodes import (
    critique_node,
    execute_node,
    plan_node,
    respond_node,
)
from app.agent.state import AgentState

# 节点名不能与 AgentState 的字段名重名（LangGraph 会抛 ValueError），
# 所以统一加 -er/-or 后缀，与状态字段 plan / respond 区分开。
NODE_PLAN = "planner"
NODE_EXECUTE = "executor"
NODE_CRITIQUE = "critic"
NODE_RESPOND = "responder"


def _route_after_critique(state: AgentState) -> str:
    return NODE_EXECUTE if state.get("should_continue") else NODE_RESPOND


def build_graph():
    builder = StateGraph(AgentState)
    builder.add_node(NODE_PLAN, plan_node)
    builder.add_node(NODE_EXECUTE, execute_node)
    builder.add_node(NODE_CRITIQUE, critique_node)
    builder.add_node(NODE_RESPOND, respond_node)

    builder.set_entry_point(NODE_PLAN)
    builder.add_edge(NODE_PLAN, NODE_EXECUTE)
    builder.add_edge(NODE_EXECUTE, NODE_CRITIQUE)
    builder.add_conditional_edges(
        NODE_CRITIQUE,
        _route_after_critique,
        {NODE_EXECUTE: NODE_EXECUTE, NODE_RESPOND: NODE_RESPOND},
    )
    builder.add_edge(NODE_RESPOND, END)
    return builder.compile()


agent_graph = build_graph()
