"""
Cross-platform configuration path resolution.

This module handles finding the appropriate location for storing
configuration files on different operating systems.
"""
import os
from pathlib import Path
from typing import Optional


def get_config_dir() -> Path:
    """
    Get the directory for storing qwen CLI configuration.
    
    Uses platform-specific locations:
    - Linux: ~/.config/qwen or $XDG_CONFIG_HOME/qwen
    - macOS: ~/Library/Application Support/qwen
    - Windows: %APPDATA%/qwen
    
    Falls back to ~/.qwen if none of the above are available.
    """
    # Check for explicit override
    env_override = os.environ.get("QWEN_CONFIG_DIR")
    if env_override:
        return Path(env_override).expanduser().resolve()
    
    # Platform-specific defaults
    if os.name == "nt":  # Windows
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "qwen"
    
    elif os.name == "posix":
        # Check XDG config (Linux standard)
        xdg_config = os.environ.get("XDG_CONFIG_HOME")
        if xdg_config:
            return Path(xdg_config) / "qwen"
        
        # macOS specific
        if os.uname().sysname == "Darwin":
            home = Path.home()
            return home / "Library" / "Application Support" / "qwen"
        
        # Default Linux/Unix
        return Path.home() / ".config" / "qwen"
    
    # Fallback for any other system
    return Path.home() / ".qwen"


def get_config_file() -> Path:
    """Get the path to the main config file."""
    return get_config_dir() / "config.yaml"


def get_token_file() -> Path:
    """Get the path to the token storage file."""
    return get_config_dir() / "token"


def get_runs_dir() -> Path:
    """Get the directory for storing run artifacts."""
    return get_config_dir() / "runs"


def ensure_config_dir() -> Path:
    """Ensure the config directory exists and return it."""
    config_dir = get_config_dir()
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def ensure_runs_dir() -> Path:
    """Ensure the runs directory exists and return it."""
    runs_dir = get_runs_dir()
    runs_dir.mkdir(parents=True, exist_ok=True)
    return runs_dir
