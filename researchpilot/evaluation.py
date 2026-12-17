"""Simple smoke-test evaluation over a set of questions."""
import time

import pandas as pd

from .graph import initial_state, research_graph

TEST_QUESTIONS = [
    "What is the main objective of the uploaded research paper?",
    "What research methodology was used?",
    "Compare the methodologies and findings across the uploaded papers.",
    "Who is the chief minister of tamilnadu?",
]


def evaluate_researchpilot(questions=TEST_QUESTIONS) -> list[dict]:
    results = []
    for i, question in enumerate(questions, 1):
        print(f"Running test {i}/{len(questions)}: {question}")
        start = time.time()
        try:
            out = research_graph.invoke(initial_state(question))
            results.append({
                "question": question,
                "status": "Success",
                "answer": out.get("answer", ""),
                "evidence_count": len(out.get("retrieved_evidence", [])),
                "web_results": len(out.get("web_evidence", [])),
                "citation_status": out.get("citation_audit", {}).get("status", "Not checked"),
                "time_seconds": round(time.time() - start, 2),
            })
        except Exception as exc:
            results.append({
                "question": question, "status": "Failed", "answer": str(exc),
                "evidence_count": 0, "web_results": 0,
                "citation_status": "Failed", "time_seconds": 0,
            })
    return results


def summarize(results: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "Question": r["question"], "Execution": r["status"],
            "Evidence": r["evidence_count"], "Web Results": r["web_results"],
            "Citations": r["citation_status"], "Time (s)": r["time_seconds"],
        }
        for r in results
    ])
