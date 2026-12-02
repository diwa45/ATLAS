"""Verify runtime boundaries without launching host applications."""
from pathlib import Path
from unittest.mock import Mock

import pytest
import rag
import tools


@pytest.mark.parametrize("container, os_name", [("1", "Windows"), ("0", "Linux"), ("0", "Darwin")])
def test_host_application_blocked(monkeypatch, container, os_name):
    monkeypatch.setenv("ATLAS_CONTAINER", container)
    monkeypatch.setattr(tools.platform, "system", lambda: os_name)
    launch = Mock()
    monkeypatch.setattr(tools.subprocess, "Popen", launch)
    assert "error" in tools.open_application("calculator")
    launch.assert_not_called()


def test_native_windows_application_still_available(monkeypatch):
    monkeypatch.delenv("ATLAS_CONTAINER", raising=False)
    monkeypatch.setattr(tools.platform, "system", lambda: "Windows")
    launch = Mock()
    monkeypatch.setattr(tools.subprocess, "Popen", launch)
    assert tools.open_application("calculator")["status"] == "Launch requested"
    assert launch.call_args.args[0][0].endswith("calc.exe")
    assert launch.call_args.kwargs["shell"] is False


def test_container_battery_blocked(monkeypatch):
    monkeypatch.setenv("ATLAS_CONTAINER", "1")
    battery = Mock()
    monkeypatch.setattr(tools.psutil, "sensors_battery", battery)
    assert "error" in tools.get_battery_status()
    battery.assert_not_called()


def test_native_rag_paths(monkeypatch):
    monkeypatch.delenv("ATLAS_DOCUMENTS_DIR", raising=False)
    monkeypatch.delenv("ATLAS_RAG_INDEX_PATH", raising=False)
    root = Path(rag.__file__).resolve().parent
    assert rag.get_rag_paths() == (root / "documents", root / "rag_index.json")


def test_configurable_rag_paths(monkeypatch, tmp_path):
    docs, index = tmp_path / "docs", tmp_path / "data" / "index.json"
    monkeypatch.setenv("ATLAS_DOCUMENTS_DIR", str(docs))
    monkeypatch.setenv("ATLAS_RAG_INDEX_PATH", str(index))
    assert rag.get_rag_paths() == (docs, index)
