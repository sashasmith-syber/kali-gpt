"""
Authentication and authorization module for KaliGPT
Implements JWT-based authentication with secure password hashing
"""

from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, Literal, Union
import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError
from fastapi import Depends, HTTPException, status, Header
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field, field_validator
import os
import re
import secrets
import threading
import time
import logging
import requests

logger = logging.getLogger(__name__)

_PLACEHOLDER_SECRET = "your-secret-key-here-change-this-in-production"


def _load_secret_key() -> str:
    """Use a configured SECRET_KEY when it is real, otherwise an ephemeral per-process key."""
    configured = os.getenv("SECRET_KEY", "").strip()
    if len(configured) >= 32 and configured != _PLACEHOLDER_SECRET:
        return configured
    if configured:
        logger.warning(
            "Ignoring SECRET_KEY: it must be at least 32 characters and not the example placeholder"
        )
    return secrets.token_urlsafe(32)


# Security configuration
SECRET_KEY = _load_secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60
REFRESH_TOKEN_EXPIRE_DAYS = 7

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
    role: str = "user"  # user, admin
    created_at: datetime = Field(default_factory=datetime.now)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator('username')
    @classmethod
    def username_alphanumeric(cls, v: str) -> str:
        if not v.replace('_', '').replace('-', '').isalnum():
            raise ValueError('Username must be alphanumeric (with _ or - allowed)')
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

    @field_validator('password')
    @classmethod
    def password_strength(cls, v: str) -> str:
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        if not any(c.isupper() for c in v):
            raise ValueError('Password must contain at least one uppercase letter')
        if not any(c.islower() for c in v):
            raise ValueError('Password must contain at least one lowercase letter')
        if not any(c.isdigit() for c in v):
            raise ValueError('Password must contain at least one digit')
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
    """API Key model"""
    key: str
    name: str
    user: str
    created_at: datetime
    expires_at: Optional[datetime] = None
    is_active: bool = True


# In-memory storage (replace with database in production)
users_db: Dict[str, UserInDB] = {}
api_keys_db: Dict[str, APIKey] = {}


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

            # Check token type
            if payload.get("type") != token_type:
                return None

            username: Optional[str] = payload.get("sub")
            role: Optional[str] = payload.get("role")
            exp_ts = payload.get("exp")
            exp: Optional[datetime] = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else None

            if username is None:
                return None

            return TokenData(username=username, role=role, exp=exp)

        except InvalidTokenError as e:
            logger.error(f"Token verification failed: {str(e)}")
            return None


class AuthService:
    """Authentication service"""
    
    @staticmethod
    def get_user(username: str) -> Optional[UserInDB]:
        """Get user from database"""
        return users_db.get(username)
    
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
    def create_user(user_data: UserCreate) -> UserInDB:
        """Create new user"""
        # Check if user already exists
        if user_data.username in users_db:
            raise ValueError("Username already exists")

        # The owner username is reserved for GitHub-verified owner access
        if user_data.username.casefold() == get_owner_github_username().casefold():
            raise ValueError("Username is reserved for GitHub-backed owner access")
        
        # Check if email already exists
        for user in users_db.values():
            if user.email == user_data.email:
                raise ValueError("Email already exists")
        
        # Create user
        hashed_password = PasswordHasher.hash_password(user_data.password)
        user = UserInDB(
            username=user_data.username,
            email=user_data.email,
            full_name=user_data.full_name,
            hashed_password=hashed_password,
            role="user",
            disabled=False
        )
        
        users_db[user.username] = user
        logger.info(f"User created: {user.username}")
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
        """Create or refresh the owner account after GitHub App authorization succeeded.

        This is the only path that can grant the owner role, and owner accounts
        never store a password hash so they can never use password login.
        """
        metadata = {
            "github_login": github_login,
            "github_user_id": github_user_id,
            "auth_provider": "github_app",
        }
        existing = users_db.get(github_login)
        if existing:
            existing.role = OWNER_ROLE
            existing.disabled = False
            existing.hashed_password = None
            existing.auth_provider = "github_app"
            existing.metadata = {**existing.metadata, **metadata}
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
        users_db[github_login] = owner
        return owner


class APIKeyService:
    """API Key management service"""
    
    @staticmethod
    def generate_api_key() -> str:
        """Generate a secure API key"""
        return f"kgpt_{secrets.token_urlsafe(32)}"
    
    @staticmethod
    def create_api_key(user: str, name: str, expires_days: Optional[int] = None) -> APIKey:
        """Create new API key for user"""
        key = APIKeyService.generate_api_key()
        
        expires_at = None
        if expires_days:
            expires_at = datetime.now() + timedelta(days=expires_days)
        
        api_key = APIKey(
            key=key,
            name=name,
            user=user,
            created_at=datetime.now(),
            expires_at=expires_at,
            is_active=True
        )
        
        api_keys_db[key] = api_key
        logger.info(f"API key created for user: {user}")
        return api_key
    
    @staticmethod
    def verify_api_key(key: str) -> Optional[APIKey]:
        """Verify API key"""
        api_key = api_keys_db.get(key)
        
        if not api_key:
            return None
        
        if not api_key.is_active:
            return None
        
        if api_key.expires_at and datetime.now() > api_key.expires_at:
            return None
        
        return api_key
    
    @staticmethod
    def revoke_api_key(key: str) -> bool:
        """Revoke API key"""
        api_key = api_keys_db.get(key)
        if api_key:
            api_key.is_active = False
            logger.info(f"API key revoked: {key[:10]}...")
            return True
        return False


class GitHubOwnerAuthError(Exception):
    """Failure while completing passwordless owner authorization."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class _PendingDeviceFlowStore:
    """Server-side store for in-flight GitHub device flows.

    Device codes never reach the browser: clients only receive an opaque flow id
    and the human-readable user code that GitHub shows for approval.
    """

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
    """Passwordless owner/admin authorization backed by GitHub App user authorization.

    Uses the OAuth device flow so no client secret is involved and the device
    code stays on the server. A session is only issued after GitHub confirms the
    authorizing account is the configured owner and the GitHub App authorization
    grants that account access to the configured repository.
    """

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

        # Single use: drop before further checks so the device code can never be replayed.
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
    credentials: HTTPAuthorizationCredentials = Depends(security)
) -> UserInDB:
    """Get current authenticated user from JWT token"""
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
    
    return user


async def get_current_active_user(
    current_user: UserInDB = Depends(get_current_user)
) -> UserInDB:
    """Get current active user"""
    if current_user.disabled:
        raise HTTPException(status_code=400, detail="Inactive user")
    return current_user


async def get_current_admin_user(
    current_user: UserInDB = Depends(get_current_user)
) -> UserInDB:
    """Get current user with admin or owner role"""
    if current_user.role not in ADMIN_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions"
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
            detail="Invalid or expired API key"
        )
    
    return api_key.user


def init_default_admin():
    """Initialize default admin user with secure random password"""
    if "admin" not in users_db:
        # Generate secure random password
        import secrets
        import string
        
        # Generate a 16-character secure password
        alphabet = string.ascii_letters + string.digits + "!@#$%^&*"
        default_password = ''.join(secrets.choice(alphabet) for _ in range(16))
        
        admin_user = UserInDB(
            username="admin",
            email="admin@kaligpt.dev",
            full_name="Administrator",
            hashed_password=PasswordHasher.hash_password(default_password),
            role="admin",
            disabled=False,
            # Track that password needs to be changed
            metadata={"password_change_required": True}
        )
        users_db["admin"] = admin_user
        
        # Log the password securely - only show once at startup
        logger.critical("=" * 70)
        logger.critical("DEFAULT ADMIN USER CREATED - SECURE THIS IMMEDIATELY")
        logger.critical("=" * 70)
        logger.critical(f"Username: admin")
        logger.critical(f"Password: {default_password}")
        logger.critical("=" * 70)
        logger.critical("⚠️  ACTION REQUIRED: Change this password after first login!")
        logger.critical("⚠️  This password will NOT be shown again!")
        logger.critical("=" * 70)
        
        # Also print to console for visibility
        print("\n" + "=" * 70)
        print("DEFAULT ADMIN USER CREATED - SECURE THIS IMMEDIATELY")
        print("=" * 70)
        print(f"Username: admin")
        print(f"Password: {default_password}")
        print("=" * 70)
        print("⚠️  ACTION REQUIRED: Change this password after first login!")
        print("⚠️  This password will NOT be shown again!")
        print("=" * 70 + "\n")
