"""
Authentication and authorization module for KaliGPT
Implements JWT-based authentication, persistent SQLite identity storage,
hashed API keys, and scoped, expiring server-side authorization grants.
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List, Literal, Union
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import sqlite3
import threading
import time

import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError
from fastapi import Depends, HTTPException, Request, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field, field_validator
import requests

logger = logging.getLogger(__name__)

_PLACEHOLDER_SECRET = "your-secret-key-here-change-this-in-production"


def _load_secret_key() -> str:
    """Use a configured SECRET_KEY when valid; fail closed in production."""
    configured = os.getenv("SECRET_KEY", "").strip()
    if len(configured) >= 32 and configured != _PLACEHOLDER_SECRET:
        return configured

    is_production = os.getenv("ENVIRONMENT", "development").strip().lower() == "production"
    if is_production:
        raise RuntimeError(
            "SECRET_KEY must be set to a cryptographically strong value (>= 32 chars) in production."
        )

    if configured:
        logger.warning(
            "Ignoring SECRET_KEY: it must be at least 32 characters and not the example placeholder"
        )
    return secrets.token_urlsafe(32)


# Security configuration
SECRET_KEY = _load_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
REFRESH_TOKEN_EXPIRE_DAYS = int(os.getenv("REFRESH_TOKEN_EXPIRE_DAYS", "7"))

# Owner access configuration (passwordless, verified through GitHub App user authorization)
OWNER_ROLE = "owner"
DEFAULT_OWNER_GITHUB_USERNAME = "sashasmith-syber"
DEFAULT_OWNER_REPO = "sashasmith-syber/kali-gpt"
ADMIN_ROLES = {"admin", OWNER_ROLE}
GITHUB_DEVICE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"
GITHUB_API_VERSION = "2022-11-28"
GITHUB_HTTP_TIMEOUT_SECONDS = 15
GITHUB_LOGIN_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}")
GITHUB_REPO_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")


def get_github_client_id() -> str:
    return os.getenv("GITHUB_APP_CLIENT_ID", "").strip()


def get_owner_github_username() -> str:
    return (
        os.getenv("GITHUB_OWNER_USERNAME", DEFAULT_OWNER_GITHUB_USERNAME).strip()
        or DEFAULT_OWNER_GITHUB_USERNAME
    )


def get_owner_repo() -> str:
    return os.getenv("GITHUB_OWNER_REPO", DEFAULT_OWNER_REPO).strip() or DEFAULT_OWNER_REPO


def get_github_web_base_url() -> str:
    return os.getenv("GITHUB_WEB_BASE_URL", "https://github.com").rstrip("/")


def get_github_api_base_url() -> str:
    return os.getenv("GITHUB_API_BASE_URL", "https://api.github.com").rstrip("/")


# HTTP Bearer token scheme
security = HTTPBearer()


# Models
class User(BaseModel):
    """User model"""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    full_name: Optional[str] = None
    disabled: bool = False
    role: str = "user"  # user, admin, owner
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("username")
    @classmethod
    def username_alphanumeric(cls, v: str) -> str:
        if not v.replace("_", "").replace("-", "").isalnum():
            raise ValueError("Username must be alphanumeric (with _ or - allowed)")
        return v


class UserInDB(User):
    """User model with optional hashed password (owner accounts have no password)"""
    hashed_password: Optional[str] = None
    auth_provider: str = "password"


class UserCreate(BaseModel):
    """User registration model"""
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    full_name: Optional[str] = None

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters")
        if not any(c.isupper() for c in v):
            raise ValueError("Password must contain at least one uppercase letter")
        if not any(c.islower() for c in v):
            raise ValueError("Password must contain at least one lowercase letter")
        if not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one digit")
        return v


class UserLogin(BaseModel):
    """User login model"""
    username: str
    password: str


class Token(BaseModel):
    """Token response model"""
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    username: str
    role: str


class GitHubDeviceStartResponse(BaseModel):
    """Device-flow challenge for passwordless owner authorization"""
    flow_id: str
    user_code: str
    verification_uri: str
    expires_in: int
    interval: int
    owner_username: str
    owner_repo: str


class GitHubDevicePollRequest(BaseModel):
    flow_id: str = Field(..., min_length=16, max_length=200)


class GitHubDevicePending(BaseModel):
    status: Literal["pending"] = "pending"
    interval: int
    detail: str = "Waiting for GitHub authorization"


class GitHubDeviceComplete(Token):
    status: Literal["complete"] = "complete"


GitHubDevicePollResponse = Union[GitHubDevicePending, GitHubDeviceComplete]


class TokenData(BaseModel):
    """Token payload data"""
    username: Optional[str] = None
    role: Optional[str] = None
    exp: Optional[datetime] = None


class APIKey(BaseModel):
    """API Key metadata model (raw key is only returned once upon creation)"""
    key_id: str
    key: Optional[str] = None
    name: str
    user: str
    created_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True


class AuthorizationGrantCreate(BaseModel):
    """Request model for creating a scoped, expiring execution authorization grant"""
    username: str = Field(..., min_length=3, max_length=50)
    target: str = Field(..., min_length=1, max_length=253)
    scope: str = Field(..., min_length=1, max_length=200)
    allowed_tools: List[str] = Field(default_factory=lambda: ["nmap"])
    expires_in_minutes: int = Field(default=60, ge=1, le=1440)


class AuthorizationGrant(BaseModel):
    """Server-side verified authorization grant for security tool execution"""
    grant_id: str
    username: str
    target: str
    scope: str
    allowed_tools: List[str]
    granted_by: str
    created_at: datetime
    expires_at: datetime
    revoked: bool = False


def _default_db_path() -> str:
    explicit = os.getenv("KALIGPT_DB_PATH", "").strip()
    if explicit:
        return explicit
    data_dir = os.getenv("KALIGPT_DATA_DIR", "").strip()
    if data_dir:
        os.makedirs(data_dir, exist_ok=True)
        return os.path.join(data_dir, "kaligpt.db")
    base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
    os.makedirs(base_dir, exist_ok=True)
    return os.path.join(base_dir, "kaligpt.db")


class IdentityStore:
    """Thread-safe SQLite store for users, hashed API keys, and authorization grants."""

    def __init__(self, db_path: Optional[str] = None):
        self._db_path = db_path or _default_db_path()
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self._db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    username TEXT PRIMARY KEY,
                    email TEXT UNIQUE NOT NULL,
                    full_name TEXT,
                    hashed_password TEXT,
                    role TEXT NOT NULL DEFAULT 'user',
                    auth_provider TEXT NOT NULL DEFAULT 'password',
                    disabled INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS api_keys (
                    key_id TEXT PRIMARY KEY,
                    key_hash TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    username TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS authorization_grants (
                    grant_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    target TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    allowed_tools_json TEXT NOT NULL,
                    granted_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked INTEGER NOT NULL DEFAULT 0
                );
                """
            )
            self._conn.commit()

    def upsert_user(self, user: UserInDB) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO users (
                    username, email, full_name, hashed_password, role,
                    auth_provider, disabled, created_at, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    email=excluded.email,
                    full_name=excluded.full_name,
                    hashed_password=excluded.hashed_password,
                    role=excluded.role,
                    auth_provider=excluded.auth_provider,
                    disabled=excluded.disabled,
                    metadata_json=excluded.metadata_json
                """,
                (
                    user.username,
                    str(user.email),
                    user.full_name,
                    user.hashed_password,
                    user.role,
                    user.auth_provider,
                    int(user.disabled),
                    user.created_at.isoformat(),
                    json.dumps(user.metadata),
                ),
            )
            self._conn.commit()

    def get_user(self, username: str) -> Optional[UserInDB]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
        if not row:
            return None
        return UserInDB(
            username=row["username"],
            email=row["email"],
            full_name=row["full_name"],
            hashed_password=row["hashed_password"],
            role=row["role"],
            auth_provider=row["auth_provider"],
            disabled=bool(row["disabled"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            metadata=json.loads(row["metadata_json"] or "{}"),
        )

    def email_exists(self, email: str) -> bool:
        with self._lock:
            row = self._conn.execute(
                "SELECT 1 FROM users WHERE lower(email) = lower(?)", (email,)
            ).fetchone()
        return row is not None

    def insert_api_key(
        self,
        key_id: str,
        key_hash: str,
        name: str,
        username: str,
        created_at: datetime,
        expires_at: Optional[datetime],
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO api_keys (key_id, key_hash, name, username, created_at, expires_at, is_active)
                VALUES (?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    key_id,
                    key_hash,
                    name,
                    username,
                    created_at.isoformat(),
                    expires_at.isoformat() if expires_at else None,
                ),
            )
            self._conn.commit()

    def get_api_key_by_hash(self, key_hash: str) -> Optional[APIKey]:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM api_keys WHERE key_hash = ?", (key_hash,)
            ).fetchone()
        if not row:
            return None
        return APIKey(
            key_id=row["key_id"],
            key=None,
            name=row["name"],
            user=row["username"],
            created_at=datetime.fromisoformat(row["created_at"]),
            expires_at=datetime.fromisoformat(row["expires_at"]) if row["expires_at"] else None,
            is_active=bool(row["is_active"]),
        )

    def revoke_api_key_by_hash(self, key_hash: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE api_keys SET is_active = 0 WHERE key_hash = ? AND is_active = 1",
                (key_hash,),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def insert_grant(self, grant: AuthorizationGrant) -> None:
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO authorization_grants (
                    grant_id, username, target, scope, allowed_tools_json,
                    granted_by, created_at, expires_at, revoked
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    grant.grant_id,
                    grant.username,
                    grant.target,
                    grant.scope,
                    json.dumps(grant.allowed_tools),
                    grant.granted_by,
                    grant.created_at.isoformat(),
                    grant.expires_at.isoformat(),
                    int(grant.revoked),
                ),
            )
            self._conn.commit()

    def list_grants(self, username: Optional[str] = None) -> List[AuthorizationGrant]:
        with self._lock:
            if username:
                rows = self._conn.execute(
                    "SELECT * FROM authorization_grants WHERE username = ? ORDER BY created_at DESC",
                    (username,),
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM authorization_grants ORDER BY created_at DESC"
                ).fetchall()
        return [
            AuthorizationGrant(
                grant_id=row["grant_id"],
                username=row["username"],
                target=row["target"],
                scope=row["scope"],
                allowed_tools=json.loads(row["allowed_tools_json"]),
                granted_by=row["granted_by"],
                created_at=datetime.fromisoformat(row["created_at"]),
                expires_at=datetime.fromisoformat(row["expires_at"]),
                revoked=bool(row["revoked"]),
            )
            for row in rows
        ]

    def revoke_grant(self, grant_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "UPDATE authorization_grants SET revoked = 1 WHERE grant_id = ? AND revoked = 0",
                (grant_id,),
            )
            self._conn.commit()
            return cur.rowcount > 0


identity_store = IdentityStore()


def configure_identity_store(db_path: str) -> IdentityStore:
    """Reconfigure the module-level identity store (e.g. for isolated tests)."""
    global identity_store
    identity_store = IdentityStore(db_path=db_path)
    return identity_store


class PasswordHasher:
    """Password hashing utilities using bcrypt directly"""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash a password with bcrypt"""
        pw_bytes = password.encode("utf-8")[:72]
        return bcrypt.hashpw(pw_bytes, bcrypt.gensalt()).decode("utf-8")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify a password against its bcrypt hash"""
        try:
            pw_bytes = plain_password.encode("utf-8")[:72]
            return bcrypt.checkpw(pw_bytes, hashed_password.encode("utf-8"))
        except ValueError:
            return False


class TokenManager:
    """JWT token management using PyJWT"""

    @staticmethod
    def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
        """Create JWT access token"""
        to_encode = data.copy()

        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)

        to_encode.update({"exp": expire, "type": "access"})
        return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    @staticmethod
    def create_refresh_token(data: dict) -> str:
        """Create JWT refresh token"""
        to_encode = data.copy()
        expire = datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
        to_encode.update({"exp": expire, "type": "refresh"})
        return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

    @staticmethod
    def verify_token(token: str, token_type: str = "access") -> Optional[TokenData]:
        """Verify and decode JWT token"""
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])

            if payload.get("type") != token_type:
                return None

            username: Optional[str] = payload.get("sub")
            role: Optional[str] = payload.get("role")
            exp_ts = payload.get("exp")
            exp: Optional[datetime] = (
                datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None
            )

            if username is None:
                return None

            return TokenData(username=username, role=role, exp=exp)

        except InvalidTokenError:
            logger.warning("JWT token verification failed")
            return None


class AuthService:
    """Authentication service backed by persistent SQLite storage"""

    @staticmethod
    def get_user(username: str) -> Optional[UserInDB]:
        """Get user from database"""
        return identity_store.get_user(username)

    @staticmethod
    def authenticate_user(username: str, password: str) -> Optional[UserInDB]:
        """Authenticate user with username and password (owner accounts are GitHub-only)"""
        user = AuthService.get_user(username)
        if not user or not user.hashed_password or user.role == OWNER_ROLE:
            return None
        if not PasswordHasher.verify_password(password, user.hashed_password):
            return None
        return user

    @staticmethod
    def create_user(user_data: UserCreate, role: str = "user") -> UserInDB:
        """Create new user"""
        if identity_store.get_user(user_data.username) is not None:
            raise ValueError("Username already exists")

        if user_data.username.casefold() == get_owner_github_username().casefold():
            raise ValueError("Username is reserved for GitHub-backed owner access")

        if identity_store.email_exists(str(user_data.email)):
            raise ValueError("Email already exists")

        hashed_password = PasswordHasher.hash_password(user_data.password)
        user = UserInDB(
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            hashed_password=hashed_password,
            role=role,
            disabled=False,
        )

        identity_store.upsert_user(user)
        logger.info("User created: %s", user.username)
        return user

    @staticmethod
    def create_tokens(user: UserInDB) -> Token:
        """Create access and refresh tokens for user"""
        access_token = TokenManager.create_access_token(
            data={"sub": user.username, "role": user.role}
        )
        refresh_token = TokenManager.create_refresh_token(
            data={"sub": user.username, "role": user.role}
        )

        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            username=user.username,
            role=user.role,
        )

    @staticmethod
    def provision_owner_from_github(
        github_login: str,
        github_user_id: int,
        github_email: Optional[str] = None,
    ) -> UserInDB:
        """Create or refresh the owner account after GitHub App authorization succeeded."""
        metadata = {
            "github_login": github_login,
            "github_user_id": github_user_id,
            "auth_provider": "github_app",
        }
        existing = identity_store.get_user(github_login)
        if existing:
            existing.role = OWNER_ROLE
            existing.disabled = False
            existing.hashed_password = None
            existing.auth_provider = "github_app"
            existing.metadata = {**existing.metadata, **metadata}
            identity_store.upsert_user(existing)
            return existing

        owner = UserInDB(
            username=github_login,
            email=github_email or f"{github_login}@users.noreply.github.com",
            full_name=github_login,
            hashed_password=None,
            role=OWNER_ROLE,
            auth_provider="github_app",
            disabled=False,
            metadata=metadata,
        )
        identity_store.upsert_user(owner)
        return owner


class APIKeyService:
    """API Key management service storing only SHA-256 digests at rest"""

    @staticmethod
    def _hash_key(raw_key: str) -> str:
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    @staticmethod
    def generate_api_key() -> str:
        """Generate a secure API key"""
        return f"kgpt_{secrets.token_urlsafe(32)}"

    @staticmethod
    def create_api_key(user: str, name: str, expires_days: Optional[int] = None) -> APIKey:
        """Create new API key for user; raw key is returned once and never stored."""
        raw_key = APIKeyService.generate_api_key()
        key_id = f"key_{secrets.token_hex(8)}"
        now = datetime.now(timezone.utc)
        expires_at = now + timedelta(days=expires_days) if expires_days else None

        identity_store.insert_api_key(
            key_id=key_id,
            key_hash=APIKeyService._hash_key(raw_key),
            name=name,
            username=user,
            created_at=now,
            expires_at=expires_at,
        )
        logger.info("API key %s created for user: %s", key_id, user)
        return APIKey(
            key_id=key_id,
            key=raw_key,
            name=name,
            user=user,
            created_at=now,
            expires_at=expires_at,
            is_active=True,
        )

    @staticmethod
    def verify_api_key(raw_key: str) -> Optional[APIKey]:
        """Verify API key by comparing SHA-256 digest"""
        api_key = identity_store.get_api_key_by_hash(APIKeyService._hash_key(raw_key))
        if not api_key or not api_key.is_active:
            return None
        if api_key.expires_at and datetime.now(timezone.utc) > api_key.expires_at:
            return None
        return api_key

    @staticmethod
    def revoke_api_key(raw_key: str) -> bool:
        """Revoke API key without logging any key material"""
        revoked = identity_store.revoke_api_key_by_hash(APIKeyService._hash_key(raw_key))
        if revoked:
            logger.info("API key revoked")
        return revoked


def _target_matches_grant(requested_target: str, granted_target: str) -> bool:
    """Return True if requested_target is equal to or contained within granted_target."""
    req = requested_target.strip().lower()
    grant = granted_target.strip().lower()
    if req == grant:
        return True
    try:
        grant_net = ipaddress.ip_network(grant, strict=False)
        try:
            req_ip = ipaddress.ip_address(req)
            return req_ip in grant_net
        except ValueError:
            req_net = ipaddress.ip_network(req, strict=False)
            return req_net.version == grant_net.version and req_net.subnet_of(grant_net)
    except ValueError:
        return False


class AuthorizationGrantService:
    """Server-side scoped, expiring authorization grants for command execution."""

    @staticmethod
    def create_grant(
        req: AuthorizationGrantCreate, granted_by: str
    ) -> AuthorizationGrant:
        now = datetime.now(timezone.utc)
        grant = AuthorizationGrant(
            grant_id=f"auth_{secrets.token_hex(12)}",
            username=req.username,
            target=req.target.strip(),
            scope=req.scope.strip(),
            allowed_tools=[t.strip().lower() for t in req.allowed_tools if t.strip()],
            granted_by=granted_by,
            created_at=now,
            expires_at=now + timedelta(minutes=req.expires_in_minutes),
            revoked=False,
        )
        identity_store.insert_grant(grant)
        logger.info(
            "Authorization grant %s created by %s for user=%s target=%s expires=%s",
            grant.grant_id,
            granted_by,
            grant.username,
            grant.target,
            grant.expires_at.isoformat(),
        )
        return grant

    @staticmethod
    def verify_grant(
        username: str, target: str, tool: str
    ) -> Optional[AuthorizationGrant]:
        now = datetime.now(timezone.utc)
        tool_norm = tool.strip().lower()
        for grant in identity_store.list_grants(username=username):
            if grant.revoked or grant.expires_at <= now:
                continue
            if not _target_matches_grant(target, grant.target):
                continue
            if "*" in grant.allowed_tools or tool_norm in grant.allowed_tools:
                return grant
        return None

    @staticmethod
    def list_grants(username: Optional[str] = None) -> List[AuthorizationGrant]:
        return identity_store.list_grants(username=username)

    @staticmethod
    def revoke_grant(grant_id: str) -> bool:
        revoked = identity_store.revoke_grant(grant_id)
        if revoked:
            logger.info("Authorization grant revoked: %s", grant_id)
        return revoked


class GitHubOwnerAuthError(Exception):
    """Failure while completing passwordless owner authorization."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _PendingDeviceFlowStore:
    """Server-side store for in-flight GitHub device flows."""

    def __init__(self, max_entries: int = 100):
        self._flows: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._max_entries = max_entries

    def _prune(self, now: float) -> None:
        expired = [key for key, flow in self._flows.items() if flow["expires_at"] <= now]
        for key in expired:
            self._flows.pop(key, None)

    def create(self, device_code: str, interval: int, expires_in: int) -> str:
        now = time.time()
        interval = max(5, interval)
        flow_id = secrets.token_urlsafe(24)
        with self._lock:
            self._prune(now)
            while len(self._flows) >= self._max_entries:
                oldest = min(self._flows, key=lambda key: self._flows[key]["expires_at"])
                self._flows.pop(oldest, None)
            self._flows[flow_id] = {
                "device_code": device_code,
                "interval": interval,
                "expires_at": now + expires_in,
                "next_poll_at": now + interval,
            }
        return flow_id

    def get(self, flow_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            flow = self._flows.get(flow_id)
            if flow and flow["expires_at"] <= time.time():
                self._flows.pop(flow_id, None)
                return None
            return flow

    def drop(self, flow_id: str) -> None:
        with self._lock:
            self._flows.pop(flow_id, None)


device_flows = _PendingDeviceFlowStore()


class GitHubOwnerAuth:
    """Passwordless owner/admin authorization backed by GitHub App user authorization."""

    @staticmethod
    def _post_form(url: str, data: Dict[str, str]) -> Dict[str, Any]:
        try:
            response = requests.post(
                url,
                data=data,
                headers={"Accept": "application/json"},
                timeout=GITHUB_HTTP_TIMEOUT_SECONDS,
            )
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.error("GitHub device flow request failed: %s", type(exc).__name__)
            raise GitHubOwnerAuthError("Could not reach GitHub to complete authorization.", 502)
        if not isinstance(payload, dict):
            raise GitHubOwnerAuthError("GitHub returned an unexpected authorization response.", 502)
        return payload

    @staticmethod
    def _github_get(token: str, path: str) -> requests.Response:
        return requests.get(
            f"{get_github_api_base_url()}{path}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": GITHUB_API_VERSION,
                "User-Agent": "KaliGPT-OwnerAuth",
            },
            timeout=GITHUB_HTTP_TIMEOUT_SECONDS,
        )

    @staticmethod
    def start() -> GitHubDeviceStartResponse:
        client_id = get_github_client_id()
        if not client_id:
            raise GitHubOwnerAuthError(
                "Owner GitHub sign-in is not configured on the backend. "
                "Set GITHUB_APP_CLIENT_ID to the Client ID of a GitHub App with Device Flow enabled.",
                503,
            )

        payload = GitHubOwnerAuth._post_form(
            f"{get_github_web_base_url()}/login/device/code",
            {"client_id": client_id},
        )
        if not payload.get("device_code") or not payload.get("user_code"):
            logger.error(
                "GitHub device code start rejected: %s",
                payload.get("error_description") or payload.get("error") or "missing fields",
            )
            raise GitHubOwnerAuthError(
                "GitHub rejected the device authorization request. Verify GITHUB_APP_CLIENT_ID "
                "and that Device Flow is enabled on the GitHub App.",
                502,
            )

        interval = int(payload.get("interval") or 5)
        expires_in = int(payload.get("expires_in") or 900)
        flow_id = device_flows.create(payload["device_code"], interval, expires_in)

        verification_uri = str(payload.get("verification_uri") or "https://github.com/login/device")
        if not verification_uri.startswith("https://"):
            verification_uri = "https://github.com/login/device"

        return GitHubDeviceStartResponse(
            flow_id=flow_id,
            user_code=str(payload["user_code"]),
            verification_uri=verification_uri,
            expires_in=expires_in,
            interval=max(5, interval),
            owner_username=get_owner_github_username(),
            owner_repo=get_owner_repo(),
        )

    @staticmethod
    def poll(flow_id: str) -> GitHubDevicePollResponse:
        client_id = get_github_client_id()
        if not client_id:
            raise GitHubOwnerAuthError(
                "Owner GitHub sign-in is not configured on the backend. Set GITHUB_APP_CLIENT_ID.",
                503,
            )

        flow = device_flows.get(flow_id)
        if flow is None:
            raise GitHubOwnerAuthError(
                "This GitHub authorization request expired or was already used. Start a new sign-in.",
                410,
            )

        now = time.time()
        if now < flow["next_poll_at"]:
            return GitHubDevicePending(
                interval=flow["interval"],
                detail="Waiting for GitHub authorization",
            )

        payload = GitHubOwnerAuth._post_form(
            f"{get_github_web_base_url()}/login/oauth/access_token",
            {
                "client_id": client_id,
                "device_code": flow["device_code"],
                "grant_type": GITHUB_DEVICE_GRANT_TYPE,
            },
        )
        error = payload.get("error")
        if error == "authorization_pending":
            flow["next_poll_at"] = now + flow["interval"]
            return GitHubDevicePending(interval=flow["interval"])
        if error == "slow_down":
            flow["interval"] = int(payload.get("interval") or flow["interval"] + 5)
            flow["next_poll_at"] = now + flow["interval"]
            return GitHubDevicePending(interval=flow["interval"])
        if error in {"expired_token", "access_denied"}:
            device_flows.drop(flow_id)
            logger.warning("Owner GitHub authorization ended with %s", error)
            if error == "access_denied":
                raise GitHubOwnerAuthError("GitHub authorization was denied.", 403)
            raise GitHubOwnerAuthError(
                "The GitHub authorization request expired. Start a new sign-in.",
                410,
            )

        access_token = payload.get("access_token")
        if error or not access_token:
            device_flows.drop(flow_id)
            logger.error(
                "GitHub device token exchange failed: %s",
                payload.get("error_description") or error or "no access token",
            )
            raise GitHubOwnerAuthError(
                "GitHub did not issue an authorization token. Check the GitHub App configuration and try again.",
                502,
            )

        device_flows.drop(flow_id)

        try:
            identity_response = GitHubOwnerAuth._github_get(access_token, "/user")
            if identity_response.status_code != 200:
                raise GitHubOwnerAuthError("Could not verify your GitHub identity. Try again.", 502)
            identity = identity_response.json()
            github_login = str(identity.get("login") or "").strip()
            github_user_id = identity.get("id")
            github_email = identity.get("email") if isinstance(identity.get("email"), str) else None
            if (
                not GITHUB_LOGIN_PATTERN.fullmatch(github_login)
                or not isinstance(github_user_id, int)
            ):
                raise GitHubOwnerAuthError("Could not verify your GitHub identity. Try again.", 502)

            owner_login = get_owner_github_username()
            if github_login.casefold() != owner_login.casefold():
                logger.warning("Rejected owner sign-in from non-owner GitHub account @%s", github_login)
                raise GitHubOwnerAuthError(
                    f"@{github_login} is not authorized for owner access. "
                    f"Only @{owner_login} can sign in as owner.",
                    403,
                )

            owner_repo = get_owner_repo()
            if not GITHUB_REPO_PATTERN.fullmatch(owner_repo):
                raise GitHubOwnerAuthError(
                    "Owner repository configuration is invalid. Check GITHUB_OWNER_REPO on the backend.",
                    503,
                )
            repo_response = GitHubOwnerAuth._github_get(access_token, f"/repos/{owner_repo}")
            if repo_response.status_code != 200:
                logger.warning(
                    "Owner GitHub account @%s lacks access to %s (HTTP %s)",
                    github_login,
                    owner_repo,
                    repo_response.status_code,
                )
                raise GitHubOwnerAuthError(
                    f"Your GitHub App authorization does not grant access to {owner_repo}. "
                    "Install the GitHub App on that repository and try again.",
                    403,
                )
        except GitHubOwnerAuthError:
            raise
        except (requests.RequestException, ValueError) as exc:
            logger.error("GitHub owner verification failed: %s", type(exc).__name__)
            raise GitHubOwnerAuthError("Could not verify owner access with GitHub. Try again.", 502)

        owner = AuthService.provision_owner_from_github(github_login, github_user_id, github_email)
        tokens = AuthService.create_tokens(owner)
        logger.info("Owner session issued via GitHub App authorization for @%s", github_login)
        return GitHubDeviceComplete(
            status="complete",
            access_token=tokens.access_token,
            refresh_token=tokens.refresh_token,
            expires_in=tokens.expires_in,
            username=owner.username,
            role=owner.role,
        )


# Dependency functions
async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> UserInDB:
    """Get current authenticated user from JWT token and attach to request.state."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token = credentials.credentials
    token_data = TokenManager.verify_token(token, token_type="access")

    if token_data is None or token_data.username is None:
        raise credentials_exception

    user = AuthService.get_user(username=token_data.username)
    if user is None:
        raise credentials_exception

    if user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")

    request.state.user = user
    return user


async def get_current_active_user(
    current_user: UserInDB = Depends(get_current_user),
) -> UserInDB:
    """Get current active user"""
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def get_current_admin_user(
    current_user: UserInDB = Depends(get_current_user),
) -> UserInDB:
    """Get current user with admin or owner role"""
    if current_user.role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )
    return current_user


async def verify_api_key_header(x_api_key: Optional[str] = Header(None)) -> Optional[str]:
    """Verify API key from header"""
    if not x_api_key:
        return None

    api_key = APIKeyService.verify_api_key(x_api_key)
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired API key",
        )

    return api_key.user


def init_default_admin() -> bool:
    """
    Secure, fail-closed admin bootstrap.
    Never logs or prints plaintext credentials.

    Provisions the 'admin' account only when explicitly configured via:
      - ADMIN_BOOTSTRAP_PASSWORD_HASH (bcrypt hash), or
      - ADMIN_BOOTSTRAP_PASSWORD (>= 12 chars, mixed complexity).
    Otherwise leaves password admin unprovisioned (owner GitHub App auth remains available).
    """
    if identity_store.get_user("admin") is not None:
        return False

    pw_hash = os.getenv("ADMIN_BOOTSTRAP_PASSWORD_HASH", "").strip()
    if pw_hash:
        if not pw_hash.startswith(("$2a$", "$2b$", "$2y$")) or len(pw_hash) < 50:
            logger.error("Ignoring invalid ADMIN_BOOTSTRAP_PASSWORD_HASH format")
            return False
        hashed_password = pw_hash
    else:
        raw_pw = os.getenv("ADMIN_BOOTSTRAP_PASSWORD", "").strip()
        if not raw_pw:
            logger.info(
                "No bootstrap admin credentials configured; use GitHub Owner Auth "
                "or set ADMIN_BOOTSTRAP_PASSWORD_HASH to provision an admin user."
            )
            return False
        if (
            len(raw_pw) < 12
            or not any(c.isupper() for c in raw_pw)
            or not any(c.islower() for c in raw_pw)
            or not any(c.isdigit() for c in raw_pw)
        ):
            logger.error(
                "Ignoring ADMIN_BOOTSTRAP_PASSWORD: must be >= 12 chars with upper, lower, and digit"
            )
            return False
        hashed_password = PasswordHasher.hash_password(raw_pw)

    admin_user = UserInDB(
        username="admin",
        email=os.getenv("ADMIN_BOOTSTRAP_EMAIL", "admin@kaligpt.dev"),
        full_name="Administrator",
        hashed_password=hashed_password,
        role="admin",
        disabled=False,
        metadata={"bootstrap_source": "env"},
    )
    identity_store.upsert_user(admin_user)
    logger.info("Bootstrap admin user provisioned from environment configuration")
    return True
