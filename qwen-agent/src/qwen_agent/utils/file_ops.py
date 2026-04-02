"""File operations utilities."""

from pathlib import Path
from typing import Optional


def safe_read_file(file_path: str, max_size: int = 1024*1024) -> Optional[str]:
    """
    Safely read a file with size limits.
    
    Args:
        file_path: Path to the file
        max_size: Maximum file size in bytes (default 1MB)
        
    Returns:
        File content as string, or None if file doesn't exist
        
    Raises:
        ValueError: If file is too large or appears to be binary
    """
    path = Path(file_path)
    
    # Check if file exists
    if not path.exists():
        return None
    
    # Check file size
    if path.stat().st_size > max_size:
        raise ValueError(f"File {file_path} exceeds maximum size limit of {max_size} bytes")
    
    # Check if it's a binary file
    if _is_binary_file(path):
        raise ValueError(f"File {file_path} appears to be binary")
    
    with open(path, 'r', encoding='utf-8', errors='ignore') as f:
        return f.read()


def safe_write_file(file_path: str, content: str) -> bool:
    """
    Safely write content to a file.
    
    Creates parent directories if they don't exist.
    
    Args:
        file_path: Path to the file
        content: Content to write
        
    Returns:
        True if successful
    """
    path = Path(file_path)
    
    # Create parent directories if they don't exist
    path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    
    return True


def _is_binary_file(file_path: Path) -> bool:
    """Check if a file is binary by looking for null bytes."""
    try:
        with open(file_path, 'rb') as f:
            chunk = f.read(1024)
            return b'\0' in chunk
    except:
        return True  # Assume binary if we can't read it


def get_file_info(file_path: str) -> dict:
    """
    Get information about a file.
    
    Returns:
        Dictionary with file metadata
    """
    path = Path(file_path)
    
    if not path.exists():
        return {'exists': False}
    
    stat = path.stat()
    
    return {
        'exists': True,
        'path': str(path),
        'size': stat.st_size,
        'is_file': path.is_file(),
        'is_dir': path.is_dir(),
        'extension': path.suffix.lower(),
        'name': path.name,
    }


def list_files(directory: str, pattern: str = "*", recursive: bool = False) -> list:
    """
    List files in a directory matching a pattern.
    
    Args:
        directory: Directory to search
        pattern: Glob pattern to match
        recursive: Whether to search recursively
        
    Returns:
        List of file paths as strings
    """
    path = Path(directory)
    
    if not path.exists() or not path.is_dir():
        return []
    
    if recursive:
        files = path.rglob(pattern)
    else:
        files = path.glob(pattern)
    
    return [str(f) for f in files if f.is_file()]
