import time
from threading import Lock
from typing import Literal
from uuid import UUID
from urllib.parse import quote
import agent_control as controls

from fastapi import FastAPI, HTTPException, Request, Response, File, Form, UploadFile
from stream_agent import stream_agent, check_cancelled
from stream_transport import AgentStreamingResponse, stream_events
from pydantic import BaseModel, Field, StrictBool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from main import run_agent, tool_registry, capture_document_sources
import document_store as documents
import conversations as chats
from response_format import format_response
from vision import analyze_image, InvalidImage, MAX_IMAGE_BYTES

ATLAS_VERSION = "2.0.0"

app = FastAPI(
    telemetry={
        "tracing": False,
        "metrics": False,
        "logs": False,
        "auto_configure": False,
    },
    title="ATLAS AI Agent",
    description="Autonomous Task and Language Assistance System",
    version=ATLAS_VERSION
)

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1"]
)

agent_lock = Lock()

allowed_origins = {
    "http://localhost:8000",
    "http://127.0.0.1:8000",
    "http://localhost:5173",
    "http://127.0.0.1:5173"
}


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    language: Literal["fr-CA", "en-US"] = "fr-CA"
    conversation_id: UUID | None = None
    save_history: bool = False
    plan_only: StrictBool = False


class RenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


def check_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in allowed_origins:
        raise HTTPException(403, "Origin not authorized.")


def check_control_write(request: Request):
    check_origin(request)
    # Non-simple header requires a same-origin browser or explicit local API client.
    if request.headers.get('x-atlas-control') != '1':
        raise HTTPException(403, 'Explicit local control request required.')


class MemoryEdit(BaseModel):
    key: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=500)
    category: Literal['preference', 'project', 'general'] = 'general'


class MemoryDelete(BaseModel):
    key: str = Field(min_length=1, max_length=120)


class ControlSettings(BaseModel):
    suggest_memory: StrictBool | None = None
    recall_context: StrictBool | None = None


class PermissionEdit(BaseModel):
    enabled: StrictBool


class Approval(BaseModel):
    approved: StrictBool


@app.get('/controls')
def control_state(request: Request, response: Response):
    check_origin(request)
    response.headers['Cache-Control'] = 'no-store'
    return controls.control_state()


@app.put('/controls/memory')
def memory_edit(data: MemoryEdit, request: Request):
    check_control_write(request)
    with agent_lock:
        try:
            return {"status": "saved", **controls.put_memory(data.key, data.value, data.category)}
        except controls.ControlError as error:
            raise HTTPException(400, str(error)) from None


@app.post('/controls/memory/delete')
def memory_delete(data: MemoryDelete, request: Request):
    check_control_write(request)
    with agent_lock:
        try:
            controls.remove_memory(data.key)
        except KeyError:
            raise HTTPException(404, 'Memory not found.') from None
        except controls.ControlError as error:
            raise HTTPException(400, str(error)) from None
    return {'status': 'deleted'}


@app.patch('/controls/settings')
def change_settings(data: ControlSettings, request: Request):
    check_control_write(request)
    with agent_lock:
        try:
            controls.set_preferences(data.model_dump(exclude_none=True))
        except controls.ControlError as error:
            raise HTTPException(400, str(error)) from None
    return {'status': 'updated'}


@app.put('/controls/permissions/{name}')
def change_permission(name: str, data: PermissionEdit, request: Request):
    check_control_write(request)
    with agent_lock:
        try:
            controls.set_permission(name, data.enabled)
        except controls.ControlError as error:
            raise HTTPException(400, str(error)) from None
    return {'status': 'updated'}


@app.post('/controls/actions/{action_id}')
def approve_action(action_id: UUID, data: Approval, request: Request):
    check_control_write(request)
    with agent_lock:
        try:
            return controls.resolve_action(str(action_id), data.approved)
        except KeyError:
            raise HTTPException(404, 'Action expired or already resolved.') from None


def conversation_context(conversation_id):
    if conversation_id is None:
        return []
    try:
        return chats.recent_context(str(conversation_id))
    except chats.ConversationNotFound:
        raise HTTPException(404, "Conversation not found.") from None


def save_exchange(conversation_id, message, formatted, image_name=None):
    return chats.save_turn(str(conversation_id) if conversation_id else None,
                           message, formatted["response"], formatted["sources"], image_name)


@app.get("/conversations")
def conversation_list(request: Request, response: Response):
    check_origin(request)
    response.headers["Cache-Control"] = "no-store"
    return {"conversations": chats.list_conversations()}


@app.get("/conversations/{conversation_id}")
def conversation_detail(conversation_id: UUID, request: Request, response: Response):
    check_origin(request)
    response.headers["Cache-Control"] = "no-store"
    try:
        return chats.get_conversation(str(conversation_id))
    except chats.ConversationNotFound:
        raise HTTPException(404, "Conversation not found.") from None


@app.patch("/conversations/{conversation_id}")
def conversation_rename(conversation_id: UUID, data: RenameRequest, request: Request):
    check_origin(request)
    with agent_lock:
        try:
            return chats.rename_conversation(str(conversation_id), data.title)
        except chats.ConversationNotFound:
            raise HTTPException(404, "Conversation not found.") from None
        except ValueError as error:
            raise HTTPException(400, str(error)) from None


@app.delete("/conversations/{conversation_id}")
def conversation_delete(conversation_id: UUID, request: Request):
    check_origin(request)
    with agent_lock:
        try:
            chats.delete_conversation(str(conversation_id))
        except chats.ConversationNotFound:
            raise HTTPException(404, "Conversation not found.") from None
    return {"status": "deleted"}


@app.get("/documents")
def document_list(request: Request, response: Response):
    check_origin(request)
    response.headers["Cache-Control"] = "no-store"
    return {"documents": documents.list_documents()}


@app.post("/documents", status_code=201)
def document_import(request: Request, file: UploadFile = File(...)):
    try:
        check_origin(request)
        if file.content_type not in ("application/pdf", "application/octet-stream"):
            raise HTTPException(415, "Only PDF files are supported.")
        raw = file.file.read(documents.MAX_PDF_BYTES + 1)
        if len(raw) > documents.MAX_PDF_BYTES:
            raise HTTPException(413, "PDF exceeds 20 MiB.")
        with agent_lock:
            return documents.import_pdf(raw, file.filename or "")
    except documents.DuplicateDocument as error:
        raise HTTPException(409, str(error)) from None
    except documents.InvalidDocument as error:
        raise HTTPException(400, str(error)) from None
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(502, "PDF indexing failed. Check the local embedding model.") from None
    finally:
        file.file.close()


@app.get("/documents/{document_id}/file")
def document_download(document_id: UUID, request: Request):
    check_origin(request)
    try:
        name, raw = documents.get_pdf(str(document_id))
    except documents.DocumentNotFound:
        raise HTTPException(404, "Document not found.") from None
    return Response(raw, media_type="application/pdf", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name, safe=""),
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@app.delete("/documents/{document_id}")
def document_delete(document_id: UUID, request: Request):
    check_origin(request)
    with agent_lock:
        try:
            documents.delete_document(str(document_id))
        except documents.DocumentNotFound:
            raise HTTPException(404, "Document not found.") from None
    return {"status": "deleted"}


@app.get("/")
def home():
    return {
        "name": "ATLAS",
        "status": "online",
        "version": ATLAS_VERSION
    }


@app.get("/health")
def health():
    return {
        "status": "operational",
        "available_tools": len(tool_registry)
    }


@app.get("/tools")
def get_tools():
    return {
        "total": len(tool_registry),
        "tools": list(tool_registry.keys())
    }


@app.post("/chat")
def chat(data: ChatRequest, request: Request):
    check_origin(request)

    if not data.message.strip():
        raise HTTPException(400, "Message cannot be empty.")

    start = time.perf_counter()

    try:
        with agent_lock:
            context = conversation_context(data.conversation_id)
            with controls.controlled_turn(data.message, data.plan_only) as turn, capture_document_sources() as document_sources:
                answer = run_agent(data.message, conversation_history=context)
            answer += controls.blocked_action_notice(turn, data.language)
            formatted = format_response(answer, data.language)
            formatted["sources"].extend(document_sources)
            if data.save_history or data.conversation_id:
                formatted["conversation"] = save_exchange(data.conversation_id, data.message, formatted)
            formatted["pending_actions"] = controls.publish_proposals(turn)

        elapsed = time.perf_counter() - start

        return {
            **formatted,
            "response_time": round(elapsed, 3),
            "status": "success"
        }

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=502,
            detail="ATLAS could not complete the request."
        )


@app.post("/chat/stream")
def chat_stream(data: ChatRequest, request: Request):
    check_origin(request)
    if not data.message.strip():
        raise HTTPException(400, "Message cannot be empty.")
    # Fail fast on invalid conversation IDs, then revalidate under the agent lock.
    conversation_context(data.conversation_id)
    start = time.perf_counter()

    def work(cancelled, emit):
        context = conversation_context(data.conversation_id)
        answer_parts = []
        first_text = None
        emit({"type": "working"})
        with controls.controlled_turn(data.message, data.plan_only) as turn, capture_document_sources() as document_sources:
            events = stream_agent(data.message, context, cancelled)
            try:
                for event in events:
                    check_cancelled(cancelled)
                    if event["type"] == "reset":
                        answer_parts.clear()
                        first_text = None
                    elif event["type"] == "delta":
                        if first_text is None:
                            first_text = time.perf_counter() - start
                        answer_parts.append(event["text"])
                    emit(event)
            finally:
                events.close()
        check_cancelled(cancelled)
        answer = "".join(answer_parts)
        if not answer.strip() or first_text is None:
            raise RuntimeError("Empty final answer.")
        notice = controls.blocked_action_notice(turn, data.language)
        if notice:
            # Preserve the NDJSON invariant: final text equals the emitted deltas.
            # Bound the combined response to the existing client limit.
            if len(answer) + len(notice) > 200_000:
                raise RuntimeError("Output limit exceeded.")
            check_cancelled(cancelled)
            emit({"type": "delta", "text": notice})
            answer += notice
        formatted = format_response(answer, data.language)
        formatted["sources"].extend(document_sources)
        check_cancelled(cancelled)
        if data.save_history or data.conversation_id:
            formatted["conversation"] = save_exchange(data.conversation_id, data.message, formatted)
        check_cancelled(cancelled)
        formatted["pending_actions"] = controls.publish_proposals(turn)
        emit({"type": "done", **formatted, "status": "success",
              "ttft": round(first_text, 3), "response_time": round(time.perf_counter() - start, 3)})

    return AgentStreamingResponse(stream_events(work, agent_lock), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no"})


@app.post("/vision")
def vision(
    request: Request,
    message: str = Form(..., max_length=10000),
    image: UploadFile = File(...),
    language: Literal["fr-CA", "en-US"] = Form("fr-CA"),
    conversation_id: UUID | None = Form(None),
    save_history: bool = Form(False)
):
    start = time.perf_counter()

    try:
        check_origin(request)
        if not message.strip():
            raise HTTPException(400, "Message cannot be empty.")
        raw = image.file.read(MAX_IMAGE_BYTES + 1)

        with agent_lock:
            # Validate the thread before calling the vision provider. Only text
            # chat receives prior context; vision stays an isolated image request.
            if conversation_id:
                conversation_context(conversation_id)
            answer = analyze_image(raw, message)
            formatted = format_response(answer, language)
            if save_history or conversation_id:
                filename = (image.filename or "image").replace("\\", "/").rsplit("/", 1)[-1][:255] or "image"
                formatted["conversation"] = save_exchange(conversation_id, message, formatted, filename)

        elapsed = time.perf_counter() - start

        return {
            **formatted,
            "response_time": round(elapsed, 3),
            "status": "success"
        }

    except HTTPException:
        raise
    except InvalidImage as error:
        raise HTTPException(400, str(error))

    except Exception:
        raise HTTPException(
            502,
            "ATLAS could not analyze the image."
        )

    finally:
        image.file.close()