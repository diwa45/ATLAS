"""Local conversation transcripts. No cloud calls or image bytes in storage."""
import json
from datetime import datetime, timezone
from uuid import uuid4

from database import database_connection

MAX_CONTEXT_TURNS = 12
MAX_CONTEXT_CHARS = 24000


class ConversationNotFound(LookupError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _summary(row):
    return dict(zip(('id', 'title', 'created_at', 'updated_at'), row))


def _require(conn, conversation_id):
    row = conn.execute('SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?',
                       (conversation_id,)).fetchone()
    if row is None:
        raise ConversationNotFound()
    return _summary(row)


def list_conversations():
    with database_connection() as conn:
        rows = conn.execute('SELECT id, title, created_at, updated_at FROM conversations '
                            'ORDER BY updated_at DESC, id DESC').fetchall()
        return [_summary(row) for row in rows]


def get_conversation(conversation_id):
    with database_connection() as conn:
        result = _require(conn, conversation_id)
        rows = conn.execute('SELECT role, content, image_name, sources_json FROM conversation_messages '
                            'WHERE conversation_id = ? ORDER BY id', (conversation_id,)).fetchall()
        result['messages'] = [dict(role=role, content=content, imageName=image_name,
                                   sources=json.loads(sources))
                              for role, content, image_name, sources in rows]
        return result


def recent_context(conversation_id):
    """Return whole recent text turns, bounded by turn count and characters."""
    with database_connection() as conn:
        _require(conn, conversation_id)
        rows = conn.execute('SELECT role, content, image_name FROM conversation_messages '
                            'WHERE conversation_id = ? ORDER BY id DESC LIMIT ?',
                            (conversation_id, MAX_CONTEXT_TURNS * 2)).fetchall()
    result = []
    remaining = MAX_CONTEXT_CHARS
    for i in range(0, len(rows) - 1, 2):
        assistant, user = rows[i:i + 2]
        if assistant[0] != 'assistant' or user[0] != 'user':
            break
        user_text = user[1] + ('\n[Image was analyzed earlier; original image is not available.]' if user[2] else '')
        size = len(user_text) + len(assistant[1])
        if size > remaining:
            break
        remaining -= size
        result[0:0] = [{'role': 'user', 'content': user_text},
                       {'role': 'assistant', 'content': assistant[1]}]
    return result


def save_turn(conversation_id, message, answer, sources, image_name=None):
    """Persist a successful pair atomically; create a thread on its first turn."""
    now = _now()
    with database_connection() as conn:
        if conversation_id is None:
            conversation_id = str(uuid4())
            title = ' '.join(message.split())[:80] or 'Conversation'
            conn.execute('INSERT INTO conversations VALUES (?, ?, ?, ?)',
                         (conversation_id, title, now, now))
        else:
            _require(conn, conversation_id)
        conn.executemany('INSERT INTO conversation_messages '
                         '(conversation_id, role, content, image_name, sources_json) VALUES (?, ?, ?, ?, ?)',
                         [(conversation_id, 'user', message, image_name, '[]'),
                          (conversation_id, 'assistant', answer, None, json.dumps(sources, ensure_ascii=False))])
        conn.execute('UPDATE conversations SET updated_at = ? WHERE id = ?', (now, conversation_id))
        return _require(conn, conversation_id)


def rename_conversation(conversation_id, title):
    title = ' '.join(title.split())
    if not title or len(title) > 120:
        raise ValueError('Title must contain 1 to 120 characters.')
    with database_connection() as conn:
        _require(conn, conversation_id)
        conn.execute('UPDATE conversations SET title = ? WHERE id = ?', (title, conversation_id))
        return _require(conn, conversation_id)


def delete_conversation(conversation_id):
    with database_connection() as conn:
        _require(conn, conversation_id)
        conn.execute('DELETE FROM conversations WHERE id = ?', (conversation_id,))
