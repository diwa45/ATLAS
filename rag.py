import json
import os
import sys
import time
import numpy as np

from pathlib import Path
from functools import lru_cache
from pypdf import PdfReader
from sentence_transformers import SentenceTransformer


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

    if not INDEX_PATH.exists():
        return {
            "error": "No document index. Run rag.py first."
        }

    start = time.perf_counter()

    index = json.loads(
        INDEX_PATH.read_text(encoding="utf-8")
    )

    if index["model"] != MODEL_NAME:
        return {"error": "Rebuild the document index."}

    passages = index["passages"]

    vectors = np.array(
        index["embeddings"],
        dtype=np.float32
    )

    model = get_embedding_model()

    query_vector = model.encode(
        ["query: " + query],
        normalize_embeddings=True,
        show_progress_bar=False
    )[0]

    # Cosine similarity using normalized vectors
    scores = vectors @ query_vector

    best_indices = np.argsort(scores)[::-1][:TOP_K]

    results = []

    for position in best_indices:
        item = passages[int(position)]

        results.append({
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
        "indexed_chunks": len(passages),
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