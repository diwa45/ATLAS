"""Real Gemini streaming; reuse the existing tool execution and retrieval guard."""
from threading import Event
from typing import Iterator

from google.genai import types
import main as agent

MAX_OUTPUT_CHARS = 200_000


class StreamCancelled(Exception):
    """The client stopped waiting for this generation."""


def check_cancelled(cancelled: Event) -> None:
    if cancelled.is_set():
        raise StreamCancelled()


def stream_agent(user_input: str, conversation_history: list, cancelled: Event) -> Iterator[dict]:
    """Yield visible deltas and tool status; never expose thoughts or tool payloads.

    Function calls are complete parts by default in generateContent. Preserve
    all provider parts (including signatures) for the next model request.
    Only execute tools after a complete, successful provider round.
    """
    check_cancelled(cancelled)
    client, model = agent.get_gemini()
    messages = [types.Content(role='user' if item['role'] == 'user' else 'model',
                              parts=[types.Part.from_text(text=item['content'])])
                for item in conversation_history]
    messages.append(types.Content(role='user', parts=[types.Part.from_text(text=user_input)]))
    rag_turn = False
    for _ in range(5):
        check_cancelled(cancelled)
        parts, calls = [], []
        text_size = 0
        finish_reason = None
        stream = client.models.generate_content_stream(
            model=model, contents=messages,
            config=agent.retrieval_config if rag_turn else agent.config)
        try:
            for chunk in stream:
                check_cancelled(cancelled)
                if not chunk.candidates:
                    continue
                candidate = chunk.candidates[0]
                if candidate.finish_reason is not None:
                    finish_reason = getattr(candidate.finish_reason, 'value', candidate.finish_reason)
                if candidate.content is None:
                    continue
                for part in candidate.content.parts or []:
                    check_cancelled(cancelled)
                    parts.append(part)
                    call = part.function_call
                    if call is not None:
                        # Partial function argument streaming is not requested.
                        # Reject incomplete calls rather than executing guesses.
                        if (getattr(call, 'will_continue', False) or getattr(call, 'partial_args', None)
                                or not call.name):
                            raise RuntimeError('Incomplete function call.')
                        calls.append(call)
                    elif part.text and not part.thought:
                        text_size += len(part.text)
                        if text_size > MAX_OUTPUT_CHARS:
                            raise RuntimeError('Output limit exceeded.')
                        if not calls:
                            yield {'type': 'delta', 'text': part.text}
        finally:
            close = getattr(stream, 'close', None)
            if close is not None:
                close()
        check_cancelled(cancelled)
        if finish_reason != 'STOP':
            raise RuntimeError('Model stream did not finish successfully.')
        if not calls:
            if not text_size:
                raise RuntimeError('Empty model response.')
            return
        # Any text preceding a function call was provisional, not the answer.
        yield {'type': 'reset'}
        if rag_turn:
            raise RuntimeError('Additional tool calls blocked after retrieval.')
        if any(call.name in ('search_documents', 'search_web') for call in calls):
            rag_turn = True
        # Preserve exact provider parts, notably function-call thought signatures.
        messages.append(types.Content(role='model', parts=parts))
        responses = []
        seen_ids = set()
        for call in calls:
            check_cancelled(cancelled)
            if call.id and call.id in seen_ids:
                raise RuntimeError('Duplicate function call ID.')
            if call.id:
                seen_ids.add(call.id)
            yield {'type': 'tool', 'name': call.name if call.name in agent.tool_registry else 'unknown'}
            check_cancelled(cancelled)
            responses.append(agent.execute_tool_call(call, rag_turn))
            check_cancelled(cancelled)
        messages.append(types.Content(role='user', parts=responses))
        yield {'type': 'working'}
    raise RuntimeError('Agent execution limit reached.')
