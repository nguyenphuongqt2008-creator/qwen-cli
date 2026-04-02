"""
Authentication Manager for Qwen CLI.

Handles secure token storage, validation, and retrieval.
Supports environment variable override and cross-platform secure storage.
"""
import os
from pathlib import Path
from typing import Optional, Tuple

from ..config.paths import get_token_file, ensure_config_dir


class AuthError(Exception):
    """Base exception for authentication errors."""
    pass


class TokenNotFoundError(AuthError):
    """Raised when no token is found."""
    pass


class TokenInvalidError(AuthError):
    """Raised when token validation fails."""
    pass


class AuthManager:
    """
    Manages API token storage and validation.
    
    Responsibilities:
    - Store token securely (file with restricted permissions)
    - Retrieve token for API calls
    - Validate token against provider
    - Support environment variable override
    - Redact token from logs/output
    
    Token lookup priority:
    1. QWEN_API_KEY environment variable
    2. Stored token file
    """
    
    ENV_VAR = "QWEN_API_KEY"
    
    def __init__(self, token_path: Optional[Path] = None):
        self.token_path = token_path or get_token_file()
    
    def get_token(self) -> Optional[str]:
        """
        Get the API token.
        
        Priority:
        1. Environment variable QWEN_API_KEY
        2. Stored token file
        
        Returns None if no token is found.
        """
        # Check environment variable first
        env_token = os.environ.get(self.ENV_VAR)
        if env_token:
            return env_token.strip()
        
        # Fall back to stored token
        if self.token_path.exists():
            try:
                token = self.token_path.read_text().strip()
                if token:
                    return token
            except IOError:
                pass
        
        return None
    
    def has_token(self) -> bool:
        """Check if a token is available."""
        return self.get_token() is not None
    
    def save_token(self, token: str) -> None:
        """
        Save token to secure storage.
        
        Sets file permissions to owner-only read/write (600).
        """
        ensure_config_dir()
        
        token = token.strip()
        
        # Write token
        self.token_path.write_text(token)
        
        # Set restrictive permissions (Unix only)
        if os.name == "posix":
            try:
                os.chmod(self.token_path, 0o600)
            except OSError:
                pass  # May fail on some filesystems, continue anyway
    
    def delete_token(self) -> bool:
        """
        Delete stored token.
        
        Returns True if token was deleted, False if none existed.
        """
        if self.token_path.exists():
            try:
                self.token_path.unlink()
                return True
            except IOError:
                return False
        return False
    
    def redact(self, text: str) -> str:
        """
        Redact any occurrence of the token from text.
        
        Useful for logging without exposing secrets.
        """
        token = self.get_token()
        if token:
            # Replace full token
            text = text.replace(token, "***REDACTED***")
            # Also redact partial tokens (first/last few chars)
            if len(token) > 8:
                text = text.replace(token[:4], "****")
                text = text.replace(token[-4:], "****")
        return text
    
    def validate_token(
        self, 
        base_url: str, 
        model: str,
        timeout: int = 10
    ) -> Tuple[bool, str]:
        """
        Validate the token with a lightweight API request.
        
        Args:
            base_url: Provider base URL
            model: Model name to test
            timeout: Request timeout in seconds
            
        Returns:
            Tuple of (is_valid, message)
        """
        import requests
        
        token = self.get_token()
        if not token:
            return False, "No token found. Please run 'qwen login' first."
        
        try:
            # Make a minimal request to validate token
            # This uses the models endpoint which is typically always available
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            }
            
            # Try a simple completion request with minimal tokens
            url = f"{base_url.rstrip('/')}/chat/completions"
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": "Hi"}],
                "max_tokens": 1,
            }
            
            response = requests.post(
                url,
                headers=headers,
                json=payload,
                timeout=timeout,
            )
            
            if response.status_code == 200:
                return True, "Token is valid."
            elif response.status_code == 401:
                return False, "Token is invalid or expired (401 Unauthorized)."
            elif response.status_code == 403:
                return False, "Token does not have permission for this resource (403)."
            else:
                return False, f"Validation failed with status {response.status_code}: {response.text[:100]}"
                
        except requests.exceptions.Timeout:
            return False, "Validation request timed out."
        except requests.exceptions.ConnectionError as e:
            return False, f"Could not connect to provider: {e}"
        except Exception as e:
            return False, f"Validation error: {e}"
