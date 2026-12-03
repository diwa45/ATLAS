"""Offline history tests; each test gets a fresh private temporary DB."""
import sqlite3

import pytest

import conversations as chats
from database import database_connection
from memory import save_memory, recall_memory, create_note, list_notes


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    path = tmp_path / 'atlas.db'
    monkeypatch.setenv('ATLAS_DB_PATH', str(path))
    return path


def turn(message='First question', answer='First answer', conversation_id=None, **kwargs):
    return chats.save_turn(conversation_id, message, answer, kwargs.get('sources', []), kwargs.get('image_name'))


def test_round_trip_and_title(isolated_db):
    summary = turn('  Bonjour   ATLAS ', 'Salut', sources=[{'title': 'Docs', 'url': 'https://example.org'}])
    assert summary['title'] == 'Bonjour ATLAS'
    assert chats.list_conversations() == [summary]
    detail = chats.get_conversation(summary['id'])
    assert [m['role'] for m in detail['messages']] == ['user', 'assistant']
    assert detail['messages'][1]['sources'][0]['url'] == 'https://example.org'
    assert isolated_db.exists()


def test_threads_are_isolated():
    a = turn('Secret A')['id']
    b = turn('Separate B')['id']
    turn('Follow up A', conversation_id=a)
    assert [m['content'] for m in chats.recent_context(a)][::2] == ['Secret A', 'Follow up A']
    assert [m['content'] for m in chats.recent_context(b)][::2] == ['Separate B']
    assert chats.list_conversations()[0]['id'] == a


def test_rename_keeps_messages():
    cid = turn()['id']
    assert chats.rename_conversation(cid, ' New   title ')['title'] == 'New title'
    assert len(chats.get_conversation(cid)['messages']) == 2


@pytest.mark.parametrize('title', ['  ', 'x'*121])
def test_invalid_title(title):
    cid = turn()['id']
    with pytest.raises(ValueError):
        chats.rename_conversation(cid, title)
    assert chats.get_conversation(cid)['title'] == 'First question'


def test_delete_cascades_only_selected_thread():
    save_memory('language', 'Python')
    create_note('Keep note')
    a, b = turn()['id'], turn('Another')['id']
    chats.delete_conversation(a)
    with database_connection() as conn:
        assert conn.execute('SELECT count(*) FROM conversation_messages WHERE conversation_id=?', (a,)).fetchone()[0] == 0
    assert chats.get_conversation(b)['messages']
    assert recall_memory()['memories'] == {'language': 'Python'}
    assert list_notes()['notes'][0]['content'] == 'Keep note'


def test_existing_db_migration(isolated_db):
    with sqlite3.connect(isolated_db) as conn:
        conn.execute('CREATE TABLE memory (key TEXT PRIMARY KEY, value TEXT NOT NULL)')
        conn.execute("INSERT INTO memory VALUES ('legacy', 'preserve')")
    turn()
    assert recall_memory()['memories'] == {'legacy': 'preserve'}


def test_context_turn_limit():
    cid = turn('turn 0')['id']
    for i in range(1, 16):
        turn(f'turn {i}', conversation_id=cid)
    context = chats.recent_context(cid)
    assert len(context) == 24
    assert context[0]['content'] == 'turn 4'
    assert len(chats.get_conversation(cid)['messages']) == 32


def test_context_character_limit():
    cid = turn('x'*12000, 'y'*13000)['id']
    turn('recent', 'answer', cid)
    assert [m['content'] for m in chats.recent_context(cid)] == ['recent', 'answer']


def test_image_metadata_only():
    cid = turn('Describe', 'Blue picture', image_name='picture.png')['id']
    assert chats.get_conversation(cid)['messages'][0]['imageName'] == 'picture.png'
    assert 'original image is not available' in chats.recent_context(cid)[0]['content']


def test_atomic_pair_on_failure():
    cid = turn()['id']
    with pytest.raises(TypeError):
        turn('Bad turn', conversation_id=cid, sources=[object()])
    assert len(chats.get_conversation(cid)['messages']) == 2


@pytest.mark.parametrize('operation', [chats.get_conversation, chats.recent_context, chats.delete_conversation])
def test_missing_thread(operation):
    with pytest.raises(chats.ConversationNotFound):
        operation('absent')
