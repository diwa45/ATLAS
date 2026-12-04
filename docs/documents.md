# Managed PDF library (phase 11)

## Usage

Open ATLAS on loopback. The DOCUMENTS sidebar accepts one PDF at a time by file picker or by dropping it on the import control. Upload progress is measured in bytes; the indexing stage uses an indeterminate indicator, not a fabricated percentage. A successful import lists the PDF's page and passage counts. Ask ATLAS about a document by its filename, optionally explicitly asking it to use `search_documents`. Expand “Sources and retrieved passages” to see document names and page numbers returned by the search tool. The download icon saves the original PDF; deletion requires confirmation in the UI. The refresh icon reconciles the list if an operation timed out.

The library is shared across conversations. Indexing, extraction and embeddings run locally, without using Gemini quota. When a question uses document search, the retrieved text and relevant conversation context are sent to Gemini. Do not import confidential documents you cannot send to this provider. Only import trusted PDFs. There is no OCR, PDF sandbox or malware scanning. The source panel shows candidate pages actually returned to Gemini, not independently verified evidence for each claim. It may include pages not used in the final answer. PDF references persist in conversation history, even after deleting the PDF. Delete the corresponding conversations separately if desired.

## Storage

Managed PDF bytes, metadata, normalized vectors and extracted text are stored in a new `managed_documents` table in the same SQLite database. Imports commit atomically after successful embedding; failed imports do not leave partial entries. SHA-256 detects identical bytes even under a different filename. Limits: 20 MiB per PDF, 300 pages, 1,000 passages per PDF, 50 PDFs / 100 MiB original PDFs / 5,000 passages per managed library. Extracted text and embeddings increase storage usage beyond the original PDF byte limit. No new dependencies or volumes. Existing memory, reminders, notes and conversations are preserved. Native storage and Docker storage are separate. Deletion removes managed PDF bytes and vectors from search, not older conversation text, and is not a secure disk erase. SQLite can retain freed pages and file size. Back up the database privately; never commit it. Do not use `docker compose down -v`.

Existing read-only `/documents` and JSON index remain supported by `python rag.py`; these legacy PDFs/TXT files are not listed or deletable in the managed library. Search combines both indexes, with ranking over matching filenames if a known filename appears in the search query, or the entire combined index otherwise. Two files with the same name may be ambiguous; use unique filenames. A corrupt/incompatible legacy index may require rebuilding. For isolated CLI tests use `ATLAS_RAG_LEGACY_ONLY=1` and an isolated legacy index. The live benchmark explicitly excludes managed documents to avoid leaking personal PDFs. The PDF model remains `intfloat/multilingual-e5-small`, 384 dimensions, normalized cosine scores and up to four returned passages. Similarity is not confidence. The retrieval algorithm is not a full-document summarizer; scanned PDFs need external OCR first. PDFs with mixed scanned/text pages only index readable text.

## HTTP endpoints

- `GET /documents`: metadata only.
- `POST /documents`: multipart field `file`, synchronous extraction and embedding, 201 on success, 409 identical bytes, 400 invalid/unsupported PDF or quota, 413 oversized, 415 wrong MIME, 502 embedding failure.
- `GET /documents/{uuid}/file`: original file as attachment, not inline rendering.
- `DELETE /documents/{uuid}`: removes that managed file and vectors.
- `/chat` keeps its existing response fields; `sources` may contain `{kind:"document", title, page, document_id?}` in addition to existing `{url,title}` web references. The server gathers document references directly from actual tool results. Old conversation records remain readable.

Origin and trusted-host validation remain in place. Operations serialize with the existing agent lock. The nginx upload envelope is 22 MiB; the app enforces 20 MiB for PDF bytes after multipart parsing. Long indexing is synchronous and can exceed the HTTP timeout; refresh before retrying. The current local single-user architecture is not intended for hostile remote uploads or public deployment.

## Validation

- `docker compose up -d --build` then `docker compose ps`.
- `docker compose exec backend python -m pytest -q` (new tests mock model inference).
- Open ATLAS and import `tests/fixtures/atlas_test.pdf`. Check one page, one passage and download; try importing the same bytes again under another filename.
- Ask `Selon atlas_test.pdf, quel est le code expérimental ? Utilise search_documents et cite la page.` Expect ORION-7842 and a structured reference to page 1. Ask for the director: the document does not specify one.
- Refresh and reopen the conversation; verify the sources remain. Recreate containers with `docker compose down` then `docker compose up -d --no-build --pull never`; check PDF and source persistence. Delete only the imported synthetic document. Verify it disappears from managed results. Do not delete the legacy index or personal PDFs.
- For real multi-document quality, prepare two synthetic text PDFs with distinct facts and multiple pages, measure retrieval ranks and answers. The unit test uses deterministic simulated vectors, not a quality benchmark of the real embedding model.
