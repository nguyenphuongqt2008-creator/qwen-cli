"""
Retry Controller for bounded retries.

Implements retry logic with:
- Exponential backoff
- Maximum retry limits
- Jitter to avoid thundering herd
"""
import random
import time
from typing import Callable, Optional, Type, TypeVar

T = TypeVar('T')


class RetryExhaustedError(Exception):
    """Raised when all retries are exhausted."""
    pass


class RetryController:
    """
    Controls retry logic for operations.
    
    Responsibilities:
    - Execute operations with retries
    - Apply exponential backoff
    - Add jitter to prevent thundering herd
    - Track retry attempts
    """
    
    def __init__(
        self,
        max_retries: int = 3,
        base_delay: float = 1.0,
        max_delay: float = 60.0,
        exponential_base: float = 2.0,
        jitter: bool = True,
    ):
        self.max_retries = max_retries
        self.base_delay = base_delay
        self.max_delay = max_delay
        self.exponential_base = exponential_base
        self.jitter = jitter
    
    def execute(
        self,
        func: Callable[[], T],
        retryable_exceptions: tuple[Type[Exception], ...] = (Exception,),
        on_retry: Optional[Callable[[int, Exception], None]] = None,
    ) -> T:
        """
        Execute a function with retries.
        
        Args:
            func: Function to execute
            retryable_exceptions: Tuple of exception types that trigger retry
            on_retry: Optional callback called before each retry
            
        Returns:
            Result from func
            
        Raises:
            RetryExhaustedError: If all retries fail
        """
        last_exception = None
        
        for attempt in range(self.max_retries + 1):
            try:
                return func()
                
            except retryable_exceptions as e:
                last_exception = e
                
                if attempt >= self.max_retries:
                    break
                
                # Call retry callback
                if on_retry:
                    on_retry(attempt, e)
                
                # Calculate delay
                delay = self._calculate_delay(attempt)
                time.sleep(delay)
        
        raise RetryExhaustedError(
            f"All {self.max_retries} retries failed"
        ) from last_exception
    
    def _calculate_delay(self, attempt: int) -> float:
        """Calculate delay for given attempt number."""
        # Exponential backoff
        delay = self.base_delay * (self.exponential_base ** attempt)
        
        # Cap at max delay
        delay = min(delay, self.max_delay)
        
        # Add jitter
        if self.jitter:
            delay = delay * (0.5 + random.random())
        
        return delay


def with_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    retryable_exceptions: tuple = (Exception,),
):
    """
    Decorator for adding retry logic to functions.
    
    Usage:
        @with_retry(max_retries=3)
        def my_function():
            ...
    """
    controller = RetryController(
        max_retries=max_retries,
        base_delay=base_delay,
    )
    
    def decorator(func: Callable[[], T]) -> Callable[[], T]:
        def wrapper() -> T:
            return controller.execute(
                func,
                retryable_exceptions=retryable_exceptions,
            )
        return wrapper
    
    return decorator
