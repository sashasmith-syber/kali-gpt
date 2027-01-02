# AGENTS.md — KaliGPT

Guidance for AI coding agents working in this repository. Read this before making changes.

## Project Overview

**KaliGPT** (v2.0.0, MIT license, owner: sashasmith-syber) is an AI-powered penetration testing assistant for Kali Linux environments. It provides a natural-language chat interface to Kali security tools (nmap, nikto, sqlmap, gobuster, hydra, metasploit, etc.), with local LLM support (Ollama or LM Studio) for offline/private analysis.

The repository contains several related components:

| Component | Path | Description |
|---|---|---|
| Backend API | `backend/` | FastAPI (Python 3.11+) server on port 8000 — chat, command execution, auth, rate limiting, Net Reaper endpoints |
| Frontend | `backend/frontend/` | React 18 + TypeScript + Vite chat UI on port 5173. **Note:** the root README describes a top-level `frontend/`; the actual location is `backend/frontend/` |
| Net Reaper | `backend/net_reaper.py` | "Active defense" module: response profiles (`passive`/`defensive`/`aggressive`/`scorched_earth`), IP blocking, threat-event processing |
| Incident Validation | `backend/incident_validation.py` | Forensic-only module that validates/falsifies high-severity alerts (ransomware, recon, brute-force, DNS); see `docs/KALI_INCIDENT_VALIDATION_PLAYBOOK.md` |
| Desktop Defender | `desktop-defender/` | Separate defensive-only desktop app: Electron + React 19 UI with a local Python FastAPI agent on 127.0.0.1:8787 |
| Net-Reaper Command Center | `Net-Reaper-Claude Integration Architecture/app/` | React 19 + Vite + Tailwind + Radix/shadcn dashboard UI with a `backend-client` abstraction |
| Codebase Atlas | `site/` | Static 3D architecture map, deployed to GitHub Pages by `.github/workflows/pages.yml` |

## Build and Run

### Docker (recommended)

```bash
docker-compose up -d --build              # backend:8000, frontend:5173, ollama:11434
docker-compose exec ollama ollama pull llama3
```

Three services on `kaligpt-network`: `backend` (built from `backend/Dockerfile`, based on `kalilinux/kali-rolling` with security tools apt-installed and Python deps in a venv at `/opt/venv`), `frontend` (built from `backend/frontend/Dockerfile`, Node 20 Vite dev server), and `ollama`. The backend container bind-mounts `/var/run/docker.sock` and the whole `backend/` directory.

### Manual

Backend:

```bash
cd backend
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 main.py            # uvicorn on 0.0.0.0:8000, docs at /docs
```

Frontend (separate terminal):

```bash
cd backend/frontend
npm install
npm run dev                # Vite dev server on :5173
npm run build              # tsc && vite build
npm run lint               # eslint, --max-warnings 0
```

Desktop Defender (see `desktop-defender/README.md`):

```bash
cd desktop-defender/agent
pip install -r requirements.txt
set DESKTOP_DEFENDER_AGENT_TOKEN=<token>   # Windows; use export on Unix
uvicorn main:app --host 127.0.0.1 --port 8787
# separate terminal:
cd desktop-defender && npm install && npm run dev   # renderer on :5174 + Electron
```

### Configuration

Copy `backend/.env.example` to `backend/.env`. Key variables consumed by the code: `LLM_PROVIDER` (`ollama`|`lm_studio`), `OLLAMA_HOST`, `LM_STUDIO_HOST`, `LLM_MODEL`, `LLM_TIMEOUT`, `ALLOWED_ORIGINS` (comma-separated CORS origins), `MAX_COMMAND_TIMEOUT` (seconds, default 300), `LOG_LEVEL`, `LOG_FILE`. The docker-compose file sets the LLM variables for the backend container.

## Testing

There is **no pytest/unit-test framework** in this project. Testing is done with two standalone Python scripts at the repo root, which are plain scripts with custom pass/fail logging (no test runner needed):

```bash
python critical_path_test.py         # static checks: backend structure, imports, config; writes critical_path_results.json
python comprehensive_test_suite.py   # HTTP-level tests against localhost:8000; auto-starts backend/main.py if not running; writes comprehensive_test_results.json
```

Both scripts exit non-zero on failure and write their `*_results.json` reports to the repo root (these report files are committed; regenerate rather than hand-editing them).

Other root-level operational scripts (not tests): `activate_offensive_mode.py` (switches Net Reaper to the aggressive profile), `frontend_integration.py` (wires the Command Center to the live backend). They read/write their corresponding `*.json` state files.

## Code Organization

### Backend (`backend/`)

Single-package flat module layout; `main.py` wires everything together:

- `main.py` — FastAPI app. Endpoints: `GET /health`, `POST /api/chat`, `POST /api/execute` (JWT-authenticated, rate-limited), `GET /api/tools`, `GET /api/tool/{name}`, plus `/net-reaper/*` endpoints. Also defines the request/response Pydantic models and a security-headers middleware.
- `security.py` — `CommandValidator` (whitelist-based command validation via `ALLOWED_TOOLS`, per-tool `allowed_flags` and `risk_level`, dangerous-pattern blocking, `shell=False` execution), `SecurityContextValidator` (target/scope validation), `list_all_tools()`/`get_tool_info()`.
- `auth.py` — JWT auth (HTTP Bearer), bcrypt password hashing via passlib, user/API-key services, `get_current_active_user` / `get_current_admin_user` dependencies, `init_default_admin()`.
- `rate_limit.py` — slowapi `Limiter` keyed by authenticated user, falling back to client IP.
- `llm.py` — `LLMService` with a provider-factory pattern: separate `LLMProvider` adapters for Ollama and LM Studio, configured from env vars.
- `net_reaper.py` — `NetReaperService` singleton (`get_net_reaper_service()`), `ResponseProfile` enum, threat processing, IP block/unblock, counter-recon scanning. Includes a `_sanitize_log()` helper — use it when logging untrusted values (CodeQL log-injection requirement).
- `incident_validation.py` — alert-validation logic (ransomware, recon, brute-force, suspicious DNS, data exfil) based on host evidence + rule confidence. Analytic only; deliberately runs no offensive tools.

### Frontend (`backend/frontend/src/`)

- `kali-gpt-claude.tsx` — the entire main component (chat UI, security-context bar with target/scope/authorization, command suggestions with risk badges, execute button). Talks to the backend with axios at `http://localhost:8000` (hardcoded `API_BASE_URL`; Docker also provides `VITE_API_BASE_URL`).
- `main.tsx`, `index.css` — entry point and styles.

### Conventions

- **Python:** type hints everywhere, Pydantic models for request/response and internal data, module-level `logger = logging.getLogger(__name__)`, docstrings on modules and public functions.
- **Dependencies are pinned with CVE rationale.** `backend/requirements.txt` documents *why* each pin exists (e.g. `python-multipart==0.0.20` fixes 3 HIGH CVEs; PyJWT replaced python-jose due to a CRITICAL algorithm-confusion CVE). When changing dependencies, keep the pin + security-comment style.
- **TypeScript/React:** functional components with hooks, axios for HTTP, TypeScript interfaces mirroring backend Pydantic models (`Message`, `SecurityContext`, `CommandSuggestion`).
- **Security-first changes:** every layer validates — frontend checks context, API validates via Pydantic, commands go through whitelist + dangerous-pattern checks, execution is sandboxed by timeout and logged. Preserve these layers when editing.

## CI/CD and Deployment

- `.github/workflows/security-hardening.yml` — runs on push to `main` and `blackboxai/security-audit-fixes`, PRs to `main`, and nightly: dependency-review, CodeQL (Python + JS/TS), pip-audit, npm audit (`--audit-level=high`), gitleaks secret scanning, CycloneDX SBOM. Actions are pinned to full SHAs; keep that pattern.
- `.github/workflows/pages.yml` — deploys `site/` to GitHub Pages on pushes to `main` touching `site/**`.
- `.github/dependabot.yml`, `.github/CODEOWNERS` are present.
- `README.md` documents a sample GitLab CI stage that runs `comprehensive_test_suite.py` in a `python:3.11` image.
- Deployment docs: `DEPLOYMENT_GUIDE.md`, `DEPLOYMENT_STATUS.md`, `deployment_config.json`, `start_deployment.bat` (Windows).

## Security Considerations

This is a security tool; treat safety mechanisms as load-bearing:

1. **Authorization gate** — `POST /api/execute` requires JWT auth *and* `context.authorization == true` *and* a validated target. Never bypass these checks.
2. **Command whitelist** — only tools in `security.py`'s `ALLOWED_TOOLS` run, only with their `allowed_flags`, always with `shell=False`. Add new tools by extending `ALLOWED_TOOLS`, never by passing raw strings to subprocess.
3. **Log injection** — `net_reaper.py`'s `_sanitize_log()` strips CR/LF/TAB from untrusted values before logging; CodeQL flags violations. Follow the same pattern elsewhere.
4. **JWT secret** — `auth.py` generates `SECRET_KEY` with `secrets.token_urlsafe(32)` at startup, so all tokens invalidate on every restart. This is intentional for local use; changing it is a design decision, not a bug fix.
5. **CORS/headers** — origins restricted via `ALLOWED_ORIGINS`; security headers middleware in `main.py` sets CSP, HSTS, X-Frame-Options, etc.
6. **Ethical scope** — the project is for authorized security testing only. Desktop Defender is strictly defensive (monitor/alert/contain; process-suspend only in `contain` mode, firewall block is dry-run). Keep offensive capability gated behind explicit authorization context.
7. **Secrets** — never commit `.env` (gitignored). Agent tokens (`DESKTOP_DEFENDER_AGENT_TOKEN`) are generated/stored under `~/.desktop-defender-agent-token` when not provided via env. Report vulnerabilities privately per `SECURITY.md`.

## API Reference (backend, port 8000)

| Endpoint | Method | Auth | Description |
|---|---|---|---|
| `/health` | GET | none | Liveness probe: status, timestamp, version |
| `/api/chat` | POST | none | Chat with the local LLM; body `ChatRequest{message, context, history}` |
| `/api/execute` | POST | JWT bearer + rate limit | Execute an allowlisted security tool; requires `context.authorization == true` and a valid `context.target` |
| `/api/tools` | GET | none | List `ALLOWED_TOOLS` with flags/risk levels |
| `/api/tool/{name}` | GET | none | Info for one tool |
| `/net-reaper/*` | GET/POST | none | Health, profile switch, IP block/unblock, scan, threat intake |

Interactive docs at `/docs` and `/redoc` when the server is running.

## CommandValidator rules (`backend/security.py`)

The execution pipeline for `POST /api/execute` is, in order:

1. `check_dangerous_patterns` — regex blocklist (`rm -rf`, fork bombs, `wget|sh`, `/etc/shadow`, reverse shells, etc.).
2. `check_shell_metacharacters` — rejects any of `; && || | \` $ ( ) < > & \n \r`, making shell injection impossible even before parsing.
3. `parse_command_safely` — tokenizes with `shlex.split` (no shell).
4. `validate_tool_command` — base command must be in `SAFE_COMMANDS` or `ALLOWED_TOOLS`; every `-flag` must be in that tool's `allowed_flags`.
5. Execution in `main.py` — `subprocess.run(args, shell=False, timeout=MAX_COMMAND_TIMEOUT)`; output is ANSI-stripped and truncated by `sanitize_output`.
6. Context gate — `SecurityContext.validate_target` (IP/CIDR/hostname syntax) and `validate_scope`, plus `authorization == true` and non-empty target enforced in the endpoint.

`ALLOWED_TOOLS` currently: nmap, nikto, sqlmap, dirb, gobuster, hydra, john, aircrack-ng, wireshark (runs `tshark`), metasploit (`msfconsole`).

## WSL2 / Ollama Local Stack

- Workspace lives on Windows at `C:\kali-gpt` (= `/mnt/c/kali-gpt` in WSL). The minimal **Kali WSL2** distro (`wsl -d kali-linux`, user `sashasmith-syber`) is the local runtime; Qwen Code CLI `0.34.0` is at `~/.local/bin/qwen`.
- Backend venv: `/home/sashasmith-syber/kaligpt-venv` (Python 3.13 — no 3.11 exists on either side; built with `--without-pip` + `get-pip.py` because the sub-OS lacks `python3-venv` and sudo needs a password).
- Run locally: `cd /mnt/c/kali-gpt/backend && ~/kaligpt-venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000`.
- Ollama runs on the Windows host with `qwen3.5:4b` pulled; WSL2 mirrored networking makes `http://127.0.0.1:11434` work from both Windows and Kali WSL. In Docker, the backend uses `http://host.docker.internal:11434` (compose sets `extra_hosts: host-gateway`); the compose `ollama` service is optional (`--profile ollama`).
- `OLLAMA_CONTEXT_LENGTH=65536` is read by `llm.py` and sent as `num_ctx` on every Ollama request — without it prompts truncate at the 4K default. Set it on the Ollama server too.
- The Kali sub-OS ships **none** of the allowlisted tools. Install the in-scope set with: `sudo apt-get update && sudo apt-get install -y nmap nikto sqlmap dirb gobuster john hydra metasploit-framework aircrack-ng tshark`
- Calling WSL from Git Bash: use `MSYS_NO_PATHCONV=1 wsl -d kali-linux bash -l < script.sh` — inline `bash -lc '...'` gets its `$vars` mangled by wsl.exe argument parsing.
- Line endings: `backend/Dockerfile` and `docker-compose.yml` are normalized to LF. Most Python sources are CRLF (harmless to the interpreter, but configure `core.autocrlf` deliberately).

## Known Issues / Gotchas (verify before relying)

- `backend/requirements.txt.txt` is a stray duplicate of `requirements.txt`.
- Root `hs_err_pid*.log` files are JVM crash logs, unrelated to the Python/Node code.
- Root documentation (README, ARCHITECTURE.md, PROJECT_SUMMARY.md) predates some refactors: paths shown as `frontend/` mean `backend/frontend/`, and some "future" features listed there (auth, rate limiting) are already implemented in `backend/`.
- Fixed 2026-12-29 (previously listed here): `package.json` merge conflict resolved (React-18 types + typescript-eslint v8 + TS 5.9); `auth.py` now uses PyJWT (`from jose import ...` removed); `net_reaper.py` indentation corruption rewritten; `llm.py` missing `datetime` import fixed; default admin email changed to `admin@kaligpt.example.com` (`.local` is rejected by email-validator).
