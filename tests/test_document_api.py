"""Document endpoints and grounded references, with external model calls mocked."""
from pathlib import Path
from uuid import uuid4

import numpy as np
import pytest
from fastapi.testclient import TestClient

import api
import document_store as docs
import main
import rag

PDF = Path(__file__).parent / 'fixtures' / 'atlas_test.pdf'


class FakeModel:
    def encode(self, texts, **kwargs):
        result = np.zeros((len(texts), 384), dtype=np.float32)
        result[:, 0] = 1
        return result


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv('ATLAS_DB_PATH', str(tmp_path / 'atlas.db'))
    monkeypatch.delenv('ATLAS_RAG_LEGACY_ONLY', raising=False)
    monkeypatch.setattr(rag, 'INDEX_PATH', tmp_path / 'legacy.json')
    monkeypatch.setattr(rag, 'get_embedding_model', lambda: FakeModel())
    with TestClient(api.app, base_url='http://127.0.0.1:8000') as client:
        yield client


def upload(http, name='atlas_test.pdf', raw=None, content_type='application/pdf'):
    return http.post('/documents', files={'file': (name, PDF.read_bytes() if raw is None else raw, content_type)})


def test_document_lifecycle(http):
    assert http.get('/documents').json() == {'documents': []}
    response = upload(http)
    assert response.status_code == 201
    item = response.json()
    assert http.get('/documents').json() == {'documents': [item]}
    assert http.get('/documents').headers['cache-control'] == 'no-store'
    file = http.get('/documents/'+item['id']+'/file')
    assert file.content == PDF.read_bytes()
    assert file.headers['content-disposition'].startswith('attachment;')
    assert file.headers['x-content-type-options'] == 'nosniff'
    assert http.delete('/documents/'+item['id']).status_code == 200
    assert http.get('/documents/'+item['id']+'/file').status_code == 404
    assert 'error' in rag.search_documents('Orion')


def test_duplicate_conflict(http):
    assert upload(http).status_code == 201
    assert upload(http, name='renamed.pdf').status_code == 409


@pytest.mark.parametrize('name,raw,mime,status', [('x.txt', b'abc', 'text/plain', 415), ('x.pdf', b'bad', 'application/pdf', 400), ('x.txt', b'%PDF-test', 'application/pdf', 400)])
def test_reject_invalid_upload(http, name, raw, mime, status):
    assert upload(http, name, raw, mime).status_code == status
    assert http.get('/documents').json()['documents'] == []


def test_oversize(http, monkeypatch):
    monkeypatch.setattr(docs, 'MAX_PDF_BYTES', 10)
    assert upload(http).status_code == 413


@pytest.mark.parametrize('method,path', [('GET','/documents'), ('POST','/documents'), ('GET','/documents/'+str(uuid4())+'/file'), ('DELETE','/documents/'+str(uuid4()))])
def test_origin_guard(http, method, path):
    kwargs = {'files': {'file': ('x.pdf', PDF.read_bytes(), 'application/pdf')}} if method == 'POST' else {}
    assert http.request(method,path,headers={'origin':'https://untrusted.example'},**kwargs).status_code == 403


def test_failed_indexing_returns_generic_error(http, monkeypatch):
    def fail(*args):
        raise RuntimeError('secret internal error')
    monkeypatch.setattr(docs, 'import_pdf', fail)
    response = upload(http)
    assert response.status_code == 502 and 'secret' not in response.text


def test_document_references_persist_and_do_not_leak_between_requests(http, monkeypatch):
    item = upload(http).json()
    def answer(message, **kwargs):
        if message == 'Find Orion':
            main.record_document_sources(rag.search_documents(message))
            main.record_document_sources(rag.search_documents(message))
        return 'Answer'
    monkeypatch.setattr(api, 'run_agent', answer)
    data = http.post('/chat',json={'message':'Find Orion','save_history':True}).json()
    expected = [{'kind':'document','title':'atlas_test.pdf','page':1,'document_id':item['id']}]
    assert data['sources'] == expected
    assert http.get('/conversations/'+data['conversation']['id']).json()['messages'][1]['sources'] == expected
    assert http.post('/chat',json={'message':'Other'}).json()['sources'] == []
