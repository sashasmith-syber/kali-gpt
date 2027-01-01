# Security Hardening & Maintenance Tracker

## Completed Security Controls (Verified via Automated Tests)

- [x] **Container Isolation**: Removed `/var/run/docker.sock` and raw host `.env` bind mounts in `docker-compose.yml`; bound ports to `127.0.0.1`; switched containers to non-root users (`kaligpt`, `node`) with `cap_drop: [ALL]`, `no-new-privileges:true`, and read-only root filesystems.
- [x] **Authentication & RBAC**: Protected `/api/chat` with JWT auth and rate limiting; protected all `/net-reaper/*` endpoints with authentication and admin/owner RBAC for mutating/scan operations.
- [x] **Server-Side Scoped Authorization Grants**: Replaced client-supplied `context.authorization` trust on `/api/execute` with SQLite-backed, expiring, target- and tool-scoped grants (`/api/authorizations`).
- [x] **Strict Command Validation**: Removed `cat`, `grep`, `msfconsole`, `nmap --script`, and arbitrary file-write flags; enforced target binding and path-traversal blocking in `backend/security.py`.
- [x] **Zero Credential Logging & Encrypted Storage**: Removed all plaintext password/token logging in `backend/auth.py` and `desktop-defender/agent/main.py`; hashed API keys with SHA-256; encrypted Desktop Defender `agentToken` via Electron `safeStorage`; enforced fail-closed `SECRET_KEY` in production.
- [x] **Fail-Closed NET REAPER Defaults**: Disabled offensive profiles and active counter-scanning by default (`ALLOW_OFFENSIVE_PROFILES=false`, `ALLOW_ACTIVE_COUNTER_SCAN=false`); removed `activate_offensive_mode.py` and checked-in test/activation JSON artifacts.
- [x] **Blocking CI Security Gates**: Removed `|| true` from `pip-audit` and `npm audit --audit-level=high`; added blocking Python security test (`pytest`) and frontend lint/build jobs; expanded CycloneDX SBOM generation across Python and Node workspaces.

## Ongoing Operational Follow-Ups

- [ ] Review and resolve GitHub Dependabot alert `#168` (moderate advisory on default branch).
- [ ] Configure GitHub branch protection rules and required status checks on `main` in repository Settings.
- [ ] Provision `SECRET_KEY` and `ADMIN_BOOTSTRAP_PASSWORD_HASH` (or `GITHUB_APP_CLIENT_ID`) in deployment secret managers.
