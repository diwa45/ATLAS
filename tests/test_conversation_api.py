"""HTTP contracts and context isolation, with all model calls mocked."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import api
import main
from google.genai import types
from types import SimpleNamespace


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv('ATLAS_DB_PATH', str(tmp_path / 'atlas.db'))
    with TestClient(api.app, base_url='http://127.0.0.1:8000') as client:
        yield client


def test_thread_lifecycle_and_context(http, monkeypatch):
    seen = []
    def reply(message, conversation_history):
        seen.append(conversation_history)
        return 'Answer: ' + message
    monkeypatch.setattr(api, 'run_agent', reply)
    a = http.post('/chat', json={'message':'A', 'save_history':True}).json()['conversation']['id']
    b = http.post('/chat', json={'message':'B', 'save_history':True}).json()['conversation']['id']
    response = http.post('/chat', json={'message':'A2', 'conversation_id':a})
    assert response.status_code == 200
    assert seen == [[], [], [{'role':'user','content':'A'}, {'role':'assistant','content':'Answer: A'}]]
    assert len(http.get('/conversations/'+b).json()['messages']) == 2
    assert len(http.get('/conversations/'+a).json()['messages']) == 4
    assert http.patch('/conversations/'+a, json={'title':'Renamed'}).json()['title'] == 'Renamed'
    assert http.delete('/conversations/'+a).status_code == 200
    assert http.get('/conversations/'+a).status_code == 404
    assert [c['id'] for c in http.get('/conversations').json()['conversations']] == [b]


def test_legacy_chat_is_stateless(http, monkeypatch):
    seen = []
    monkeypatch.setattr(api, 'run_agent', lambda message, conversation_history: seen.append(conversation_history) or 'ok')
    for _ in range(2):
        data = http.post('/chat', json={'message':'Hello'}).json()
        assert 'conversation' not in data
    assert seen == [[], []]
    assert http.get('/conversations').json() == {'conversations':[]}


def test_missing_id_rejected_before_model(http, monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail('Model must not be called')
    monkeypatch.setattr(api, 'run_agent', fail)
    assert http.post('/chat', json={'message':'Hello','conversation_id':str(uuid4())}).status_code == 404
    assert http.post('/chat', json={'message':'Hello','conversation_id':'invalid'}).status_code == 422


def test_failed_turn_not_saved(http, monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError('fake failure')
    monkeypatch.setattr(api, 'run_agent', fail)
    assert http.post('/chat', json={'message':'Hello','save_history':True}).status_code == 502
    assert http.get('/conversations').json()['conversations'] == []


@pytest.mark.parametrize('method,path,body', [
    ('GET','/conversations',None), ('GET','/conversations/'+str(uuid4()),None),
    ('PATCH','/conversations/'+str(uuid4()),{'title':'test'}),
    ('DELETE','/conversations/'+str(uuid4()),None),
])
def test_history_origin_guard(http, method, path, body):
    assert http.request(method,path,json=body,headers={'origin':'https://untrusted.example'}).status_code == 403


def test_vision_history(http, monkeypatch):
    monkeypatch.setattr(api, 'analyze_image', lambda raw, question: 'Blue image')
    response = http.post('/vision', data={'message':'Describe', 'save_history':'true'}, files={'image':('sample.png',b'fake','image/png')})
    assert response.status_code == 200
    detail = http.get('/conversations/'+response.json()['conversation']['id']).json()
    assert detail['messages'][0]['imageName'] == 'sample.png'
    assert detail['messages'][1]['content'] == 'Blue image'


def test_explicit_context_does_not_use_or_update_global_history(monkeypatch):
    captured = []
    def generate_content(**kwargs):
        captured.extend(kwargs['contents'])
        return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role='model', parts=[types.Part.from_text(text='done')]))], function_calls=[], text='done')
    monkeypatch.setattr(main, 'get_gemini', lambda: (SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)), 'fake'))
    sentinel = ['CLI only']
    monkeypatch.setattr(main, 'history', sentinel.copy())
    assert main.run_agent('Follow up', conversation_history=[{'role':'user','content':'Question'},{'role':'assistant','content':'Answer'}]) == 'done'
    assert [c.role for c in captured] == ['user','model','user']
    assert [c.parts[0].text for c in captured] == ['Question','Answer','Follow up']
    assert main.history == sentinel
