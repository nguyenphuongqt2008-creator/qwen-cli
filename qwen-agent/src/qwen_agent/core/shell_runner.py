"""Secure shell command execution module."""

import subprocess
import re
from typing import Dict, Any, Tuple, List
from pathlib import Path


class ShellRunner:
    """Safely executes shell commands with security measures."""
    
    # Commands that are always blocked (denylist)
    DANGEROUS_COMMANDS = {
        'rm', 'rmdir', 'mv', 'cp', 'ln', 'chmod', 'chown', 'chgrp',
        'kill', 'pkill', 'killall', 'shutdown', 'reboot', 'halt', 'poweroff',
        'wget', 'curl', 'scp', 'ssh', 'sftp', 'rsync', 'ftp', 'nc',
        'dd', 'mkfs', 'fdisk', 'parted', 'mount', 'umount',
        'sudo', 'su', 'doas', 'pkexec',
        'docker', 'podman', 'kubectl',
        'npm', 'pip', 'pip3', 'gem', 'cargo', 'go',
        '> /dev/', '>> /dev/', '/dev/null',
    }
    
    # Dangerous patterns in commands
    DANGEROUS_PATTERNS = [
        r'\|\s*\w+',  # Piping to another command
        r';\s*\w+',   # Command chaining with semicolon
        r'&&\s*\w+',  # Command chaining with &&
        r'\|\|',      # OR operator
        r'\$\(',      # Command substitution
        r'`[^`]+`',   # Backtick command substitution
        r'>\s*/',     # Redirecting to absolute path
        r'>>\s*/',    # Appending to absolute path
        r'/dev/',     # Device files
        r'\bxargs\b', # xargs can be dangerous
    ]
    
    # Allowed commands for safe operations (allowlist for verification)
    SAFE_COMMANDS = {
        'python', 'python3', 'python2',
        'node', 'npm', 'yarn', 'pnpm',
        'pytest', 'py.test', 'unittest',
        'make', 'cmake', 'ninja',
        'gcc', 'g++', 'clang', 'clang++',
        'javac', 'java', 'gradle', 'maven', 'mvn',
        'go', 'gofmt', 'go test',
        'rustc', 'cargo',
        'git',
        'ls', 'cat', 'head', 'tail', 'wc', 'grep', 'find',
        'echo', 'printf',
        'cd', 'pwd',
        'mkdir', 'touch',
        'diff', 'patch',
    }
    
    def __init__(self, timeout: int = 60):
        self.timeout = timeout
    
    def run_command(
        self, 
        command: str, 
        cwd: str = None, 
        allow_dangerous: bool = False,
        capture_output: bool = True
    ) -> Dict[str, Any]:
        """
        Execute a shell command safely.
        
        Returns a dictionary with:
        - success: bool
        - stdout: str
        - stderr: str
        - exit_code: int
        - command: str (the command that was run)
        - duration: float (execution time in seconds)
        """
        import time
        
        start_time = time.time()
        
        # Check for dangerous patterns unless explicitly allowed
        if not allow_dangerous:
            is_safe, reason = self.validate_command(command)
            if not is_safe:
                return {
                    'success': False,
                    'stdout': '',
                    'stderr': f"Command blocked: {reason}",
                    'exit_code': -1,
                    'command': command,
                    'duration': time.time() - start_time,
                    'blocked': True
                }
        
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=capture_output,
                text=True,
                timeout=self.timeout
            )
            
            duration = time.time() - start_time
            
            return {
                'success': result.returncode == 0,
                'stdout': result.stdout or '',
                'stderr': result.stderr or '',
                'exit_code': result.returncode,
                'command': command,
                'duration': duration,
                'blocked': False
            }
            
        except subprocess.TimeoutExpired:
            duration = time.time() - start_time
            return {
                'success': False,
                'stdout': '',
                'stderr': f"Command timed out after {self.timeout} seconds",
                'exit_code': -1,
                'command': command,
                'duration': duration,
                'blocked': False,
                'timed_out': True
            }
        except Exception as e:
            duration = time.time() - start_time
            return {
                'success': False,
                'stdout': '',
                'stderr': f"Command execution failed: {str(e)}",
                'exit_code': -1,
                'command': command,
                'duration': duration,
                'blocked': False
            }
    
    def validate_command(self, command: str) -> Tuple[bool, str]:
        """
        Validate if a command is safe to run.
        
        Returns:
            Tuple of (is_safe, reason)
        """
        cmd_stripped = command.strip()
        
        # Empty command
        if not cmd_stripped:
            return False, "Empty command"
        
        # Get the primary command (first word)
        parts = cmd_stripped.split()
        primary_cmd = parts[0].lower() if parts else ''
        
        # Remove any leading path
        primary_cmd = primary_cmd.split('/')[-1]
        
        # Check against denylist
        if primary_cmd in self.DANGEROUS_COMMANDS:
            return False, f"Command '{primary_cmd}' is in the denylist"
        
        # Check for dangerous patterns
        for pattern in self.DANGEROUS_PATTERNS:
            if re.search(pattern, command):
                return False, f"Command contains dangerous pattern: {pattern}"
        
        # Additional safety checks
        # Block if trying to write to system directories
        system_paths = ['/etc/', '/usr/', '/bin/', '/sbin/', '/var/', '/root/']
        for path in system_paths:
            if path in command and ('>' in command or '>>' in command or 'tee' in command):
                return False, f"Attempt to modify system directory: {path}"
        
        return True, "Command appears safe"
    
    def is_command_allowed(self, command: str) -> bool:
        """Check if command is in the allowed list."""
        primary_cmd = command.strip().split()[0].lower().split('/')[-1]
        return primary_cmd in self.SAFE_COMMANDS
