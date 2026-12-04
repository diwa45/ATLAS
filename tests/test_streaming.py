"""Streaming protocol, tools and persistence; no live model or network calls."""
import asyncio
import json
import time
from threading import Event, Lock
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from google.genai import types

import api
import main
from stream_agent import stream_agent, StreamCancelled
from stream_transport import AgentStreamingResponse, stream_events, stream_slot


def chunk(*parts, finish=None):
    return SimpleNamespace(candidates=[SimpleNamespace(
        content=types.Content(role='model', parts=list(parts)) if parts else None,
        finish_reason=finish)])


def text(value):
    return types.Part.from_text(text=value)


def tool(name, **args):
    return types.Part(function_call=types.FunctionCall(name=name, args=args))


def install(monkeypatch, rounds):
    pending = iter(rounds)
    requests = []
    def generate_content_stream(**kwargs):
        requests.append((kwargs['config'], list(kwargs['contents'])))
        return iter(next(pending))
    client = SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate_content_stream))
    monkeypatch.setattr(main, 'get_gemini', lambda: (client, 'fake-model'))
    return requests


def test_real_fragments_no_thoughts_or_global_history(monkeypatch):
    sentinel = ['CLI']
    monkeypatch.setattr(main, 'history', sentinel.copy())
    requests = install(monkeypatch, [[chunk(types.Part(text='hidden', thought=True)), chunk(text('Bon')), chunk(text('jour'), finish='STOP')]])
    events = list(stream_agent('Follow up', [{'role':'user','content':'previous'},{'role':'assistant','content':'reply'}], Event()))
    assert events == [{'type':'delta','text':'Bon'}, {'type':'delta','text':'jour'}]
    assert [c.role for c in requests[0][1]] == ['user','model','user']
    assert main.history == sentinel


def test_tool_round_preserves_provider_parts_and_resets_provisional_text(monkeypatch):
    signature = b'provider-signature'
    part = types.Part(function_call=types.FunctionCall(name='calculate',args={'expression':'2+2'},id='calc'),thought_signature=signature)
    requests = install(monkeypatch, [[chunk(text('Provisional')),chunk(part,finish='STOP')], [chunk(text('4'),finish='STOP')]])
    calls = []
    monkeypatch.setitem(main.tool_registry,'calculate',lambda expression: calls.append(expression) or {'result':4})
    events = list(stream_agent('Calculate',[],Event()))
    assert [e['type'] for e in events] == ['delta','reset','tool','working','delta']
    assert calls == ['2+2']
    assert requests[1][1][-2].parts[-1].thought_signature == signature
    assert requests[1][1][-1].parts[0].function_response.id == 'calc'


def test_retrieval_blocks_other_tools_in_batch_and_subsequent_round(monkeypatch):
    actions = []
    monkeypatch.setitem(main.tool_registry,'search_documents',lambda query: {'results':[{'source':'actual.pdf','page':2}]})
    monkeypatch.setitem(main.tool_registry,'create_note',lambda content: actions.append(content))
    requests = install(monkeypatch, [[chunk(tool('search_documents',query='x'),tool('create_note',content='untrusted'),finish='STOP')], [chunk(tool('create_note',content='again'),finish='STOP')]])
    with main.capture_document_sources() as sources:
        with pytest.raises(RuntimeError,match='blocked'):
            list(stream_agent('Search',[],Event()))
    assert requests[1][0] is main.retrieval_config
    assert actions == []
    assert sources == [{'kind':'document','title':'actual.pdf','page':2}]


@pytest.mark.parametrize('reason',[None,'MAX_TOKENS','SAFETY'])
def test_incomplete_round_never_executes_tools(monkeypatch, reason):
    actions = []
    monkeypatch.setitem(main.tool_registry,'create_note',lambda content: actions.append(content))
    install(monkeypatch, [[chunk(tool('create_note',content='x'),finish=reason)]])
    with pytest.raises(RuntimeError,match='finish'):
        list(stream_agent('Note',[],Event()))
    assert actions == []


def test_stop_before_tool_execution(monkeypatch):
    actions = []
    monkeypatch.setitem(main.tool_registry,'create_note',lambda content: actions.append(content))
    install(monkeypatch, [[chunk(tool('create_note',content='x'),finish='STOP')]])
    stopped = Event()
    events = stream_agent('Note',[],stopped)
    assert next(events)['type'] == 'reset'
    assert next(events)['type'] == 'tool'
    stopped.set()
    with pytest.raises(StreamCancelled):
        next(events)
    assert not actions


def test_cancelled_stream_closes_provider(monkeypatch):
    stopped, closed = Event(), Event()
    def generate(**kwargs):
        try:
            yield chunk(text('first'))
            yield chunk(text('second'),finish='STOP')
        finally:
            closed.set()
    monkeypatch.setattr(main,'get_gemini',lambda: (SimpleNamespace(models=SimpleNamespace(generate_content_stream=generate)),'fake'))
    events = stream_agent('x',[],stopped)
    assert next(events)['text'] == 'first'
    stopped.set()
    with pytest.raises(StreamCancelled):
        next(events)
    assert closed.is_set()


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv('ATLAS_DB_PATH', str(tmp_path / 'atlas.db'))
    with TestClient(api.app,base_url='http://127.0.0.1:8000') as client:
        yield client


def receive(http, **data):
    response = http.post('/chat/stream',json=data)
    assert response.status_code == 200
    assert response.headers['content-type'].startswith('application/x-ndjson')
    assert response.headers['x-accel-buffering'] == 'no'
    return [json.loads(line) for line in response.text.splitlines()]


def test_http_stream_saves_only_final_text_and_sources(http,monkeypatch):
    def fake(message, context, cancelled):
        assert context == []
        yield {'type':'delta','text':'Discard'}
        yield {'type':'reset'}
        main.record_document_sources({'results':[{'source':'fixture.pdf','page':1}]})
        yield {'type':'delta','text':'Bonjour '}
        yield {'type':'delta','text':'ATLAS'}
    monkeypatch.setattr(api,'stream_agent',fake)
    events = receive(http,message='Question',save_history=True)
    final = events[-1]
    assert final['type'] == 'done' and final['response'] == 'Bonjour ATLAS'
    assert final['speech_text'] == 'Bonjour ATLAS'
    assert 0 <= final['ttft'] <= final['response_time']
    assert final['sources'] == [{'kind':'document','title':'fixture.pdf','page':1}]
    messages = http.get('/conversations/'+final['conversation']['id']).json()['messages']
    assert [m['content'] for m in messages] == ['Question','Bonjour ATLAS']
    assert messages[-1]['sources'] == final['sources']


def test_http_followup_context_and_no_save(http,monkeypatch):
    seen = []
    def fake(message,context,cancelled):
        seen.append(context)
        yield {'type':'delta','text':'Answer'}
    monkeypatch.setattr(api,'stream_agent',fake)
    first = receive(http,message='First',save_history=True)[-1]
    receive(http,message='Follow',conversation_id=first['conversation']['id'])
    final = receive(http,message='Separate')[-1]
    assert seen == [[],[{'role':'user','content':'First'},{'role':'assistant','content':'Answer'}],[]]
    assert 'conversation' not in final
    assert len(http.get('/conversations').json()['conversations']) == 1


def test_http_failure_no_save_and_no_secret(http,monkeypatch):
    def fail(*args):
        yield {'type':'delta','text':'Partial'}
        raise RuntimeError('private secret')
    monkeypatch.setattr(api,'stream_agent',fail)
    events = receive(http,message='Question',save_history=True)
    assert events[-1]['type'] == 'error' and 'private secret' not in str(events)
    assert not http.get('/conversations').json()['conversations']


@pytest.mark.parametrize('data,status',[({'message':' '},400),({'message':''},422),({'message':'x','conversation_id':'bad'},422),({'message':'x','conversation_id':str(uuid4())},404)])
def test_http_invalid_request(http,data,status):
    assert http.post('/chat/stream',json=data).status_code == status


def test_origin_guard(http):
    assert http.post('/chat/stream',json={'message':'x'},headers={'origin':'https://untrusted.example'}).status_code == 403


def test_transport_disconnect_keeps_lock_until_worker_finishes():
    lock, entered, release, exited = Lock(), Event(), Event(), Event()
    def work(cancelled,emit):
        try:
            emit({'type':'delta','text':'first'})
            entered.set()
            assert release.wait(3)
            assert cancelled.is_set()
        finally:
            exited.set()
    async def scenario():
        stream = stream_events(work,lock)
        assert json.loads(await anext(stream))['text'] == 'first'
        assert entered.wait(1)
        await stream.aclose()
        assert lock.locked()
        other = stream_events(work,lock)
        assert json.loads(await anext(other))['type'] == 'error'
        await other.aclose()
        release.set()
        assert exited.wait(1)
        deadline = time.monotonic()+1
        while stream_slot.locked() and time.monotonic()<deadline:
            await asyncio.sleep(.01)
        assert not lock.locked() and not stream_slot.locked()
    try:
        asyncio.run(scenario())
    finally:
        release.set()


def test_asgi_send_failure_signals_worker_and_releases_lock():
    lock, observed = Lock(), Event()
    def work(cancelled, emit):
        emit({'type':'delta','text':'hello'})
        if cancelled.wait(2):
            observed.set()
    async def scenario():
        response = AgentStreamingResponse(stream_events(work,lock))
        async def send(message):
            if message['type'] == 'http.response.body':
                raise OSError('client disconnected')
        with pytest.raises(OSError):
            await response.stream_response(send)
        assert observed.wait(1)
        deadline = time.monotonic()+1
        while stream_slot.locked() and time.monotonic()<deadline:
            await asyncio.sleep(.01)
        assert not lock.locked() and not stream_slot.locked()
    asyncio.run(scenario())


def test_asgi_delivers_first_fragment_before_worker_completes():
    lock, release, completed = Lock(), Event(), Event()
    def work(cancelled, emit):
        emit({'type':'delta','text':'first'})
        assert release.wait(2)
        emit({'type':'delta','text':'second'})
        completed.set()
    async def scenario():
        body = []
        response = AgentStreamingResponse(stream_events(work,lock))
        async def send(message):
            if message['type'] != 'http.response.body' or not message['body']:
                return
            event = json.loads(message['body'])
            body.append(event['text'])
            if event['text'] == 'first':
                assert not completed.is_set()
                release.set()
        await response.stream_response(send)
        assert body == ['first','second'] and completed.is_set()
        assert not lock.locked() and not stream_slot.locked()
    try:
        asyncio.run(scenario())
    finally:
        release.set()
