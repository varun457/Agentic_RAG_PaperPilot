"""LangGraph nodes and routing functions."""
import logging
import re

from .config import MAX_RETRIES
from .llm import get_llm
from .retrieval import hybrid_retrieval, rerank_results
from .state import ResearchState

log = logging.getLogger(__name__)


def _numbered_lines(text: str) -> list[str]:
    return [line.strip() for line in text.split("\n") if line.strip()]


# ---------------------------------------------------------------- routing / planning
def query_router(state: ResearchState):
    question = state["question"]
    mode = state.get("mode", "Standard Q&A")

    if mode in ("Deep Research", "Paper Comparison"):
        route = "deep_research"
    else:
        prompt = f"""
        Classify this question into exactly one category:

        general_qa: General questions unrelated to uploaded papers.

        simple_qa: Questions requiring information from uploaded papers.

        Question: {question}

        Return only general_qa or simple_qa.
        """
        response = get_llm().invoke(prompt)
        route = "general_qa" if "general_qa" in response.content.strip().lower() else "simple_qa"

    log.info("Selected route: %s", route)
    return {"route": route}


def research_planner(state: ResearchState):
    prompt = f"""
    You are a research planning assistant.

    Break the following research question into
    3-5 focused sub-questions.

    Return only the sub-questions as a numbered list.

    Question: {state["question"]}
    """
    response = get_llm().invoke(prompt)
    return {"sub_questions": _numbered_lines(response.content)}


def simple_qa_node(state: ResearchState):
    return {"sub_questions": [state["question"]]}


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
    grade = get_llm().invoke(prompt).content.strip().lower()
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
    new_queries = _numbered_lines(get_llm().invoke(prompt).content)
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

    prompt = f"""
    You are PaperPilot AI, an intelligent research assistant.

    Question:
    {state["question"]}

    Available evidence:
    {context if context else "No document or web evidence available."}

    Instructions:
    1. Answer the question directly.
    2. Use available evidence when relevant.
    3. Cite documents as [Source: filename, Page: number].
    4. Cite web sources as [Web: URL].
    5. Never invent citations.
    6. Clearly acknowledge insufficient evidence.
    7. Do not present unrelated evidence as supporting information.

    Response style:
    {response_style}
    """
    return {"answer": get_llm().invoke(prompt).content}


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

    prompt = f"""
    You are ResearchPilot AI, an academic research analyst.

    Compare the following research papers.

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

    Cite factual claims using:
    [Source: filename, Page: number]

    Important:
    - Do not invent missing information.
    - Distinguish between documented findings and interpretation.
    - If information is unavailable for a paper, say so.
    - Base comparisons only on supplied evidence.
    """
    return {"answer": get_llm().invoke(prompt).content}


def general_qa_node(state: ResearchState):
    prompt = f"""
    You are PaperPilot AI, a helpful general-purpose assistant.

    Answer this question directly:
    {state["question"]}

    Instructions:
    - Be accurate and clear.
    - Keep answers concise.
    - Do not generate academic research reports.
    - Do not invent sources or citations.
    - If the question requires current information you
      cannot verify, acknowledge that limitation.
    """
    return {
        "answer": get_llm().invoke(prompt).content,
        "citation_audit": {"status": "not_required"},
    }


def citation_verifier(state: ResearchState):
    answer = state["answer"]

    valid_documents = {
        (item["source"], str(item["page"])) for item in state.get("retrieved_evidence", [])
    }
    valid_urls = {item["url"] for item in state.get("web_evidence", [])}

    document_citations = re.findall(r"\[Source:\s*(.*?),\s*Page:\s*(\d+)\]", answer)
    web_citations = re.findall(r"\[Web:\s*(https?://[^\]\s]+)\]", answer)

    verified, invalid = [], []
    for source, page in document_citations:
        citation = (source.strip(), page.strip())
        (verified if citation in valid_documents else invalid).append(citation)
    for url in web_citations:
        (verified if url in valid_urls else invalid).append(url)

    return {
        "citation_audit": {
            "total_citations": len(document_citations) + len(web_citations),
            "verified_citations": len(verified),
            "invalid_citations": len(invalid),
            "invalid_details": invalid,
            "status": "passed" if (verified and not invalid) else "needs_review",
        }
    }


# ---------------------------------------------------------------- conditional edges
def route_question(state: ResearchState) -> str:
    return state.get("route", "simple_qa")


def evaluate_evidence(state: ResearchState) -> str:
    if state["evidence_grade"] == "sufficient":
        return "continue"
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
    if any(word in question for word in comparison_keywords) and len(sources) >= 2:
        return "comparison"
    return "answer"
