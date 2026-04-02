"""
Test fixtures and configuration.
"""
import os
import tempfile
from pathlib import Path

import pytest


@pytest.fixture
def temp_dir():
    """Create a temporary directory for tests."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_repo(temp_dir):
    """Create a sample repository structure for testing."""
    # Create some sample files
    (temp_dir / "main.py").write_text("""
def hello():
    print("Hello, World!")

if __name__ == "__main__":
    hello()
""")
    
    (temp_dir / "utils.py").write_text("""
def add(a, b):
    return a + b

def subtract(a, b):
    return a - b
""")
    
    (temp_dir / "README.md").write_text("# Sample Repo\n\nA test repository.")
    
    # Create a subdirectory
    subdir = temp_dir / "tests"
    subdir.mkdir()
    (subdir / "test_main.py").write_text("""
def test_hello():
    assert True
""")
    
    # Create some files to ignore
    (temp_dir / ".gitignore").write_text("*.pyc\n__pycache__/")
    
    return temp_dir


@pytest.fixture
def mock_env_token(monkeypatch):
    """Set up a mock API token in environment."""
    monkeypatch.setenv("QWEN_API_KEY", "test_token_12345678901234567890")
    return "test_token_12345678901234567890"


@pytest.fixture
def demo_repo_with_bug(temp_dir):
    """
    Create a demo repository with a known bug.
    
    The bug: The add function has an off-by-one error.
    """
    # Create app.py with a bug
    (temp_dir / "app.py").write_text("""
def add(a, b):
    # BUG: Off by one error
    return a + b - 1

def multiply(a, b):
    return a * b

if __name__ == "__main__":
    print(f"2 + 3 = {add(2, 3)}")  # Should be 5, but returns 4
""")
    
    # Create tests
    test_dir = temp_dir / "tests"
    test_dir.mkdir()
    (test_dir / "test_app.py").write_text("""
from app import add, multiply

def test_add():
    assert add(2, 3) == 5, "2 + 3 should equal 5"
    assert add(0, 0) == 0, "0 + 0 should equal 0"
    assert add(-1, 1) == 0, "-1 + 1 should equal 0"

def test_multiply():
    assert multiply(2, 3) == 6
    assert multiply(0, 5) == 0
""")
    
    # Create requirements
    (temp_dir / "requirements.txt").write_text("")
    
    # Create README
    (temp_dir / "README.md").write_text("""
# Demo Bug Repository

This repository contains a simple Python application with a known bug.

## The Bug

The `add` function in `app.py` has an off-by-one error.
It returns `a + b - 1` instead of `a + b`.

## Running Tests

```bash
python -m pytest tests/
```
""")
    
    return temp_dir
