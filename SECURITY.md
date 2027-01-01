# Security Policy

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 2.x     | :white_check_mark: |
| < 2.0   | :x:                |

## Reporting a Vulnerability

**Please do NOT open a public GitHub issue for security vulnerabilities.**

Use GitHub **Private Vulnerability Reporting** via the **"Report a vulnerability"** button on the [Security tab](../../security/advisories/new).

Please include:
- Description of the vulnerability and affected component
- Steps to reproduce / proof-of-concept (without exploiting live systems)
- Impact assessment (CVSS score if available)
- Any suggested remediation

We acknowledge receipt within **48 hours** and target fixes within **7 days** for Critical/High issues.

## Security Controls (Verified)

| Control | Status |
|---------|--------|
| Dependabot (daily/weekly, all ecosystems) | ✅ Enabled |
| CodeQL SAST (Python + JS/TS) | ✅ Enabled (Default Setup) |
| Blocking `pip-audit` (backend + agent) | ✅ CI pipeline |
| Blocking `npm audit --audit-level=high` | ✅ CI pipeline |
| Blocking Security & Unit Tests (`pytest`) | ✅ CI pipeline |
| Secret scanning (`gitleaks`) | ✅ CI pipeline |
| Multi-component CycloneDX SBOMs | ✅ Generated on release / dispatch |
| Server-side expiring authorization grants | ✅ Enforced on `/api/execute` |
| Authenticated & admin-gated `/net-reaper/*` | ✅ Enforced |
| Fail-closed Net Reaper defensive default | ✅ Enforced |
| Non-root containers, no Docker socket mount | ✅ Enforced in `docker-compose.yml` |
| Persistent SQLite identity + hashed API keys | ✅ Enforced in `backend/auth.py` |
| Zero plaintext credential logging | ✅ Enforced in backend & local agent |
| CODEOWNERS | ✅ `.github/CODEOWNERS` present |

## Dependency Update Policy

- **Critical/High CVEs**: patched within 7 days of Dependabot alert
- **Moderate CVEs**: patched within 30 days
- **Low CVEs**: addressed in next scheduled sprint
- Authentication uses `PyJWT[crypto]` and `bcrypt` directly (`python-jose` and `passlib` have been removed).

## Disclosure Policy

We follow **coordinated disclosure**:
1. Researcher reports privately via GitHub Security Advisories
2. We confirm and investigate (≤ 48 h)
3. We develop and test a fix
4. We release the fix and publish a GitHub Security Advisory (GHSA)
