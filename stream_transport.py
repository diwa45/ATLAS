"""Bounded bridge from a synchronous provider worker to an async HTTP stream."""
import asyncio
import json
import time
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from typing import AsyncIterator, Callable

from starlette.responses import StreamingResponse

from stream_agent import StreamCancelled, check_cancelled

# A stopped upstream request may still be returning from a blocking SDK call.
# Keep one worker slot until it actually exits, not merely until the UI stops.
stream_slot = Lock()


class AgentStreamingResponse(StreamingResponse):
    """Ensure the worker sees disconnect even if ASGI send fails at a yield."""

    async def stream_response(self, send):
        try:
            await super().stream_response(send)
        finally:
            # The body is our async generator. Its finally signals cancellation.
            await self.body_iterator.aclose()


def encode_event(event: dict) -> str:
    return json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n'


async def stream_events(work: Callable, agent_lock: Lock) -> AsyncIterator[str]:
    """Serialize agent execution; cancellation never releases a live worker's lock."""
    if not stream_slot.acquire(blocking=False):
        yield encode_event({'type': 'error', 'message': 'ATLAS is still processing a previous request. Check history before retrying.'})
        return
    pending: Queue = Queue(maxsize=32)
    cancelled, finished = Event(), Event()

    def emit(event: dict) -> None:
        while not cancelled.is_set():
            try:
                pending.put(event, timeout=0.1)
                return
            except Full:
                pass
        raise StreamCancelled()

    def worker() -> None:
        acquired = False
        try:
            while not acquired:
                check_cancelled(cancelled)
                acquired = agent_lock.acquire(timeout=0.1)
            check_cancelled(cancelled)
            work(cancelled, emit)
        except StreamCancelled:
            pass
        except Exception:
            # Do not send provider exception text, credentials, or retrieved data.
            try:
                emit({'type': 'error', 'message': 'ATLAS could not complete the stream. Check history before retrying.'})
            except StreamCancelled:
                pass
        finally:
            if acquired:
                agent_lock.release()
            stream_slot.release()
            finished.set()

    thread = Thread(target=worker, daemon=True, name='atlas-stream')
    try:
        thread.start()
    except Exception:
        stream_slot.release()
        raise
    try:
        last_event = time.monotonic()
        while True:
            try:
                event = pending.get_nowait()
            except Empty:
                if finished.is_set():
                    # Worker can enqueue between the first empty read and set().
                    try:
                        event = pending.get_nowait()
                    except Empty:
                        break
                else:
                    if time.monotonic() - last_event >= 5:
                        yield encode_event({'type': 'heartbeat'})
                        last_event = time.monotonic()
                    await asyncio.sleep(0.02)
                    continue
            yield encode_event(event)
            last_event = time.monotonic()
    finally:
        cancelled.set()
