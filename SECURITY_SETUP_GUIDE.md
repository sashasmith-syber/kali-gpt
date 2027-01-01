# Security Setup Guide — KaliGPT & Desktop Defender

## Overview

This guide describes how to securely configure the hardened KaliGPT backend and Desktop Defender local agent without exposing plaintext credentials in source code, logs, or console output.

---

## 1. Backend Configuration (`backend/.env`)

Copy `backend/.env.example` to `backend/.env` (never commit `.env`):

1. **Generate a strong `SECRET_KEY`** (mandatory in `ENVIRONMENT=production`; at least 32 characters):
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
2. **Choose an Admin / Owner Authentication Method** (plaintext credentials are never printed or logged):
   - **Recommended — Passwordless Owner Auth via GitHub App (Device Flow)**:
     Set `GITHUB_APP_CLIENT_ID`, `GITHUB_OWNER_USERNAME`, and `GITHUB_OWNER_REPO`. No client secret is required; the backend verifies both the owner identity and repository installation before issuing an `owner` JWT.
   - **Optional — Environment-Bootstrapped Admin Account**:
     Generate a bcrypt hash offline and set `ADMIN_BOOTSTRAP_PASSWORD_HASH`:
     ```bash
     python -c "import bcrypt; print(bcrypt.hashpw(b'YourStrongPass123!', bcrypt.gensalt()).decode())"
     ```
3. **Loopback Binding & CORS**:
   - Keep `API_HOST=127.0.0.1` unless explicitly placed behind a TLS-terminating reverse proxy.
   - Set `ALLOWED_ORIGINS` to explicit origins only (wildcards `*` are ignored).
   - Set `TRUSTED_PROXIES` only if running behind a trusted reverse proxy so `X-Forwarded-For` cannot be spoofed.
4. **Server-Side Execution Authorization Grants**:
   - `/api/execute` requires both user confirmation (`context.authorization=true`) **and** an active, unexpired server-side grant issued by an `admin`/`owner` via `POST /api/authorizations` scoped to the exact target (IP/CIDR/hostname) and allowed tools.
5. **Fail-Closed NET REAPER Controls**:
   - Keep `ALLOW_OFFENSIVE_PROFILES=false` and `ALLOW_ACTIVE_COUNTER_SCAN=false` in normal defensive operation.

---

## 2. Desktop Defender Local Agent (`desktop-defender/`)

1. **Agent Token Initialization**:
   - On first start (when `DESKTOP_DEFENDER_AGENT_TOKEN` is not set), the agent generates a `dd_` token and writes it to `~/.desktop-defender-agent-token` with mode `0600`.
   - The token is **never printed to stdout or written to logs**.
2. **Electron Token Storage**:
   - Paste the token from `~/.desktop-defender-agent-token` into the Desktop Defender UI configuration.
   - The Electron main process encrypts the token at rest using OS-backed `safeStorage` whenever encryption is available and restricts `agentBaseUrl` to loopback origins (`127.0.0.1`, `localhost`, `[::1]`).
3. **Containment Guardrails**:
   - Containment endpoints (`/contain/process/{pid}`, `/contain/firewall-block`) fail closed unless policy mode is explicitly set to `contain`, reject invalid IP addresses, and refuse to suspend system or agent PIDs.
