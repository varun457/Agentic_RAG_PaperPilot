from typing import Any, Dict, List, TypedDict


class ResearchState(TypedDict, total=False):
    question: str
    mode: str
    llm_provider: str
    chat_history: List[Dict[str, str]]
    route: str
    sub_questions: List[str]
    retrieved_evidence: List[Dict[str, Any]]
    evidence_grade: str
    retry_count: int
    answer: str
    citation_audit: Dict[str, Any]
    web_evidence: List[Dict[str, Any]]
