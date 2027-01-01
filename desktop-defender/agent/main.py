"""
Desktop Defender Local Security Agent API
Defensive-only local monitoring, alerting, and containment hooks.
"""

from datetime import datetime, timezone
import hashlib
import ipaddress
import logging
import os
import secrets
from typing import Any, Dict, List, Optional
import uuid

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
import psutil

logger = logging.getLogger(__name__)
APP_VERSION = "1.0.0"


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_agent_token() -> str:
    """
    Get or generate a secure local agent token.
    Never prints or logs plaintext token material.
    """
    env_token = os.getenv("DESKTOP_DEFENDER_AGENT_TOKEN", "").strip()
    if env_token:
        return env_token

    token_file = os.getenv(
        "DESKTOP_DEFENDER_TOKEN_FILE",
        os.path.expanduser("~/.desktop-defender-agent-token"),
    )
    if os.path.exists(token_file):
        with open(token_file, "r", encoding="utf-8") as f:
            existing = f.read().strip()
            if existing:
                return existing

    new_token = f"dd_{secrets.token_urlsafe(32)}"
    try:
        parent = os.path.dirname(os.path.abspath(token_file))
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(token_file, "w", encoding="utf-8") as f:
            f.write(new_token)
        os.chmod(token_file, 0o600)
        logger.info("Desktop Defender agent token initialized at %s (mode 0600)", token_file)
    except OSError as exc:
        logger.warning("Could not persist agent token to file (%s); using ephemeral in-memory token", type(exc).__name__)

    return new_token


AGENT_TOKEN = get_agent_token()

app = FastAPI(title="Desktop Defender Agent", version=APP_VERSION)


class Policy(BaseModel):
    mode: str = Field(default="alert", pattern="^(monitor|alert|contain)$")
    monitorProcesses: bool = True
    monitorFiles: bool = True
    monitorLogins: bool = True
    autoContainHighRisk: bool = False


class Incident(BaseModel):
    id: str
    timestamp: str
    severity: str
    type: str
    summary: str
    details: Dict[str, Any] = Field(default_factory=dict)


class FirewallBlockRequest(BaseModel):
    ip: str = Field(..., min_length=3, max_length=64)


CURRENT_POLICY = Policy()
INCIDENTS: List[Incident] = []
AUDIT_LOG: List[Dict[str, Any]] = []

WATCH_PATHS = [
    os.path.expanduser("~\\Desktop"),
    os.path.expanduser("~\\Documents"),
]

SUSPICIOUS_PROCESS_NAMES = {
    "mimikatz.exe",
    "pwdump.exe",
    "procdump.exe",
}


def require_token(x_agent_token: Optional[str] = Header(default=None)) -> bool:
    if not x_agent_token or not secrets.compare_digest(x_agent_token, AGENT_TOKEN):
        raise HTTPException(status_code=401, detail="Invalid agent token")
    return True


def audit(action: str, payload: Dict[str, Any]) -> None:
    AUDIT_LOG.append(
        {
            "id": str(uuid.uuid4()),
            "timestamp": _utc_now_iso(),
            "action": action,
            "payload": payload,
        }
    )
    if len(AUDIT_LOG) > 1000:
        del AUDIT_LOG[:200]


def add_incident(
    severity: str, incident_type: str, summary: str, details: Dict[str, Any]
) -> Incident:
    incident = Incident(
        id=str(uuid.uuid4()),
        timestamp=_utc_now_iso(),
        severity=severity,
        type=incident_type,
        summary=summary,
        details=details,
    )
    INCIDENTS.insert(0, incident)
    if len(INCIDENTS) > 2000:
        del INCIDENTS[1800:]
    return incident


def hash_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


@app.get("/health")
def health(_: bool = Depends(require_token)):
    return {
        "status": "healthy",
        "version": APP_VERSION,
        "policy_mode": CURRENT_POLICY.mode,
        "incident_count": len(INCIDENTS),
        "timestamp": _utc_now_iso(),
    }


@app.get("/incidents")
def list_incidents(_: bool = Depends(require_token)):
    return {"incidents": [i.model_dump() for i in INCIDENTS[:200]]}


@app.get("/audit")
def list_audit(_: bool = Depends(require_token)):
    return {"audit": AUDIT_LOG[-300:]}


@app.get("/policy")
def get_policy(_: bool = Depends(require_token)):
    return CURRENT_POLICY.model_dump()


@app.post("/policy")
def set_policy(policy: Policy, _: bool = Depends(require_token)):
    global CURRENT_POLICY
    CURRENT_POLICY = policy
    audit("policy.updated", policy.model_dump())
    return {"ok": True, "policy": CURRENT_POLICY.model_dump()}


@app.post("/scan/quick")
def quick_scan(_: bool = Depends(require_token)):
    findings = 0

    if CURRENT_POLICY.monitorProcesses:
        for proc in psutil.process_iter(["name", "pid", "username"]):
            name = (proc.info.get("name") or "").lower()
            if name in SUSPICIOUS_PROCESS_NAMES:
                findings += 1
                add_incident(
                    severity="high",
                    incident_type="suspicious_process",
                    summary=f"Suspicious process detected: {name}",
                    details=proc.info,
                )

    if CURRENT_POLICY.monitorFiles:
        for base in WATCH_PATHS:
            if not os.path.isdir(base):
                continue
            for root, _dirs, files in os.walk(base):
                for fname in files[:50]:
                    full_path = os.path.join(root, fname)
                    try:
                        if fname.lower().endswith((".exe", ".dll", ".ps1", ".bat")):
                            findings += 1
                            add_incident(
                                severity="medium",
                                incident_type="sensitive_file_presence",
                                summary=f"Sensitive executable/script discovered: {full_path}",
                                details={"path": full_path, "sha256": hash_file(full_path)},
                            )
                    except OSError:
                        continue

    if CURRENT_POLICY.mode == "contain" and CURRENT_POLICY.autoContainHighRisk:
        high = [i for i in INCIDENTS[:20] if i.severity == "high"]
        if high:
            audit("containment.triggered", {"count": len(high), "mode": CURRENT_POLICY.mode})

    audit("scan.quick", {"findings": findings})
    return {"ok": True, "findings": findings}


@app.post("/contain/process/{pid}")
def contain_process(pid: int, _: bool = Depends(require_token)):
    if CURRENT_POLICY.mode != "contain":
        raise HTTPException(status_code=403, detail="Containment is disabled unless mode=contain")

    if pid <= 4 or pid == os.getpid():
        raise HTTPException(status_code=403, detail="Cannot suspend protected system or agent process")

    try:
        proc = psutil.Process(pid)
        name = proc.name()
        proc.suspend()
        add_incident(
            severity="high",
            incident_type="process_contained",
            summary=f"Process suspended: {name} ({pid})",
            details={"pid": pid, "name": name},
        )
        audit("contain.process_suspend", {"pid": pid, "name": name})
        return {"ok": True, "action": "suspended", "pid": pid, "name": name}
    except psutil.NoSuchProcess:
        raise HTTPException(status_code=404, detail="Process not found")
    except psutil.AccessDenied:
        raise HTTPException(status_code=403, detail="Access denied while suspending process")
    except Exception:
        logger.error("Unexpected error suspending process %s", pid, exc_info=True)
        raise HTTPException(status_code=500, detail="Process containment failed")


@app.post("/contain/firewall-block")
def firewall_block(payload: FirewallBlockRequest, _: bool = Depends(require_token)):
    """
    Defensive hook only. Dry-run by default for safety.
    """
    if CURRENT_POLICY.mode != "contain":
        raise HTTPException(status_code=403, detail="Containment is disabled unless mode=contain")

    try:
        validated_ip = str(ipaddress.ip_address(payload.ip.strip()))
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid IP address")

    audit("contain.firewall_block.requested", {"ip": validated_ip, "dry_run": True})
    add_incident(
        severity="medium",
        incident_type="containment_firewall_hook",
        summary=f"Firewall block requested for {validated_ip} (dry-run)",
        details={"ip": validated_ip, "dry_run": True},
    )
    return {"ok": True, "dry_run": True, "ip": validated_ip}


@app.get("/")
def root():
    return {"service": "desktop-defender-agent", "version": APP_VERSION}
