from langgraph.graph import (StateGraph,START,END)

from graph.analisys_router import analysis_router
from graph.nodes.strategy_analyst_node import strategy_node
from graph.router import router
from graph.nodes.context_node import context_node
from graph.state import F1State

from graph.nodes.data_analyst_node import (data_analyst_node)

from graph.nodes.race_engineer_node import (race_engineer_node)

builder = StateGraph(F1State)

builder.add_node(
    "data_analyst",
    data_analyst_node
)

builder.add_node(
    "race_engineer",
    race_engineer_node
)

builder.add_node(
    "context",
    context_node
)

builder.add_node(
    "strategy_analyst",
    strategy_node
)

builder.add_conditional_edges(
    START,
    router,
    {
        "context": "context",
        "data_analyst": "data_analyst"
    }
)

# If the session could not be found, context_node already wrote a report: stop there.
builder.add_conditional_edges(
    "context",
    lambda state: "end" if state.get("report") else "data_analyst",
    {
        "end": END,
        "data_analyst": "data_analyst"
    }
)

builder.add_conditional_edges(
    "data_analyst",
    analysis_router,
    {
        "strategy": "strategy_analyst",
        "report": "race_engineer"
    }
)

builder.add_edge("strategy_analyst", "race_engineer")
builder.add_edge("race_engineer", END)

graph = builder.compile()