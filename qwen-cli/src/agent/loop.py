"""
Agent Loop - The autonomous coding agent core.

Implements the main loop:
1. Inspect repository
2. Build context
3. Ask model for plan
4. Ask model for patch/commands
5. Execute and verify
6. Retry on failure (bounded)
7. Generate report
"""
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..provider.client import ProviderClient, ProviderConfig, ChatMessage, ChatResponse
from ..repo.scanner import RepoScanner
from ..shell.runner import ShellRunner, ShellResult
from .patcher import PatchGenerator, PatchApplier, PatchResult
from .planner import Planner
from .verifier import Verifier


@dataclass
class AgentState:
    """Current state of the agent."""
    task: str = ""
    iteration: int = 0
    max_iterations: int = 5
    plan: Optional[str] = None
    patches_applied: List[str] = field(default_factory=list)
    commands_run: List[Dict] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    success: bool = False
    start_time: float = 0.0
    end_time: float = 0.0
    
    @property
    def duration(self) -> float:
        """Total duration in seconds."""
        if self.end_time:
            return self.end_time - self.start_time
        return time.time() - self.start_time
    
    def to_dict(self) -> Dict[str, Any]:
        """Serialize state for artifacts."""
        return {
            "task": self.task,
            "iteration": self.iteration,
            "max_iterations": self.max_iterations,
            "plan": self.plan,
            "patches_applied": self.patches_applied,
            "commands_run": self.commands_run,
            "errors": self.errors,
            "success": self.success,
            "duration": self.duration,
            "start_time": datetime.fromtimestamp(self.start_time).isoformat() if self.start_time else None,
        }


class AgentLoop:
    """
    Main autonomous coding agent loop.
    
    This is the core intelligence that:
    - Understands tasks
    - Plans approach
    - Generates and applies patches
    - Runs commands/tests
    - Verifies results
    - Retries on failure
    
    The loop is verification-driven: success is determined by
    actual command results, not model claims.
    """
    
    SYSTEM_PROMPT = """You are an expert coding assistant. You help developers by:
1. Understanding their tasks clearly
2. Creating detailed plans before acting
3. Writing correct, tested code
4. Following best practices for the detected tech stack

When proposing changes:
- Use clear, minimal diffs
- Explain your reasoning
- Include tests when appropriate
- Consider edge cases

Format patches as:
```patch <filepath>
<new file content>
```

For shell commands, be explicit about what each command does."""

    def __init__(
        self,
        provider_client: ProviderClient,
        working_dir: str,
        max_iterations: int = 5,
        dry_run: bool = False,
    ):
        self.client = provider_client
        self.working_dir = Path(working_dir)
        self.max_iterations = max_iterations
        self.dry_run = dry_run
        
        # Initialize components
        self.scanner = RepoScanner(str(working_dir))
        self.shell = ShellRunner(working_dir=self.working_dir)
        self.patch_generator = PatchGenerator()
        self.patch_applier = PatchApplier(str(working_dir))
        self.planner = Plannner()
        self.verifier = Verifier()
        
        # State
        self.state = AgentState()
        self.conversation_history: List[ChatMessage] = []
    
    def run(self, task: str) -> AgentState:
        """
        Run the agent loop for a task.
        
        Args:
            task: Natural language task description
            
        Returns:
            Final agent state
        """
        self.state = AgentState(
            task=task,
            max_iterations=self.max_iterations,
            start_time=time.time(),
        )
        
        try:
            # Phase 1: Inspect and understand
            self._inspect_repo()
            
            # Phase 2: Create plan
            self._create_plan()
            
            # Phase 3: Execute loop
            while self.state.iteration < self.state.max_iterations:
                self.state.iteration += 1
                
                # Generate patch or commands
                response = self._generate_solution()
                
                # Apply patches
                if not self.dry_run:
                    patches = self._extract_and_apply_patches(response)
                    if patches.applied:
                        self.state.patches_applied.extend(patches.applied)
                
                # Run verification commands
                commands = self._extract_commands(response)
                for cmd in commands:
                    result = self._run_command(cmd)
                    self.state.commands_run.append({
                        "command": cmd,
                        "exit_code": result.exit_code,
                        "stdout": result.stdout[:500] if result.stdout else "",
                        "stderr": result.stderr[:500] if result.stderr else "",
                        "success": result.success,
                    })
                
                # Verify success
                if self._verify_success():
                    self.state.success = True
                    break
                
            # Phase 4: Generate report
            self._generate_report()
            
        except Exception as e:
            self.state.errors.append(str(e))
        
        finally:
            self.state.end_time = time.time()
        
        return self.state
    
    def _inspect_repo(self) -> None:
        """Inspect repository and build initial context."""
        info = self.scanner.scan()
        context = f"Repository Info:\n{info.to_summary()}"
        
        self.conversation_history.append(
            ChatMessage(role="system", content=self.SYSTEM_PROMPT)
        )
        self.conversation_history.append(
            ChatMessage(role="user", content=f"Context:\n{context}")
        )
    
    def _create_plan(self) -> None:
        """Ask model to create a plan for the task."""
        plan_prompt = f"""Given this task: {self.state.task}

Please create a detailed plan including:
1. What files need to be modified or created
2. What changes are needed
3. How to verify the changes work
4. Any potential risks or considerations
"""
        
        response = self.client.chat(
            messages=[ChatMessage(role="user", content=plan_prompt)],
            system_prompt=self.SYSTEM_PROMPT,
        )
        
        self.state.plan = response.content
        self.conversation_history.append(
            ChatMessage(role="assistant", content=response.content)
        )
    
    def _generate_solution(self) -> str:
        """Generate solution (patches/commands) for current iteration."""
        # Build prompt with current state
        error_context = ""
        if self.state.errors:
            error_context = f"\nPrevious errors encountered:\n" + "\n".join(self.state.errors)
        
        if self.state.commands_run:
            last_cmd = self.state.commands_run[-1]
            if not last_cmd["success"]:
                error_context += f"\nLast command failed: {last_cmd['command']}\nExit code: {last_cmd['exit_code']}\nStderr: {last_cmd['stderr']}"
        
        prompt = f"""Task: {self.state.task}
Iteration: {self.state.iteration}/{self.state.max_iterations}
Plan: {self.state.plan}
{error_context}

Please provide:
1. Code patches for files that need to change
2. Shell commands to verify the changes

Use the patch format:
```patch <filepath>
<new content>
```
"""
        
        response = self.client.chat(
            messages=self.conversation_history + [ChatMessage(role="user", content=prompt)],
        )
        
        self.conversation_history.append(
            ChatMessage(role="assistant", content=response.content)
        )
        
        return response.content
    
    def _extract_and_apply_patches(self, response: str) -> PatchResult:
        """Extract patches from response and apply them."""
        try:
            patches = self.patch_generator.parse_patch_response(response)
            
            if self.dry_run:
                # Just preview, don't apply
                result = PatchResult(
                    success=True,
                    patches=[
                        self.patch_applier.preview_patch(fp, content)
                        for fp, content in patches
                    ],
                    applied=[],
                    failed=[],
                    rolled_back=[],
                )
            else:
                result = self.patch_applier.apply_patches(patches)
            
            return result
            
        except Exception as e:
            self.state.errors.append(f"Patch error: {e}")
            return PatchResult(
                success=False,
                patches=[],
                applied=[],
                failed=[],
                rolled_back=[],
                error=str(e),
            )
    
    def _extract_commands(self, response: str) -> List[str]:
        """Extract shell commands from response."""
        import re
        
        # Look for commands in code blocks marked as shell/bash
        pattern = r'```(?:shell|bash|sh)?\s*\n([^`]+?)```'
        matches = re.findall(pattern, response, re.DOTALL)
        
        commands = []
        for match in matches:
            # Split by newlines, filter empty lines and comments
            for line in match.strip().split("\n"):
                line = line.strip()
                if line and not line.startswith("#"):
                    commands.append(line)
        
        return commands
    
    def _run_command(self, command: str) -> ShellResult:
        """Run a shell command safely."""
        try:
            return self.shell.run(command, check=False)
        except Exception as e:
            return ShellResult(
                command=command,
                exit_code=-1,
                stdout="",
                stderr=str(e),
                duration=0,
                timed_out=False,
            )
    
    def _verify_success(self) -> bool:
        """Verify if the task was completed successfully."""
        # Check if there were any errors
        if self.state.errors:
            return False
        
        # Check if all commands succeeded
        if self.state.commands_run:
            last_cmd = self.state.commands_run[-1]
            if not last_cmd.get("success", False):
                return False
        
        # If we have patches applied and no errors, consider it success
        # A more sophisticated verifier would run specific tests
        return len(self.state.patches_applied) > 0 or len(self.state.commands_run) > 0
    
    def _generate_report(self) -> None:
        """Generate final report."""
        # This is handled by ReportWriter externally
        pass
    
    def get_artifacts(self) -> Dict[str, Any]:
        """Get all artifacts from the run."""
        return {
            "state": self.state.to_dict(),
            "conversation": [
                {"role": m.role, "content": m.content[:1000]}  # Truncate for readability
                for m in self.conversation_history
            ],
            "shell_history": self.shell.get_history(),
            "patches": [
                {
                    "filepath": p.filepath,
                    "diff": p.diff,
                    "changes": p.changes_summary,
                }
                for p in self.patch_applier.backups.keys()
            ] if not self.dry_run else [],
        }
