"""
KaliGPT Backend API
Main FastAPI application for handling chat requests, scoped command execution,
and fail-closed NET REAPER defensive controls.
"""

import asyncio
from datetime import datetime, timezone
import json
import logging
import os
import subprocess
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from slowapi.errors import RateLimitExceeded

from auth import (
    AuthService,
    AuthorizationGrant,
    AuthorizationGrantCreate,
    AuthorizationGrantService,
    GitHubDevicePollRequest,
    GitHubDevicePollResponse,
    GitHubDeviceStartResponse,
    GitHubOwnerAuth,
    GitHubOwnerAuthError,
    Token,
    UserInDB,
    UserLogin,
    get_current_active_user,
    get_current_admin_user,
    init_default_admin,
)
from llm import LLMService
from net_reaper import (
    NetReaperHealth,
    ResponseProfile,
    get_net_reaper_service,
)
from rate_limit import (
    custom_rate_limit_handler,
    get_client_ip,
    get_rate_limit,
    limiter,
)
from security import (
    ALLOWED_TOOLS,
    SAFE_COMMANDS,
    CommandValidator,
    SecurityContext as SecurityContextValidator,
    get_tool_info,
    list_all_tools,
    sanitize_for_log,
)

# Load environment variables
load_dotenv()


def _configure_logging() -> logging.Logger:
    log_handlers: List[logging.Handler] = [logging.StreamHandler()]
    log_file = os.getenv("LOG_FILE", "").strip()
    if log_file:
        try:
            log_dir = os.path.dirname(log_file)
            if log_dir:
                os.makedirs(log_dir, exist_ok=True)
            log_handlers.append(logging.FileHandler(log_file))
        except OSError:
            pass
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO"),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        handlers=log_handlers,
    )
    return logging.getLogger(__name__)


logger = _configure_logging()
audit_logger = logging.getLogger("kaligpt.audit")


def emit_audit_event(
    event: str,
    actor: str,
    request: Optional[Request] = None,
    outcome: str = "success",
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Emit a structured, sanitized audit log entry."""
    safe_details = {
        str(k): sanitize_for_log(v) for k, v in (details or {}).items()
    }
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": sanitize_for_log(event),
        "actor": sanitize_for_log(actor),
        "client_ip": get_client_ip(request) if request else "local",
        "outcome": sanitize_for_log(outcome),
        "details": safe_details,
    }
    audit_logger.info(json.dumps(record, sort_keys=True))


# Disable interactive docs in production unless explicitly enabled
_is_prod = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
_enable_docs = os.getenv("ENABLE_API_DOCS", "false" if _is_prod else "true").strip().lower() == "true"

app = FastAPI(
    title="KaliGPT API",
    description="AI-powered security assistant API - Hardened",
    version="2.0.0",
    docs_url="/docs" if _enable_docs else None,
    redoc_url="/redoc" if _enable_docs else None,
    openapi_url="/openapi.json" if _enable_docs else None,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, custom_rate_limit_handler)

# CORS configuration - strictly explicit origins
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip() and origin.strip() != "*"
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
    max_age=3600,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add defense-in-depth security headers to all responses"""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response


# Initialize services
init_default_admin()
llm_service = LLMService()
net_reaper = get_net_reaper_service()
logger.info("KaliGPT API initialized with hardened security controls")


# ── Models ────────────────────────────────────────────────────────────────────
class Message(BaseModel):
    id: str = Field(..., max_length=128)
    role: str = Field(..., pattern="^(user|assistant|system)$")
    content: str = Field(..., max_length=8000)
    timestamp: datetime


class SecurityContext(BaseModel):
    target: Optional[str] = Field(default=None, max_length=253)
    scope: Optional[str] = Field(default=None, max_length=200)
    authorization: bool = False


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    context: SecurityContext
    history: List[Message] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    response: str
    command_suggestion: Optional[Dict[str, Any]] = None


class ExecuteRequest(BaseModel):
    command: str = Field(..., min_length=1, max_length=1000)
    context: SecurityContext


class ExecuteResponse(BaseModel):
    output: str
    exit_code: int
    executed_at: datetime


class NetReaperProfileRequest(BaseModel):
    profile: ResponseProfile


class NetReaperBlockRequest(BaseModel):
    ip: str = Field(..., min_length=3, max_length=64)
    reason: str = Field(default="Manual block from Command Center", max_length=200)


class NetReaperIpRequest(BaseModel):
    ip: str = Field(..., min_length=3, max_length=64)


class NetReaperThreatRequest(BaseModel):
    risk_level: int = Field(..., ge=0, le=10)
    threat_type: str = Field(..., min_length=1, max_length=100)
    source_ips: List[str] = Field(default_factory=list, max_length=50)


# ── Core & Auth Endpoints ─────────────────────────────────────────────────────
@app.get("/health")
@limiter.limit(get_rate_limit("health"))
async def health_check(request: Request, response: Response):
    """Health check endpoint"""
    return {
        "status": "healthy",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": "2.0.0",
    }


@app.post("/api/auth/login", response_model=Token)
@limiter.limit(get_rate_limit("auth_login"))
async def login(request: Request, response: Response, credentials: UserLogin):
    """Authenticate a user and issue access and refresh tokens"""
    user = AuthService.authenticate_user(credentials.username, credentials.password)
    if not user:
        emit_audit_event("auth.login", credentials.username, request, outcome="denied")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
        )
    if user.disabled:
        emit_audit_event("auth.login", user.username, request, outcome="disabled")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user")
    emit_audit_event("auth.login", user.username, request, outcome="success")
    return AuthService.create_tokens(user)


@app.post("/api/auth/github/device", response_model=GitHubDeviceStartResponse)
@limiter.limit(get_rate_limit("auth_login"))
async def start_github_owner_auth(request: Request, response: Response):
    """Start passwordless owner authentication through GitHub App authorization"""
    try:
        return await asyncio.to_thread(GitHubOwnerAuth.start)
    except GitHubOwnerAuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


@app.post("/api/auth/github/device/poll", response_model=GitHubDevicePollResponse)
@limiter.limit(get_rate_limit("auth_github_poll"))
async def poll_github_owner_auth(
    request: Request,
    response: Response,
    poll_req: GitHubDevicePollRequest,
):
    """Issue an owner session once GitHub approves the device authorization"""
    try:
        return await asyncio.to_thread(GitHubOwnerAuth.poll, poll_req.flow_id)
    except GitHubOwnerAuthError as e:
        raise HTTPException(status_code=e.status_code, detail=e.message)


# ── Server-Side Authorization Grant Endpoints (Admin/Owner Only) ──────────────
@app.post("/api/authorizations", response_model=AuthorizationGrant)
@limiter.limit(get_rate_limit("admin"))
async def create_authorization_grant(
    request: Request,
    response: Response,
    grant_req: AuthorizationGrantCreate,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Create a scoped, expiring server-side execution authorization grant."""
    is_valid, message = SecurityContextValidator.validate_target(grant_req.target)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"Invalid target: {message}")

    is_valid, message = SecurityContextValidator.validate_scope(grant_req.scope)
    if not is_valid:
        raise HTTPException(status_code=400, detail=f"Invalid scope: {message}")

    valid_tool_names = set(ALLOWED_TOOLS.keys()) | set(SAFE_COMMANDS) | {"*"}
    for tool in grant_req.allowed_tools:
        if tool.strip().lower() not in valid_tool_names:
            raise HTTPException(status_code=400, detail=f"Unsupported tool in grant: {tool}")

    grant = AuthorizationGrantService.create_grant(grant_req, granted_by=current_admin.username)
    emit_audit_event(
        "authorization.grant.created",
        current_admin.username,
        request,
        details={"grant_id": grant.grant_id, "user": grant.username, "target": grant.target},
    )
    return grant


@app.get("/api/authorizations", response_model=List[AuthorizationGrant])
@limiter.limit(get_rate_limit("admin"))
async def list_authorization_grants(
    request: Request,
    response: Response,
    username: Optional[str] = None,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """List server-side authorization grants."""
    return AuthorizationGrantService.list_grants(username=username)


@app.delete("/api/authorizations/{grant_id}")
@limiter.limit(get_rate_limit("admin"))
async def revoke_authorization_grant(
    request: Request,
    response: Response,
    grant_id: str,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Revoke an authorization grant."""
    revoked = AuthorizationGrantService.revoke_grant(grant_id)
    if not revoked:
        raise HTTPException(status_code=404, detail="Authorization grant not found or already revoked")
    emit_audit_event(
        "authorization.grant.revoked",
        current_admin.username,
        request,
        details={"grant_id": grant_id},
    )
    return {"revoked": True, "grant_id": grant_id}


# ── Chat & Command Execution Endpoints ────────────────────────────────────────
@app.post("/api/chat", response_model=ChatResponse)
@limiter.limit(get_rate_limit("chat"))
async def chat(
    request: Request,
    response: Response,
    chat_req: ChatRequest,
    current_user: UserInDB = Depends(get_current_active_user),
):
    """Handle chat messages using the local LLM - REQUIRES AUTHENTICATION"""
    try:
        logger.info("Chat request from user=%s", sanitize_for_log(current_user.username))
        history_formatted = [
            {"role": msg.role, "content": msg.content} for msg in chat_req.history
        ]
        prompt = (
            "Context:\n"
            f"Target: {chat_req.context.target or 'Not set'}\n"
            f"Scope: {chat_req.context.scope or 'Not set'}\n"
            f"Authorized: {'Yes' if chat_req.context.authorization else 'No'}\n\n"
            f"User Question: {chat_req.message}\n\n"
            "Based on the context, provide a helpful and safe response."
        )

        llm_response = llm_service.generate_response(prompt, history_formatted)
        if llm_response.error:
            raise HTTPException(status_code=502, detail="LLM service unavailable")

        return ChatResponse(response=llm_response.content)

    except HTTPException:
        raise
    except Exception:
        logger.error("Unexpected error in chat endpoint", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error")


@app.post("/api/execute", response_model=ExecuteResponse)
@limiter.limit(get_rate_limit("execute"))
async def execute_command(
    request: Request,
    response: Response,
    execute_req: ExecuteRequest,
    current_user: UserInDB = Depends(get_current_active_user),
):
    """Execute allowlisted security tool commands - REQUIRES AUTH + SERVER-SIDE GRANT"""
    if not execute_req.context.authorization:
        emit_audit_event("command.execute", current_user.username, request, outcome="denied_context")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Authorization not confirmed in security context",
        )

    if not execute_req.context.target:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Target not specified in security context",
        )

    is_valid, message = SecurityContextValidator.validate_target(execute_req.context.target)
    if not is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid target: {message}")

    if execute_req.context.scope:
        is_valid, message = SecurityContextValidator.validate_scope(execute_req.context.scope)
        if not is_valid:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid scope: {message}")

    is_valid, parsed_args, error_message = CommandValidator.validate_command(
        execute_req.command,
        expected_target=execute_req.context.target,
    )
    if not is_valid or not parsed_args:
        emit_audit_event(
            "command.execute",
            current_user.username,
            request,
            outcome="validation_failed",
            details={"reason": error_message or "invalid"},
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Command validation failed: {error_message}",
        )

    canonical_tool = CommandValidator.resolve_tool_name(parsed_args[0])
    if not canonical_tool:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported tool")

    grant = AuthorizationGrantService.verify_grant(
        username=current_user.username,
        target=execute_req.context.target,
        tool=canonical_tool,
    )
    if grant is None:
        emit_audit_event(
            "command.execute",
            current_user.username,
            request,
            outcome="denied_no_grant",
            details={"tool": canonical_tool, "target": execute_req.context.target},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No active server-side authorization grant covers this user, target, and tool",
        )

    try:
        max_timeout = min(int(os.getenv("MAX_COMMAND_TIMEOUT", "300")), 300)
        result = subprocess.run(
            parsed_args,
            capture_output=True,
            text=True,
            timeout=max_timeout,
            shell=False,
            check=False,
        )
        output = CommandValidator.sanitize_output(result.stdout or result.stderr)
        emit_audit_event(
            "command.execute",
            current_user.username,
            request,
            outcome="executed",
            details={
                "grant_id": grant.grant_id,
                "tool": canonical_tool,
                "target": execute_req.context.target,
                "exit_code": result.returncode,
            },
        )
        return ExecuteResponse(
            output=output,
            exit_code=result.returncode,
            executed_at=datetime.now(timezone.utc),
        )
    except subprocess.TimeoutExpired:
        emit_audit_event("command.execute", current_user.username, request, outcome="timeout")
        raise HTTPException(status_code=408, detail="Command execution timeout")
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Command binary not found: {parsed_args[0]}")
    except Exception:
        logger.error("Unexpected execution error", exc_info=True)
        raise HTTPException(status_code=500, detail="Command execution failed")


@app.get("/api/tools")
@limiter.limit(get_rate_limit("tools_list"))
async def list_tools_endpoint(request: Request, response: Response):
    """List available allowlisted security tools"""
    return list_all_tools()


@app.get("/api/tool/{tool_name}")
@limiter.limit(get_rate_limit("tools_info"))
async def get_tool_info_endpoint(request: Request, response: Response, tool_name: str):
    """Get information about a specific tool"""
    info = get_tool_info(tool_name)
    if not info:
        raise HTTPException(status_code=404, detail="Tool not found")
    return info


# ── NET REAPER API Endpoints (Authenticated / Admin-Protected) ───────────────
@app.get("/net-reaper/health", response_model=NetReaperHealth)
@limiter.limit(get_rate_limit("net_reaper_read"))
async def net_reaper_health(
    request: Request,
    response: Response,
    current_user: UserInDB = Depends(get_current_active_user),
):
    """Get NET REAPER health status - REQUIRES AUTHENTICATION"""
    return net_reaper.get_health()


@app.get("/net-reaper/profile")
@limiter.limit(get_rate_limit("net_reaper_read"))
async def net_reaper_profile(
    request: Request,
    response: Response,
    current_user: UserInDB = Depends(get_current_active_user),
):
    """Get current NET REAPER profile info - REQUIRES AUTHENTICATION"""
    return net_reaper.get_profile_info()


@app.post("/net-reaper/api/profile")
@limiter.limit(get_rate_limit("net_reaper_write"))
async def net_reaper_switch_profile(
    request: Request,
    response: Response,
    profile_data: NetReaperProfileRequest,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Switch NET REAPER response profile - REQUIRES ADMIN/OWNER"""
    success, message = net_reaper.switch_profile(
        profile_data.profile, actor=current_admin.username
    )
    emit_audit_event(
        "net_reaper.profile.switch",
        current_admin.username,
        request,
        outcome="success" if success else "denied",
        details={"profile": profile_data.profile.value},
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=message)
    return {"success": True, "profile": profile_data.profile.value, "message": message}


@app.post("/net-reaper/api/block")
@limiter.limit(get_rate_limit("net_reaper_write"))
async def net_reaper_block_ip(
    request: Request,
    response: Response,
    block_data: NetReaperBlockRequest,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Block an IP address - REQUIRES ADMIN/OWNER"""
    success, message = net_reaper.block_ip(
        block_data.ip, block_data.reason, actor=current_admin.username
    )
    emit_audit_event(
        "net_reaper.ip.block",
        current_admin.username,
        request,
        outcome="success" if success else "failed",
        details={"ip": block_data.ip},
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return {"success": True, "message": message}


@app.post("/net-reaper/api/unblock")
@limiter.limit(get_rate_limit("net_reaper_write"))
async def net_reaper_unblock_ip(
    request: Request,
    response: Response,
    unblock_data: NetReaperIpRequest,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Unblock an IP address - REQUIRES ADMIN/OWNER"""
    success, message = net_reaper.unblock_ip(
        unblock_data.ip, actor=current_admin.username
    )
    emit_audit_event(
        "net_reaper.ip.unblock",
        current_admin.username,
        request,
        outcome="success" if success else "failed",
        details={"ip": unblock_data.ip},
    )
    if not success:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)
    return {"success": True, "message": message}


@app.post("/net-reaper/api/scan")
@limiter.limit(get_rate_limit("net_reaper_write"))
async def net_reaper_scan_ip(
    request: Request,
    response: Response,
    scan_data: NetReaperIpRequest,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Perform authorized reconnaissance scan - REQUIRES ADMIN/OWNER"""
    success, scan_result, message = net_reaper.scan_ip(
        scan_data.ip, actor=current_admin.username
    )
    emit_audit_event(
        "net_reaper.scan",
        current_admin.username,
        request,
        outcome="success" if success else "failed",
        details={"ip": scan_data.ip},
    )
    if success and scan_result:
        return {
            "success": True,
            "scan": {
                "ip": scan_result.ip,
                "open_ports": scan_result.open_ports,
                "services": scan_result.services,
                "timestamp": scan_result.timestamp,
            },
        }
    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=message)


@app.get("/net-reaper/blocked")
@limiter.limit(get_rate_limit("net_reaper_read"))
async def net_reaper_blocked_ips(
    request: Request,
    response: Response,
    current_user: UserInDB = Depends(get_current_active_user),
):
    """Get list of blocked IPs - REQUIRES AUTHENTICATION"""
    blocked = net_reaper.get_blocked_ips()
    return {
        "success": True,
        "blocked_ips": [
            {
                "ip": b.ip,
                "reason": b.reason,
                "timestamp": b.timestamp,
                "blocked_by": b.blocked_by,
            }
            for b in blocked
        ],
        "count": len(blocked),
    }


@app.post("/net-reaper/api/threat")
@limiter.limit(get_rate_limit("net_reaper_write"))
async def net_reaper_process_threat(
    request: Request,
    response: Response,
    threat_data: NetReaperThreatRequest,
    current_admin: UserInDB = Depends(get_current_admin_user),
):
    """Process a threat event - REQUIRES ADMIN/OWNER"""
    event = net_reaper.process_threat(
        threat_data.model_dump(), actor=current_admin.username
    )
    emit_audit_event(
        "net_reaper.threat.process",
        current_admin.username,
        request,
        outcome="success" if event.success else "failed",
        details={"threat_type": event.threat_type, "risk_level": event.risk_level},
    )
    return {
        "success": event.success,
        "event": {
            "timestamp": event.timestamp,
            "risk_level": event.risk_level,
            "threat_type": event.threat_type,
            "action_taken": event.action_taken,
            "profile": event.profile,
        },
    }


if __name__ == "__main__":
    import uvicorn

    host = os.getenv("API_HOST", "127.0.0.1")
    port = int(os.getenv("API_PORT", "8000"))
    uvicorn.run(app, host=host, port=port)
