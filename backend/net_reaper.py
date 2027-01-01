"""
NET REAPER Integration Module for KaliGPT
Provides defensive threat monitoring, IP blocking, and fail-closed profile controls.
"""

import ipaddress
import logging
import os
import re
import subprocess
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

_LOG_SANITIZE_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]")


def _sanitize_log(value: Any) -> str:
    """Sanitize a value before embedding it in a log message to prevent log injection."""
    return _LOG_SANITIZE_RE.sub(" ", str(value))


class ResponseProfile(str, Enum):
    """Net Reaper response profiles"""
    PASSIVE = "passive"
    DEFENSIVE = "defensive"
    AGGRESSIVE = "aggressive"
    SCORCHED_EARTH = "scorched_earth"


OFFENSIVE_PROFILES = {ResponseProfile.AGGRESSIVE, ResponseProfile.SCORCHED_EARTH}


class ThreatEvent(BaseModel):
    """Threat event from Net Reaper"""
    source: str = "net-reaper"
    event: str
    timestamp: str
    risk_level: int = Field(ge=0, le=10)
    threat_type: str
    source_ips: List[str]
    action_taken: str
    success: bool
    profile: str
    vcs_commit: Optional[str] = None


class NetReaperHealth(BaseModel):
    """Net Reaper health status"""
    status: str
    profile: str
    blocked_count: int
    tarpit_active: bool
    threat_count: int


class BlockedIp(BaseModel):
    """Blocked IP entry"""
    ip: str
    reason: str
    timestamp: str
    blocked_by: str = "net-reaper"


class ScanResult(BaseModel):
    """Result of a reconnaissance scan"""
    ip: str
    open_ports: List[int]
    services: Dict[str, str]
    timestamp: str


def _env_flag(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(default)).strip().lower() == "true"


class NetReaperService:
    """
    NET REAPER defensive security service.
    Defaults to fail-closed defensive operation:
      - Offensive profiles (aggressive/scorched_earth) require ALLOW_OFFENSIVE_PROFILES=true.
      - Active counter-scanning requires ALLOW_ACTIVE_COUNTER_SCAN=true and explicit opt-in.
    """

    def __init__(self):
        self.current_profile: ResponseProfile = ResponseProfile.DEFENSIVE
        self.blocked_ips: Dict[str, BlockedIp] = {}
        self.threat_events: List[ThreatEvent] = []
        self.tarpit_active: bool = False
        self.threat_count: int = 0

        self.profile_configs: Dict[ResponseProfile, Dict[str, Any]] = {
            ResponseProfile.PASSIVE: {
                "threshold": 10,
                "block_duration": 0,
                "counter_scan": False,
                "tarpit": False,
                "description": "Monitor only, no blocking",
            },
            ResponseProfile.DEFENSIVE: {
                "threshold": 8,
                "block_duration": 3600,
                "counter_scan": False,
                "tarpit": False,
                "description": "Block confirmed threats (threshold 8+)",
            },
            ResponseProfile.AGGRESSIVE: {
                "threshold": 6,
                "block_duration": 7200,
                "counter_scan": False,
                "tarpit": False,
                "description": "Lower-threshold blocking (threshold 6+); counter-scan disabled by default",
            },
            ResponseProfile.SCORCHED_EARTH: {
                "threshold": 4,
                "block_duration": 86400,
                "counter_scan": False,
                "tarpit": False,
                "description": "Strict blocking (threshold 4+); counter-scan disabled by default",
            },
        }

        logger.info("NET REAPER Service initialised in fail-closed defensive mode")

    def get_health(self) -> NetReaperHealth:
        """Return current health/status."""
        return NetReaperHealth(
            status="active",
            profile=self.current_profile.value,
            blocked_count=len(self.blocked_ips),
            tarpit_active=self.tarpit_active,
            threat_count=self.threat_count,
        )

    def get_profile_info(self) -> Dict[str, Any]:
        """Get current profile configuration."""
        config = self.profile_configs[self.current_profile]
        return {
            "profile": self.current_profile.value,
            "config": config,
            "blocked_count": len(self.blocked_ips),
            "tarpit_active": self.tarpit_active,
            "offensive_profiles_enabled": _env_flag("ALLOW_OFFENSIVE_PROFILES", False),
            "active_counter_scan_enabled": _env_flag("ALLOW_ACTIVE_COUNTER_SCAN", False),
        }

    def switch_profile(
        self, profile: ResponseProfile, actor: str = "system"
    ) -> Tuple[bool, str]:
        """Switch to a different response profile (fail-closed for offensive profiles)."""
        if profile in OFFENSIVE_PROFILES and not _env_flag("ALLOW_OFFENSIVE_PROFILES", False):
            logger.warning(
                "Blocked profile switch to %s by %s: ALLOW_OFFENSIVE_PROFILES is not enabled",
                _sanitize_log(profile.value),
                _sanitize_log(actor),
            )
            return (
                False,
                f"Profile '{profile.value}' is disabled (fail-closed). "
                "Set ALLOW_OFFENSIVE_PROFILES=true to permit elevated profiles.",
            )

        old = self.current_profile
        self.current_profile = profile
        self.tarpit_active = bool(self.profile_configs[profile]["tarpit"])
        logger.info(
            "NET REAPER profile switched by %s: %s -> %s",
            _sanitize_log(actor),
            _sanitize_log(old.value),
            _sanitize_log(profile.value),
        )
        return True, f"Profile switched to {profile.value}"

    def block_ip(
        self, ip: str, reason: str = "Manual block", actor: str = "net-reaper"
    ) -> Tuple[bool, str]:
        """Block an IP address."""
        try:
            validated_ip = str(ipaddress.ip_address(ip))
        except ValueError:
            return False, f"Invalid IP address: {_sanitize_log(ip)}"

        if validated_ip in self.blocked_ips:
            return False, f"IP {validated_ip} is already blocked"

        self.blocked_ips[validated_ip] = BlockedIp(
            ip=validated_ip,
            reason=reason[:200],
            timestamp=datetime.now(timezone.utc).isoformat(),
            blocked_by=actor,
        )
        self.threat_count += 1
        logger.warning(
            "IP BLOCKED by %s: %s | Reason: %s",
            _sanitize_log(actor),
            validated_ip,
            _sanitize_log(reason),
        )

        # Counter-scanning is strictly fail-closed and disabled by default
        if (
            self.current_profile in OFFENSIVE_PROFILES
            and _env_flag("ALLOW_ACTIVE_COUNTER_SCAN", False)
        ):
            self._counter_scan(validated_ip)

        return True, f"IP {validated_ip} blocked successfully"

    def unblock_ip(self, ip: str, actor: str = "net-reaper") -> Tuple[bool, str]:
        """Unblock a previously blocked IP address."""
        try:
            validated_ip = str(ipaddress.ip_address(ip))
        except ValueError:
            return False, f"Invalid IP address: {_sanitize_log(ip)}"

        if validated_ip not in self.blocked_ips:
            return False, f"IP {validated_ip} is not blocked"

        del self.blocked_ips[validated_ip]
        logger.info("IP UNBLOCKED by %s: %s", _sanitize_log(actor), validated_ip)
        return True, f"IP {validated_ip} unblocked successfully"

    def process_threat(
        self, threat_data: Dict[str, Any], actor: str = "net-reaper"
    ) -> ThreatEvent:
        """Process an incoming threat event and take appropriate defensive action."""
        try:
            risk_level = int(threat_data.get("risk_level", 0))
            threat_type = str(threat_data.get("threat_type", "unknown"))[:100]
            raw_ips = list(threat_data.get("source_ips", []))[:50]

            config = self.profile_configs[self.current_profile]
            threshold = config["threshold"]
            action_taken = "monitored"
            validated_ips: List[str] = []

            for ip in raw_ips:
                try:
                    validated_ips.append(str(ipaddress.ip_address(str(ip))))
                except ValueError:
                    continue

            if risk_level >= threshold:
                for ip in validated_ips:
                    if ip not in self.blocked_ips:
                        block_success, _ = self.block_ip(
                            ip,
                            f"Auto-block: {threat_type} (risk: {risk_level})",
                            actor=actor,
                        )
                        if block_success:
                            action_taken = f"blocked:{ip}"

            event = ThreatEvent(
                event=f"threat_detected:{threat_type}",
                timestamp=datetime.now(timezone.utc).isoformat(),
                risk_level=min(max(risk_level, 0), 10),
                threat_type=threat_type,
                source_ips=validated_ips,
                action_taken=action_taken,
                success=True,
                profile=self.current_profile.value,
            )
            self.threat_events.append(event)
            if len(self.threat_events) > 2000:
                del self.threat_events[:500]
            logger.info(
                "Threat processed by %s: type=%s risk=%d action=%s",
                _sanitize_log(actor),
                _sanitize_log(threat_type),
                risk_level,
                _sanitize_log(action_taken),
            )
            return event

        except Exception as exc:
            logger.error("Threat processing error: %s", _sanitize_log(str(exc)))
            return ThreatEvent(
                event="processing_error",
                timestamp=datetime.now(timezone.utc).isoformat(),
                risk_level=0,
                threat_type="unknown",
                source_ips=[],
                action_taken="error",
                success=False,
                profile=self.current_profile.value,
            )

    def _counter_scan(self, ip: str) -> None:
        """
        Bounded counter-reconnaissance hook.
        Never executes unless ALLOW_ACTIVE_COUNTER_SCAN=true AND profile is offensive.
        """
        if not _env_flag("ALLOW_ACTIVE_COUNTER_SCAN", False):
            logger.info("Counter-scan skipped (fail-closed) for %s", _sanitize_log(ip))
            return

        try:
            validated_ip = str(ipaddress.ip_address(ip))
        except ValueError:
            logger.error("_counter_scan called with invalid IP: %s", _sanitize_log(ip))
            return

        try:
            cmd: List[str] = [
                "nmap",
                "-sT",
                "-Pn",
                "-T2",
                "--max-retries", "1",
                "--max-rtt-timeout", "500ms",
                "-p", "22,80,443",
                validated_ip,
            ]
            subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
                shell=False,
                check=False,
            )
            logger.info("Bounded counter-scan completed for %s", validated_ip)
        except Exception as exc:
            logger.error("Counter-scan failed for %s: %s", validated_ip, _sanitize_log(str(exc)))

    def scan_ip(self, ip: str, actor: str = "net-reaper") -> Tuple[bool, Optional[ScanResult], str]:
        """Perform an authorised reconnaissance scan of a target IP."""
        try:
            validated_ip = str(ipaddress.ip_address(ip))
        except ValueError:
            return False, None, f"Invalid IP address: {_sanitize_log(ip)}"

        try:
            logger.info("Authorised scan requested by %s for %s", _sanitize_log(actor), validated_ip)
            result = subprocess.run(
                ["nmap", "-sV", "-Pn", "-p", "1-1000", "--open", validated_ip],
                capture_output=True,
                text=True,
                timeout=300,
                shell=False,
                check=False,
            )

            open_ports: List[int] = []
            services: Dict[str, str] = {}
            for line in result.stdout.split("\n"):
                if "/tcp" in line and "open" in line:
                    parts = line.split()
                    try:
                        port = int(parts[0].split("/")[0])
                        open_ports.append(port)
                        if len(parts) > 2:
                            services[str(port)] = parts[2]
                    except (IndexError, ValueError):
                        continue

            scan_result = ScanResult(
                ip=validated_ip,
                open_ports=open_ports,
                services=services,
                timestamp=datetime.now(timezone.utc).isoformat(),
            )
            logger.info("Scan completed for %s: %d open ports", validated_ip, len(open_ports))
            return True, scan_result, "Scan completed successfully"

        except subprocess.TimeoutExpired:
            logger.warning("Scan timed out for %s", validated_ip)
            return False, None, "Scan timed out"
        except FileNotFoundError:
            logger.error("nmap binary not found on host")
            return False, None, "Scanner binary not available"
        except Exception as exc:
            logger.error("Scan failed for %s: %s", validated_ip, _sanitize_log(str(exc)))
            return False, None, "Scan failed"

    def get_blocked_ips(self) -> List[BlockedIp]:
        """Get list of all currently blocked IPs."""
        return list(self.blocked_ips.values())


net_reaper_service: Optional[NetReaperService] = None


def get_net_reaper_service() -> NetReaperService:
    """Get or create the Net Reaper service singleton."""
    global net_reaper_service
    if net_reaper_service is None:
        net_reaper_service = NetReaperService()
    return net_reaper_service
