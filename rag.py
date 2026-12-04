import json
import os
import sys
import time
import numpy as np

from pathlib import Path
from functools import lru_cache
from pypdf import PdfReader


BASE_DIR = Path(__file__).resolve().parent
def get_rag_paths():
    """Keep native defaults, with explicit storage paths for containers."""
    return (
        Path(os.environ.get("ATLAS_DOCUMENTS_DIR") or BASE_DIR / "documents").expanduser(),
        Path(os.environ.get("ATLAS_RAG_INDEX_PATH") or BASE_DIR / "rag_index.json").expanduser(),
    )


DOCUMENTS_DIR, INDEX_PATH = get_rag_paths()

MODEL_NAME = "intfloat/multilingual-e5-small"

CHUNK_SIZE = 120
CHUNK_OVERLAP = 30
TOP_K = 4


# ==========================
# EMBEDDING MODEL
# ==========================

@lru_cache(maxsize=1)
def get_embedding_model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(
        MODEL_NAME,
        device="cpu",
        trust_remote_code=False
    )


# ==========================
# TEXT CHUNKING
# ==========================

def split_text(text):
    words = text.split()
    chunks = []

    step = CHUNK_SIZE - CHUNK_OVERLAP

    for start in range(0, len(words), step):
        chunk = words[start:start + CHUNK_SIZE]

        if chunk:
            chunks.append(" ".join(chunk))

        if start + CHUNK_SIZE >= len(words):
            break

    return chunks


# ==========================
# DOCUMENT EXTRACTION
# ==========================

def extract_documents():
    DOCUMENTS_DIR.mkdir(parents=True, exist_ok=True)

    passages = []

    for file in sorted(DOCUMENTS_DIR.iterdir()):

        if not file.is_file() or file.is_symlink():
            continue

        try:
            if file.suffix.lower() == ".pdf":

                reader = PdfReader(file)

                for page_number, page in enumerate(
                    reader.pages, start=1
                ):
                    text = page.extract_text() or ""

                    for chunk in split_text(text):
                        passages.append({
                            "source": file.name,
                            "page": page_number,
                            "text": chunk
                        })

            elif file.suffix.lower() == ".txt":

                text = file.read_text(encoding="utf-8-sig")

                for chunk in split_text(text):
                    passages.append({
                        "source": file.name,
                        "page": None,
                        "text": chunk
                    })

        except Exception as error:
            print(f"Skipped {file.name}: {error}")

    return passages


# ==========================
# VECTOR INDEX
# ==========================

def build_index():
    start = time.perf_counter()

    passages = extract_documents()

    if not passages:
        INDEX_PATH.unlink(missing_ok=True)
        return {
            "error": "No readable documents found."
        }

    model = get_embedding_model()

    texts = [
        "passage: " + item["text"]
        for item in passages
    ]

    embeddings = model.encode(
        texts,
        normalize_embeddings=True,
        show_progress_bar=True,
        batch_size=16
    )

    index = {
        "model": MODEL_NAME,
        "passages": passages,
        "embeddings": embeddings.tolist()
    }

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = INDEX_PATH.with_suffix(".json.tmp")

    temporary_path.write_text(
        json.dumps(index, ensure_ascii=False),
        encoding="utf-8"
    )

    temporary_path.replace(INDEX_PATH)

    elapsed = time.perf_counter() - start

    return {
        "status": "indexed",
        "documents": len({
            item["source"] for item in passages
        }),
        "chunks": len(passages),
        "embedding_dimensions": embeddings.shape[1],
        "indexing_time_seconds": round(elapsed, 3)
    }


# ==========================
# SEMANTIC SEARCH
# ==========================

def search_documents(query):
    """Searches indexed documents and returns relevant passages with sources."""

    if not isinstance(query, str):
        return {"error": "Invalid search query."}

    query = query.strip()

    if not query or len(query) > 1000:
        return {"error": "Invalid query length."}

    start = time.perf_counter()
    passages, embeddings = [], []
    legacy_warning = None
    if INDEX_PATH.exists():
        try:
            index = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
            if index["model"] != MODEL_NAME or len(index["passages"]) != len(index["embeddings"]):
                raise ValueError("Incompatible index")
            passages.extend(index["passages"])
            embeddings.extend(index["embeddings"])
        except (OSError, ValueError, KeyError, TypeError):
            legacy_warning = "Rebuild the legacy document index."
    if os.environ.get("ATLAS_RAG_LEGACY_ONLY") != "1":
        from document_store import indexed_passages
        managed, vectors = indexed_passages(MODEL_NAME)
        passages.extend(managed)
        embeddings.extend(vectors)
    if not passages:
        return {"error": legacy_warning or "No document index. Import a PDF or run rag.py first."}
    indexed_chunks = len(passages)
    # If the query explicitly names an indexed file, restrict ranking to it.
    named = {item["source"].casefold() for item in passages if item["source"].casefold() in query.casefold()}
    if named:
        selected = [(p, v) for p, v in zip(passages, embeddings) if p["source"].casefold() in named]
        passages, embeddings = map(list, zip(*selected))
    vectors = np.asarray(embeddings, dtype=np.float32)

    model = get_embedding_model()

    query_vector = model.encode(
        ["query: " + query],
        normalize_embeddings=True,
        show_progress_bar=False
    )[0]

    # Cosine similarity using normalized vectors
    scores = vectors @ query_vector

    # Stable ranking on ties. A similarity score is not a confidence estimate.
    best_indices = np.argsort(-scores, kind="stable")[:TOP_K]

    results = []

    for position in best_indices:
        item = passages[int(position)]

        results.append({
            **({"document_id": item["document_id"]} if "document_id" in item else {}),
            "source": item["source"],
            "page": item["page"],
            "text": item["text"],
            "similarity": round(
                float(scores[position]), 4
            )
        })

    elapsed = time.perf_counter() - start

    return {
        "query": query,
        **({"warning": legacy_warning} if legacy_warning else {}),
        "indexed_chunks": indexed_chunks,
        "searched_chunks": len(passages),
        "results": results,
        "retrieval_time_seconds": round(elapsed, 3)
    }


# ==========================
# COMMAND LINE INTERFACE
# ==========================

if __name__ == "__main__":

    if len(sys.argv) > 1:
        result = search_documents(
            " ".join(sys.argv[1:])
        )
    else:
        result = build_index()

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=False
    ))