"""Real PDF parsing and SQLite; deterministic synthetic embeddings, no downloads."""
import json
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

import document_store as docs
import rag
from memory import save_memory, recall_memory

FIXTURE = Path(__file__).parent / 'fixtures' / 'atlas_test.pdf'


def pdf_bytes(*texts):
    writer = PdfWriter()
    for text in texts:
        page = writer.add_blank_page(width=300, height=300)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        stream = DecodedStreamObject()
        stream.set_data(f'BT /F1 12 Tf 20 200 Td ({text}) Tj ET'.encode())
        page[NameObject('/Contents')] = writer._add_object(stream)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


class FakeModel:
    def encode(self, texts, **kwargs):
        vectors = np.zeros((len(texts), 384), dtype=np.float32)
        for i, text in enumerate(texts):
            vectors[i, 0 if 'orion' in text.lower() else 1 if 'phoenix' in text.lower() else 2] = 1
        return vectors


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setenv('ATLAS_DB_PATH', str(tmp_path / 'atlas.db'))
    monkeypatch.delenv('ATLAS_RAG_LEGACY_ONLY', raising=False)
    monkeypatch.setattr(rag, 'INDEX_PATH', tmp_path / 'legacy.json')
    monkeypatch.setattr(rag, 'get_embedding_model', lambda: FakeModel())


def test_import_round_trip_and_safe_basename():
    raw = FIXTURE.read_bytes()
    added = docs.import_pdf(raw, '../../atlas_test.pdf')
    assert added['name'] == 'atlas_test.pdf'
    assert added['page_count'] == 1 and added['chunk_count'] == 1
    assert docs.list_documents() == [added]
    assert docs.get_pdf(added['id']) == ('atlas_test.pdf', raw)
    assert 'ORION-7842' in rag.search_documents('Orion')['results'][0]['text']


def test_duplicate_content_under_different_name():
    docs.import_pdf(FIXTURE.read_bytes(), 'first.pdf')
    with pytest.raises(docs.DuplicateDocument):
        docs.import_pdf(FIXTURE.read_bytes(), 'second.pdf')
    assert len(docs.list_documents()) == 1


@pytest.mark.parametrize('raw,name', [(b'', 'empty.pdf'), (b'not pdf', 'wrong.pdf'), (b'%PDF-broken', 'broken.pdf'), (b'%PDF-', 'file.txt'), (b'%PDF-', 'bad\nname.pdf')])
def test_invalid_pdf(raw, name):
    with pytest.raises(docs.InvalidDocument):
        docs.import_pdf(raw, name)
    assert docs.list_documents() == []


def test_blank_pdf_rejected():
    writer = PdfWriter(); writer.add_blank_page(width=100, height=100)
    out = BytesIO(); writer.write(out)
    with pytest.raises(docs.InvalidDocument, match='No readable text'):
        docs.import_pdf(out.getvalue(), 'scan.pdf')


def test_encrypted_pdf_rejected():
    writer = PdfWriter(clone_from=PdfReader(FIXTURE)); writer.encrypt('test')
    out = BytesIO(); writer.write(out)
    with pytest.raises(docs.InvalidDocument, match='Encrypted'):
        docs.import_pdf(out.getvalue(), 'encrypted.pdf')


def test_limits(monkeypatch):
    monkeypatch.setattr(docs, 'MAX_PDF_BYTES', 10)
    with pytest.raises(docs.InvalidDocument, match='20 MiB'):
        docs.import_pdf(FIXTURE.read_bytes(), 'large.pdf')


def test_page_limit(monkeypatch):
    monkeypatch.setattr(docs, 'MAX_PAGES', 1)
    with pytest.raises(docs.InvalidDocument, match='pages'):
        docs.import_pdf(pdf_bytes('Orion', 'Phoenix'), 'large.pdf')


def test_library_limit(monkeypatch):
    monkeypatch.setattr(docs, 'MAX_DOCUMENTS', 1)
    docs.import_pdf(pdf_bytes('Orion'), 'one.pdf')
    with pytest.raises(docs.InvalidDocument, match='library limit'):
        docs.import_pdf(pdf_bytes('Phoenix'), 'two.pdf')


def test_index_failure_is_atomic(monkeypatch):
    class Broken:
        def encode(self, *args, **kwargs):
            raise RuntimeError('simulated model failure')
    monkeypatch.setattr(rag, 'get_embedding_model', lambda: Broken())
    with pytest.raises(RuntimeError):
        docs.import_pdf(FIXTURE.read_bytes(), 'failed.pdf')
    assert docs.list_documents() == []


def test_multi_document_page_ranking_and_name_filter():
    a = docs.import_pdf(pdf_bytes('Other information', 'Orion identification code'), 'alpha.pdf')
    b = docs.import_pdf(pdf_bytes('Phoenix recovery protocol'), 'beta.pdf')
    result = rag.search_documents('Orion')
    assert result['indexed_chunks'] == 3
    assert result['results'][0]['document_id'] == a['id']
    assert result['results'][0]['page'] == 2
    result = rag.search_documents('Orion in beta.pdf')
    assert len(result['results']) == 1 and result['results'][0]['document_id'] == b['id']


def test_delete_removes_index_but_preserves_memory():
    save_memory('language', 'Python')
    a = docs.import_pdf(pdf_bytes('Orion'), 'one.pdf')
    b = docs.import_pdf(pdf_bytes('Phoenix'), 'two.pdf')
    docs.delete_document(a['id'])
    assert docs.list_documents() == [b]
    assert all(p['document_id'] == b['id'] for p in rag.search_documents('Orion')['results'])
    assert recall_memory()['memories'] == {'language': 'Python'}
    with pytest.raises(docs.DocumentNotFound):
        docs.get_pdf(a['id'])
    with pytest.raises(docs.DocumentNotFound):
        docs.delete_document(a['id'])


def test_legacy_index_and_isolated_benchmark(monkeypatch):
    docs.import_pdf(pdf_bytes('Phoenix'), 'managed.pdf')
    rag.INDEX_PATH.write_text(json.dumps({'model':rag.MODEL_NAME,'passages':[{'source':'legacy.pdf','page':1,'text':'Orion'}], 'embeddings':FakeModel().encode(['Orion']).tolist()}))
    assert rag.search_documents('Orion')['indexed_chunks'] == 2
    monkeypatch.setenv('ATLAS_RAG_LEGACY_ONLY', '1')
    result = rag.search_documents('Orion')
    assert result['indexed_chunks'] == 1 and result['results'][0]['source'] == 'legacy.pdf'


def test_missing_document():
    with pytest.raises(docs.DocumentNotFound):
        docs.get_pdf(str(uuid4()))
