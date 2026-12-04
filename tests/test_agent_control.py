"""Offline policy, approval, memory and HTTP integration tests."""
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import agent_control as control
import api
import main
import memory
import productivity
from database import database_connection

HEADERS = {'X-ATLAS-Control': '1'}


@pytest.fixture(autouse=True)
def clear_pending():
    with control._pending_lock:
        control._pending.clear()
    yield
    with control._pending_lock:
        control._pending.clear()


@pytest.fixture
def http():
    with TestClient(api.app, base_url='http://127.0.0.1:8000') as client:
        yield client


def propose(name='save_memory', args=None):
    args = args if args is not None else {'key': 'favorite_language', 'value': 'Rust'}
    with control.controlled_turn('Please perform the requested action') as turn:
        result = control.dispatch(name, args, False)
        assert result['status'] == 'confirmation_required'
        assert control.pending_actions() == []
    control.publish_proposals(turn)
    return control.pending_actions()[0]


def test_legacy_memory_and_categories():
    memory.save_memory('favorite_language', 'Python')
    assert control.memory_values() == [{'key':'favorite_language','value':'Python','category':'preference'}]
    control.put_memory('favorite_language','Rust','project')
    assert memory.recall_memory()['memories'] == {'favorite_language':'Rust'}
    assert control.memory_values()[0]['category'] == 'project'
    memory.create_note('Keep this note')
    control.remove_memory('favorite_language')
    assert not control.memory_values()
    assert memory.list_notes()['notes'][0]['content'] == 'Keep this note'
    with database_connection() as conn:
        assert conn.execute('SELECT count(*) FROM memory_metadata').fetchone()[0] == 0


@pytest.mark.parametrize('key,value', [('password','test'),('api_key','test'),('language','Bearer demo-token'),('','value'),('x','x'*501)])
def test_memory_validation(key,value):
    with pytest.raises(control.ControlError):
        control.put_memory(key,value)
    assert not control.memory_values()


def test_memory_limit_and_existing_update(monkeypatch):
    monkeypatch.setattr(control,'MAX_MEMORY',1)
    control.put_memory('a','one')
    control.put_memory('a','two')
    with pytest.raises(control.ControlError):
        control.put_memory('b','three')
    assert memory.recall_memory()['memories'] == {'a':'two'}


def test_opt_in_context_and_suggestions():
    control.put_memory('favorite_programming_language','Rust','preference')
    control.put_memory('favorite_drink','Tea','preference')
    with control.controlled_turn('Quel langage de programming ?'):
        assert control.contextual_part() is None
    control.set_preferences({'recall_context':True,'suggest_memory':True})
    with control.controlled_turn('Which programming language?') as turn:
        assert [x['value'] for x in turn.memories] == ['Rust']
        extra = control.contextual_part()
        assert 'Rust' in extra and 'Tea' not in extra and 'suggest_memory enabled' in extra
    control.set_permission('recall_memory',False)
    with control.controlled_turn('Which programming language?') as turn:
        assert not turn.memories


def test_one_use_approval_exact_value():
    action = propose()
    assert memory.recall_memory()['memories'] == {}
    assert control.resolve_action(action['id'],True)['status'] == 'completed'
    assert memory.recall_memory()['memories'] == {'favorite_language':'Rust'}
    with pytest.raises(KeyError):
        control.resolve_action(action['id'],True)


def test_rejected_note_never_executes():
    action = propose('create_note',{'content':'Test note'})
    assert control.resolve_action(action['id'],False)['status'] == 'rejected'
    assert memory.list_notes()['notes'] == []


def test_reminder_requires_confirmation_and_starts_on_approval():
    action = propose('create_reminder',{'content':'Test reminder','minutes_from_now':5})
    assert productivity.list_reminders()['reminders'] == []
    assert control.resolve_action(action['id'],True)['status'] == 'completed'
    assert productivity.list_reminders()['reminders'][0]['content'] == 'Test reminder'


def test_expiration(monkeypatch):
    action = propose()
    monkeypatch.setattr(control.time,'monotonic',lambda: float('inf'))
    assert not control.pending_actions()
    with pytest.raises(KeyError):
        control.resolve_action(action['id'],True)


def test_permission_rechecked_after_proposal():
    action = propose()
    control.set_permission('save_memory',False)
    assert control.resolve_action(action['id'],True)['status'] == 'blocked'
    assert not memory.recall_memory()['memories']


def test_blocked_tool_never_called(monkeypatch):
    calls=[]
    monkeypatch.setitem(main.tool_registry,'calculate',lambda **kw: calls.append(kw))
    control.set_permission('calculate',False)
    with control.controlled_turn('Calculate'):
        assert 'error' in control.dispatch('calculate',{'expression':'2+2'},False)
    assert not calls


def test_plan_only_blocks_actions_but_calculates():
    with control.controlled_turn('Plan this',plan_only=True) as turn:
        assert 'plan-only' in control.contextual_part()
        assert 'error' in control.dispatch('save_memory',{'key':'language','value':'Rust'},False)
        assert 'error' not in control.dispatch('calculate',{'expression':'2+2'},False)
    control.publish_proposals(turn)
    assert not control.pending_actions()


def test_private_tool_read_blocks_later_web(monkeypatch):
    calls=[]
    monkeypatch.setitem(main.tool_registry,'search_web',lambda **kw: calls.append(kw))
    with control.controlled_turn('Recall and search'):
        control.dispatch('recall_memory',{},False)
        assert 'error' in control.dispatch('search_web',{'query':'public'},True)
    assert not calls


def test_rag_guard_prevents_proposals():
    with control.controlled_turn('Read PDF') as turn:
        assert 'error' in control.dispatch('save_memory',{'key':'language','value':'Rust'},True)
    control.publish_proposals(turn)
    assert not control.pending_actions()


def test_unpublished_and_duplicate_proposals():
    with control.controlled_turn('Remember') as turn:
        for _ in range(2):
            assert control.dispatch('save_memory',{'key':'language','value':'Rust'},False)['status'] == 'confirmation_required'
        assert len(turn.proposals) == 1
    # Simulate failed or cancelled request: don't publish.
    assert not control.pending_actions()
    assert not memory.recall_memory()['memories']


def test_proposals_cannot_cross_database(tmp_path,monkeypatch):
    action = propose()
    monkeypatch.setenv('ATLAS_DB_PATH',str(tmp_path/'other.db'))
    assert not control.pending_actions()
    with pytest.raises(KeyError):
        control.resolve_action(action['id'],True)


def test_direct_call_cannot_bypass_approval():
    part = main.execute_tool_call(SimpleNamespace(name='save_memory',args={'key':'language','value':'Rust'},id=None),False)
    assert 'error' in part.function_response.response
    assert not memory.recall_memory()['memories']


def test_audit_has_no_payload_and_is_bounded():
    action = propose('create_note',{'content':'UNIQUE PRIVATE TEST CONTENT'})
    control.resolve_action(action['id'],True)
    for _ in range(205):
        control.audit('calculate','completed')
    with database_connection() as conn:
        assert conn.execute('SELECT count(*) FROM agent_activity').fetchone()[0] == 200
        assert 'UNIQUE PRIVATE TEST CONTENT' not in str(conn.execute('SELECT * FROM agent_activity').fetchall())
    assert len(control.control_state()['activity']) == 30


def test_tool_budget():
    with control.controlled_turn('Calculate several values'):
        for _ in range(12):
            assert 'error' not in control.dispatch('calculate',{'expression':'2+2'},False)
        assert 'error' in control.dispatch('calculate',{'expression':'2+2'},False)


def test_http_crud_settings_permissions(http):
    state = http.get('/controls').json()
    assert state['settings'] == {'suggest_memory':False,'recall_context':False}
    assert http.get('/controls').headers['cache-control'] == 'no-store'
    assert http.put('/controls/memory',headers=HEADERS,json={'key':'project','value':'NOVA','category':'project'}).status_code == 200
    assert http.patch('/controls/settings',headers=HEADERS,json={'suggest_memory':True}).status_code == 200
    assert http.put('/controls/permissions/search_web',headers=HEADERS,json={'enabled':False}).status_code == 200
    state = http.get('/controls').json()
    assert state['memories'][0]['value'] == 'NOVA' and state['settings']['suggest_memory']
    assert next(x for x in state['permissions'] if x['name']=='search_web')['mode'] == 'blocked'
    assert http.post('/controls/memory/delete',headers=HEADERS,json={'key':'project'}).status_code == 200
    assert http.get('/controls').json()['memories'] == []


@pytest.mark.parametrize('headers',[{}, {'X-ATLAS-Control':'1','Origin':'https://untrusted.example'}])
def test_http_write_guard(http,headers):
    assert http.put('/controls/memory',headers=headers,json={'key':'x','value':'y'}).status_code == 403
    assert not memory.recall_memory()['memories']


def test_http_sync_proposal_requires_approval(http,monkeypatch):
    def fake(message,conversation_history):
        result = control.dispatch('save_memory',{'key':'language','value':'Rust'},False)
        assert result['status'] == 'confirmation_required'
        return 'Approve in controls.'
    monkeypatch.setattr(api,'run_agent',fake)
    assert http.post('/chat',json={'message':'Remember Rust'}).json()['pending_actions'] == 1
    assert not memory.recall_memory()['memories']
    action = http.get('/controls').json()['pending'][0]
    path = '/controls/actions/'+action['id']
    assert http.post(path,headers=HEADERS,json={'approved':True}).json()['status'] == 'completed'
    assert http.post(path,headers=HEADERS,json={'approved':True}).status_code == 404


def test_http_stream_proposal_requires_approval(http,monkeypatch):
    def fake(message,context,cancelled):
        result = control.dispatch('create_note',{'content':'Test note'},False)
        assert result['status'] == 'confirmation_required'
        yield {'type':'delta','text':'Confirm the note.'}
    monkeypatch.setattr(api,'stream_agent',fake)
    events=[json.loads(line) for line in http.post('/chat/stream',json={'message':'Note'}).text.splitlines()]
    assert events[-1]['type']=='done' and events[-1]['pending_actions']==1
    assert not memory.list_notes()['notes']
    action=http.get('/controls').json()['pending'][0]
    assert http.post('/controls/actions/'+action['id'],headers=HEADERS,json={'approved':True}).json()['status']=='completed'
    assert memory.list_notes()['notes'][0]['content']=='Test note'


def test_failed_stream_does_not_publish_proposal(http,monkeypatch):
    def fake(*args):
        control.dispatch('create_note',{'content':'Do not save'},False)
        yield {'type':'delta','text':'Partial'}
        raise RuntimeError('failure')
    monkeypatch.setattr(api,'stream_agent',fake)
    events=[json.loads(line) for line in http.post('/chat/stream',json={'message':'Note'}).text.splitlines()]
    assert events[-1]['type']=='error'
    assert not http.get('/controls').json()['pending']
    assert not memory.list_notes()['notes']


def test_unknown_new_tool_fails_closed(monkeypatch):
    actions=[]
    monkeypatch.setitem(main.tool_registry,'unclassified_tool',lambda: actions.append(True))
    with control.controlled_turn('Try a new tool'):
        assert 'error' in control.dispatch('unclassified_tool',{},False)
    assert not actions


def test_http_approval_requires_boolean(http):
    action=propose()
    assert http.post('/controls/actions/'+action['id'],headers=HEADERS,json={'approved':'true'}).status_code == 422
    assert len(control.pending_actions()) == 1


def test_real_stream_agent_uses_control_gate(http,monkeypatch):
    from google.genai import types
    def chunk(part):
        return SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role='model',parts=[part]),finish_reason='STOP')])
    rounds=iter([[chunk(types.Part(function_call=types.FunctionCall(name='save_memory',args={'key':'favorite_language','value':'Rust'})))], [chunk(types.Part.from_text(text='Awaiting approval.'))]])
    client=SimpleNamespace(models=SimpleNamespace(generate_content_stream=lambda **kw: iter(next(rounds))))
    monkeypatch.setattr(main,'get_gemini',lambda: (client,'fake'))
    events=[json.loads(line) for line in http.post('/chat/stream',json={'message':'Remember Rust'}).text.splitlines()]
    assert events[-1]['type']=='done' and events[-1]['pending_actions']==1
    assert not memory.recall_memory()['memories']
    assert control.pending_actions()[0]['arguments']=={'key':'favorite_language','value':'Rust'}


def test_real_sync_agent_uses_control_gate(http,monkeypatch):
    from google.genai import types
    call=types.FunctionCall(name='create_note',args={'content':'Do not write yet'})
    rounds=iter([SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role='model',parts=[types.Part(function_call=call)]))],function_calls=[call],text=None), SimpleNamespace(candidates=[SimpleNamespace(content=types.Content(role='model',parts=[types.Part.from_text(text='Awaiting approval.')]))],function_calls=[],text='Awaiting approval.')])
    client=SimpleNamespace(models=SimpleNamespace(generate_content=lambda **kw: next(rounds)))
    monkeypatch.setattr(main,'get_gemini',lambda: (client,'fake'))
    data=http.post('/chat',json={'message':'Save a note'}).json()
    assert data['pending_actions']==1
    assert not memory.list_notes()['notes']
