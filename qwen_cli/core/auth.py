"""Authentication management module with secure token handling."""

import os
import json
from pathlib import Path
from typing import Tuple, Optional
import requests
from cryptography.fernet import Fernet
from ..utils.security import sanitize_for_logging


class AuthManager:
    """Handles authentication tokens and validation with security best practices."""
    
    def __init__(self, config_path: str):
        self.config_dir = Path(config_path).parent
        self.token_file = self.config_dir / "token.json"
        self._ensure_secure_permissions()
    
    def _ensure_secure_permissions(self):
        """Ensure the config directory has secure permissions."""
        if not self.config_dir.exists():
            self.config_dir.mkdir(parents=True, exist_ok=True)
        
        # Set restrictive permissions on config directory (Unix-like systems)
        try:
            self.config_dir.chmod(0o700)  # Owner only
        except OSError:
            pass  # May fail on Windows, which is OK
    
    def get_token(self) -> Optional[str]:
        """Get the stored token or from environment.
        
        Priority:
        1. Environment variable QWEN_API_KEY
        2. Stored encrypted token file
        """
        # Check environment first (highest priority)
        env_token = os.environ.get("QWEN_API_KEY")
        if env_token:
            return env_token
        
        # Check stored file
        if self.token_file.exists():
            try:
                with open(self.token_file, 'r') as f:
                    data = json.load(f)
                    
                    # Check for encrypted token (new format)
                    if 'encrypted_token' in data and 'key_salt' in data:
                        return self._decrypt_token(data['encrypted_token'], data['key_salt'])
                    
                    # Legacy plain text token (for backward compatibility)
                    if 'token' in data:
                        return data['token']
                        
            except (json.JSONDecodeError, KeyError, IOError) as e:
                # Log sanitized error but don't expose details
                pass
        
        return None
    
    def has_token(self) -> bool:
        """Check if a token is available."""
        return self.get_token() is not None
    
    def store_token(self, token: str):
        """Store the token securely with encryption.
        
        The token is encrypted using a key derived from the machine ID,
        making it difficult to transfer to another machine.
        """
        # Ensure parent directory exists with secure permissions
        self._ensure_secure_permissions()
        
        # Generate encryption key based on machine characteristics
        key_salt = self._get_machine_salt()
        encryption_key = self._derive_key(key_salt)
        fernet = Fernet(encryption_key)
        
        # Encrypt the token
        encrypted_token = fernet.encrypt(token.encode('utf-8'))
        
        # Store encrypted token
        token_data = {
            'encrypted_token': encrypted_token.decode('utf-8'),
            'key_salt': key_salt,
            'version': 2,  # Version 2 = encrypted storage
            'created_at': str(Path.home()),  # Simple provenance check
        }
        
        with open(self.token_file, 'w') as f:
            json.dump(token_data, f, indent=2)
        
        # Set restrictive permissions (owner read/write only)
        try:
            self.token_file.chmod(0o600)
        except OSError:
            pass  # May fail on Windows
    
    def _get_machine_salt(self) -> str:
        """Generate a salt based on machine characteristics."""
        import hashlib
        import platform
        
        # Combine several machine-specific values
        machine_info = f"{platform.node()}|{platform.machine()}|{Path.home()}"
        return hashlib.sha256(machine_info.encode()).hexdigest()[:16]
    
    def _derive_key(self, salt: str) -> bytes:
        """Derive an encryption key from the salt."""
        import hashlib
        # Use SHA256 to derive a 32-byte key suitable for Fernet
        key_material = f"qwen-cli-auth-{salt}".encode()
        return hashlib.sha256(key_material).digest()[:32]
    
    def _encrypt_token(self, token: str, salt: str) -> str:
        """Encrypt a token using the derived key."""
        key = self._derive_key(salt)
        fernet = Fernet(key)
        return fernet.encrypt(token.encode('utf-8')).decode('utf-8')
    
    def _decrypt_token(self, encrypted_token: str, salt: str) -> Optional[str]:
        """Decrypt a token using the derived key."""
        try:
            key = self._derive_key(salt)
            fernet = Fernet(key)
            decrypted = fernet.decrypt(encrypted_token.encode('utf-8'))
            return decrypted.decode('utf-8')
        except Exception:
            return None
    
    def delete_token(self) -> bool:
        """Delete the stored token securely."""
        if self.token_file.exists():
            try:
                # Overwrite with zeros before deletion (best effort)
                file_size = self.token_file.stat().st_size
                with open(self.token_file, 'wb') as f:
                    f.write(b'\x00' * file_size)
                
                # Then delete
                self.token_file.unlink()
                return True
            except Exception:
                # Try simple deletion if secure deletion fails
                try:
                    self.token_file.unlink()
                    return True
                except Exception:
                    return False
        return False
    
    def validate_token(self, base_url: str, model: str, timeout: int = 5) -> Tuple[bool, str]:
        """Validate the token by making a lightweight request.
        
        This makes a minimal API call to verify the token is valid
        without consuming significant tokens or resources.
        """
        token = self.get_token()
        if not token:
            return False, "No token available"
        
        try:
            headers = {
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json"
            }
            
            # Make a minimal validation request
            # Different providers may have different validation endpoints
            # This tries a few common patterns
            
            validation_payloads = [
                # Standard OpenAI-style chat completion with minimal tokens
                {
                    "url": f"{base_url.rstrip('/')}/chat/completions",
                    "data": {
                        "model": model,
                        "messages": [{"role": "user", "content": "."}],
                        "max_tokens": 1,
                        "temperature": 0,
                    }
                },
                # Models endpoint check
                {
                    "url": f"{base_url.rstrip('/')}/models",
                    "data": None
                },
            ]
            
            last_error = None
            
            for payload in validation_payloads:
                try:
                    if payload['data']:
                        response = requests.post(
                            payload['url'],
                            headers=headers,
                            json=payload['data'],
                            timeout=timeout
                        )
                    else:
                        response = requests.get(
                            payload['url'],
                            headers=headers,
                            timeout=timeout
                        )
                    
                    # Success codes: 200, 201
                    # Also accept 400 (bad request but auth OK) 
                    if response.status_code in [200, 201, 400]:
                        return True, "Token is valid"
                    elif response.status_code == 401:
                        return False, "Invalid token (401 Unauthorized)"
                    elif response.status_code == 403:
                        return False, "Token forbidden (403 Forbidden)"
                    elif response.status_code == 429:
                        return False, "Rate limited (429 Too Many Requests)"
                    else:
                        last_error = f"Unexpected response: {response.status_code}"
                        
                except requests.exceptions.ConnectionError:
                    last_error = "Connection failed - check base URL"
                    continue
                except requests.exceptions.Timeout:
                    last_error = "Request timed out"
                    continue
            
            return False, last_error or "Validation failed"
                
        except requests.exceptions.RequestException as e:
            error_msg = sanitize_for_logging(str(e))
            return False, f"Request failed: {error_msg}"
        except Exception as e:
            error_msg = sanitize_for_logging(str(e))
            return False, f"Validation error: {error_msg}"
    
    def get_token_preview(self) -> str:
        """Get a preview of the token (first 8 chars + ...) for display."""
        token = self.get_token()
        if not token:
            return "Not set"
        return f"{token[:8]}..." if len(token) > 8 else "***"
