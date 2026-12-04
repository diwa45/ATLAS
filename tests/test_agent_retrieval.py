"""Regression tests for final answers after untrusted retrieval."""
from types import SimpleNamespace

import pytest
from google.genai import types

import main


def tool_response(tool_name, **arguments):
    call = types.FunctionCall(name=tool_name, args=arguments)
    content = types.Content(role="model", parts=[types.Part(function_call=call)])
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        function_calls=[call], text=None,
    )


def text_response(text):
    content = types.Content(role="model", parts=[types.Part.from_text(text=text)])
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=content)],
        function_calls=[], text=text,
    )


def install_fake_model(monkeypatch, responses):
    configurations = []
    pending = iter(responses)

    def generate_content(**kwargs):
        configurations.append(kwargs["config"])
        return next(pending)

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    monkeypatch.setattr(main, "get_gemini", lambda: (client, "fake-model"))
    monkeypatch.setattr(main, "history", [])
    return configurations


@pytest.mark.parametrize("name", ["search_web", "search_documents"])
def test_retrieval_finishes_with_tools_disabled(monkeypatch, name):
    calls = []

    def search(query):
        calls.append(query)
        return {"results": [{"title": "Example", "text": "Sample result"}]}

    monkeypatch.setitem(main.tool_registry, name, search)
    configs = install_fake_model(monkeypatch, [
        tool_response(name, query="example"), text_response("Final answer"),
    ])
    assert main.run_agent("Find example") == "Final answer"
    assert calls == ["example"]
    assert configs[0] is main.config
    assert configs[1].tool_config.function_calling_config.mode == "NONE"
    assert main.history == []


def test_unexpected_post_retrieval_action_is_blocked(monkeypatch):
    monkeypatch.setitem(main.tool_registry, "search_web", lambda query: {"results": []})
    actions = []
    monkeypatch.setitem(main.tool_registry, "open_application", lambda name: actions.append(name))
    install_fake_model(monkeypatch, [
        tool_response("search_web", query="example"),
        tool_response("open_application", name="calculator"),
    ])
    assert main.run_agent("Find example") == "Additional tool calls blocked after retrieval."
    assert actions == []
    assert main.history == []


def test_non_retrieval_tool_keeps_normal_configuration(monkeypatch):
    monkeypatch.setitem(main.tool_registry, "calculate", lambda expression: {"result": 4})
    configs = install_fake_model(monkeypatch, [
        tool_response("calculate", expression="2+2"), text_response("4"),
    ])
    assert main.run_agent("Calculate 2+2") == "4"
    assert len(configs) == 2
    assert all(c is main.config for c in configs)
    assert main.history


def test_document_sources_are_collected_from_tool_not_model(monkeypatch):
    monkeypatch.setitem(main.tool_registry, 'search_documents', lambda query: {
        'results': [{'source':'actual.pdf', 'page':2, 'text':'fact'}, {'source':'actual.pdf', 'page':2, 'text':'second passage'}]
    })
    install_fake_model(monkeypatch, [tool_response('search_documents', query='fact'), text_response('Answer cites invented.pdf')])
    with main.capture_document_sources() as sources:
        assert main.run_agent('Find fact') == 'Answer cites invented.pdf'
    assert sources == [{'kind':'document','title':'actual.pdf','page':2}]
    with main.capture_document_sources() as other:
        assert other == []
