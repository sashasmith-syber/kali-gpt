# Security Remediation Status

This document supersedes earlier draft progress checklists and reflects the verified security posture of the repository.

## Completed Hardening Controls

- [x] **Container isolation**: Removed `/var/run/docker.sock` mount, bound Docker Compose ports to `127.0.0.1`, added non-root container users, `cap_drop: [ALL]`, `no-new-privileges:true`, read-only root filesystems, and `.dockerignore` files.
- [x] **Authentication & RBAC**: Protected `/api/chat` with active-user JWT auth and rate limiting; protected all `/net-reaper/*` endpoints with authentication and admin/owner RBAC for mutating/scan operations.
- [x] **Server-side authorization grants**: Replaced client-only `context.authorization` trust on `/api/execute` with SQLite-backed, scoped, expiring authorization grants managed via `/api/authorizations`.
- [x] **Strict command validation**: Removed arbitrary file-read (`cat`, `grep`), arbitrary code execution (`msfconsole`, `nmap --script`), and file-write flags (`-o`, `-oN`, `-oX`, `-w`); enforced target binding against the authorized target and path-traversal blocking.
- [x] **Credential & secret hygiene**: Removed all plaintext password/token logging in `backend/auth.py` and `desktop-defender/agent/main.py`; hashed API keys with SHA-256; added `safeStorage` encryption for Desktop Defender token storage; enforced `SECRET_KEY` fail-closed check in production.
- [x] **Fail-closed Net Reaper activation**: Disabled offensive profiles and active counter-scanning by default (`ALLOW_OFFENSIVE_PROFILES=false`, `ALLOW_ACTIVE_COUNTER_SCAN=false`); removed `activate_offensive_mode.py` and checked-in JSON test/activation artifacts.
- [x] **Enforceable CI gates**: Removed `|| true` from `pip-audit` and `npm audit`, added blocking Python security tests and frontend lint/build checks, and expanded CycloneDX SBOM generation across Python and Node components.
