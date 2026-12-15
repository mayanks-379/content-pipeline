from langfuse import get_client, propagate_attributes
from langfuse.langchain import CallbackHandler

from src.graph import build_graph


def run_idea(idea: str, audience: str = "", tone: str = "", tags: list[str] | None = None, graph=None):
    langfuse = get_client()
    graph = graph or build_graph()
    with langfuse.start_as_current_observation(name="pipeline", as_type="span", input={"idea": idea}) as span:
        with propagate_attributes(
            trace_name="pipeline", tags=tags or [], metadata={"audience": audience, "tone": tone}
        ):
            result = graph.invoke(
                {"idea": idea, "audience": audience, "tone": tone},
                config={"callbacks": [CallbackHandler()], "run_name": "pipeline"},
            )
        for name, value in result.get("scores", {}).items():
            span.score_trace(name=name, value=float(value), data_type="NUMERIC")
        span.update(output={"status": result.get("status"), "draft": result.get("draft")})
        trace_id = span.trace_id
    langfuse.flush()
    return result, trace_id
