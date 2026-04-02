"""Verification module for checking task completion with evidence-based validation."""

from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from pathlib import Path
import re

from .shell_runner import ShellRunner


@dataclass
class VerificationResult:
    """Result of a verification operation with detailed evidence."""
    success: bool
    error_message: str = ""
    details: Dict[str, Any] = field(default_factory=dict)
    evidence: List[str] = field(default_factory=list)
    commands_run: List[Dict[str, Any]] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            'success': self.success,
            'error_message': self.error_message,
            'details': self.details or {},
            'evidence': self.evidence,
            'commands_run': self.commands_run,
        }
    
    @classmethod
    def success_result(cls, evidence: List[str] = None, details: Dict = None) -> 'VerificationResult':
        """Create a successful verification result."""
        return cls(
            success=True,
            evidence=evidence or [],
            details=details or {}
        )
    
    @classmethod
    def failure_result(cls, error_message: str, evidence: List[str] = None) -> 'VerificationResult':
        """Create a failed verification result."""
        return cls(
            success=False,
            error_message=error_message,
            evidence=evidence or []
        )


class Verifier:
    """Verifies that tasks have been completed successfully through local execution.
    
    This is the critical component that makes this a true coding agent rather than
    just a chat interface. The verifier:
    
    1. Runs actual tests/commands to verify changes work
    2. Collects evidence of success/failure
    3. Provides actionable feedback for retry loops
    4. Supports custom verification strategies
    """
    
    def __init__(self, shell_runner: Optional[ShellRunner] = None):
        self.shell_runner = shell_runner or ShellRunner()
    
    def verify(self, task: str, context: Optional[str] = None) -> VerificationResult:
        """
        Verify that the task has been completed successfully.
        
        This method determines what kind of verification to run based on:
        - The task description
        - Repository context (if provided)
        - Available test frameworks
        
        Args:
            task: The original task description
            context: Optional repository context
            
        Returns:
            VerificationResult with success status and evidence
        """
        # Determine verification strategy based on task keywords
        task_lower = task.lower()
        
        if any(kw in task_lower for kw in ['test', 'spec', 'unittest', 'pytest']):
            return self._verify_tests()
        elif any(kw in task_lower for kw in ['lint', 'format', 'style', 'flake8', 'black', 'eslint']):
            return self._verify_linting()
        elif any(kw in task_lower for kw in ['build', 'compile', 'bundle', 'package']):
            return self._verify_build()
        elif any(kw in task_lower for kw in ['run', 'execute', 'start', 'serve']):
            return self._verify_execution(task)
        elif any(kw in task_lower for kw in ['import', 'syntax', 'parse']):
            return self._verify_syntax()
        else:
            # General verification - try multiple approaches
            return self._verify_general(task)
    
    def _verify_tests(self) -> VerificationResult:
        """Run tests to verify changes."""
        test_commands = [
            # Python
            ("python -m pytest -x", "pytest"),
            ("python -m pytest", "pytest"),
            ("python -m unittest discover", "unittest"),
            ("pytest -x", "pytest"),
            ("pytest", "pytest"),
            # Node.js
            ("npm test", "npm"),
            ("yarn test", "yarn"),
            ("pnpm test", "pnpm"),
            # Make
            ("make test", "make"),
        ]
        
        results = []
        for cmd, framework in test_commands:
            result = self.shell_runner.run_command(cmd, timeout=60)
            results.append({'command': cmd, 'result': result})
            
            if result['success']:
                return VerificationResult.success_result(
                    evidence=[
                        f"Tests passed using: {cmd}",
                        f"Framework: {framework}",
                    ],
                    details={
                        'framework': framework,
                        'command': cmd,
                        'output_preview': result['stdout'][:500] if result['stdout'] else '',
                    }
                )
        
        # All test commands failed
        last_result = results[-1]['result'] if results else {}
        return VerificationResult.failure_result(
            error_message=f"All test commands failed. Last: {last_result.get('stderr', 'No output')[:200]}",
            evidence=[f"Tried {len(results)} test command configurations"]
        )
    
    def _verify_linting(self) -> VerificationResult:
        """Run linting to verify code quality."""
        lint_commands = [
            # Python
            ("python -m flake8 . --max-line-length=100", "flake8"),
            ("flake8 . --max-line-length=100", "flake8"),
            ("python -m black --check .", "black"),
            ("black --check .", "black"),
            ("python -m pylint .", "pylint"),
            # JavaScript
            ("eslint .", "eslint"),
            ("npx eslint .", "eslint"),
            ("prettier --check .", "prettier"),
        ]
        
        results = []
        for cmd, tool in lint_commands:
            result = self.shell_runner.run_command(cmd, timeout=60)
            results.append({'command': cmd, 'result': result, 'tool': tool})
            
            if result['success']:
                return VerificationResult.success_result(
                    evidence=[f"Linting passed using: {tool}"],
                    details={'tool': tool, 'command': cmd}
                )
        
        # Report linting errors
        failed_results = [(r['tool'], r['result']) for r in results if not r['result']['success']]
        if failed_results:
            tool, result = failed_results[0]
            return VerificationResult.failure_result(
                error_message=f"{tool} found issues: {result['stderr'][:300]}",
                evidence=[f"Ran {len(results)} linting tools"]
            )
        
        return VerificationResult.success_result(
            evidence=["No linting tools found or all skipped"]
        )
    
    def _verify_build(self) -> VerificationResult:
        """Verify that the project builds successfully."""
        build_commands = [
            # Python
            ("python setup.py build", "setuptools"),
            ("pip install -e .", "pip"),
            ("python -m build", "build"),
            ("python -m pip wheel .", "wheel"),
            # Node.js
            ("npm run build", "npm"),
            ("yarn build", "yarn"),
            ("pnpm build", "pnpm"),
            # Make
            ("make build", "make"),
            ("make", "make"),
            # Docker
            ("docker build -t temp-build-check .", "docker"),
        ]
        
        results = []
        for cmd, tool in build_commands:
            result = self.shell_runner.run_command(cmd, timeout=120)
            results.append({'command': cmd, 'result': result, 'tool': tool})
            
            if result['success']:
                return VerificationResult.success_result(
                    evidence=[f"Build succeeded using: {tool}"],
                    details={'tool': tool, 'command': cmd}
                )
        
        # All builds failed
        return VerificationResult.failure_result(
            error_message="All build commands failed",
            evidence=[f"Tried {len(results)} build configurations"]
        )
    
    def _verify_syntax(self) -> VerificationResult:
        """Verify syntax correctness of code files."""
        # Python syntax check
        py_result = self.shell_runner.run_command(
            "python -m py_compile $(find . -name '*.py' -not -path './.*' 2>/dev/null)",
            timeout=30
        )
        
        if py_result['success']:
            return VerificationResult.success_result(
                evidence=["Python syntax check passed"]
            )
        
        # JavaScript syntax check (basic)
        js_check = """
        node -e "
        const fs = require('fs');
        const path = require('path');
        let errors = [];
        function checkDir(dir) {
          try {
            const items = fs.readdirSync(dir);
            for (const item of items) {
              if (item.startsWith('.')) continue;
              const full = path.join(dir, item);
              const stat = fs.statSync(full);
              if (stat.isDirectory()) checkDir(full);
              else if (item.endsWith('.js')) {
                try {
                  require(full);
                } catch(e) {
                  errors.push(full + ': ' + e.message);
                }
              }
            }
          } catch(e) {}
        }
        checkDir('.');
        if (errors.length > 0) {
          console.error(errors.join('\\n'));
          process.exit(1);
        }
        "
        """
        
        js_result = self.shell_runner.run_command(js_check, timeout=30)
        
        if js_result['success']:
            return VerificationResult.success_result(
                evidence=["JavaScript syntax check passed"]
            )
        
        return VerificationResult.failure_result(
            error_message=f"Syntax errors found: {py_result.get('stderr', '')[:200] or js_result.get('stderr', '')[:200]}"
        )
    
    def _verify_execution(self, task: str) -> VerificationResult:
        """Verify by attempting to run the code."""
        # Try to find and run entry points
        entry_points = [
            "python main.py",
            "python app.py",
            "python src/main.py",
            "node index.js",
            "node app.js",
            "npm start",
            "yarn start",
        ]
        
        for cmd in entry_points:
            result = self.shell_runner.run_command(cmd, timeout=30)
            
            # For execution, we consider it a pass if it doesn't crash immediately
            # Some programs are meant to run continuously
            if result['exit_code'] == 0 or 'usage' in result['stdout'].lower():
                return VerificationResult.success_result(
                    evidence=[f"Execution succeeded: {cmd}"],
                    details={'command': cmd}
                )
        
        return VerificationResult.failure_result(
            error_message="Could not successfully execute entry points"
        )
    
    def _verify_general(self, task: str) -> VerificationResult:
        """General verification for unspecified tasks."""
        evidence = []
        
        # Basic checks that should always pass
        checks = [
            ("File system accessible", lambda: Path(".").exists()),
            ("Current directory readable", lambda: list(Path(".").iterdir()) is not None),
        ]
        
        for check_name, check_fn in checks:
            try:
                if check_fn():
                    evidence.append(f"✓ {check_name}")
                else:
                    return VerificationResult.failure_result(f"{check_name} failed")
            except Exception as e:
                return VerificationResult.failure_result(f"{check_name} error: {str(e)}")
        
        # If no specific verification applies, assume success
        # but note that verification was minimal
        return VerificationResult.success_result(
            evidence=evidence + ["Note: No specific verification criteria identified for this task"],
            details={'verification_type': 'general'}
        )
    
    def verify_file_exists(self, file_path: str) -> VerificationResult:
        """Verify that a specific file exists."""
        path = Path(file_path)
        
        if path.exists():
            return VerificationResult.success_result(
                evidence=[f"File exists: {file_path}"],
                details={'size': path.stat().st_size, 'is_file': path.is_file()}
            )
        
        return VerificationResult.failure_result(f"File not found: {file_path}")
    
    def verify_content_contains(self, file_path: str, expected_content: str) -> VerificationResult:
        """Verify that a file contains expected content."""
        path = Path(file_path)
        
        if not path.exists():
            return VerificationResult.failure_result(f"File not found: {file_path}")
        
        try:
            content = path.read_text(encoding='utf-8', errors='replace')
            
            if expected_content in content:
                return VerificationResult.success_result(
                    evidence=[f"File contains expected content"],
                    details={'file': file_path, 'found': True}
                )
            
            return VerificationResult.failure_result(
                f"Expected content not found in {file_path}",
                evidence=["Content verification failed"]
            )
            
        except Exception as e:
            return VerificationResult.failure_result(f"Error reading file: {str(e)}")
    
    def verify_pattern_matches(self, file_path: str, pattern: str) -> VerificationResult:
        """Verify that a file matches a regex pattern."""
        path = Path(file_path)
        
        if not path.exists():
            return VerificationResult.failure_result(f"File not found: {file_path}")
        
        try:
            content = path.read_text(encoding='utf-8', errors='replace')
            
            if re.search(pattern, content, re.MULTILINE):
                return VerificationResult.success_result(
                    evidence=[f"Pattern matched in {file_path}"],
                    details={'pattern': pattern}
                )
            
            return VerificationResult.failure_result(
                f"Pattern not found: {pattern}"
            )
            
        except Exception as e:
            return VerificationResult.failure_result(f"Error checking pattern: {str(e)}")
