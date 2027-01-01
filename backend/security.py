"""
Security utilities for KaliGPT
Strict allowlisted command validation, target binding, and output/log sanitization.
"""

import ipaddress
import logging
import re
import shlex
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

# Allowed security tools with strict read-only/bounded flag schemas.
# Arbitrary file-write (-o/-oN/-oX/-w), arbitrary script execution (--script/-x/-r),
# and arbitrary file-read flags are intentionally excluded.
ALLOWED_TOOLS: Dict[str, Dict[str, object]] = {
    "nmap": {
        "binary": "nmap",
        "allowed_flags": [
            "-sV", "-sC", "-p", "-sT", "-Pn", "-T2", "-T3", "-T4", "--open", "--top-ports",
        ],
        "flags_with_value": {"-p", "--top-ports"},
        "requires_target": True,
        "risk_level": "medium",
        "description": "Network exploration and security auditing",
    },
    "nikto": {
        "binary": "nikto",
        "allowed_flags": ["-h", "-p", "-ssl"],
        "flags_with_value": {"-h", "-p"},
        "requires_target": True,
        "risk_level": "medium",
        "description": "Web server scanner",
    },
    "sqlmap": {
        "binary": "sqlmap",
        "allowed_flags": ["-u", "--dbs", "--batch", "--level", "--risk"],
        "flags_with_value": {"-u", "--level", "--risk"},
        "requires_target": True,
        "risk_level": "high",
        "description": "SQL injection detection",
    },
    "dirb": {
        "binary": "dirb",
        "allowed_flags": ["-r", "-z"],
        "flags_with_value": {"-z"},
        "requires_target": True,
        "risk_level": "low",
        "description": "Web content scanner",
    },
    "gobuster": {
        "binary": "gobuster",
        "allowed_flags": ["-u", "-t", "-x"],
        "allowed_subcommands": {"dir", "dns"},
        "flags_with_value": {"-u", "-t", "-x"},
        "requires_target": True,
        "risk_level": "low",
        "description": "Directory/DNS enumeration tool",
    },
    "hydra": {
        "binary": "hydra",
        "allowed_flags": ["-l", "-t"],
        "flags_with_value": {"-l", "-t"},
        "requires_target": True,
        "risk_level": "high",
        "description": "Authentication auditing tool",
    },
    "john": {
        "binary": "john",
        "allowed_flags": ["--format", "--show"],
        "flags_with_value": {"--format"},
        "requires_target": False,
        "risk_level": "medium",
        "description": "Password hash auditing tool",
    },
    "aircrack-ng": {
        "binary": "aircrack-ng",
        "allowed_flags": ["-b", "-e"],
        "flags_with_value": {"-b", "-e"},
        "requires_target": False,
        "risk_level": "high",
        "description": "WiFi security auditing",
    },
    "wireshark": {
        "binary": "tshark",
        "allowed_flags": ["-i", "-f", "-Y", "-c"],
        "flags_with_value": {"-i", "-f", "-Y", "-c"},
        "requires_target": False,
        "risk_level": "low",
        "description": "Network protocol analyzer",
    },
}

# Strictly read-only diagnostic commands that cannot read arbitrary files
SAFE_COMMANDS = {"pwd", "whoami", "id", "uname", "hostname"}

# Dangerous patterns that must never be allowed
DANGEROUS_PATTERNS = [
    r"rm\s+-rf",
    r"mkfs",
    r"dd\s+if=",
    r":\(\)\{.*\};:",
    r">\s*/dev/sd",
    r"wget.*\|.*sh",
    r"curl.*\|.*bash",
    r"chmod\s+777",
    r"/etc/passwd",
    r"/etc/shadow",
    r"/proc/",
    r"/sys/",
    r"\.env\b",
    r"kaligpt\.db",
    r"kaligpt\.log",
    r"sudo\s+",
    r"su\s+",
    r"nc\s+-e",
    r"bash\s+-i",
    r"/bin/sh",
    r"eval\s*\(",
    r"exec\s*\(",
    r"system\s*\(",
]

# Shell metacharacters that indicate command injection attempts
SHELL_METACHARACTERS = [";", "&&", "||", "|", "`", "$", "(", ")", "<", ">", "&", "\n", "\r", "\x00"]

_LOG_CONTROL_RE = re.compile(r"[\r\n\t\x00-\x1f\x7f]")
_SECRET_PATTERNS = [
    re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*"),
    re.compile(r"kgpt_[A-Za-z0-9_-]{16,}"),
    re.compile(r"dd_[A-Za-z0-9_-]{16,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def sanitize_for_log(value: object, max_length: int = 500) -> str:
    """Sanitize and redact a value before writing it to logs or audit trails."""
    text = _LOG_CONTROL_RE.sub(" ", str(value))
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    if len(text) > max_length:
        text = text[:max_length] + "...[truncated]"
    return text


def _extract_host_from_token(token: str) -> Optional[str]:
    """Extract an IP, CIDR, or hostname from a CLI token or HTTP(S) URL."""
    stripped = token.strip()
    if not stripped or stripped.startswith("-"):
        return None
    if stripped.startswith(("http://", "https://")):
        parsed = urlparse(stripped)
        return parsed.hostname
    valid, _ = CommandValidator.validate_ip_address(stripped)
    return stripped if valid else None


def _host_within_target(candidate: str, authorized_target: str) -> bool:
    """Return True if candidate host/IP/CIDR matches or lies within authorized_target."""
    cand = candidate.strip().lower()
    auth = authorized_target.strip().lower()
    if cand == auth:
        return True
    try:
        auth_net = ipaddress.ip_network(auth, strict=False)
        try:
            return ipaddress.ip_address(cand) in auth_net
        except ValueError:
            cand_net = ipaddress.ip_network(cand, strict=False)
            return cand_net.version == auth_net.version and cand_net.subnet_of(auth_net)
    except ValueError:
        return False


class CommandValidator:
    """Validates and sanitizes commands for safe execution"""

    @staticmethod
    def validate_ip_address(ip: str) -> Tuple[bool, str]:
        """Validate IP address, CIDR notation, or hostname"""
        try:
            ipaddress.ip_address(ip)
            return True, "Valid IP address"
        except ValueError:
            try:
                ipaddress.ip_network(ip, strict=False)
                return True, "Valid network address"
            except ValueError:
                hostname_pattern = (
                    r"^[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?"
                    r"(\.[a-zA-Z0-9]([a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)*$"
                )
                if re.match(hostname_pattern, ip) and len(ip) <= 253:
                    return True, "Valid hostname"
                return False, "Invalid IP address, network, or hostname"

    @staticmethod
    def check_dangerous_patterns(command: str) -> Tuple[bool, Optional[str]]:
        """Check for dangerous command patterns"""
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, command, re.IGNORECASE):
                logger.warning(
                    "Dangerous pattern detected in command: %s",
                    sanitize_for_log(command),
                )
                return False, "Dangerous pattern detected in command"
        return True, None

    @staticmethod
    def check_shell_metacharacters(command: str) -> Tuple[bool, Optional[str]]:
        """Check for shell metacharacters that could enable command injection"""
        for char in SHELL_METACHARACTERS:
            if char in command:
                logger.warning("Shell metacharacter detected in command")
                return False, f"Shell metacharacter not allowed: {repr(char)}"
        return True, None

    @staticmethod
    def parse_command_safely(command: str) -> Tuple[bool, Optional[List[str]], Optional[str]]:
        """Parse command into safe argument list using shlex"""
        try:
            args = shlex.split(command)
            if not args:
                return False, None, "Empty command"
            return True, args, None
        except ValueError as e:
            logger.error("Failed to parse command syntax: %s", sanitize_for_log(str(e)))
            return False, None, "Invalid command syntax"

    @staticmethod
    def resolve_tool_name(base_command: str) -> Optional[str]:
        """Map a binary or tool alias to its canonical ALLOWED_TOOLS or SAFE_COMMANDS name."""
        if base_command in SAFE_COMMANDS:
            return base_command
        for tool_name, info in ALLOWED_TOOLS.items():
            if base_command == info["binary"] or base_command == tool_name:
                return tool_name
        return None

    @staticmethod
    def validate_tool_command(
        args: List[str],
        expected_target: Optional[str] = None,
    ) -> Tuple[bool, Optional[str]]:
        """Validate that the command uses an allowed tool with strict argument schemas."""
        if not args:
            return False, "Empty command"

        base_command = args[0]

        # Reject path traversal or absolute sensitive paths in any argument
        for arg in args[1:]:
            if ".." in arg or arg.startswith(("/etc", "/proc", "/sys", "/root", "/var/run")):
                return False, f"Restricted path argument not allowed: {arg}"

        # Safe read-only diagnostic commands (only allow short flags like uname -a)
        if base_command in SAFE_COMMANDS:
            if len(args) > 2:
                return False, f"Too many arguments for '{base_command}'"
            for arg in args[1:]:
                if not re.fullmatch(r"-[a-zA-Z]{1,3}", arg):
                    return False, f"Argument '{arg}' is not allowed for '{base_command}'"
            return True, None

        # Lookup allowed security tool
        canonical_tool = None
        tool_info = None
        for tool_name, info in ALLOWED_TOOLS.items():
            if base_command == info["binary"] or base_command == tool_name:
                canonical_tool = tool_name
                tool_info = info
                break

        if not tool_info or not canonical_tool:
            return False, f"Command '{base_command}' is not in the allowed tools list"

        # Normalize binary name to canonical binary (e.g. wireshark -> tshark)
        args[0] = str(tool_info["binary"])

        allowed_flags = list(tool_info.get("allowed_flags", []))
        flags_with_value = set(tool_info.get("flags_with_value", set()))
        allowed_subcommands = set(tool_info.get("allowed_subcommands", set()))

        discovered_hosts: List[str] = []
        idx = 1
        while idx < len(args):
            arg = args[idx]
            if arg.startswith("-"):
                flag_name = arg.split("=", 1)[0]
                if flag_name not in allowed_flags:
                    return False, f"Flag '{arg}' is not allowed for {canonical_tool}"
                if "=" in arg:
                    value = arg.split("=", 1)[1]
                    if flag_name in {"-u", "-h"}:
                        host = _extract_host_from_token(value)
                        if not host:
                            return False, f"Invalid target value for {flag_name}"
                        discovered_hosts.append(host)
                elif flag_name in flags_with_value:
                    if idx + 1 >= len(args):
                        return False, f"Flag '{flag_name}' requires a value"
                    value = args[idx + 1]
                    if value.startswith("-"):
                        return False, f"Flag '{flag_name}' requires a non-flag value"
                    if flag_name in {"-u", "-h"}:
                        host = _extract_host_from_token(value)
                        if not host:
                            return False, f"Invalid target value for {flag_name}"
                        discovered_hosts.append(host)
                    idx += 1
            else:
                if idx == 1 and allowed_subcommands:
                    if arg not in allowed_subcommands:
                        return False, f"Subcommand '{arg}' is not allowed for {canonical_tool}"
                else:
                    host = _extract_host_from_token(arg)
                    if host:
                        discovered_hosts.append(host)
            idx += 1

        # Enforce target binding for network tools when expected_target is supplied
        if expected_target and tool_info.get("requires_target"):
            if not discovered_hosts:
                return False, f"Command for '{canonical_tool}' must specify the authorized target"
            for host in discovered_hosts:
                if not _host_within_target(host, expected_target):
                    return (
                        False,
                        f"Command target '{host}' does not match authorized target '{expected_target}'",
                    )

        return True, None

    @staticmethod
    def validate_command(
        command: str,
        expected_target: Optional[str] = None,
    ) -> Tuple[bool, Optional[List[str]], Optional[str]]:
        """Complete command validation pipeline."""
        is_safe, error = CommandValidator.check_dangerous_patterns(command)
        if not is_safe:
            return False, None, error

        is_safe, error = CommandValidator.check_shell_metacharacters(command)
        if not is_safe:
            return False, None, error

        success, args, error = CommandValidator.parse_command_safely(command)
        if not success or not args:
            return False, None, error

        is_valid, error = CommandValidator.validate_tool_command(
            args, expected_target=expected_target
        )
        if not is_valid:
            return False, None, error

        logger.info("Command validated successfully: %s", sanitize_for_log(args[0]))
        return True, args, None

    @staticmethod
    def sanitize_output(output: str, max_length: int = 10000) -> str:
        """Sanitize command output before returning to client"""
        if not output:
            return ""
        if len(output) > max_length:
            output = (
                output[:max_length]
                + f"\n\n... (output truncated, {len(output) - max_length} characters omitted)"
            )
        ansi_escape = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")
        return ansi_escape.sub("", output)


class SecurityContext:
    """Security context validation"""

    @staticmethod
    def validate_target(target: str) -> Tuple[bool, str]:
        """Validate target IP/hostname"""
        if not target:
            return False, "Target is required"
        if len(target) > 253:
            return False, "Target too long"
        is_valid, message = CommandValidator.validate_ip_address(target)
        if not is_valid:
            return False, message
        return True, "Valid target"

    @staticmethod
    def validate_scope(scope: str) -> Tuple[bool, str]:
        """Validate testing scope"""
        if not scope:
            return False, "Scope is required"
        if len(scope) > 200:
            return False, "Scope description too long"
        if any(char in scope for char in ["<", ">", "&", '"', "'"]):
            return False, "Scope contains invalid characters"
        return True, "Valid scope"


def get_tool_info(tool_name: str) -> Optional[dict]:
    """Get information about a specific tool"""
    info = ALLOWED_TOOLS.get(tool_name)
    if not info:
        return None
    return {
        "binary": info["binary"],
        "allowed_flags": info["allowed_flags"],
        "risk_level": info["risk_level"],
        "description": info["description"],
    }


def list_all_tools() -> dict:
    """List all available tools"""
    return {name: get_tool_info(name) for name in ALLOWED_TOOLS}
