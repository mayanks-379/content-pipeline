from langgraph.graph import END, START, StateGraph

from src.agents.editor import editor
from src.agents.evaluator import evaluator
from src.agents.fact_checker import fact_checker
from src.agents.researcher import researcher
from src.agents.writer import writer
from src.approval import human_approval, route_after_approval
from src.publisher import publisher
from src.router import (
    revise,
    route_after_editor,
    route_after_fact_check,
    route_after_research,
    route_after_revise,
)
from src.state import PipelineState


def build_graph(
    checkpointer=None,
    researcher_node=researcher,
    writer_node=writer,
    fact_checker_node=fact_checker,
    editor_node=editor,
    evaluator_node=evaluator,
    approval: bool = False,
):
    """approval=True adds the human pause and the publisher."""
    g = StateGraph(PipelineState)
    g.add_node("researcher", researcher_node)
    g.add_node("writer", writer_node)
    g.add_node("fact_checker", fact_checker_node)
    g.add_node("editor", editor_node)
    g.add_node("revise", revise)
    g.add_node("evaluator", evaluator_node)

    g.add_edge(START, "researcher")
    g.add_conditional_edges(
        "researcher", route_after_research, {"writer": "writer", "end": END}
    )
    g.add_edge("writer", "fact_checker")
    g.add_conditional_edges(
        "fact_checker", route_after_fact_check, {"editor": "editor", "revise": "revise"}
    )
    g.add_conditional_edges(
        "editor", route_after_editor, {"evaluator": "evaluator", "revise": "revise"}
    )
    g.add_conditional_edges(
        "revise",
        route_after_revise,
        {"researcher": "researcher", "writer": "writer", "evaluator": "evaluator"},
    )
    if not approval:
        g.add_edge("evaluator", END)
        return g.compile(checkpointer=checkpointer)

    if checkpointer is None:
        raise ValueError("approval=True needs a checkpointer to pause and resume runs")
    g.add_node("human_approval", human_approval)
    g.add_node("publisher", publisher)
    g.add_edge("evaluator", "human_approval")
    g.add_conditional_edges(
        "human_approval",
        route_after_approval,
        {"publisher": "publisher", "writer": "writer", "end": END},
    )
    g.add_edge("publisher", END)
    return g.compile(checkpointer=checkpointer)
