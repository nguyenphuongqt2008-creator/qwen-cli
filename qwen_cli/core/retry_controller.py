"""Retry controller with bounded, evidence-based retry logic."""

import time
from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field
from enum import Enum


class RetryDecision(Enum):
    """Decision for whether to retry."""
    RETRY = "retry"
    STOP = "stop"
    MODIFY_AND_RETRY = "modify_and_retry"


@dataclass
class RetryState:
    """Tracks state across retry attempts."""
    attempt: int = 0
    max_attempts: int = 3
    total_duration: float = 0.0
    errors: List[str] = field(default_factory=list)
    evidence: List[Dict[str, Any]] = field(default_factory=list)
    last_result: Optional[Dict[str, Any]] = None
    
    def can_retry(self) -> bool:
        return self.attempt < self.max_attempts
    
    def record_attempt(self, result: Dict[str, Any], error: str = None):
        self.attempt += 1
        self.last_result = result
        if error:
            self.errors.append(error)
        if result:
            self.evidence.append(result)


@dataclass
class RetryPolicy:
    """Configuration for retry behavior."""
    max_attempts: int = 3
    initial_delay: float = 1.0
    max_delay: float = 30.0
    exponential_base: float = 2.0
    jitter: bool = True
    
    # Evidence-based retry settings
    require_evidence_of_failure: bool = True
    stop_on_repeated_same_error: bool = True
    max_same_error_count: int = 2
    
    # Timeout settings
    overall_timeout: float = 300.0  # 5 minutes total
    per_attempt_timeout: float = 60.0


class RetryController:
    """Manages retry logic with bounded attempts and evidence-based decisions.
    
    This controller ensures retries are:
    1. Bounded - limited number of attempts
    2. Time-bounded - overall timeout enforced
    3. Evidence-based - only retries when there's meaningful failure evidence
    4. Intelligent - avoids repeating the same failing approach
    """
    
    def __init__(self, policy: Optional[RetryPolicy] = None):
        self.policy = policy or RetryPolicy()
        self._start_time: Optional[float] = None
    
    def should_retry(
        self,
        state: RetryState,
        error_message: str = None,
        verification_result: Optional[Dict[str, Any]] = None
    ) -> tuple[RetryDecision, str]:
        """Determine whether to retry based on current state and evidence.
        
        Args:
            state: Current retry state
            error_message: Error from the last attempt
            verification_result: Verification result if available
            
        Returns:
            Tuple of (decision, reason)
        """
        # Check hard limits first
        if not state.can_retry():
            return RetryDecision.STOP, f"Max attempts ({self.policy.max_attempts}) reached"
        
        elapsed = time.time() - self._start_time if self._start_time else 0
        if elapsed > self.policy.overall_timeout:
            return RetryDecision.STOP, f"Overall timeout ({self.policy.overall_timeout}s) exceeded"
        
        # Check for repeated same errors
        if self.policy.stop_on_repeated_same_error and error_message:
            same_error_count = sum(
                1 for e in state.errors[-self.policy.max_same_error_count:]
                if error_message[:100] in e[:100]  # Compare first 100 chars
            )
            if same_error_count >= self.policy.max_same_error_count:
                return RetryDecision.STOP, f"Same error repeated {same_error_count} times"
        
        # Check verification result for evidence of failure
        if verification_result and not verification_result.get('success', True):
            if self.policy.require_evidence_of_failure:
                evidence = verification_result.get('evidence', [])
                if not evidence:
                    return RetryDecision.STOP, "No evidence of what went wrong"
            
            # Analyze the type of failure
            error_msg = verification_result.get('error_message', '')
            
            # Some errors indicate we should modify approach, not just retry
            if any(kw in error_msg.lower() for kw in [
                'syntax error',
                'compilation failed',
                'import error',
                'module not found',
            ]):
                return RetryDecision.MODIFY_AND_RETRY, "Fundamental error requires different approach"
            
            # Transient errors are good candidates for retry
            if any(kw in error_msg.lower() for kw in [
                'timeout',
                'connection',
                'temporary',
                'resource busy',
            ]):
                return RetryDecision.RETRY, "Transient error - retry may help"
        
        # Default: allow retry but suggest modification
        return RetryDecision.MODIFY_AND_RETRY, "Retrying with modified approach recommended"
    
    def calculate_delay(self, attempt: int) -> float:
        """Calculate delay before next retry using exponential backoff with jitter."""
        import random
        
        delay = self.policy.initial_delay * (self.policy.exponential_base ** attempt)
        delay = min(delay, self.policy.max_delay)
        
        if self.policy.jitter:
            # Add 0-25% jitter
            delay = delay * (1 + random.random() * 0.25)
        
        return delay
    
    def wait_before_retry(self, attempt: int):
        """Wait the calculated delay before retrying."""
        delay = self.calculate_delay(attempt)
        time.sleep(delay)
    
    def start(self):
        """Mark the beginning of a retry sequence."""
        self._start_time = time.time()
    
    def get_elapsed_time(self) -> float:
        """Get time elapsed since retry sequence started."""
        if self._start_time is None:
            return 0.0
        return time.time() - self._start_time
    
    def get_remaining_time(self) -> float:
        """Get remaining time before overall timeout."""
        elapsed = self.get_elapsed_time()
        return max(0, self.policy.overall_timeout - elapsed)
    
    def execute_with_retry(
        self,
        operation: Callable[[], Dict[str, Any]],
        verify: Callable[[Dict[str, Any]], tuple[bool, str]] = None,
        on_retry: Callable[[int, Dict[str, Any], str], None] = None,
    ) -> Dict[str, Any]:
        """Execute an operation with automatic retry.
        
        Args:
            operation: Function that performs the operation and returns result dict
            verify: Optional function to verify result, returns (success, error_msg)
            on_retry: Optional callback called before each retry with (attempt, result, error)
            
        Returns:
            Final result dictionary with retry metadata
        """
        self.start()
        state = RetryState(max_attempts=self.policy.max_attempts)
        
        while True:
            try:
                # Execute the operation
                result = operation()
                state.record_attempt(result)
                
                # Verify if verifier provided
                if verify:
                    success, error_msg = verify(result)
                else:
                    success = result.get('success', True)
                    error_msg = result.get('error', '')
                
                if success:
                    # Success! Add retry metadata and return
                    result['_retry_state'] = {
                        'attempts': state.attempt,
                        'total_duration': self.get_elapsed_time(),
                        'errors': state.errors,
                    }
                    return result
                
                # Failed - decide whether to retry
                decision, reason = self.should_retry(
                    state,
                    error_msg,
                    result if not verify else None
                )
                
                if decision == RetryDecision.STOP:
                    result['_stopped_reason'] = reason
                    result['_retry_state'] = {
                        'attempts': state.attempt,
                        'total_duration': self.get_elapsed_time(),
                        'errors': state.errors,
                    }
                    return result
                
                # Call retry callback if provided
                if on_retry:
                    on_retry(state.attempt, result, error_msg)
                
                # Wait before retry
                self.wait_before_retry(state.attempt)
                
            except Exception as e:
                state.record_attempt({}, str(e))
                
                decision, reason = self.should_retry(state, str(e))
                
                if decision == RetryDecision.STOP:
                    return {
                        'success': False,
                        'error': str(e),
                        '_stopped_reason': reason,
                        '_retry_state': {
                            'attempts': state.attempt,
                            'total_duration': self.get_elapsed_time(),
                            'errors': state.errors,
                        }
                    }
                
                if on_retry:
                    on_retry(state.attempt, {}, str(e))
                
                self.wait_before_retry(state.attempt)
