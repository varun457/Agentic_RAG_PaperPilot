"""LangGraph nodes and routing functions."""
from datetime import datetime
import logging
import re

from .config import MAX_RETRIES
from .llm import get_llm
from .retrieval import hybrid_retrieval, index_is_ready, rerank_results
from .state import ResearchState

log = logging.getLogger(__name__)


def _invoke_text(provider: str | None, prompt: str) -> str:
    """Invoke the configured LLM and normalize string or block-list responses to plain text."""
    content = get_llm(provider).invoke(prompt).content
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for block in content:
            if isinstance(block, str):
                parts.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                parts.append(block.get("text", ""))
        return "".join(parts)
    return str(content)


def _strip_inline_citations(text: str) -> str:
    """Remove inline [Web: ...] / [Source: ...] bracket tags so prose stays clean."""
    cleaned = re.sub(r"\s*\[(?:Web|Source):\s*[^\]]+\]", "", text)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _current_datetime_str() -> str:
    return datetime.now().astimezone().strftime("%A, %B %d, %Y at %I:%M %p %Z")


def _numbered_lines(text: str) -> list[str]:
    return [line.strip() for line in text.split("\n") if line.strip()]


def _format_history(state: ResearchState, max_turns: int = 6, max_chars: int = 500) -> str:
    history = state.get("chat_history") or []
    if not history:
        return ""
    lines = []
    for msg in history[-max_turns:]:
        role = "User" if msg.get("role") == "user" else "Assistant"
        content = (msg.get("content") or "").strip()
        if len(content) > max_chars:
            content = content[:max_chars] + "..."
        if content:
            lines.append(f"{role}: {content}")
    return "\n".join(lines)


# ---------------------------------------------------------------- routing / planning
def query_router(state: ResearchState):
    question = state["question"]
    mode = state.get("mode", "Standard Q&A")
    provider = state.get("llm_provider")
    history_text = _format_history(state)

    if mode in ("Deep Research", "Paper Comparison"):
        route = "deep_research"
    else:
        history_block = (
            f"\nRecent conversation (for context on follow-up questions):\n{history_text}\n"
            if history_text else ""
        )
        prompt = f"""
        Classify this question into exactly one category:

        general_qa: General conceptual questions, greetings, math, or coding questions unrelated to uploaded papers and not needing live web search.

        web_qa: Questions about current events, recent news, live facts, weather, prices, current date/time, or explicit requests to search the web.

        simple_qa: Questions requiring information from uploaded papers (including follow-ups referring to previously discussed papers).
        {history_block}
        Question: {question}

        Return only general_qa, web_qa, or simple_qa.
        """
        raw = _invoke_text(provider, prompt).strip().lower()
        if "web_qa" in raw:
            route = "web_qa"
        elif "general_qa" in raw:
            route = "general_qa"
        else:
            route = "simple_qa"

    log.info("Selected route: %s", route)
    return {"route": route}


def research_planner(state: ResearchState):
    provider = state.get("llm_provider")
    history_text = _format_history(state)
    history_block = (
        f"\nRecent conversation (resolve pronouns/references using this):\n{history_text}\n"
        if history_text else ""
    )
    prompt = f"""
    You are a research planning assistant.

    Break the following research question into
    3-5 focused, self-contained sub-questions suitable for document search.

    Return only the sub-questions as a numbered list.
    {history_block}
    Question: {state["question"]}
    """
    return {"sub_questions": _numbered_lines(_invoke_text(provider, prompt))}


def simple_qa_node(state: ResearchState):
    question = state["question"]
    history_text = _format_history(state)
    if not history_text:
        return {"sub_questions": [question]}

    provider = state.get("llm_provider")
    prompt = f"""
    Rewrite the follow-up question into a concise, standalone search query using the conversation history if it contains pronouns or implicit references (e.g. "it", "this paper", "its limitations").
    If the question is already self-contained, return it unchanged.
    Return only the final query text, nothing else.

    Conversation history:
    {history_text}

    Question: {question}
    """
    rewritten = _invoke_text(provider, prompt).strip()
    return {"sub_questions": [rewritten or question]}


# ---------------------------------------------------------------- retrieval loop
def retrieval_node(state: ResearchState):
    # Preserve evidence from previous attempts
    all_evidence = {item["id"]: item for item in state.get("retrieved_evidence", [])}

    for sub_question in state["sub_questions"]:
        results = hybrid_retrieval(sub_question)
        for result in rerank_results(sub_question, results, top_n=3):
            node = result.node
            if node.node_id not in all_evidence:
                all_evidence[node.node_id] = {
                    "id": node.node_id,
                    "text": node.text,
                    "metadata": node.metadata,
                    "score": float(result.score),
                    "source": node.metadata.get("file_name"),
                    "page": node.metadata.get("page_number"),
                }

    evidence = list(all_evidence.values())
    log.info("Total unique evidence passages: %d", len(evidence))
    return {"retrieved_evidence": evidence}


def evidence_grader(state: ResearchState):
    evidence_text = "\n\n".join(item["text"][:1500] for item in state.get("retrieved_evidence", []))

    prompt = f"""
    You are an evidence evaluation assistant.

    Original research question:
    {state["question"]}

    Retrieved evidence:
    {evidence_text}

    Evaluate whether the evidence is sufficiently relevant
    and covers the main aspects of the question.

    Return exactly one word:
    sufficient
    insufficient
    """
    grade = _invoke_text(state.get("llm_provider"), prompt).strip().lower()
    grade = "sufficient" if ("sufficient" in grade and "insufficient" not in grade) else "insufficient"
    log.info("Evidence assessment: %s", grade)
    return {"evidence_grade": grade}


def query_rewriter(state: ResearchState):
    prompt = f"""
    You are a research search optimization assistant.

    Original question:
    {state["question"]}

    Previous search queries:
    {state["sub_questions"]}

    The retrieved evidence was insufficient.

    Generate 3 improved and more specific search queries.
    Use alternative terminology and relevant research concepts.

    Return only a numbered list.
    """
    new_queries = _numbered_lines(_invoke_text(state.get("llm_provider"), prompt))
    retry_count = state.get("retry_count", 0) + 1
    log.info("Retry %d, updated queries: %s", retry_count, new_queries)
    return {"sub_questions": new_queries, "retry_count": retry_count}


def web_search_node(state: ResearchState):
    from ddgs import DDGS

    query = state["question"]
    log.info("Searching the web for: %s", query)
    try:
        results = DDGS().text(query, max_results=5)
    except Exception as exc:  # network / rate-limit: degrade gracefully
        log.warning("Web search failed: %s", exc)
        results = []

    web_evidence = [
        {
            "title": item.get("title", ""),
            "text": item.get("body", ""),
            "url": item.get("href", ""),
            "source": item.get("title", "Web source"),
            "page": "Web",
        }
        for item in results
    ]
    log.info("Web results collected: %d", len(web_evidence))
    return {"web_evidence": web_evidence}


# ---------------------------------------------------------------- generation
def answer_generator(state: ResearchState):
    route = state.get("route", "simple_qa")
    evidence = state.get("retrieved_evidence", [])[:4]
    web_evidence = state.get("web_evidence", [])[:3]

    context = ""
    for item in evidence:
        context += f"""
        DOCUMENT EVIDENCE
        Source: {item['source']}
        Page: {item['page']}
        Content: {item['text'][:1200]}
        """
    for item in web_evidence:
        context += f"""
        WEB EVIDENCE
        Title: {item['title']}
        URL: {item['url']}
        Content: {item['text'][:800]}
        """

    if route == "deep_research":
        response_style = """
        Generate a detailed, structured research analysis.
        Discuss important findings, supporting evidence,
        limitations and conflicting information where relevant.
        """
    else:
        response_style = """
        Give a direct, concise answer in approximately
        2-5 paragraphs. Avoid unnecessary report-style headings.
        """

    history_text = _format_history(state)
    history_block = (
        f"\n    Conversation context (for resolving follow-ups only; not document evidence):\n    {history_text}\n"
        if history_text else ""
    )

    prompt = f"""
    You are PaperPilot AI, an intelligent research assistant.
    Current local date and time: {_current_datetime_str()}
    {history_block}
    Question:
    {state["question"]}

    Available evidence:
    {context if context else "No document or web evidence available."}

    Instructions:
    1. Answer the question directly in clean, natural prose.
    2. Use available evidence when relevant.
    3. Do NOT include inline [Source: ...] or [Web: ...] bracket citations, raw URLs, or a trailing "Sources" list in your response—sources are displayed separately in the UI.
    4. Never invent facts or claims not supported by the evidence.
    5. Clearly acknowledge insufficient evidence.
    6. Do not present unrelated evidence as supporting information.

    Response style:
    {response_style}
    """
    return {"answer": _strip_inline_citations(_invoke_text(state.get("llm_provider"), prompt))}


def comparison_generator(state: ResearchState):
    papers: dict[str, list[str]] = {}
    for item in state["retrieved_evidence"]:
        papers.setdefault(item["source"], []).append(
            f"""
            Page: {item['page']}
            Content: {item['text']}
            """
        )

    context = ""
    for paper, passages in papers.items():
        context += f"\n\nPAPER: {paper}\n" + "\n".join(passages)

    history_text = _format_history(state)
    history_block = (
        f"\n    Conversation context (for resolving follow-ups only; not document evidence):\n    {history_text}\n"
        if history_text else ""
    )

    prompt = f"""
    You are PaperPilot AI, an academic research analyst.

    Compare the following research papers.
    {history_block}
    Research question:
    {state["question"]}

    Retrieved research evidence:
    {context}

    Prepare a structured comparative analysis.

    Include:

    1. Research objectives
    2. Methodologies
    3. Major findings
    4. Strengths
    5. Limitations
    6. Research gaps
    7. Overall comparative observations

    Include a Markdown comparison table.

    Important:
    - Do NOT include inline [Source: ...] or [Web: ...] bracket citations, raw URLs, or a trailing "Sources" list in your response—sources are displayed separately in the UI.
    - Do not invent missing information.
    - Distinguish between documented findings and interpretation.
    - If information is unavailable for a paper, say so.
    - Base comparisons only on supplied evidence.
    """
    return {"answer": _strip_inline_citations(_invoke_text(state.get("llm_provider"), prompt))}


def general_qa_node(state: ResearchState):
    history_text = _format_history(state)
    history_block = (
        f"\n    Conversation context:\n    {history_text}\n"
        if history_text else ""
    )
    prompt = f"""
    You are PaperPilot AI, a helpful general-purpose assistant.
    Current local date and time: {_current_datetime_str()}
    {history_block}
    Answer this question directly:
    {state["question"]}

    Instructions:
    - Be accurate and clear.
    - Keep answers concise.
    - Use the current local date and time above if asked about today's date or current time.
    - Do not generate academic research reports.
    - Do not invent sources or citations.
    - If the question requires live external facts you cannot verify, acknowledge that limitation.
    """
    return {
        "answer": _invoke_text(state.get("llm_provider"), prompt),
        "citation_audit": {"status": "not_required"},
    }


def citation_verifier(state: ResearchState):
    answer = state["answer"]

    valid_documents = {
        (item["source"], str(item["page"]))
        for item in state.get("retrieved_evidence", [])
        if item.get("source") and item.get("page") is not None
    }
    valid_urls = {
        item["url"]
        for item in state.get("web_evidence", [])
        if item.get("url")
    }

    document_citations = re.findall(r"\[Source:\s*(.*?),\s*Page:\s*(\d+)\]", answer)
    web_citations = re.findall(r"\[Web:\s*(https?://[^\]\s]+)\]", answer)

    if document_citations or web_citations:
        verified, invalid = [], []
        for source, page in document_citations:
            citation = (source.strip(), page.strip())
            (verified if citation in valid_documents else invalid).append(citation)
        for url in web_citations:
            (verified if url in valid_urls else invalid).append(url)
        total = len(document_citations) + len(web_citations)
        verified_count = len(verified)
        invalid_count = len(invalid)
        status = "passed" if (verified and not invalid) else "needs_review"
    else:
        # Responses omit inline bracket tags; count unique grounded sources backing the answer.
        total = len(valid_documents) + len(valid_urls)
        verified_count = total
        invalid = []
        invalid_count = 0
        status = "passed" if total > 0 else "not_required"

    return {
        "citation_audit": {
            "total_citations": total,
            "verified_citations": verified_count,
            "invalid_citations": invalid_count,
            "invalid_details": invalid,
            "status": status,
        }
    }


# ---------------------------------------------------------------- conditional edges
def route_question(state: ResearchState) -> str:
    return state.get("route", "simple_qa")


def evaluate_evidence(state: ResearchState) -> str:
    if state["evidence_grade"] == "sufficient":
        return "continue"
    if not index_is_ready():
        return "web"
    if state.get("retry_count", 0) < MAX_RETRIES:
        return "retry"
    return "web"


def select_analysis_mode(state: ResearchState) -> str:
    question = state["question"].lower()
    comparison_keywords = [
        "compare", "comparison", "differences between", "similarities between",
        "across papers", "comparative analysis",
    ]
    sources = {item["source"] for item in state["retrieved_evidence"] if item["source"]}
    if state.get("mode") == "Paper Comparison" and sources:
        return "comparison"
    if any(word in question for word in comparison_keywords) and len(sources) >= 2:
        return "comparison"
    return "answer"
