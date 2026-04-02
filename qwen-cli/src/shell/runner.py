"""
Shell Runner with safety features.

Handles command execution with:
- stdout/stderr capture
- Exit code tracking
- Timeout enforcement
- Safe-mode blocking of dangerous commands
- Structured logging
"""
import os
import shlex
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set


@dataclass
class ShellResult:
    """Result of a shell command execution."""
    command: str
    exit_code: int
    stdout: str
    stderr: str
    duration: float
    timed_out: bool = False
    
    @property
    def success(self) -> bool:
        """Check if command succeeded (exit code 0)."""
        return self.exit_code == 0 and not self.timed_out


# Dangerous commands that are blocked in safe mode
DANGEROUS_COMMANDS: Set[str] = {
    "rm", "del", "rmdir",
    "chmod", "chown", "icacls",
    "dd", "mkfs", "format",
    "shutdown", "reboot", "init", "systemctl",
    "curl", "wget",  # Network operations
    "nc", "netcat",
    "ssh", "scp",
    "sudo", "su", "runas",
    "docker", "kubectl",  # Container ops (can be risky)
}

# Commands that require explicit confirmation even with --force
HIGH_RISK_PATTERNS = [
    "rm -rf /",
    "rm -rf *",
    "del /s /q",
    "> /dev/",
    "mkfs",
    "dd if=",
    ":(){ :|:& };:",  # Fork bomb
]


class ShellSafetyError(Exception):
    """Raised when a command is blocked for safety reasons."""
    pass


class ShellTimeoutError(Exception):
    """Raised when a command times out."""
    pass


class ShellRunner:
    """
    Executes shell commands with safety features.
    
    Responsibilities:
    - Run commands and capture output
    - Enforce timeouts
    - Block dangerous commands in safe mode
    - Track command history
    - Provide structured results
    """
    
    def __init__(
        self,
        safe_mode: bool = True,
        timeout: int = 30,
        working_dir: Optional[Path] = None,
    ):
        self.safe_mode = safe_mode
        self.default_timeout = timeout
        self.working_dir = working_dir or Path.cwd()
        self.command_history: List[ShellResult] = []
    
    def _is_dangerous(self, command: str) -> tuple[bool, str]:
        """
        Check if a command is dangerous.
        
        Returns:
            Tuple of (is_dangerous, reason)
        """
        # Parse the command
        try:
            parts = shlex.split(command)
        except ValueError:
            # If parsing fails, check raw string
            parts = command.split()
        
        if not parts:
            return False, ""
        
        base_cmd = parts[0].lower()
        
        # Check high-risk patterns first
        cmd_lower = command.lower()
        for pattern in HIGH_RISK_PATTERNS:
            if pattern in cmd_lower:
                return True, f"High-risk pattern detected: '{pattern}'"
        
        # Check against dangerous commands list
        if base_cmd in DANGEROUS_COMMANDS:
            return True, f"Dangerous command: '{base_cmd}'"
        
        # Additional checks for destructive operations
        if base_cmd == "rm" and ("-rf" in parts or "-r" in parts and "-f" in parts):
            return True, "Recursive force delete is高风险"
        
        return False, ""
    
    def run(
        self,
        command: str,
        timeout: Optional[int] = None,
        capture_output: bool = True,
        check: bool = False,
        allow_dangerous: bool = False,
    ) -> ShellResult:
        """
        Execute a shell command.
        
        Args:
            command: The command to execute
            timeout: Override default timeout (seconds)
            capture_output: Whether to capture stdout/stderr
            check: Raise exception on non-zero exit
            allow_dangerous: Allow dangerous commands (bypass safe mode)
            
        Returns:
            ShellResult with command output
            
        Raises:
            ShellSafetyError: If command is blocked in safe mode
            ShellTimeoutError: If command times out
            subprocess.CalledProcessError: If check=True and command fails
        """
        # Safety check
        if self.safe_mode and not allow_dangerous:
            is_dangerous, reason = self._is_dangerous(command)
            if is_dangerous:
                raise ShellSafetyError(f"Command blocked: {reason}")
        
        timeout = timeout or self.default_timeout
        start_time = time.time()
        
        try:
            process = subprocess.Popen(
                command,
                shell=True,
                cwd=str(self.working_dir),
                stdout=subprocess.PIPE if capture_output else None,
                stderr=subprocess.PIPE if capture_output else None,
                text=True,
            )
            
            try:
                stdout, stderr = process.communicate(timeout=timeout)
                exit_code = process.returncode
                timed_out = False
                
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate()
                timed_out = True
                exit_code = -1
                stdout = stdout or ""
                stderr = stderr or ""
                
        except Exception as e:
            # Handle unexpected errors
            return ShellResult(
                command=command,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                duration=time.time() - start_time,
                timed_out=False,
            )
        
        result = ShellResult(
            command=command,
            exit_code=exit_code,
            stdout=stdout or "",
            stderr=stderr or "",
            duration=time.time() - start_time,
            timed_out=timed_out,
        )
        
        self.command_history.append(result)
        
        if check and not result.success:
            raise subprocess.CalledProcessError(
                exit_code, command, output=stdout, stderr=stderr
            )
        
        return result
    
    def run_safe(
        self,
        command: str,
        allowed_commands: Optional[Set[str]] = None,
    ) -> ShellResult:
        """
        Run a command in extra-safe mode with allowlist.
        
        Args:
            command: Command to run
            allowed_commands: Set of allowed base commands
            
        Returns:
            ShellResult
            
        Raises:
            ShellSafetyError: If command is not in allowlist
        """
        if allowed_commands is None:
            allowed_commands = {
                "ls", "dir", "pwd", "cd",
                "cat", "head", "tail", "less",
                "grep", "find", "which", "where",
                "python", "python3", "node", "npm", "pip",
                "git", "make", "cmake",
                "echo", "printf",
                "test", "[",
                "true", "false",
            }
        
        try:
            parts = shlex.split(command)
        except ValueError:
            parts = command.split()
        
        if not parts:
            raise ShellSafetyError("Empty command")
        
        base_cmd = parts[0].lower()
        
        # Strip path prefix for comparison
        base_cmd_name = os.path.basename(base_cmd)
        
        if base_cmd_name not in allowed_commands:
            raise ShellSafetyError(
                f"Command '{base_cmd_name}' not in allowlist. "
                f"Allowed: {', '.join(sorted(allowed_commands))}"
            )
        
        return self.run(command, allow_dangerous=True)
    
    def get_history(self) -> List[Dict]:
        """Get command history as serializable dicts."""
        return [
            {
                "command": r.command,
                "exit_code": r.exit_code,
                "stdout": r.stdout,
                "stderr": r.stderr,
                "duration": r.duration,
                "timed_out": r.timed_out,
                "success": r.success,
            }
            for r in self.command_history
        ]
    
    def clear_history(self) -> None:
        """Clear command history."""
        self.command_history.clear()
