"""RAG module: load policies.md, chunk by section, embed, and search with citations."""

import os
import re
from typing import Optional

from langchain_google_genai import GoogleGenerativeAIEmbeddings

POLICIES_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "policies.md")

# In-memory vector store: list of (chunk_text, source, embedding)
_vector_store: list[tuple[str, str, list[float]]] = []
_embeddings: Optional[GoogleGenerativeAIEmbeddings] = None


def _get_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Lazily initialize the Gemini embedding model."""
    global _embeddings
    if _embeddings is None:
        _embeddings = GoogleGenerativeAIEmbeddings(
            model=os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001"),
            google_api_key=os.getenv("GOOGLE_API_KEY"),
        )
    return _embeddings


def _chunk_by_section(text: str) -> list[tuple[str, str]]:
    """Split policies.md into sections by markdown headings.

    Returns a list of (section_title, chunk_text).
    """
    chunks: list[tuple[str, str]] = []
    current_title = "General"
    current_lines: list[str] = []

    for line in text.splitlines():
        if line.startswith("# "):
            if current_lines:
                chunks.append((current_title, "\n".join(current_lines).strip()))
                current_lines = []
            current_title = line[2:].strip()
        elif line.startswith("## "):
            if current_lines:
                chunks.append((current_title, "\n".join(current_lines).strip()))
                current_lines = []
            current_title = line[3:].strip()
        else:
            current_lines.append(line)

    if current_lines:
        chunks.append((current_title, "\n".join(current_lines).strip()))

    return [(title, body) for title, body in chunks if body]


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two vectors."""
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def load_policies() -> None:
    """Load policies.md, chunk by section, embed each chunk, and store in memory.

    If embedding fails (e.g., invalid API key), the vector store stays empty
    and search_policies() will return empty results — the server still starts.
    """
    global _vector_store
    if not os.path.exists(POLICIES_PATH):
        print(f"[RAG] policies.md not found at {POLICIES_PATH}")
        return

    with open(POLICIES_PATH, "r", encoding="utf-8") as f:
        text = f.read()

    chunks = _chunk_by_section(text)
    print(f"[RAG] Loaded {len(chunks)} policy sections from policies.md")

    try:
        embeddings = _get_embeddings()
        _vector_store = []
        for title, body in chunks:
            vector = embeddings.embed_query(body)
            _vector_store.append((body, title, vector))
            print(f"[RAG] Embedded section: {title}")
        print(f"[RAG] Vector store ready with {len(_vector_store)} chunks")
    except Exception as exc:  # noqa: BLE001
        print(f"[RAG] Embedding failed (check GOOGLE_API_KEY): {exc}")
        print("[RAG] Vector store left empty — RAG search will return no results")
        _vector_store = []


def search_policies(query: str, top_k: int = 3) -> list[dict]:
    """Search policy chunks by cosine similarity.

    Returns a list of dicts with keys: title, content, source.
    """
    if not _vector_store:
        print("[RAG] Vector store empty — calling load_policies()")
        load_policies()

    embeddings = _get_embeddings()
    query_vector = embeddings.embed_query(query)

    scored = []
    for content, source, vector in _vector_store:
        sim = _cosine_similarity(query_vector, vector)
        scored.append((sim, content, source))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:top_k]

    results = []
    for sim, content, source in top:
        results.append(
            {
                "title": source,
                "content": content,
                "source": "policies.md",
                "score": round(sim, 4),
            }
        )
        print(f"[RAG] Match '{source}' score={sim:.4f}")

    return results
