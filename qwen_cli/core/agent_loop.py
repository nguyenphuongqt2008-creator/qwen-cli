"""Main agent loop that orchestrates all components."""

import time
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config
from .provider import ProviderClient
from .repo_scanner import RepoScanner
from .context_builder import ContextBuilder
from .planner import Planner
from .patch_generator import PatchGenerator
from .patch_applier import PatchApplier
from .shell_runner import ShellRunner, ShellSafetyConfig
from .verifier import Verifier
from .retry_controller import RetryController, RetryPolicy, RetryState, RetryDecision
from .report_writer import ReportWriter


@dataclass
class AgentLoopResult:
    """Result of a complete agent loop execution."""
    success: bool
    attempts: int
    patches_generated: int
    commands_executed: int
    duration: float
    error_message: str = ""
    artifacts_dir: str = ""
    artifacts: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'success': self.success,
            'attempts': self.attempts,
            'patches_generated': self.patches_generated,
            'commands_executed': self.commands_executed,
            'duration': self.duration,
            'error_message': self.error_message,
            'artifacts_dir': self.artifacts_dir,
            'artifacts': self.artifacts,
        }


class AgentLoop:
    """Orchestrates the complete autonomous coding agent loop.
    
    The agent loop follows this process:
    1. Analyze repository and build context
    2. Generate a plan for the task
    3. Generate patches based on the plan
    4. Apply patches with backup
    5. Verify the changes work
    6. If verification fails, retry with modified approach (bounded)
    7. Write comprehensive report
    
    This is what makes it a true coding agent rather than just a chat interface -
    the verification-driven execution with bounded retries.
    """
    
    def __init__(
        self,
        provider: ProviderClient,
        token: str,
        config: Config,
        max_attempts: int = 3,
        overall_timeout: float = 300.0,
        allow_dangerous: bool = False,
        dry_run: bool = False,
        verbose: bool = False,
    ):
        self.provider = provider
        self.token = token
        self.config = config
        self.max_attempts = max_attempts
        self.overall_timeout = overall_timeout
        self.allow_dangerous = allow_dangerous
        self.dry_run = dry_run
        self.verbose = verbose
        
        # Initialize components
        self.scanner = RepoScanner()
        self.context_builder = ContextBuilder()
        self.planner = Planner(provider, token)
        self.patch_generator = PatchGenerator(provider, token)
        self.patch_applier = PatchApplier()
        
        shell_config = ShellSafetyConfig(
            default_timeout=config.shell_timeout,
        )
        self.shell_runner = ShellRunner(shell_config)
        self.verifier = Verifier(self.shell_runner)
        
        retry_policy = RetryPolicy(
            max_attempts=max_attempts,
            overall_timeout=overall_timeout,
        )
        self.retry_controller = RetryController(retry_policy)
        
        self.report_writer = ReportWriter()
        
        # State tracking
        self._start_time: Optional[float] = None
        self._run_id: Optional[str] = None
        self._run_dir: Optional[Path] = None
        self._patches_applied: List[Dict[str, Any]] = []
        self._verification_results: List[Dict[str, Any]] = []
    
    def run(self, task: str) -> AgentLoopResult:
        """Execute the full agent loop for the given task.
        
        Args:
            task: The task description to complete
            
        Returns:
            AgentLoopResult with success status and metadata
        """
        self._start_time = time.time()
        
        # Create run directory for artifacts
        self._run_dir, self._run_id = self.report_writer.create_run_directory(task)
        
        try:
            # Step 1: Analyze repository
            repo_info = self.scanner.scan_repo(".")
            context = self.context_builder.build_context(repo_info, task)
            
            # Step 2: Generate plan
            plan = self.planner.generate_plan(task, context)
            
            # Save plan to artifacts
            plan_path = self._run_dir / "plan.md"
            with open(plan_path, 'w') as f:
                f.write(plan)
            
            # Step 3-6: Execute with retry loop
            result = self._execute_with_retry(task, context, plan)
            
            # Step 7: Write report
            report_path = self.report_writer.write_report(
                run_id=self._run_id,
                task=task,
                result=result.to_dict(),
                patches=self._patches_applied,
                verification_results=self._verification_results,
                execution_log=self.shell_runner.get_execution_log(),
            )
            
            # Collect artifact paths
            artifacts = list(self.report_writer.get_artifact_paths(self._run_id).keys())
            
            return AgentLoopResult(
                success=result['success'],
                attempts=result.get('attempts', 1),
                patches_generated=len(self._patches_applied),
                commands_executed=len(self.shell_runner.get_execution_log()),
                duration=time.time() - self._start_time,
                error_message=result.get('error', ''),
                artifacts_dir=str(self._run_dir),
                artifacts=artifacts,
            )
            
        except Exception as e:
            # Write error report
            error_result = {
                'success': False,
                'error': str(e),
                'attempts': 1,
            }
            
            self.report_writer.write_report(
                run_id=self._run_id,
                task=task,
                result=error_result,
            )
            
            return AgentLoopResult(
                success=False,
                attempts=1,
                patches_generated=0,
                commands_executed=0,
                duration=time.time() - self._start_time,
                error_message=str(e),
                artifacts_dir=str(self._run_dir),
                artifacts=['report.json'],
            )
    
    def _execute_with_retry(
        self,
        task: str,
        context: str,
        plan: str,
    ) -> Dict[str, Any]:
        """Execute the patch generation and verification loop with retries."""
        
        state = RetryState(max_attempts=self.max_attempts)
        self.retry_controller.start()
        
        while state.can_retry():
            elapsed = time.time() - self._start_time
            if elapsed > self.overall_timeout:
                return {
                    'success': False,
                    'error': f'Timeout after {elapsed:.1f}s',
                    'attempts': state.attempt,
                }
            
            state.attempt += 1
            
            # Generate patches
            patches = self.patch_generator.generate_patches(task, context)
            
            if not patches:
                if state.attempt >= self.max_attempts:
                    return {
                        'success': False,
                        'error': 'No patches generated',
                        'attempts': state.attempt,
                    }
                continue
            
            # Apply patches
            applied_successfully = True
            for patch in patches:
                if self.dry_run:
                    preview = self.patch_applier.preview_patch(
                        patch['file_path'],
                        patch['diff']
                    )
                    if self.verbose:
                        print(f"[DRY RUN] Would patch {patch['file_path']}")
                else:
                    result = self.patch_applier.apply_patch(
                        patch['file_path'],
                        patch['diff'],
                        create_backup=True,
                    )
                    
                    if not result['success']:
                        applied_successfully = False
                        state.errors.append(f"Patch failed: {result.get('error', '')}")
                        break
                    
                    self._patches_applied.append({
                        **patch,
                        'applied': True,
                        'backup_path': result.get('backup_path'),
                        'changes': result.get('changes', {}),
                    })
            
            if not applied_successfully:
                if self.verbose:
                    print(f"Attempt {state.attempt}: Patch application failed")
                continue
            
            # Verify the changes
            verification = self.verifier.verify(task)
            self._verification_results.append(verification.to_dict())
            
            if verification.success:
                return {
                    'success': True,
                    'attempts': state.attempt,
                    'verification_evidence': verification.evidence,
                }
            
            # Verification failed - decide whether to retry
            decision, reason = self.retry_controller.should_retry(
                state,
                verification.error_message,
                verification.to_dict()
            )
            
            if decision == RetryDecision.STOP:
                return {
                    'success': False,
                    'error': f'Verification failed: {verification.error_message[:200]}. Stopped: {reason}',
                    'attempts': state.attempt,
                }
            
            if self.verbose:
                print(f"Attempt {state.attempt}: Verification failed, retrying... ({reason})")
            
            # Wait before retry
            self.retry_controller.wait_before_retry(state.attempt)
        
        return {
            'success': False,
            'error': f'Max attempts ({self.max_attempts}) reached',
            'attempts': state.attempt,
        }
