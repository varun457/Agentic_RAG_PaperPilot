"""Command-line entry point.

    python -m researchpilot.cli ingest
    python -m researchpilot.cli ask "your question" [--mode "Deep Research"]
    python -m researchpilot.cli evaluate
"""
import argparse
import logging


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(prog="researchpilot")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ingest", help="Build the ChromaDB index from PDFs in data/")

    ask = sub.add_parser("ask", help="Ask one question and print the report")
    ask.add_argument("question")
    ask.add_argument("--mode", default="Standard Q&A",
                     choices=["Standard Q&A", "Paper Comparison", "Deep Research"])

    sub.add_parser("evaluate", help="Run the test questions and save eval_results.csv")

    args = parser.parse_args()

    if args.command == "ingest":
        from .ingestion import build_index
        print(build_index())

    elif args.command == "ask":
        from .graph import initial_state, research_graph
        result = research_graph.invoke(initial_state(args.question, args.mode))
        print("=" * 65, "\nRESEARCH QUESTION\n", args.question, "\n\nREPORT\n", result["answer"], sep="")
        print("\nEvidence grade:", result.get("evidence_grade", "n/a"))
        print("Retries:", result.get("retry_count", 0))
        print("Evidence passages:", len(result.get("retrieved_evidence", [])))
        print("Citation audit:", result.get("citation_audit"))

    elif args.command == "evaluate":
        from .evaluation import evaluate_researchpilot, summarize
        results = evaluate_researchpilot()
        df = summarize(results)
        print(df.to_string(index=False))
        df.to_csv("eval_results.csv", index=False)
        ok = sum(r["status"] == "Success" for r in results)
        print(f"\nSUCCESS RATE: {ok / len(results) * 100:.1f}%  (saved to eval_results.csv)")


if __name__ == "__main__":
    main()
