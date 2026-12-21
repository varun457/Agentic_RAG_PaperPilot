"""Hybrid retrieval (vector + BM25, fused with RRF) followed by cross-encoder reranking.

Models and indexes are loaded lazily and cached, so importing this module is cheap.
"""
from functools import lru_cache

from llama_index.core.schema import NodeWithScore

from .config import (
    CHROMA_DIR, COLLECTION_NAME, EMBED_MODEL_NAME, NODES_PATH,
    RERANKER_MODEL_NAME, RETRIEVAL_TOP_K, RRF_K,
)


class IndexNotBuiltError(RuntimeError):
    pass


def index_is_ready() -> bool:
    return NODES_PATH.exists() and NODES_PATH.stat().st_size > 0


@lru_cache(maxsize=1)
def get_embed_model():
    from llama_index.embeddings.huggingface import HuggingFaceEmbedding
    return HuggingFaceEmbedding(model_name=EMBED_MODEL_NAME)


@lru_cache(maxsize=1)
def get_reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANKER_MODEL_NAME)


@lru_cache(maxsize=1)
def get_retrievers():
    """Returns (vector_retriever, bm25_retriever) built from the persisted index."""
    import chromadb
    from llama_index.core import VectorStoreIndex
    from llama_index.core.retrievers import VectorIndexRetriever
    from llama_index.core.schema import TextNode
    from llama_index.retrievers.bm25 import BM25Retriever
    from llama_index.vector_stores.chroma import ChromaVectorStore

    if not index_is_ready():
        raise IndexNotBuiltError(
            "Knowledge base not built yet. Put PDFs in data/ and run: "
            "python -m researchpilot.cli ingest"
        )

    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    collection = client.get_collection(COLLECTION_NAME)
    index = VectorStoreIndex.from_vector_store(
        ChromaVectorStore(chroma_collection=collection),
        embed_model=get_embed_model(),
    )

    with open(NODES_PATH, encoding="utf-8") as f:
        nodes = [TextNode.from_json(line) for line in f if line.strip()]

    k = min(RETRIEVAL_TOP_K, len(nodes))
    vector_retriever = VectorIndexRetriever(index=index, similarity_top_k=k)
    bm25_retriever = BM25Retriever.from_defaults(nodes=nodes, similarity_top_k=k)
    return vector_retriever, bm25_retriever


def reset_caches():
    get_retrievers.cache_clear()


def hybrid_retrieval(query: str) -> list[NodeWithScore]:
    if not index_is_ready():
        return []
    vector_retriever, bm25_retriever = get_retrievers()
    rankings: dict = {}

    for results in (vector_retriever.retrieve(query), bm25_retriever.retrieve(query)):
        for rank, result in enumerate(results, 1):
            entry = rankings.setdefault(result.node.node_id, {"node": result.node, "score": 0.0})
            entry["score"] += 1 / (RRF_K + rank)

    ranked = sorted(rankings.values(), key=lambda x: x["score"], reverse=True)
    return [NodeWithScore(node=r["node"], score=r["score"]) for r in ranked]


def rerank_results(query: str, results: list[NodeWithScore], top_n: int = 5) -> list[NodeWithScore]:
    if not results:
        return []
    scores = get_reranker().predict([(query, r.text) for r in results])
    reranked = sorted(zip(results, scores), key=lambda x: x[1], reverse=True)
    return [NodeWithScore(node=r.node, score=float(s)) for r, s in reranked[:top_n]]
