"""
Verifier module for checking task completion.

This module provides verification capabilities to ensure
that agent actions actually achieve the desired results.
"""
from typing import Dict, List, Optional


class Verifier:
    """
    Verifies that tasks are completed correctly.
    
    Responsibilities:
    - Run tests and checks
    - Validate outputs
    - Compare expected vs actual results
    - Report verification status
    
    Note: This is a placeholder that will be integrated
    with more sophisticated verification logic.
    """
    
    def __init__(self):
        self.checks_run: List[Dict] = []
    
    def verify(
        self, 
        task: str, 
        context: Dict
    ) -> tuple[bool, str]:
        """
        Verify if a task was completed successfully.
        
        Args:
            task: Original task description
            context: Context including command results, patches, etc.
            
        Returns:
            Tuple of (success, message)
        """
        # Basic verification - check if there were errors
        errors = context.get("errors", [])
        if errors:
            return False, f"Verification failed: {', '.join(errors)}"
        
        # Check command results
        commands_run = context.get("commands_run", [])
        if commands_run:
            last_cmd = commands_run[-1]
            if not last_cmd.get("success", True):
                return False, f"Last command failed: {last_cmd.get('command', 'unknown')}"
        
        # If we have patches applied without errors, consider success
        patches_applied = context.get("patches_applied", [])
        if patches_applied:
            return True, f"Successfully applied {len(patches_applied)} patch(es)"
        
        return True, "Task completed without errors"
    
    def add_check(self, name: str, passed: bool, details: str = "") -> None:
        """Record a verification check."""
        self.checks_run.append({
            "name": name,
            "passed": passed,
            "details": details,
        })
    
    def get_summary(self) -> Dict:
        """Get verification summary."""
        total = len(self.checks_run)
        passed = sum(1 for c in self.checks_run if c["passed"])
        
        return {
            "total_checks": total,
            "passed": passed,
            "failed": total - passed,
            "checks": self.checks_run,
        }
