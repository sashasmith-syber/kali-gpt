"""
Security verification tests for Desktop Defender Local Security Agent.
"""

import importlib.util
import logging
import os
from pathlib import Path

from fastapi.testclient import TestClient


def _load_agent_module(tmp_path, monkeypatch):
    token_file = tmp_path / "agent-token"
    monkeypatch.delenv("DESKTOP_DEFENDER_AGENT_TOKEN", raising=False)
    monkeypatch.setenv("DESKTOP_DEFENDER_TOKEN_FILE", str(token_file))

    agent_path = Path(__file__).resolve().parents[1] / "main.py"
    spec = importlib.util.spec_from_file_location("dd_agent_test", agent_path)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module, token_file


def test_agent_token_never_logged_or_printed(tmp_path, monkeypatch, capsys, caplog):
    with caplog.at_level(logging.DEBUG):
        mod, token_file = _load_agent_module(tmp_path, monkeypatch)

    assert token_file.exists()
    token = token_file.read_text(encoding="utf-8").strip()
    assert token.startswith("dd_")
    assert mod.AGENT_TOKEN == token

    captured = capsys.readouterr()
    assert token not in captured.out
    assert token not in captured.err
    assert token not in caplog.text


def test_agent_auth_ip_validation_and_protected_pids(tmp_path, monkeypatch):
    mod, _ = _load_agent_module(tmp_path, monkeypatch)
    client = TestClient(mod.app)
    headers = {"X-Agent-Token": mod.AGENT_TOKEN}

    # Missing / wrong token rejected
    assert client.get("/health").status_code == 401
    assert client.get("/health", headers={"X-Agent-Token": "wrong"}).status_code == 401
    assert client.get("/health", headers=headers).status_code == 200

    # Containment rejected while in default alert mode
    assert client.post("/contain/firewall-block", json={"ip": "203.0.113.5"}, headers=headers).status_code == 403

    # Switch to contain mode
    assert client.post("/policy", json={"mode": "contain"}, headers=headers).status_code == 200

    # Invalid IP rejected
    assert client.post("/contain/firewall-block", json={"ip": "not-an-ip; id"}, headers=headers).status_code == 400
    # Valid IP accepted (dry-run)
    ok = client.post("/contain/firewall-block", json={"ip": "203.0.113.5"}, headers=headers)
    assert ok.status_code == 200
    assert ok.json()["dry_run"] is True

    # Protected system/self PIDs rejected
    assert client.post("/contain/process/1", headers=headers).status_code == 403
    assert client.post(f"/contain/process/{os.getpid()}", headers=headers).status_code == 403
