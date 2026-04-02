"""Secure shell command execution with denylist/allowlist safety."""

import subprocess
import shlex
import time
import re
from typing import Dict, Any, Tuple, Optional, List, Set
from pathlib import Path
from dataclasses import dataclass, field


@dataclass
class ShellSafetyConfig:
    """Configuration for shell command safety."""
    
    # Commands that are always blocked (denylist)
    denylist: Set[str] = field(default_factory=lambda: {
        'rm -rf /',
        'rm -rf /*',
        'mkfs',
        'mkfs.',
        'dd if=/dev/zero',
        ':(){ :|:& };:',  # Fork bomb
        'chmod -R 777 /',
        'chown -R',
        '> /dev/',
        '>/dev/sd',
        'wget.*\\|.*sh',
        'curl.*\\|.*bash',
        'curl.*\\|.*sh',
        'nc -e',
        'netcat.*-e',
        'python -c "import.*socket.*subprocess',
        'perl -e.*socket',
        'ruby -rsocket',
        'php -r.*fsockopen',
        'lua -e.*socket',
        'nmap',
        'masscan',
        '/dev/mem',
        '/dev/kmem',
        'insmod',
        'modprobe',
        'iptables -F',
        'ufw disable',
        'setenforce 0',
    })
    
    # Patterns that indicate dangerous commands (regex)
    dangerous_patterns: Set[str] = field(default_factory=lambda: {
        r'rm\s+(-[rf]+\s+)*/\s*$',  # rm -rf /
        r'mkfs\.[a-z]+',  # Filesystem creation
        r'dd\s+if=/dev/(zero|null)',  # dd from special devices
        r'>\s*/dev/sd[a-z]',  # Write to disk devices
        r'chmod\s+(-R\s+)?777\s+/',  # chmod 777 on root
        r'curl\s+.*\|\s*(ba)?sh',  # curl | bash
        r'wget\s+.*\|\s*(ba)?sh',  # wget | bash
        r'nc\s+-e',  # Netcat reverse shell
        r':\(\)\s*\{',  # Fork bomb
        r'\$\([^)]*\)\s*:\(\)',  # Command substitution fork bomb
    })
    
    # Commands that require explicit confirmation
    risky_patterns: Set[str] = field(default_factory=lambda: {
        r'rm\s+-rf',  # Recursive force delete
        r'sudo\s+',  # Sudo commands
        r'su\s+',  # Switch user
        r'kill\s+-9',  # Force kill
        r'pkill\s+-9',  # Force pkill
        r'>\s*',  # Output redirection (potential overwrite)
        r'\|\|',  # OR operator (potential injection)
        r'&&',  # AND operator (command chaining)
        r';\s*',  # Semicolon (command separator)
        r'`[^`]+`',  # Backtick command substitution
        r'\$\([^)]+\)',  # Command substitution
    })
    
    # Default timeout in seconds
    default_timeout: int = 120
    
    # Maximum output size (in bytes)
    max_output_size: int = 10 * 1024 * 1024  # 10MB
    
    # Whether to allow network commands
    allow_network: bool = True
    
    # Working directory restriction
    restrict_to_cwd: bool = False


class ShellRunner:
    """Safely executes shell commands with comprehensive security measures.
    
    Features:
    - Denylist of dangerous commands
    - Pattern-based danger detection
    - Timeout protection
    - Output size limits
    - Structured logging
    - Exit code handling
    - Optional allowlist mode
    """
    
    def __init__(self, config: Optional[ShellSafetyConfig] = None):
        self.config = config or ShellSafetyConfig()
        self._allowlist: Set[str] = set()
        self._execution_log: List[Dict[str, Any]] = []
    
    def run_command(
        self,
        command: str,
        cwd: Optional[str] = None,
        timeout: Optional[int] = None,
        allow_dangerous: bool = False,
        capture_output: bool = True,
        shell: bool = True,
        env: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Execute a shell command safely.
        
        Args:
            command: The command to execute
            cwd: Working directory
            timeout: Command timeout in seconds
            allow_dangerous: If True, skip safety checks
            capture_output: Whether to capture stdout/stderr
            shell: Whether to run through shell
            env: Environment variables
            
        Returns:
            Dictionary with success, stdout, stderr, exit_code, duration, etc.
        """
        start_time = time.time()
        
        result = {
            'success': False,
            'stdout': '',
            'stderr': '',
            'exit_code': -1,
            'duration': 0.0,
            'command': command,
            'safety_check': 'pending',
            'timed_out': False,
            'truncated': False,
        }
        
        try:
            # Safety check (unless explicitly bypassed)
            if not allow_dangerous:
                safety_result = self.check_command_safety(command)
                result['safety_check'] = safety_result['status']
                
                if safety_result['status'] == 'blocked':
                    result['stderr'] = f"Command blocked by safety check: {safety_result['reason']}"
                    result['exit_code'] = -2
                    self._log_execution(result, start_time)
                    return result
                
                elif safety_result['status'] == 'warning':
                    result['safety_warning'] = safety_result['reason']
            
            # Check working directory restriction
            if self.config.restrict_to_cwd and cwd is None:
                cwd = str(Path.cwd())
            
            # Set timeout
            cmd_timeout = timeout or self.config.default_timeout
            
            # Execute the command
            process_kwargs = {
                'shell': shell,
                'capture_output': capture_output,
                'text': True,
                'timeout': cmd_timeout,
            }
            
            if cwd:
                process_kwargs['cwd'] = cwd
            
            if env:
                merged_env = {**os.environ, **env}
                process_kwargs['env'] = merged_env
            
            proc = subprocess.run(
                command,
                **process_kwargs
            )
            
            # Process output
            stdout = proc.stdout or ''
            stderr = proc.stderr or ''
            
            # Truncate if too large
            if len(stdout) > self.config.max_output_size:
                stdout = stdout[:self.config.max_output_size]
                result['truncated'] = True
                stdout += '\n... [output truncated]'
            
            if len(stderr) > self.config.max_output_size:
                stderr = stderr[:self.config.max_output_size]
                result['truncated'] = True
                stderr += '\n... [output truncated]'
            
            result['success'] = proc.returncode == 0
            result['stdout'] = stdout
            result['stderr'] = stderr
            result['exit_code'] = proc.returncode
            
        except subprocess.TimeoutExpired as e:
            result['timed_out'] = True
            result['stderr'] = f"Command timed out after {cmd_timeout} seconds"
            result['exit_code'] = -3
            
            # Try to capture any partial output
            if e.stdout:
                result['stdout'] = e.stdout.decode('utf-8', errors='replace')[:1000]
            if e.stderr:
                result['stderr'] += '\n' + e.stderr.decode('utf-8', errors='replace')[:1000]
                
        except FileNotFoundError:
            result['stderr'] = f"Command not found: {command.split()[0] if command else 'unknown'}"
            result['exit_code'] = 127
            
        except PermissionError:
            result['stderr'] = f"Permission denied executing command"
            result['exit_code'] = 126
            
        except Exception as e:
            result['stderr'] = f"Execution failed: {str(e)}"
            result['exit_code'] = -1
        
        result['duration'] = time.time() - start_time
        self._log_execution(result, start_time)
        
        return result
    
    def check_command_safety(self, command: str) -> Dict[str, Any]:
        """Check if a command is safe to run.
        
        Returns:
            Dictionary with status ('allowed', 'warning', 'blocked') and reason
        """
        result = {
            'status': 'allowed',
            'reason': None,
            'details': [],
        }
        
        # Check if command is in allowlist
        if self._allowlist:
            if command not in self._allowlist:
                # Check if any allowlist pattern matches
                matched = False
                for allowed in self._allowlist:
                    if allowed.startswith('/') and command.endswith(allowed):
                        matched = True
                        break
                    elif command.startswith(allowed):
                        matched = True
                        break
                
                if not matched:
                    result['status'] = 'blocked'
                    result['reason'] = 'Command not in allowlist'
                    return result
        
        # Check denylist (exact matches)
        command_lower = command.lower().strip()
        for blocked in self.config.denylist:
            if blocked.lower() in command_lower:
                result['status'] = 'blocked'
                result['reason'] = f'Command matches denylist entry: {blocked}'
                return result
        
        # Check dangerous patterns (regex)
        for pattern in self.config.dangerous_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                result['status'] = 'blocked'
                result['reason'] = f'Command matches dangerous pattern: {pattern}'
                return result
        
        # Check risky patterns (warnings)
        for pattern in self.config.risky_patterns:
            if re.search(pattern, command, re.IGNORECASE):
                result['status'] = 'warning'
                result['reason'] = f'Command contains potentially risky pattern: {pattern}'
                result['details'].append(f"Pattern match: {pattern}")
                # Don't return here - warnings don't block
        
        # Additional heuristics
        if 'sudo' in command and 'apt' not in command and 'yum' not in command:
            result['status'] = 'warning'
            result['reason'] = 'Command uses sudo'
            result['details'].append('Sudo commands should be reviewed carefully')
        
        if re.search(r'rm\s+.*\*.*\*', command):
            result['status'] = 'warning'
            result['reason'] = 'rm command with wildcard'
            result['details'].append('Double wildcards can be dangerous')
        
        return result
    
    def add_to_allowlist(self, command_or_pattern: str):
        """Add a command or pattern to the allowlist."""
        self._allowlist.add(command_or_pattern)
    
    def clear_allowlist(self):
        """Clear the allowlist."""
        self._allowlist.clear()
    
    def get_execution_log(self) -> List[Dict[str, Any]]:
        """Get the log of all executed commands."""
        return self._execution_log.copy()
    
    def _log_execution(self, result: Dict[str, Any], start_time: float):
        """Log command execution for audit purposes."""
        log_entry = {
            'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
            'command': result.get('command', ''),
            'success': result.get('success', False),
            'exit_code': result.get('exit_code', -1),
            'duration': result.get('duration', 0.0),
            'safety_status': result.get('safety_check', 'unknown'),
            'timed_out': result.get('timed_out', False),
        }
        self._execution_log.append(log_entry)
        
        # Keep log size manageable
        if len(self._execution_log) > 1000:
            self._execution_log = self._execution_log[-500:]
    
    def run_commands_sequentially(
        self,
        commands: List[str],
        stop_on_failure: bool = True,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """Run multiple commands sequentially.
        
        Args:
            commands: List of commands to run
            stop_on_failure: Stop if any command fails
            **kwargs: Arguments passed to run_command
            
        Returns:
            List of results for each command
        """
        results = []
        
        for command in commands:
            result = self.run_command(command, **kwargs)
            results.append(result)
            
            if stop_on_failure and not result['success']:
                break
        
        return results


# Import os at module level for the run_command method
import os
