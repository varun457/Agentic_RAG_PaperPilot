"""Assembles and compiles the LangGraph workflow."""
from langgraph.graph import END, START, StateGraph

from . import nodes
from .state import ResearchState


def build_graph():
    wf = StateGraph(ResearchState)

    wf.add_node("router", nodes.query_router)
    wf.add_node("general_qa", nodes.general_qa_node)
    wf.add_node("planner", nodes.research_planner)
    wf.add_node("simple_qa", nodes.simple_qa_node)
    wf.add_node("retrieval", nodes.retrieval_node)
    wf.add_node("grader", nodes.evidence_grader)
    wf.add_node("rewriter", nodes.query_rewriter)
    wf.add_node("web_search", nodes.web_search_node)
    wf.add_node("answer", nodes.answer_generator)
    wf.add_node("comparison", nodes.comparison_generator)
    wf.add_node("analysis_router", lambda state: {})
    wf.add_node("citation_check", nodes.citation_verifier)

    wf.add_edge(START, "router")
    wf.add_conditional_edges(
        "router",
        nodes.route_question,
        {
            "general_qa": "general_qa",
            "web_qa": "web_search",
            "simple_qa": "simple_qa",
            "deep_research": "planner",
        },
    )
    wf.add_edge("general_qa", END)

    wf.add_edge("planner", "retrieval")
    wf.add_edge("simple_qa", "retrieval")
    wf.add_edge("retrieval", "grader")
    wf.add_conditional_edges(
        "grader",
        nodes.evaluate_evidence,
        {"continue": "analysis_router", "retry": "rewriter", "web": "web_search"},
    )
    wf.add_edge("rewriter", "retrieval")
    wf.add_edge("web_search", "analysis_router")

    wf.add_conditional_edges(
        "analysis_router",
        nodes.select_analysis_mode,
        {"answer": "answer", "comparison": "comparison"},
    )
    wf.add_edge("answer", "citation_check")
    wf.add_edge("comparison", "citation_check")
    wf.add_edge("citation_check", END)

    return wf.compile()


research_graph = build_graph()


def initial_state(
    question: str,
    mode: str = "Standard Q&A",
    llm_provider: str | None = None,
    chat_history: list[dict[str, str]] | None = None,
) -> ResearchState:
    state: ResearchState = {
        "question": question,
        "mode": mode,
        "retry_count": 0,
        "retrieved_evidence": [],
        "web_evidence": [],
        "chat_history": chat_history or [],
    }
    if llm_provider:
        state["llm_provider"] = llm_provider
    return state
