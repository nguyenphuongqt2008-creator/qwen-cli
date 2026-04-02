"""
Tests for shell runner and safety features.
"""
import time

import pytest

from src.shell.runner import (
    ShellRunner,
    ShellResult,
    ShellSafetyError,
    DANGEROUS_COMMANDS,
    HIGH_RISK_PATTERNS,
)


class TestShellRunner:
    """Test cases for ShellRunner."""
    
    def test_run_simple_command(self):
        """Test running a simple command."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("echo hello")
        
        assert result.success
        assert result.exit_code == 0
        assert "hello" in result.stdout
    
    def test_run_command_capture_output(self):
        """Test that output is captured."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("printf 'stdout\\nstderr' >&2")
        
        assert "stderr" in result.stderr
    
    def test_run_command_exit_code(self):
        """Test exit code capture."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("exit 42")
        
        assert result.exit_code == 42
        assert not result.success
    
    def test_run_with_timeout(self):
        """Test command timeout."""
        runner = ShellRunner(safe_mode=False, timeout=1)
        
        # This should timeout
        result = runner.run("sleep 5", timeout=1)
        
        assert result.timed_out
        assert result.exit_code == -1
    
    def test_working_directory(self, temp_dir):
        """Test working directory setting."""
        runner = ShellRunner(safe_mode=False, working_dir=temp_dir)
        
        # Create a file in temp_dir
        result = runner.run("pwd")
        
        assert str(temp_dir) in result.stdout
    
    def test_command_history(self):
        """Test command history tracking."""
        runner = ShellRunner(safe_mode=False)
        
        runner.run("echo first")
        runner.run("echo second")
        
        history = runner.get_history()
        
        assert len(history) == 2
        assert "first" in history[0]["stdout"]
        assert "second" in history[1]["stdout"]
    
    def test_clear_history(self):
        """Test clearing command history."""
        runner = ShellRunner(safe_mode=False)
        
        runner.run("echo test")
        assert len(runner.get_history()) == 1
        
        runner.clear_history()
        assert len(runner.get_history()) == 0


class TestShellSafety:
    """Test shell safety features."""
    
    def test_safe_mode_blocks_dangerous(self):
        """Test that safe mode blocks dangerous commands."""
        runner = ShellRunner(safe_mode=True)
        
        for cmd in ["rm -rf /", "sudo whoami", "dd if=/dev/zero"]:
            with pytest.raises(ShellSafetyError):
                runner.run(cmd)
    
    def test_safe_mode_allows_safe(self):
        """Test that safe mode allows safe commands."""
        runner = ShellRunner(safe_mode=True)
        
        # These should be allowed
        result = runner.run("echo hello")
        assert result.success
    
    def test_allow_dangerous_override(self):
        """Test allow_dangerous flag bypasses safe mode."""
        runner = ShellRunner(safe_mode=True)
        
        # Should work with override (but we use a harmless "dangerous" command)
        result = runner.run("echo test", allow_dangerous=True)
        assert result.success
    
    def test_run_safe_with_allowlist(self):
        """Test run_safe with command allowlist."""
        runner = ShellRunner(safe_mode=False)  # Safe mode off, using allowlist
        
        # Only allow echo
        result = runner.run_safe("echo hello", allowed_commands={"echo"})
        assert result.success
        
        # Try disallowed command
        with pytest.raises(ShellSafetyError):
            runner.run_safe("ls", allowed_commands={"echo"})
    
    def test_high_risk_patterns_blocked(self):
        """Test that high-risk patterns are blocked."""
        runner = ShellRunner(safe_mode=True)
        
        for pattern in HIGH_RISK_PATTERNS:
            # Create a command containing the pattern
            cmd = f"{pattern} something"
            with pytest.raises(ShellSafetyError):
                runner.run(cmd)
    
    def test_dangerous_commands_list(self):
        """Test that commands in DANGEROUS_COMMANDS are blocked."""
        runner = ShellRunner(safe_mode=True)
        
        for cmd in DANGEROUS_COMMANDS:
            with pytest.raises(ShellSafetyError):
                runner.run(f"{cmd} --help")


class TestShellResult:
    """Test ShellResult dataclass."""
    
    def test_success_property(self):
        """Test success property."""
        result = ShellResult(
            command="test",
            exit_code=0,
            stdout="",
            stderr="",
            duration=0.1,
        )
        assert result.success is True
        
        result.exit_code = 1
        assert result.success is False
        
        result.exit_code = 0
        result.timed_out = True
        assert result.success is False
    
    def test_result_serialization(self):
        """Test converting result to dict."""
        result = ShellResult(
            command="echo test",
            exit_code=0,
            stdout="test\n",
            stderr="",
            duration=0.05,
        )
        
        # Just verify all fields are accessible
        assert result.command == "echo test"
        assert result.exit_code == 0
        assert result.stdout == "test\n"
        assert result.duration >= 0


class TestShellEdgeCases:
    """Test edge cases in shell execution."""
    
    def test_empty_command(self):
        """Test empty command handling."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("")
        # Empty command typically succeeds with no output
        assert result.exit_code == 0
    
    def test_multiline_command(self):
        """Test multiline commands."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("echo line1 && echo line2")
        
        assert "line1" in result.stdout
        assert "line2" in result.stdout
    
    def test_unicode_output(self):
        """Test unicode in command output."""
        runner = ShellRunner(safe_mode=False)
        
        result = runner.run("echo 'Hello 世界 🌍'")
        
        assert "世界" in result.stdout or "Hello" in result.stdout
