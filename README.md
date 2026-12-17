# PaperPilot AI (ResearchPilot)

Hybrid-RAG research assistant: **LlamaIndex + ChromaDB** (vector + BM25 + cross-encoder rerank),
a **LangGraph** workflow (routing, planning, evidence grading, query rewriting, web fallback,
citation verification), a **FastAPI** streaming engine and a **Streamlit** UI.

## Layout
```
researchpilot/
├── researchpilot/
│   ├── config.py      paths, model names, tunables
│   ├── llm.py         LLM factory (Groq / Gemini / OpenAI)
│   ├── ingestion.py   PDFs -> chunks -> Chroma (run once)
│   ├── retrieval.py   hybrid retrieval + reranker (lazy-loaded)
│   ├── state.py       LangGraph state
│   ├── nodes.py       all graph nodes + routing functions
│   ├── graph.py       builds/compiles the workflow
│   ├── api.py         FastAPI streaming backend
│   ├── evaluation.py  test questions + metrics
│   └── cli.py         ingest / ask / evaluate commands
├── app/streamlit_app.py
├── data/              <- put your PDFs here
└── chroma_db/         <- created by ingest
```

## Setup
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then add your API key(s)
```
In VS Code: Ctrl/Cmd+Shift+P -> "Python: Select Interpreter" -> `.venv`.

## Run (3 steps, 3 terminals or use the Run & Debug panel)
```bash
# 1. Build the index (only when PDFs change)
python -m researchpilot.cli ingest

# 2. Start the engine
uvicorn researchpilot.api:app --port 8002 --reload

# 3. Start the UI
streamlit run app/streamlit_app.py
```
Open http://localhost:8501.

## Other commands
```bash
python -m researchpilot.cli ask "What methodology was used?"
python -m researchpilot.cli ask "Compare the papers" --mode "Paper Comparison"
python -m researchpilot.cli evaluate
```

## Notes
- The first run downloads the embedding and reranker models (~150 MB); later runs use the cache.
- If `index_ready` is false or the UI warns the knowledge base is empty, run the ingest step.
- Run all commands from the project root.
