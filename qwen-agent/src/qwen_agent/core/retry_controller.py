"""Retry control module for managing agent iterations."""

import time
from typing import Callable, Any, Optional


class RetryController:
    """Controls the retry logic for the agent loop with bounded attempts."""
    
    def __init__(self, max_attempts: int = 3, backoff_factor: float = 1.0):
        """
        Initialize retry controller.
        
        Args:
            max_attempts: Maximum number of retry attempts (bounded)
            backoff_factor: Base delay between retries in seconds
        """
        self.max_attempts = max(1, min(max_attempts, 10))  # Bound between 1 and 10
        self.backoff_factor = backoff_factor
    
    def should_retry(self, attempt: int, success: bool, error_info: Optional[dict] = None) -> bool:
        """
        Determine if another retry attempt should be made.
        
        Args:
            attempt: Current attempt number (1-indexed)
            success: Whether the current attempt succeeded
            error_info: Optional dictionary with error details
            
        Returns:
            True if should retry, False otherwise
        """
        # Never retry on success
        if success:
            return False
        
        # Check if we've hit max attempts
        if attempt >= self.max_attempts:
            return False
        
        # If we have error info, check for non-retryable errors
        if error_info:
            non_retryable_errors = [
                'authentication failed',
                'invalid token',
                'permission denied',
                'file not found',
                'syntax error',  # Model can't fix syntax without understanding
            ]
            
            error_msg = error_info.get('error_message', '').lower()
            for non_retryable in non_retryable_errors:
                if non_retryable in error_msg:
                    return False
        
        return True
    
    def get_wait_time(self, attempt: int) -> float:
        """
        Calculate wait time before next retry using exponential backoff.
        
        Args:
            attempt: Current attempt number (1-indexed)
            
        Returns:
            Wait time in seconds
        """
        return self.backoff_factor * (2 ** (attempt - 1))
    
    def execute_with_retry(
        self, 
        func: Callable, 
        *args, 
        on_attempt: Optional[Callable] = None,
        **kwargs
    ) -> Any:
        """
        Execute a function with retry logic.
        
        Args:
            func: Function to execute
            *args: Arguments to pass to func
            on_attempt: Optional callback called after each attempt with (attempt, result, should_retry)
            **kwargs: Keyword arguments to pass to func
            
        Returns:
            Result from successful execution
            
        Raises:
            Last exception if all attempts fail
        """
        last_exception = None
        last_result = None
        
        for attempt in range(1, self.max_attempts + 1):
            try:
                result = func(*args, **kwargs)
                
                # Check if we should retry based on result
                if isinstance(result, dict) and not result.get('success', True):
                    should_retry = self.should_retry(attempt, False, result)
                    
                    if on_attempt:
                        on_attempt(attempt, result, should_retry)
                    
                    if should_retry and attempt < self.max_attempts:
                        wait_time = self.get_wait_time(attempt)
                        time.sleep(wait_time)
                        last_result = result
                        continue
                    
                    return result
                
                # Success
                if on_attempt:
                    on_attempt(attempt, result, False)
                return result
                
            except Exception as e:
                last_exception = e
                should_retry = self.should_retry(attempt, False, {'error': str(e)})
                
                if on_attempt:
                    on_attempt(attempt, {'error': str(e)}, should_retry)
                
                if should_retry and attempt < self.max_attempts:
                    wait_time = self.get_wait_time(attempt)
                    time.sleep(wait_time)
                    continue
                
                raise
        
        # Should not reach here normally, but just in case
        if last_exception:
            raise last_exception
        return last_result
