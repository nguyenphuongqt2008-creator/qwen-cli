"""Configuration management module with production-grade features."""

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Any, Optional
import yaml


@dataclass
class Config:
    """Configuration data class with sensible defaults."""
    provider_base_url: str = "https://api.example.com/v1"
    provider_model: str = "qwen-plus"
    provider_timeout: int = 60
    max_retries: int = 3
    max_tokens: int = 4096
    temperature: float = 0.7
    stream_responses: bool = True
    log_level: str = "INFO"
    
    # Shell safety settings
    shell_denylist: list = field(default_factory=lambda: [
        "rm -rf /",
        "mkfs",
        "dd if=/dev/zero",
        ":(){ :|:& };:",
        "chmod -R 777 /",
        "wget.*\\|.*sh",
        "curl.*\\|.*bash",
    ])
    shell_allowlist: list = field(default_factory=list)
    shell_timeout: int = 120
    
    # Agent settings
    agent_max_iterations: int = 5
    agent_verification_required: bool = True


class ConfigManager:
    """Manages configuration settings with environment variable overrides."""
    
    def __init__(self, config_file: Optional[str] = None):
        self.config_file = config_file or self._get_default_config_path()
        self.config = self._load_config()
        self._apply_env_overrides()
    
    def _get_default_config_path(self) -> str:
        """Get the default config file path."""
        from ..cli.utils import get_config_dir
        return str(get_config_dir() / "config.yaml")
    
    def _load_config(self) -> Config:
        """Load configuration from file, creating defaults if needed."""
        if not os.path.exists(self.config_file):
            self._create_default_config()
        
        try:
            with open(self.config_file, 'r') as f:
                config_data = yaml.safe_load(f) or {}
        except yaml.YAMLError as e:
            # If config is corrupted, create fresh one
            config_data = {}
        
        # Create config object with defaults, then update with loaded values
        config = Config()
        
        for key, value in config_data.items():
            if hasattr(config, key):
                # Type-safe assignment
                field_type = type(getattr(config, key))
                try:
                    if isinstance(value, list) and isinstance(getattr(config, key), list):
                        setattr(config, key, value)
                    elif field_type == bool:
                        setattr(config, key, bool(value))
                    elif field_type == int:
                        setattr(config, key, int(value))
                    elif field_type == float:
                        setattr(config, key, float(value))
                    else:
                        setattr(config, key, str(value))
                except (ValueError, TypeError):
                    pass  # Keep default on type error
        
        return config
    
    def _create_default_config(self):
        """Create a default config file."""
        default_config = Config()
        config_dir = Path(self.config_file).parent
        config_dir.mkdir(parents=True, exist_ok=True)
        
        with open(self.config_file, 'w') as f:
            yaml.dump(default_config.__dict__, f, default_flow_style=False, sort_keys=False)
    
    def _apply_env_overrides(self):
        """Apply environment variable overrides to config."""
        env_mapping = {
            'QWEN_BASE_URL': 'provider_base_url',
            'QWEN_MODEL': 'provider_model',
            'QWEN_TIMEOUT': 'provider_timeout',
            'QWEN_MAX_RETRIES': 'max_retries',
            'QWEN_MAX_TOKENS': 'max_tokens',
            'QWEN_TEMPERATURE': 'temperature',
            'QWEN_LOG_LEVEL': 'log_level',
        }
        
        for env_var, config_attr in env_mapping.items():
            value = os.environ.get(env_var)
            if value:
                try:
                    current_value = getattr(self.config, config_attr)
                    if isinstance(current_value, int):
                        value = int(value)
                    elif isinstance(current_value, float):
                        value = float(value)
                    elif isinstance(current_value, bool):
                        value = value.lower() in ('true', '1', 'yes')
                    setattr(self.config, config_attr, value)
                except (ValueError, TypeError):
                    pass  # Keep existing value on conversion error
    
    def get_config_path(self) -> str:
        """Return the path to the config file."""
        return self.config_file
    
    def update_config(self, updates: Dict[str, Any]):
        """Update configuration values and persist to file."""
        for key, value in updates.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
            else:
                raise ValueError(f"Unknown configuration key: {key}")
        
        # Save updated config
        self._save_config()
    
    def _save_config(self):
        """Save current config to file."""
        config_dir = Path(self.config_file).parent
        config_dir.mkdir(parents=True, exist_ok=True)
        
        with open(self.config_file, 'w') as f:
            yaml.dump(self.config.__dict__, f, default_flow_style=False, sort_keys=False)
    
    def reset_to_defaults(self):
        """Reset configuration to defaults."""
        self.config = Config()
        self._save_config()
