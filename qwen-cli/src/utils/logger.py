"""
Logger setup with token redaction.
"""
import logging
import sys
from typing import Optional

from rich.logging import RichHandler


class RedactingFilter(logging.Filter):
    """Filter that redacts sensitive tokens from log records."""
    
    def __init__(self, auth_manager=None):
        super().__init__()
        self.auth_manager = auth_manager
    
    def filter(self, record: logging.LogRecord) -> bool:
        """Redact tokens from log message."""
        if self.auth_manager:
            # Get token and redact it
            token = self.auth_manager.get_token()
            if token:
                # Redact full token
                record.msg = str(record.msg).replace(token, "***REDACTED***")
                # Also redact partial matches
                if len(token) > 8:
                    record.msg = str(record.msg).replace(token[:4], "****")
        return True


def setup_logger(
    name: str = "qwen",
    level: str = "INFO",
    auth_manager=None,
) -> logging.Logger:
    """
    Set up a logger with rich formatting and token redaction.
    
    Args:
        name: Logger name
        level: Log level
        auth_manager: AuthManager for token redaction
        
    Returns:
        Configured logger
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper()))
    
    # Clear existing handlers
    logger.handlers.clear()
    
    # Add rich handler
    handler = RichHandler(
        rich_tracebacks=True,
        tracebacks_show_locals=False,
        markup=True,
    )
    handler.addFilter(RedactingFilter(auth_manager))
    
    formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="[%X]",
    )
    handler.setFormatter(formatter)
    
    logger.addHandler(handler)
    
    return logger
