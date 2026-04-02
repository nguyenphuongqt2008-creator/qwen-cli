"""Security utilities for secret redaction and sanitization."""

import re
from typing import Any, Union


# Patterns that indicate secrets/sensitive data
SECRET_PATTERNS = [
    # API keys and tokens
    (r'api[_-]?key["\']?\s*[:=]\s*["\']?([a-zA-Z0-9]{20,})["\']?', 'API_KEY'),
    (r'token["\']?\s*[:=]\s*["\']?([a-zA-Z0-9_-]{20,})["\']?', 'TOKEN'),
    (r'secret["\']?\s*[:=]\s*["\']?([a-zA-Z0-9_-]{16,})["\']?', 'SECRET'),
    (r'password["\']?\s*[:=]\s*["\']?([^"\'\s]+)["\']?', 'PASSWORD'),
    (r'passwd["\']?\s*[:=]\s*["\']?([^"\'\s]+)["\']?', 'PASSWORD'),
    
    # Bearer tokens
    (r'Bearer\s+([a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+\.[a-zA-Z0-9_-]+)', 'JWT_TOKEN'),
    (r'Authorization["\']?\s*:\s*["\']?Bearer\s+([a-zA-Z0-9_-]+)', 'BEARER_TOKEN'),
    
    # AWS credentials
    (r'AKIA[0-9A-Z]{16}', 'AWS_ACCESS_KEY'),
    (r'aws[_-]?secret[_-]?access[_-]?key["\']?\s*[:=]\s*["\']?([a-zA-Z0-9/+=]{40})["\']?', 'AWS_SECRET'),
    
    # Private keys
    (r'-----BEGIN\s+(?:RSA\s+)?PRIVATE\s+KEY-----', 'PRIVATE_KEY_HEADER'),
    (r'-----BEGIN\s+CERTIFICATE-----', 'CERTIFICATE_HEADER'),
    
    # Database connection strings
    (r'(mongodb|mysql|postgres|postgresql|redis)://[^:]+:[^@]+@', 'DATABASE_URL'),
    
    # Generic URLs with credentials
    (r'https?://[^:]+:[^@]+@', 'URL_WITH_CREDENTIALS'),
]

# Compiled regex patterns for performance
COMPILED_PATTERNS = [(re.compile(pattern, re.IGNORECASE), name) for pattern, name in SECRET_PATTERNS]


def sanitize_for_logging(value: Any, max_length: int = 100) -> str:
    """Sanitize a value for logging by redacting secrets.
    
    Args:
        value: The value to sanitize (will be converted to string)
        max_length: Maximum length of the sanitized string
        
    Returns:
        Sanitized string with secrets redacted
    """
    if value is None:
        return "None"
    
    text = str(value)
    
    # Truncate if too long (before redaction to avoid partial redactions)
    if len(text) > max_length * 2:
        text = text[:max_length * 2] + "..."
    
    # Apply all redaction patterns
    for pattern, secret_type in COMPILED_PATTERNS:
        if secret_type in ['PRIVATE_KEY_HEADER', 'CERTIFICATE_HEADER']:
            # For multi-line content like private keys, replace entire block
            text = _redact_block(text, pattern, secret_type)
        else:
            text = pattern.sub(_create_replacement(secret_type), text)
    
    return text[:max_length]


def _create_replacement(secret_type: str):
    """Create a replacement function for regex substitution."""
    def replacer(match):
        matched_text = match.group(0)
        
        # Preserve some structure while hiding the secret
        if ':' in matched_text or '=' in matched_text:
            # Key-value format: keep the key, hide the value
            sep = ':' if ':' in matched_text else '='
            parts = matched_text.split(sep, 1)
            if len(parts) == 2:
                key_part = parts[0]
                # Hide quotes from value
                value_start = ''
                if parts[1].startswith('"') or parts[1].startswith("'"):
                    value_start = parts[1][0]
                return f"{key_part}{sep} {value_start}[REDACTED_{secret_type}]"
        
        # Default: just show the type
        return f"[REDACTED_{secret_type}]"
    
    return replacer


def _redact_block(text: str, pattern: re.Pattern, secret_type: str) -> str:
    """Redact a multi-line block like a private key."""
    result = []
    lines = text.split('\n')
    in_block = False
    
    for line in lines:
        if pattern.search(line):
            in_block = True
            result.append(f"[REDACTED_{secret_type}]")
        elif in_block:
            if '-----END' in line:
                in_block = False
            # Skip lines inside the block
        else:
            result.append(line)
    
    return '\n'.join(result)


def redact_secrets_from_dict(data: dict, depth: int = 0, max_depth: int = 5) -> dict:
    """Recursively redact secrets from a dictionary.
    
    Args:
        data: Dictionary to sanitize
        depth: Current recursion depth
        max_depth: Maximum recursion depth
        
    Returns:
        New dictionary with secrets redacted
    """
    if depth > max_depth:
        return {'[REDACTED_MAX_DEPTH_REACHED]': True}
    
    result = {}
    
    for key, value in data.items():
        # Check if key itself suggests sensitive data
        key_lower = key.lower()
        if any(s in key_lower for s in ['password', 'secret', 'token', 'key', 'credential', 'auth']):
            if isinstance(value, str) and value:
                result[key] = '[REDACTED]'
                continue
        
        if isinstance(value, dict):
            result[key] = redact_secrets_from_dict(value, depth + 1, max_depth)
        elif isinstance(value, list):
            result[key] = [
                redact_secrets_from_dict(item, depth + 1, max_depth) if isinstance(item, dict)
                else sanitize_for_logging(item) if isinstance(item, str)
                else item
                for item in value
            ]
        elif isinstance(value, str):
            result[key] = sanitize_for_logging(value)
        else:
            result[key] = value
    
    return result


def contains_secret(text: str) -> bool:
    """Check if text appears to contain secrets.
    
    Args:
        text: Text to check
        
    Returns:
        True if potential secret detected
    """
    for pattern, _ in COMPILED_PATTERNS:
        if pattern.search(text):
            return True
    return False


def mask_string(s: str, visible_chars: int = 4) -> str:
    """Mask a string showing only first few characters.
    
    Args:
        s: String to mask
        visible_chars: Number of characters to show at start
        
    Returns:
        Masked string like "abcd********"
    """
    if not s or len(s) <= visible_chars:
        return '*' * len(s) if s else ''
    
    return s[:visible_chars] + '*' * (len(s) - visible_chars)
