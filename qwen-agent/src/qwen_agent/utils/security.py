"""Security utilities for the CLI."""

import re
from typing import List


def sanitize_for_logging(text: str) -> str:
    """
    Remove sensitive information from text before logging.
    
    Redacts:
    - API keys and tokens
    - Passwords and secrets
    - Bearer tokens
    - Long hex strings that might be credentials
    """
    if not text:
        return text
    
    sanitized = text
    
    # Common patterns for API keys, passwords, etc.
    patterns = [
        # password = "xxx" or password: "xxx"
        (r'(?i)(password|passwd|pwd)\s*[:=]\s*[\'"]?([a-zA-Z0-9_\-+=/]{4,})[\'"]?', r'\1=[REDACTED]'),
        
        # token = "xxx" or token: "xxx"
        (r'(?i)(token|api_token|access_token|auth_token)\s*[:=]\s*[\'"]?([a-zA-Z0-9_\-+=/]{4,})[\'"]?', r'\1=[REDACTED]'),
        
        # api_key = "xxx" or api_key: "xxx"
        (r'(?i)(api[_-]?key|apikey)\s*[:=]\s*[\'"]?([a-zA-Z0-9_\-+=/]{4,})[\'"]?', r'\1=[REDACTED]'),
        
        # secret = "xxx"
        (r'(?i)(secret|secret_key|private_key)\s*[:=]\s*[\'"]?([a-zA-Z0-9_\-+=/]{4,})[\'"]?', r'\1=[REDACTED]'),
        
        # Bearer tokens
        (r'bearer\s+[a-zA-Z0-9\.\-_]+=*', 'Bearer [REDACTED]'),
        
        # Authorization headers
        (r'(Authorization:\s*)[a-zA-Z0-9\.\-_]+=', r'\1[REDACTED]'),
        
        # Long hex strings (potential tokens/hashes)
        (r'\b[a-fA-F0-9]{32,}\b', '[REDACTED_HASH]'),
        
        # sk- prefixed tokens (OpenAI style)
        (r'\bsk-[a-zA-Z0-9]{20,}\b', '[REDACTED_TOKEN]'),
    ]
    
    for pattern, replacement in patterns:
        sanitized = re.sub(pattern, replacement, sanitized, flags=re.IGNORECASE)
    
    return sanitized


def validate_filename(filename: str) -> bool:
    """
    Validate that a filename is safe to use.
    
    Checks for:
    - Path traversal attempts
    - Dangerous characters
    - Reserved names
    """
    if not filename:
        return False
    
    # Check for path traversal attempts
    if '..' in filename or filename.startswith('/') or ':' in filename:
        return False
    
    # Check for dangerous characters
    dangerous_chars = '<>:"|?*'
    if any(c in filename for c in dangerous_chars):
        return False
    
    # Check for null bytes
    if '\x00' in filename:
        return False
    
    # Check for reserved names (Windows)
    reserved_names = {'CON', 'PRN', 'AUX', 'NUL', 'COM1', 'COM2', 'COM3', 
                     'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
                     'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 
                     'LPT7', 'LPT8', 'LPT9'}
    
    name_without_ext = filename.split('.')[0].upper()
    if name_without_ext in reserved_names:
        return False
    
    return True


def is_safe_path(base_path: str, target_path: str) -> bool:
    """
    Check if target_path is safely within base_path.
    
    Prevents path traversal attacks.
    """
    from pathlib import Path
    
    try:
        base = Path(base_path).resolve()
        target = Path(target_path).resolve()
        
        # Check if target is under base
        return str(target).startswith(str(base))
    except Exception:
        return False


def mask_sensitive_data(data: dict, sensitive_keys: List[str] = None) -> dict:
    """
    Create a copy of dict with sensitive values masked.
    
    Args:
        data: Dictionary to mask
        sensitive_keys: List of key names to mask (case-insensitive)
        
    Returns:
        New dictionary with sensitive values replaced by [REDACTED]
    """
    if sensitive_keys is None:
        sensitive_keys = ['password', 'token', 'secret', 'key', 'api_key', 'apikey']
    
    result = {}
    for key, value in data.items():
        if any(sensitive.lower() in key.lower() for sensitive in sensitive_keys):
            result[key] = '[REDACTED]'
        elif isinstance(value, dict):
            result[key] = mask_sensitive_data(value, sensitive_keys)
        else:
            result[key] = value
    
    return result
