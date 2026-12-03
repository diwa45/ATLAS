"""Local ATLAS checks. Run with: python -m pytest tests/test_atlas.py -v"""
from io import BytesIO
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import api
import vision
import rag
from productivity import calculate, convert_units


@pytest.fixture
def http():
    with TestClient(api.app, base_url="http://127.0.0.1:8000") as client:
        yield client


def make_image(fmt="PNG", size=(80, 60)):
    out = BytesIO()
    Image.new("RGB", size, "blue").save(out, format=fmt)
    return out.getvalue()


def has_number(result, expected):
    if isinstance(result, dict) and "error" in result:
        return False
    return bool(re.search(rf"(?<![\d.]){expected}(?:\.0+)?(?![\d.])", str(result)))
def test_health(http):
    response = http.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "operational"
    assert response.json()["available_tools"] == len(api.tool_registry)


def test_tool_registry(http):
    data = http.get("/tools").json()
    assert data["total"] == len(data["tools"])
    assert {"calculate", "convert_units", "search_documents", "search_web"} <= set(data["tools"])


@pytest.mark.parametrize("message, status", [("", 422), ("   ", 400), ("x" * 10001, 422)])
def test_chat_invalid_message(http, message, status):
    assert http.post("/chat", json={"message": message}).status_code == status


def test_chat_origin_blocked(http):
    assert http.post("/chat", json={"message": "hello"},
                     headers={"origin": "https://untrusted.example"}).status_code == 403


def test_chat_contract(http, monkeypatch):
    # Gemini is replaced with a deterministic stub for this integration test.
    monkeypatch.setattr(api, "run_agent", lambda message, **kwargs: "Echo: " + message)
    response = http.post("/chat", json={"message": "bonjour"})
    assert response.status_code == 200
    data = response.json()
    assert data["response"] == "Echo: bonjour"
    assert data["speech_text"] == "Echo: bonjour"
    assert data["sources"] == []
    assert data["status"] == "success"
    assert data["response_time"] >= 0


def test_chat_upstream_error(http, monkeypatch):
    def fail(message, **kwargs):
        raise RuntimeError("simulated upstream error")
    monkeypatch.setattr(api, "run_agent", fail)
    assert http.post("/chat", json={"message": "hello"}).status_code == 502


@pytest.mark.parametrize("expression, expected", [("17 * 23", 391), ("(18 + 6) / 3", 8), ("15 - 6", 9)])
def test_calculate(expression, expected):
    assert has_number(calculate(expression), expected)


@pytest.mark.parametrize("value, source, target, expected", [(2, "km", "m", 2000), (3, "h", "min", 180)])
def test_convert(value, source, target, expected):
    assert has_number(convert_units(value, source, target), expected)


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_image_formats(fmt):
    raw = vision.prepare_image(make_image(fmt))
    with Image.open(BytesIO(raw)) as image:
        assert image.format == "JPEG"
        assert image.mode == "RGB"
        assert image.size == (80, 60)


@pytest.mark.parametrize("raw", [b"", b"not an image", b"x" * (vision.MAX_IMAGE_BYTES + 1)])
def test_invalid_images(raw):
    with pytest.raises(vision.InvalidImage):
        vision.prepare_image(raw)


def test_image_resize():
    raw = vision.prepare_image(make_image(size=(2500, 100)))
    with Image.open(BytesIO(raw)) as image:
        assert max(image.size) == 2048
        assert image.width > image.height


def test_vision_contract(http, monkeypatch):
    def fake_analysis(raw, question):
        vision.prepare_image(raw)
        return "Echo: " + question
    monkeypatch.setattr(api, "analyze_image", fake_analysis)
    response = http.post("/vision", data={"message": "describe"},
                         files={"image": ("test.png", make_image(), "image/png")})
    assert response.status_code == 200
    assert response.json()["response"] == "Echo: describe"
    assert response.json()["speech_text"] == "Echo: describe"
    assert response.json()["sources"] == []
    assert response.json()["response_time"] >= 0


def test_vision_invalid_file(http):
    # prepare_image rejects the bytes before the cloud model is called.
    response = http.post("/vision", data={"message": "describe"},
                         files={"image": ("bad.png", b"invalid", "image/png")})
    assert response.status_code == 400


def test_vision_origin_blocked(http):
    response = http.post("/vision", data={"message": "describe"},
                         files={"image": ("test.png", make_image(), "image/png")},
                         headers={"origin": "https://untrusted.example"})
    assert response.status_code == 403


def test_rag_chunk_overlap():
    words = [f"word{i}" for i in range(250)]
    chunks = rag.split_text(" ".join(words))
    assert len(chunks) >= 2
    assert chunks[0].split()[-30:] == chunks[1].split()[:30]
    assert chunks[0].split()[0] == words[0]
    assert chunks[-1].split()[-1] == words[-1]


def test_rag_empty_directory(tmp_path, monkeypatch):
    # Do not touch the user's real documents or index.
    docs = tmp_path / "documents"
    docs.mkdir()
    monkeypatch.setattr(rag, "DOCUMENTS_DIR", docs)
    monkeypatch.setattr(rag, "INDEX_PATH", tmp_path / "rag_index.json")
    result = rag.build_index()
    assert "error" in result
    assert not (tmp_path / "rag_index.json").exists()
