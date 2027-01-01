# KaliGPT Monorepo Overview

![Antigravity](https://img.shields.io/badge/Antigravity-Secured_%26_3D_Hardened-111827?style=flat&logo=google&logoColor=e2e8f0)
![KaliGPT](https://img.shields.io/badge/KaliGPT-v2.0.0-brightgreen)

<p align="center">
  <img src="../backend/frontend/public/assets/kaligpt-figma-3d-logotype.png" alt="KaliGPT Real 3D Parallax Liquid-Chrome Logotype" width="840" />
</p>

## Purpose and Scope

`kali-gpt` is a hardened security operations monorepo uniting:
- **KaliGPT Backend (`backend/`)**: FastAPI control plane with JWT + GitHub Owner App auth, persistent SQLite identity & scoped authorization grants, strict allowlisted command validation, local LLM integration (Ollama / LM Studio), and fail-closed **NET REAPER** defensive endpoints.
- **KaliGPT Web Console (`backend/frontend/`)**: React 19 + TypeScript + Vite console featuring the interactive Real 3D Parallax Liquid-Chrome logotype (`KaliLogo3DParallax.tsx`) and Cloud Sandbox simulation mode.
- **Desktop Defender (`desktop-defender/`)**: Defensive-only Electron desktop app (`safeStorage`-encrypted token store, sandboxed preload IPC) paired with a local FastAPI monitoring/containment agent (`desktop-defender/agent/main.py`).
- **Net-Reaper Dashboard (`Net-Reaper-Claude Integration Architecture/app/`)**: React + Vite dashboard client with Bearer authentication support for NET REAPER endpoints.
- **Codebase Atlas (`site/`)**: Static 3D component map served with strict CSP and security headers (`site/_headers`).

---

## Architecture & Trust Boundaries

```mermaid
flowchart LR
  UI["KaliGPT Web Console\n(backend/frontend)"] -->|HTTPS + JWT Bearer| API["FastAPI Backend\n(backend/main.py)"]
  NRUI["Net-Reaper Dashboard\n(Net-Reaper-Claude Integration Architecture/app)"] -->|HTTPS + Admin JWT| API
  API -->|SQLite Identity & Grants| DB[("SQLite Store\n(kaligpt.db)")]
  API -->|Local HTTP| LLM["Local LLM\n(Ollama / LM Studio)"]
  API -->|Allowlisted shell=False\n+ Server-Side Grant| TOOLS["Auditing CLI Tools\n(nmap, nikto, etc.)"]
  ELEC["Desktop Defender UI\n(Electron + React)"] -->|Loopback + X-Agent-Token\n(safeStorage)| AGENT["Local Security Agent\n(desktop-defender/agent)"]
```

---

## Component Map

| Product Area | Entry Point / Manifest | Role & Hardening Posture |
|---|---|---|
| **KaliGPT Backend** | `backend/main.py`, `backend/requirements.txt` | FastAPI + Uvicorn + PyJWT + bcrypt + slowapi. Enforces server-side expiring authorization grants on `/api/execute`, admin RBAC on `/net-reaper/api/*`, fail-closed defensive defaults, and zero plaintext credential logging. |
| **KaliGPT Web Console** | `backend/frontend/package.json` | React 19 + Vite UI with interactive Real 3D Parallax Liquid-Chrome logotype (`KaliLogo3DParallax.tsx`) and Liquid-Chrome on Obsidian accent palette. |
| **Desktop Defender** | `desktop-defender/package.json`, `desktop-defender/agent/main.py` | Sandboxed Electron renderer (`contextIsolation: true`, `nodeIntegration: false`, `safeStorage` token encryption) + local FastAPI agent with constant-time token verification, IP validation, and protected system PID guards. |
| **Net-Reaper Dashboard** | `Net-Reaper-Claude Integration Architecture/app/package.json` | React + Vite dashboard client with Bearer auth header support for authenticated NET REAPER API calls. |
| **CI & Supply Chain** | `.github/workflows/security-hardening.yml` | Blocking `pytest` security suites, frontend lint/build, blocking `pip-audit` and `npm audit --audit-level=high`, `gitleaks` secret scanning, and multi-component CycloneDX SBOMs. |
| **Security Governance** | `SECURITY.md`, `SECURITY_FIXES_PROGRESS.md`, `SECURITY_SETUP_GUIDE.md`, `TODO.md` | Coordinated disclosure policy, verified control matrix, and secure bootstrap runbook. |

---

## Generated 3D Brand & UI Visual Artifacts

All raw screen captures have been replaced by canonical, versioned 3D visual artifacts:

- **3D Studio Hero Visual**: [`backend/frontend/public/assets/kaligpt-3d-hero.jpg`](../backend/frontend/public/assets/kaligpt-3d-hero.jpg)
- **Figma Real 3D Parallax Logotype Render**: [`backend/frontend/public/assets/kaligpt-figma-3d-logotype.png`](../backend/frontend/public/assets/kaligpt-figma-3d-logotype.png)
- **Replicated Liquid-Chrome Dragon Emblem**: [`backend/frontend/public/assets/kali-dragon-chrome.png`](../backend/frontend/public/assets/kali-dragon-chrome.png)

<p align="center">
  <img src="../backend/frontend/public/assets/kaligpt-3d-hero.jpg" alt="KaliGPT Real 3D Liquid-Chrome Hero Visual" width="840" />
</p>
