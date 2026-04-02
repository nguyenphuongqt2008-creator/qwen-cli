"""
Tests for configuration module.
"""
import os
from pathlib import Path

import pytest

from src.config.manager import ConfigManager, Config
from src.config.paths import (
    get_config_dir,
    get_config_file,
    ensure_config_dir,
)


class TestConfigPaths:
    """Test configuration path resolution."""
    
    def test_get_config_dir(self):
        """Test getting config directory."""
        config_dir = get_config_dir()
        assert config_dir is not None
        assert isinstance(config_dir, Path)
    
    def test_env_override_config_dir(self, monkeypatch):
        """Test environment variable override for config dir."""
        custom_path = "/custom/config/path"
        monkeypatch.setenv("QWEN_CONFIG_DIR", custom_path)
        
        # Need to reimport to pick up env change
        import importlib
        import src.config.paths as paths_module
        importlib.reload(paths_module)
        
        from src.config.paths import get_config_dir
        assert str(get_config_dir()) == custom_path
    
    def test_ensure_config_dir(self, temp_dir, monkeypatch):
        """Test creating config directory."""
        monkeypatch.setenv("QWEN_CONFIG_DIR", str(temp_dir / "config"))
        
        import importlib
        import src.config.paths as paths_module
        importlib.reload(paths_module)
        
        from src.config.paths import ensure_config_dir
        
        config_dir = ensure_config_dir()
        assert config_dir.exists()
        assert config_dir.is_dir()


class TestConfigManager:
    """Test cases for ConfigManager."""
    
    def test_default_config(self, temp_dir):
        """Test loading default configuration."""
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        config = manager.config
        
        assert config.provider_base_url == "https://dashscope.aliyuncs.com/api/v1"
        assert config.provider_model == "qwen-plus"
        assert config.provider_timeout == 60
        assert config.shell_safe_mode is True
    
    def test_save_and_load_config(self, temp_dir):
        """Test saving and loading configuration."""
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        # Modify config
        manager.config.provider_model = "qwen-max"
        manager.config.shell_timeout = 60
        manager.save()
        
        # Create new manager and load
        manager2 = ConfigManager(config_path)
        
        assert manager2.config.provider_model == "qwen-max"
        assert manager2.config.shell_timeout == 60
    
    def test_get_set_value(self, temp_dir):
        """Test getting and setting individual values."""
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        # Get existing value
        model = manager.get("provider.model")
        assert model == "qwen-plus"
        
        # Set new value
        manager.set("provider.model", "qwen-turbo")
        
        # Verify
        assert manager.get("provider.model") == "qwen-turbo"
        
        # Get non-existent with default
        value = manager.get("nonexistent.key", "default")
        assert value == "default"
    
    def test_env_overrides(self, temp_dir, monkeypatch):
        """Test environment variable overrides."""
        monkeypatch.setenv("QWEN_BASE_URL", "https://custom.api.com")
        monkeypatch.setenv("QWEN_MODEL", "custom-model")
        monkeypatch.setenv("QWEN_TIMEOUT", "120")
        
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        assert manager.config.provider_base_url == "https://custom.api.com"
        assert manager.config.provider_model == "custom-model"
        assert manager.config.provider_timeout == 120
    
    def test_show_redacts_secrets(self, temp_dir):
        """Test that show method redacts sensitive values."""
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        # Add a fake api_key
        manager.set("provider.api_key", "secret_key_12345")
        
        shown = manager.show()
        
        assert shown["provider"]["api_key"] == "***REDACTED***"
    
    def test_config_to_dict(self):
        """Test Config serialization."""
        config = Config()
        config.provider_model = "test-model"
        
        data = config.to_dict()
        
        assert data["provider"]["model"] == "test-model"
        assert "shell" in data
        assert "agent" in data
    
    def test_config_from_dict(self):
        """Test Config deserialization."""
        data = {
            "provider": {
                "model": "from-dict-model",
                "timeout": 30,
            },
            "shell": {
                "safe_mode": False,
            },
        }
        
        config = Config.from_dict(data)
        
        assert config.provider_model == "from-dict-model"
        assert config.provider_timeout == 30
        assert config.shell_safe_mode is False


class TestConfigPersistence:
    """Test configuration persistence."""
    
    def test_reload(self, temp_dir):
        """Test reloading config from disk."""
        config_path = temp_dir / "config.yaml"
        manager = ConfigManager(config_path)
        
        # Modify and save
        manager.set("provider.model", "new-model")
        
        # Modify file externally
        config_path.write_text("""
provider:
  model: external-model
  timeout: 99
""")
        
        # Reload
        manager.reload()
        
        assert manager.config.provider_model == "external-model"
        assert manager.config.provider_timeout == 99
    
    def test_invalid_yaml_fallback(self, temp_dir):
        """Test fallback to defaults when YAML is invalid."""
        config_path = temp_dir / "config.yaml"
        config_path.write_text("invalid: yaml: content: [")
        
        manager = ConfigManager(config_path)
        
        # Should fall back to defaults without crashing
        config = manager.config
        assert config.provider_model == "qwen-plus"
