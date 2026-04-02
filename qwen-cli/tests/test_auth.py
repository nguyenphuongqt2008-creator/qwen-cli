"""
Tests for authentication module.
"""
import os
from pathlib import Path

import pytest

from src.auth.manager import AuthManager, TokenNotFoundError, TokenInvalidError


class TestAuthManager:
    """Test cases for AuthManager."""
    
    def test_save_and_get_token(self, temp_dir):
        """Test saving and retrieving a token."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        # Initially no token
        assert auth.get_token() is None
        assert not auth.has_token()
        
        # Save token
        test_token = "sk-test1234567890abcdef"
        auth.save_token(test_token)
        
        # Retrieve token
        assert auth.get_token() == test_token
        assert auth.has_token()
    
    def test_token_stripped(self, temp_dir):
        """Test that tokens are stripped of whitespace."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        # Save token with whitespace
        test_token = "  sk-test1234567890abcdef  \n"
        auth.save_token(test_token)
        
        # Should be stripped
        assert auth.get_token() == "sk-test1234567890abcdef"
    
    def test_delete_token(self, temp_dir):
        """Test deleting a token."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        # Save then delete
        auth.save_token("test_token")
        assert auth.has_token()
        
        result = auth.delete_token()
        assert result is True
        assert not auth.has_token()
        
        # Delete again should return False
        result = auth.delete_token()
        assert result is False
    
    def test_env_var_override(self, temp_dir, monkeypatch):
        """Test that environment variable takes precedence."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        # Save file token
        auth.save_token("file_token")
        
        # Set env var
        monkeypatch.setenv("QWEN_API_KEY", "env_token")
        
        # Env var should take precedence
        assert auth.get_token() == "env_token"
    
    def test_redact_token(self, temp_dir):
        """Test token redaction from text."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        test_token = "super_secret_token_12345"
        auth.save_token(test_token)
        
        text_with_token = f"API call with token {test_token} in request"
        redacted = auth.redact(text_with_token)
        
        assert test_token not in redacted
        assert "***REDACTED***" in redacted
    
    def test_redact_no_token(self, temp_dir):
        """Test redaction when no token exists."""
        auth = AuthManager(temp_dir / "token")
        
        text = "Some text without tokens"
        redacted = auth.redact(text)
        
        assert redacted == text
    
    def test_validate_token_no_token(self, temp_dir):
        """Test validation when no token exists."""
        auth = AuthManager(temp_dir / "token")
        
        is_valid, message = auth.validate_token(
            base_url="https://example.com",
            model="test-model",
        )
        
        assert not is_valid
        assert "No token found" in message
    
    def test_file_permissions(self, temp_dir):
        """Test that token file has restricted permissions (Unix only)."""
        token_path = temp_dir / "token"
        auth = AuthManager(token_path)
        
        auth.save_token("test_token")
        
        if os.name == "posix":
            # Check file permissions
            mode = token_path.stat().st_mode & 0o777
            assert mode == 0o600


class TestAuthErrors:
    """Test error handling in auth module."""
    
    def test_token_not_found_error(self):
        """Test TokenNotFoundError."""
        with pytest.raises(TokenNotFoundError):
            raise TokenNotFoundError("Token not found")
    
    def test_token_invalid_error(self):
        """Test TokenInvalidError."""
        with pytest.raises(TokenInvalidError):
            raise TokenInvalidError("Token is invalid")
