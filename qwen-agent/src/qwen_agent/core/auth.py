"""Authentication management module."""

import os
import json
from pathlib import Path
from typing import Tuple, Optional
import requests


class AuthManager:
    """Handles authentication tokens and validation."""
    
    def __init__(self, config_path: str):
        self.token_file = Path(config_path).parent / "token.json"
    
    def get_token(self) -> Optional[str]:
        """Get the stored token or from environment."""
        # Check environment first (highest priority)
        env_token = os.environ.get("QWEN_API_KEY")
        if env_token:
            return env_token
        
        # Check stored file
        if self.token_file.exists():
            with open(self.token_file, 'r') as f:
                data = json.load(f)
                return data.get('token')
        
        return None
    
    def has_token(self) -> bool:
        """Check if a token is available."""
        return self.get_token() is not None
    
    def store_token(self, token: str):
        """Store the token securely."""
        # Ensure parent directory exists
        self.token_file.parent.mkdir(parents=True, exist_ok=True)
        
        # Store token
        with open(self.token_file, 'w') as f:
            json.dump({'token': token}, f)
        
        # Set restrictive permissions (owner read/write only)
        try:
            self.token_file.chmod(0o600)
        except Exception:
            pass  # May fail on some systems
    
    def delete_token(self) -> bool:
        """Delete the stored token."""
        if self.token_file.exists():
            self.token_file.unlink()
            return True
        return False
    
    def validate_token(self, base_url: str, model: str, timeout: int = 5) -> Tuple[bool, str]:
        """Validate the token by making a lightweight request."""
        token = self.get_token()
        if not token:
            return False, "No token available"
        
        try:
            # Make a simple request to validate the token
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            
            # Try a minimal completion request for validation
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": "test"}],
                "max_tokens": 1
            }
            
            response = requests.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json=payload,
                timeout=timeout
            )
            
            # Consider 200, 201 as success
            # 400 might indicate valid auth but bad request (still means token is valid)
            if response.status_code in [200, 201, 400]:
                return True, "Token is valid"
            elif response.status_code == 401:
                return False, "Invalid token (401 Unauthorized)"
            elif response.status_code == 403:
                return False, "Token forbidden (403 Forbidden)"
            else:
                return False, f"Unexpected response: {response.status_code}"
                
        except requests.exceptions.Timeout:
            return False, "Request timed out"
        except requests.exceptions.RequestException as e:
            return False, f"Request failed: {str(e)}"
        except Exception as e:
            return False, f"Validation error: {str(e)}"
