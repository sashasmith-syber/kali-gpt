"""
Security hardening verification test suite for KaliGPT Backend.
Proves authn/authz, server-side authorization grants, strict command validation,
zero credential logging, fail-closed Net Reaper controls, LLM regression fixes,
and container hardening configuration.
"""

import logging
import os
from pathlib import Path
import sqlite3
import sys
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import auth as auth_mod
import llm as llm_mod
import main as main_mod
import net_reaper as nr_mod
from security import CommandValidator


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    db_file = str(tmp_path / "test_kaligpt.db")
    auth_mod.configure_identity_store(db_file)
    monkeypatch.delenv("ALLOW_OFFENSIVE_PROFILES", raising=False)
    monkeypatch.delenv("ALLOW_ACTIVE_COUNTER_SCAN", raising=False)

    # Reset Net Reaper state to default defensive profile
    main_mod.net_reaper = nr_mod.NetReaperService()

    # Reset rate limiter storage between tests
    if hasattr(main_mod.limiter, "_storage"):
        main_mod.limiter._storage.reset()

    admin_user = auth_mod.AuthService.create_user(
        auth_mod.UserCreate(
            username="secadmin",
            email="secadmin@example.com",
            password="AdminPassword123!",
        ),
        role="admin",
    )
    regular_user = auth_mod.AuthService.create_user(
        auth_mod.UserCreate(
            username="analyst1",
            email="analyst1@example.com",
            password="UserPassword123!",
        ),
        role="user",
    )

    admin_token = auth_mod.AuthService.create_tokens(admin_user).access_token
    user_token = auth_mod.AuthService.create_tokens(regular_user).access_token

    return {
        "client": TestClient(main_mod.app),
        "db_file": db_file,
        "admin_headers": {"Authorization": f"Bearer {admin_token}"},
        "user_headers": {"Authorization": f"Bearer {user_token}"},
    }


# ── 1. Authentication & Authorization Negative Tests ──────────────────────────
def test_unauthenticated_requests_rejected(isolated_env):
    client = isolated_env["client"]

    assert client.post(
        "/api/chat",
        json={"message": "hello", "context": {"target": "192.168.1.10", "authorization": False}},
    ).status_code in (401, 403)

    assert client.post(
        "/api/execute",
        json={
            "command": "nmap -sV 192.168.1.10",
            "context": {"target": "192.168.1.10", "authorization": True},
        },
    ).status_code in (401, 403)

    for method, path, payload in [
        ("GET", "/net-reaper/health", None),
        ("GET", "/net-reaper/profile", None),
        ("GET", "/net-reaper/blocked", None),
        ("POST", "/net-reaper/api/profile", {"profile": "passive"}),
        ("POST", "/net-reaper/api/block", {"ip": "203.0.113.5"}),
        ("POST", "/net-reaper/api/unblock", {"ip": "203.0.113.5"}),
        ("POST", "/net-reaper/api/scan", {"ip": "203.0.113.5"}),
        ("POST", "/net-reaper/api/threat", {"risk_level": 9, "threat_type": "scan", "source_ips": ["203.0.113.5"]}),
        ("GET", "/api/authorizations", None),
    ]:
        resp = client.request(method, path, json=payload)
        assert resp.status_code in (401, 403), f"{method} {path} unexpectedly returned {resp.status_code}"


def test_regular_user_cannot_access_admin_net_reaper_or_grants(isolated_env):
    client = isolated_env["client"]
    headers = isolated_env["user_headers"]

    # Read-only net-reaper health is allowed for authenticated users
    assert client.get("/net-reaper/health", headers=headers).status_code == 200

    # Mutating net-reaper and authorization grant management require admin/owner
    assert client.post("/net-reaper/api/block", json={"ip": "203.0.113.10"}, headers=headers).status_code == 403
    assert client.post("/net-reaper/api/profile", json={"profile": "passive"}, headers=headers).status_code == 403
    assert client.post("/net-reaper/api/scan", json={"ip": "203.0.113.10"}, headers=headers).status_code == 403
    assert client.get("/api/authorizations", headers=headers).status_code == 403


# ── 2. Server-Side Scoped Authorization Grants ────────────────────────────────
def test_execute_rejects_client_boolean_without_server_grant(isolated_env):
    client = isolated_env["client"]
    resp = client.post(
        "/api/execute",
        headers=isolated_env["user_headers"],
        json={
            "command": "nmap -sV 192.168.1.10",
            "context": {"target": "192.168.1.10", "scope": "lab", "authorization": True},
        },
    )
    assert resp.status_code == 403
    assert "grant" in resp.json()["detail"].lower()


def test_execute_allows_valid_grant_and_blocks_revoked_grant(isolated_env):
    client = isolated_env["client"]

    # Admin issues a scoped grant for analyst1 on 192.168.1.0/24 with nmap
    grant_resp = client.post(
        "/api/authorizations",
        headers=isolated_env["admin_headers"],
        json={
            "username": "analyst1",
            "target": "192.168.1.0/24",
            "scope": "authorized-lab",
            "allowed_tools": ["nmap"],
            "expires_in_minutes": 30,
        },
    )
    assert grant_resp.status_code == 200
    grant_id = grant_resp.json()["grant_id"]

    # Out-of-scope target is still rejected
    out_of_scope = client.post(
        "/api/execute",
        headers=isolated_env["user_headers"],
        json={
            "command": "nmap -sV 10.0.0.5",
            "context": {"target": "10.0.0.5", "scope": "authorized-lab", "authorization": True},
        },
    )
    assert out_of_scope.status_code == 403

    # In-scope target succeeds (subprocess mocked)
    fake_completed = MagicMock(stdout="Nmap done: 1 IP address", stderr="", returncode=0)
    with patch("main.subprocess.run", return_value=fake_completed) as mock_run:
        ok_resp = client.post(
            "/api/execute",
            headers=isolated_env["user_headers"],
            json={
                "command": "nmap -sV -p 80,443 192.168.1.10",
                "context": {"target": "192.168.1.10", "scope": "authorized-lab", "authorization": True},
            },
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["exit_code"] == 0
        mock_run.assert_called_once()
        assert mock_run.call_args.kwargs["shell"] is False

    # Revoke grant -> subsequent execution is rejected
    del_resp = client.delete(
        f"/api/authorizations/{grant_id}",
        headers=isolated_env["admin_headers"],
    )
    assert del_resp.status_code == 200

    revoked_resp = client.post(
        "/api/execute",
        headers=isolated_env["user_headers"],
        json={
            "command": "nmap -sV 192.168.1.10",
            "context": {"target": "192.168.1.10", "scope": "authorized-lab", "authorization": True},
        },
    )
    assert revoked_resp.status_code == 403


# ── 3. Strict Command Validation Tests ────────────────────────────────────────
@pytest.mark.parametrize(
    "bad_command,target",
    [
        ("cat .env", "192.168.1.10"),
        ("cat /etc/hostname", "192.168.1.10"),
        ("grep SECRET backend/main.py", "192.168.1.10"),
        ("nmap --script=vuln 192.168.1.10", "192.168.1.10"),
        ("nmap -oN /tmp/pwn.txt 192.168.1.10", "192.168.1.10"),
        ("msfconsole -q -x id", "192.168.1.10"),
        ("nmap -sV 192.168.1.10; id", "192.168.1.10"),
        ("nmap -sV 10.0.0.99", "192.168.1.10"),
        ("nmap -sV ../../etc/passwd", "192.168.1.10"),
        ("nikto -h http://192.168.1.10 -o /tmp/out.txt", "192.168.1.10"),
    ],
)
def test_command_validator_rejects_unsafe_commands(bad_command, target):
    is_valid, args, err = CommandValidator.validate_command(bad_command, expected_target=target)
    assert not is_valid, f"Unsafe command should have been rejected: {bad_command}"
    assert args is None
    assert err


def test_command_validator_accepts_safe_allowlisted_command():
    is_valid, args, err = CommandValidator.validate_command(
        "nmap -sV -p 80,443 192.168.1.10",
        expected_target="192.168.1.0/24",
    )
    assert is_valid
    assert err is None
    assert args == ["nmap", "-sV", "-p", "80,443", "192.168.1.10"]


# ── 4. Zero Credential Logging & Hashed API Keys ──────────────────────────────
def test_bootstrap_admin_never_logs_or_prints_password(tmp_path, monkeypatch, capsys, caplog):
    auth_mod.configure_identity_store(str(tmp_path / "boot.db"))
    secret_pw = "SuperSecretBoot99!"
    monkeypatch.setenv("ADMIN_BOOTSTRAP_PASSWORD", secret_pw)
    monkeypatch.delenv("ADMIN_BOOTSTRAP_PASSWORD_HASH", raising=False)

    with caplog.at_level(logging.DEBUG):
        created = auth_mod.init_default_admin()

    assert created is True
    captured = capsys.readouterr()
    assert secret_pw not in captured.out
    assert secret_pw not in captured.err
    assert secret_pw not in caplog.text
    assert auth_mod.AuthService.authenticate_user("admin", secret_pw) is not None


def test_api_keys_stored_hashed_only(isolated_env):
    created = auth_mod.APIKeyService.create_api_key("analyst1", "ci-key", expires_days=7)
    assert created.key and created.key.startswith("kgpt_")

    # Verify raw key is NOT stored in SQLite
    conn = sqlite3.connect(isolated_env["db_file"])
    rows = conn.execute("SELECT key_id, key_hash FROM api_keys").fetchall()
    conn.close()
    assert len(rows) == 1
    assert created.key not in rows[0][1]

    assert auth_mod.APIKeyService.verify_api_key(created.key) is not None
    assert auth_mod.APIKeyService.revoke_api_key(created.key) is True
    assert auth_mod.APIKeyService.verify_api_key(created.key) is None


# ── 5. Net Reaper Fail-Closed Behavior ────────────────────────────────────────
def test_net_reaper_fail_closed_offensive_profiles_and_no_counter_scan(isolated_env):
    client = isolated_env["client"]

    # Attempting to switch to aggressive fails closed by default
    resp = client.post(
        "/net-reaper/api/profile",
        headers=isolated_env["admin_headers"],
        json={"profile": "aggressive"},
    )
    assert resp.status_code == 403

    # Blocking an IP never spawns nmap by default
    with patch("net_reaper.subprocess.run") as mock_run:
        block_resp = client.post(
            "/net-reaper/api/block",
            headers=isolated_env["admin_headers"],
            json={"ip": "203.0.113.42", "reason": "test block"},
        )
        assert block_resp.status_code == 200
        mock_run.assert_not_called()


# ── 6. LLM Regression & Container Configuration Checks ───────────────────────
def test_llm_service_no_datetime_nameerror(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "none")
    service = llm_mod.LLMService()
    resp = service.generate_response("hello")
    assert resp.error == "LLM not configured"
    assert resp.generated_at


def test_container_configs_hardened():
    compose = (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "docker.sock" not in compose
    assert "127.0.0.1:8000:8000" in compose
    assert "127.0.0.1:5173:5173" in compose
    assert "no-new-privileges:true" in compose
    assert "cap_drop:" in compose

    dockerfile = (BACKEND_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "USER kaligpt" in dockerfile
    assert "--reload" not in dockerfile
