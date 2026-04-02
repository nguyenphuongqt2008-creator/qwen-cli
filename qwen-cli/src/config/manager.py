"""
Configuration Manager for Qwen CLI.

Handles loading, saving, and managing configuration settings.
Supports YAML config files with environment variable overrides.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

from .paths import get_config_file, ensure_config_dir


@dataclass
class Config:
    """Configuration data class."""
    provider_base_url: str = "https://dashscope.aliyuncs.com/api/v1"
    provider_model: str = "qwen-plus"
    provider_timeout: int = 60
    provider_max_retries: int = 3
    shell_timeout: int = 30
    shell_safe_mode: bool = True
    agent_max_iterations: int = 5
    log_level: str = "INFO"
    
    # Additional custom settings
    custom: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "provider": {
                "base_url": self.provider_base_url,
                "model": self.provider_model,
                "timeout": self.provider_timeout,
                "max_retries": self.provider_max_retries,
            },
            "shell": {
                "timeout": self.shell_timeout,
                "safe_mode": self.shell_safe_mode,
            },
            "agent": {
                "max_iterations": self.agent_max_iterations,
            },
            "logging": {
                "level": self.log_level,
            },
            **({"custom": self.custom} if self.custom else {}),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        """Create Config from dictionary."""
        config = cls()
        
        if "provider" in data:
            p = data["provider"]
            config.provider_base_url = p.get("base_url", config.provider_base_url)
            config.provider_model = p.get("model", config.provider_model)
            config.provider_timeout = p.get("timeout", config.provider_timeout)
            config.provider_max_retries = p.get("max_retries", config.provider_max_retries)
        
        if "shell" in data:
            s = data["shell"]
            config.shell_timeout = s.get("timeout", config.shell_timeout)
            config.shell_safe_mode = s.get("safe_mode", config.shell_safe_mode)
        
        if "agent" in data:
            config.agent_max_iterations = data["agent"].get(
                "max_iterations", config.agent_max_iterations
            )
        
        if "logging" in data:
            config.log_level = data["logging"].get("level", config.log_level)
        
        if "custom" in data:
            config.custom = data["custom"]
        
        return config


class ConfigManager:
    """
    Manages configuration loading and saving.
    
    Responsibilities:
    - Load config from YAML file
    - Apply environment variable overrides
    - Save config changes
    - Get/set individual config values
    """
    
    ENV_PREFIX = "QWEN_"
    
    def __init__(self, config_path: Optional[Path] = None):
        self.config_path = config_path or get_config_file()
        self._config: Optional[Config] = None
    
    @property
    def config(self) -> Config:
        """Lazy-load config on first access."""
        if self._config is None:
            self._config = self._load_config()
        return self._config
    
    def _load_config(self) -> Config:
        """Load config from file, applying env overrides."""
        config_data = {}
        
        # Try to load from file
        if self.config_path.exists():
            try:
                with open(self.config_path, "r") as f:
                    file_data = yaml.safe_load(f)
                    if file_data:
                        config_data = file_data
            except (yaml.YAMLError, IOError) as e:
                # Log warning but continue with defaults
                print(f"Warning: Could not load config file: {e}")
        
        # Apply environment variable overrides
        config_data = self._apply_env_overrides(config_data)
        
        return Config.from_dict(config_data)
    
    def _apply_env_overrides(self, config_data: Dict[str, Any]) -> Dict[str, Any]:
        """Apply environment variable overrides to config."""
        # Provider overrides
        if url := os.environ.get(f"{self.ENV_PREFIX}BASE_URL"):
            config_data.setdefault("provider", {})["base_url"] = url
        
        if model := os.environ.get(f"{self.ENV_PREFIX}MODEL"):
            config_data.setdefault("provider", {})["model"] = model
        
        if timeout := os.environ.get(f"{self.ENV_PREFIX}TIMEOUT"):
            config_data.setdefault("provider", {})["timeout"] = int(timeout)
        
        if api_key := os.environ.get(f"{self.ENV_PREFIX}API_KEY"):
            config_data.setdefault("provider", {})["api_key"] = api_key
        
        # Shell overrides
        if safe_mode := os.environ.get(f"{self.ENV_PREFIX}SAFE_MODE"):
            config_data.setdefault("shell", {})["safe_mode"] = safe_mode.lower() == "true"
        
        return config_data
    
    def save(self) -> None:
        """Save current config to file."""
        ensure_config_dir()
        
        with open(self.config_path, "w") as f:
            yaml.dump(self.config.to_dict(), f, default_flow_style=False)
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a config value by dot-notation key."""
        parts = key.split(".")
        value = self.config.to_dict()
        
        for part in parts:
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                return default
        
        return value
    
    def set(self, key: str, value: Any) -> None:
        """Set a config value by dot-notation key."""
        parts = key.split(".")
        config_dict = self.config.to_dict()
        
        # Navigate to the right nested dict
        current = config_dict
        for part in parts[:-1]:
            if part not in current:
                current[part] = {}
            current = current[part]
        
        current[parts[-1]] = value
        
        # Update the config object and save
        self._config = Config.from_dict(config_dict)
        self.save()
    
    def show(self) -> Dict[str, Any]:
        """Return config as dict for display (redacting sensitive values)."""
        config_dict = self.config.to_dict()
        
        # Redact any potential secrets
        if "provider" in config_dict and "api_key" in config_dict["provider"]:
            config_dict["provider"]["api_key"] = "***REDACTED***"
        
        return config_dict
    
    def reload(self) -> None:
        """Force reload of config from disk."""
        self._config = None
        _ = self.config  # Trigger reload
