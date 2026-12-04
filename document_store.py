"""Managed PDFs: atomic SQLite storage of bytes, metadata and local embeddings."""
import hashlib
import json
from datetime import datetime, timezone
from io import BytesIO
from uuid import uuid4

import numpy as np
from pypdf import PdfReader

from database import database_connection

MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_PAGES = 300
MAX_CHUNKS = 1000
MAX_LIBRARY_CHUNKS = 5000
MAX_LIBRARY_BYTES = 100 * 1024 * 1024
MAX_DOCUMENTS = 50


class InvalidDocument(ValueError):
    pass


class DuplicateDocument(ValueError):
    pass


class DocumentNotFound(LookupError):
    pass


_COLUMNS = 'id, name, size_bytes, page_count, chunk_count, created_at'


def _summary(row):
    return dict(zip(_COLUMNS.split(', '), row))


def list_documents():
    with database_connection() as conn:
        return [_summary(row) for row in conn.execute(
            f'SELECT {_COLUMNS} FROM managed_documents ORDER BY created_at DESC, id').fetchall()]


def _check_capacity(conn, digest, size, chunks=0):
    if conn.execute('SELECT 1 FROM managed_documents WHERE sha256=?', (digest,)).fetchone():
        raise DuplicateDocument('This PDF is already indexed.')
    count, total_bytes, total_chunks = conn.execute(
        'SELECT count(*), coalesce(sum(size_bytes),0), coalesce(sum(chunk_count),0) FROM managed_documents').fetchone()
    if count >= MAX_DOCUMENTS or total_bytes + size > MAX_LIBRARY_BYTES or total_chunks + chunks > MAX_LIBRARY_CHUNKS:
        raise InvalidDocument('Document library limit reached. Delete unused PDFs first.')


def import_pdf(raw: bytes, filename: str):
    """Validate, extract and embed locally; commit only after successful indexing."""
    from rag import MODEL_NAME, split_text, get_embedding_model

    name = filename.replace('\\', '/').rsplit('/', 1)[-1].strip()
    if not name.lower().endswith('.pdf') or len(name) > 200 or any(ord(c) < 32 or ord(c) == 127 for c in name):
        raise InvalidDocument('Choose a PDF with a valid filename (max 200 characters).')
    if not raw or len(raw) > MAX_PDF_BYTES:
        raise InvalidDocument('PDF must be between 1 byte and 20 MiB.')
    if not raw.startswith(b'%PDF-'):
        raise InvalidDocument('File is not a PDF.')
    digest = hashlib.sha256(raw).hexdigest()
    with database_connection() as conn:
        _check_capacity(conn, digest, len(raw))
    doc_id = str(uuid4())
    passages = []
    try:
        reader = PdfReader(BytesIO(raw))
        if reader.is_encrypted:
            raise InvalidDocument('Encrypted PDFs are not supported.')
        pages = len(reader.pages)
        if not 1 <= pages <= MAX_PAGES:
            raise InvalidDocument('PDF must contain 1 to 300 pages.')
        for number, page in enumerate(reader.pages, 1):
            text = page.extract_text() or ''
            # Bound extracted text and avoid excessively long unbroken tokens.
            if len(text) > 250000:
                raise InvalidDocument('PDF page contains too much text.')
            for chunk in split_text(text):
                if len(chunk) > 12000 or len(passages) >= MAX_CHUNKS:
                    raise InvalidDocument('PDF contains too much text (max 1000 passages).')
                passages.append(dict(source=name, page=number, text=chunk, document_id=doc_id))
    except InvalidDocument:
        raise
    except Exception:
        raise InvalidDocument('PDF could not be read.') from None
    if not passages:
        raise InvalidDocument('No readable text. Scanned PDFs need OCR before import.')
    with database_connection() as conn:
        _check_capacity(conn, digest, len(raw), len(passages))
    embeddings = np.asarray(get_embedding_model().encode(
        ['passage: ' + p['text'] for p in passages], normalize_embeddings=True,
        show_progress_bar=False, batch_size=16), dtype=np.float32)
    if embeddings.shape != (len(passages), 384) or not np.isfinite(embeddings).all():
        raise RuntimeError('Invalid embedding output.')
    created = datetime.now(timezone.utc).isoformat()
    with database_connection() as conn:
        conn.execute('BEGIN IMMEDIATE')
        _check_capacity(conn, digest, len(raw), len(passages))
        conn.execute('INSERT INTO managed_documents '
                     '(id,name,sha256,size_bytes,page_count,chunk_count,created_at,model,pdf,passages,embeddings) '
                     'VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                     (doc_id, name, digest, len(raw), pages, len(passages), created, MODEL_NAME, raw,
                      json.dumps(passages, ensure_ascii=False), json.dumps(embeddings.tolist())))
        return _summary(conn.execute(f'SELECT {_COLUMNS} FROM managed_documents WHERE id=?', (doc_id,)).fetchone())


def get_pdf(doc_id):
    with database_connection() as conn:
        row = conn.execute('SELECT name,pdf FROM managed_documents WHERE id=?', (doc_id,)).fetchone()
        if row is None:
            raise DocumentNotFound()
        return row


def delete_document(doc_id):
    with database_connection() as conn:
        if not conn.execute('DELETE FROM managed_documents WHERE id=?', (doc_id,)).rowcount:
            raise DocumentNotFound()


def indexed_passages(model):
    """Return a consistent snapshot without loading the original PDF bytes."""
    passages, embeddings = [], []
    with database_connection() as conn:
        for texts, vectors in conn.execute('SELECT passages,embeddings FROM managed_documents WHERE model=?', (model,)):
            passages.extend(json.loads(texts))
            embeddings.extend(json.loads(vectors))
    return passages, embeddings
