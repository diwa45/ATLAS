import time
from threading import Lock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, File, Form, UploadFile
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from main import run_agent, tool_registry
from response_format import format_response
from vision import analyze_image, InvalidImage, MAX_IMAGE_BYTES

app = FastAPI(
    title="ATLAS AI Agent",
    description="Autonomous Task and Language Assistance System",
    version="1.0.0"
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


@app.get("/")
def home():
    return {
        "name": "ATLAS",
        "status": "online",
        "version": "1.0.0"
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
    origin = request.headers.get("origin")

    if origin and origin not in allowed_origins:
        raise HTTPException(403, "Origin not authorized.")

    if not data.message.strip():
        raise HTTPException(400, "Message cannot be empty.")

    start = time.perf_counter()

    try:
        with agent_lock:
            answer = run_agent(data.message)

        elapsed = time.perf_counter() - start

        return {
            **format_response(answer, data.language),
            "response_time": round(elapsed, 3),
            "status": "success"
        }

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="ATLAS could not complete the request."
        )


@app.post("/vision")
def vision(
    request: Request,
    message: str = Form(..., max_length=10000),
    image: UploadFile = File(...),
    language: Literal["fr-CA", "en-US"] = Form("fr-CA")
):
    origin = request.headers.get("origin")

    if origin and origin not in allowed_origins:
        raise HTTPException(403, "Origin not authorized.")

    start = time.perf_counter()

    try:
        raw = image.file.read(MAX_IMAGE_BYTES + 1)

        with agent_lock:
            answer = analyze_image(raw, message)

        elapsed = time.perf_counter() - start

        return {
            **format_response(answer, language),
            "response_time": round(elapsed, 3),
            "status": "success"
        }

    except InvalidImage as error:
        raise HTTPException(400, str(error))

    except Exception:
        raise HTTPException(
            502,
            "ATLAS could not analyze the image."
        )

    finally:
        image.file.close()