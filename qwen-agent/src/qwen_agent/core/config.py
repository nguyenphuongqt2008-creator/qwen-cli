"""Configuration management module."""

import os
from dataclasses import dataclass
from pathlib import Path
import yaml
from typing import Dict, Any


@dataclass
class Config:
    """Configuration data class."""
    provider_base_url: str = "https://dashscope.aliyuncs.com/api/v1"
    provider_model: str = "qwen-plus"
    provider_timeout: int = 60
    max_retries: int = 3
    max_tokens: int = 2048
    temperature: float = 0.1


class ConfigManager:
    """Manages configuration settings."""
    
    def __init__(self, config_file: str = None):
        self.config_file = config_file or self._get_default_config_path()
        self.config = self._load_config()
    
    def _get_default_config_path(self) -> str:
        """Get the default config file path."""
        config_dir = Path.home() / ".qwen-agent"
        config_dir.mkdir(parents=True, exist_ok=True)
        return str(config_dir / "config.yaml")
    
    def _load_config(self) -> Config:
        """Load configuration from file, creating defaults if needed."""
        if not os.path.exists(self.config_file):
            self._create_default_config()
        
        with open(self.config_file, 'r') as f:
            config_data = yaml.safe_load(f) or {}
        
        # Create config object with defaults, then update with loaded values
        config = Config()
        for key, value in config_data.items():
            if hasattr(config, key):
                setattr(config, key, value)
        
        return config
    
    def _create_default_config(self):
        """Create a default config file."""
        default_config = Config()
        config_dir = Path(self.config_file).parent
        config_dir.mkdir(parents=True, exist_ok=True)
        
        with open(self.config_file, 'w') as f:
            yaml.dump(default_config.__dict__, f, default_flow_style=False)
    
    def get_config_path(self) -> str:
        """Return the path to the config file."""
        return self.config_file
    
    def update_config(self, updates: Dict[str, Any]):
        """Update configuration values."""
        for key, value in updates.items():
            if hasattr(self.config, key):
                setattr(self.config, key, value)
            else:
                raise ValueError(f"Unknown configuration key: {key}")
        
        # Save updated config
        with open(self.config_file, 'w') as f:
            yaml.dump(self.config.__dict__, f, default_flow_style=False)
