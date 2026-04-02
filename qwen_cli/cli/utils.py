"""CLI utility functions."""

import os
import platform
from pathlib import Path


def get_config_dir() -> Path:
    """Get the appropriate config directory for the current platform."""
    # Allow environment variable override
    env_dir = os.environ.get("QWEN_CONFIG_DIR")
    if env_dir:
        config_dir = Path(env_dir)
    else:
        system = platform.system().lower()
        
        if system == "windows":
            base_dir = Path(os.environ.get("APPDATA", ""))
        elif system == "darwin":  # macOS
            base_dir = Path.home() / "Library" / "Application Support"
        else:  # Linux and other Unix-like systems
            base_dir = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
        
        config_dir = base_dir / "qwen-cli"
    
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def get_reports_dir() -> Path:
    """Get the reports directory."""
    reports_dir = Path.home() / ".qwen-cli" / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    return reports_dir


def get_runs_dir() -> Path:
    """Get the runs directory for run-id based artifacts."""
    runs_dir = Path.home() / ".qwen-cli" / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    return runs_dir
