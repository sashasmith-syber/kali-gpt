"""
Rate limiting configuration for KaliGPT API
Protects against DoS attacks and abuse with trusted-proxy awareness.
"""

import ipaddress
import logging
import os
from typing import List

from fastapi import Request
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)


def _parse_trusted_proxies() -> List[ipaddress._BaseNetwork]:
    raw = os.getenv("TRUSTED_PROXIES", "").strip()
    networks: List[ipaddress._BaseNetwork] = []
    if not raw:
        return networks
    for entry in raw.split(","):
        token = entry.strip()
        if not token:
            continue
        try:
            networks.append(ipaddress.ip_network(token, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid TRUSTED_PROXIES entry: %s", token)
    return networks


def get_client_ip(request: Request) -> str:
    """
    Resolve client IP safely: only honor X-Forwarded-For when the direct peer
    belongs to TRUSTED_PROXIES.
    """
    peer_ip = get_remote_address(request)
    trusted = _parse_trusted_proxies()
    if not trusted:
        return peer_ip

    try:
        peer_addr = ipaddress.ip_address(peer_ip)
    except ValueError:
        return peer_ip

    if any(peer_addr in net for net in trusted):
        xff = request.headers.get("X-Forwarded-For", "")
        if xff:
            candidate = xff.split(",")[0].strip()
            try:
                return str(ipaddress.ip_address(candidate))
            except ValueError:
                pass
    return peer_ip


def get_user_identifier(request: Request) -> str:
    """
    Get identifier for rate limiting.
    Uses authenticated user if available, otherwise trusted client IP address.
    """
    if hasattr(request.state, "user") and request.state.user:
        return f"user:{request.state.user.username}"
    return f"ip:{get_client_ip(request)}"


limiter = Limiter(
    key_func=get_user_identifier,
    default_limits=["100/hour"],
    storage_uri=os.getenv("RATE_LIMIT_STORAGE", "memory://"),
    strategy="fixed-window",
    headers_enabled=True,
)


RATE_LIMITS = {
    "auth_login": "5/minute",
    "auth_register": "3/hour",
    "auth_refresh": "10/hour",
    "auth_github_poll": "60/minute",
    "chat": "30/minute",
    "chat_history": "60/minute",
    "execute": "10/minute",
    "execute_heavy": "5/minute",
    "tools_list": "100/minute",
    "tools_info": "100/minute",
    "health": "1000/minute",
    "admin": "50/minute",
    "net_reaper_read": "60/minute",
    "net_reaper_write": "20/minute",
}


def get_rate_limit(endpoint_type: str) -> str:
    """Get rate limit for specific endpoint type"""
    return RATE_LIMITS.get(endpoint_type, "100/hour")


class RateLimitConfig:
    """Rate limit configuration helper"""

    @staticmethod
    def get_limiter():
        return limiter

    @staticmethod
    def get_limit_for_endpoint(endpoint: str) -> str:
        return get_rate_limit(endpoint)

    @staticmethod
    def log_rate_limit_exceeded(request: Request, endpoint: str):
        identifier = get_user_identifier(request)
        logger.warning(
            "Rate limit exceeded - Endpoint: %s, Identifier: %s, IP: %s",
            endpoint,
            identifier,
            get_client_ip(request),
        )


async def custom_rate_limit_handler(request: Request, exc: RateLimitExceeded):
    """Custom handler for rate limit exceeded"""
    RateLimitConfig.log_rate_limit_exceeded(request, request.url.path)
    return _rate_limit_exceeded_handler(request, exc)
