"""
Repository Scanner and Context Builder.

Scans repositories to understand:
- Project structure
- Tech stack detection
- Key files identification
- Compact context building for LLM prompts
"""
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# Directories to ignore when scanning
IGNORE_DIRS: Set[str] = {
    ".git", ".svn", ".hg",
    "node_modules", "__pycache__", "venv", ".venv", "env", ".env",
    "dist", "build", "target", "out", ".idea", ".vscode",
    "*.egg-info", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "coverage", "htmlcov", ".tox",
}

# File patterns to ignore
IGNORE_FILES: Set[str] = {
    "*.pyc", "*.pyo", "*.so", "*.dll", "*.dylib",
    "*.exe", "*.bin", "*.dat", "*.db", "*.sqlite",
    "*.log", "*.lock",
}

# Binary file extensions (skip these)
BINARY_EXTENSIONS: Set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg",
    ".mp3", ".mp4", ".avi", ".mov", ".wav",
    ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx",
    ".zip", ".tar", ".gz", ".rar", ".7z",
    ".pickle", ".pkl", ".parquet", ".feather",
}

# Stack detection keywords
STACK_KEYWORDS = {
    "python": ["requirements.txt", "setup.py", "pyproject.toml", "pipfile", ".py"],
    "javascript": ["package.json", "yarn.lock", ".js", ".ts", ".jsx", ".tsx"],
    "rust": ["Cargo.toml", ".rs"],
    "go": ["go.mod", "go.sum", ".go"],
    "java": ["pom.xml", "build.gradle", ".java"],
    "ruby": ["Gemfile", ".rb", ".erb"],
    "php": ["composer.json", ".php"],
    "dotnet": [".csproj", ".sln", ".cs", ".vb"],
    "cmake": ["CMakeLists.txt", ".cmake"],
    "make": ["Makefile", "makefile"],
}


@dataclass
class FileInfo:
    """Information about a file."""
    path: str
    size: int
    extension: str
    is_binary: bool


@dataclass 
class RepoInfo:
    """Information about a repository."""
    root: str
    files: List[FileInfo] = field(default_factory=list)
    stacks: List[str] = field(default_factory=list)
    total_size: int = 0
    file_count: int = 0
    
    def to_summary(self) -> str:
        """Create a compact summary of the repo."""
        lines = [
            f"Repository: {self.root}",
            f"Total files: {self.file_count}",
            f"Total size: {self._format_size(self.total_size)}",
            f"Detected stacks: {', '.join(self.stacks) if self.stacks else 'unknown'}",
        ]
        
        # Add key files
        key_files = self._get_key_files()
        if key_files:
            lines.append("Key files:")
            for f in key_files[:10]:
                lines.append(f"  - {f}")
        
        return "\n".join(lines)
    
    @staticmethod
    def _format_size(size: int) -> str:
        """Format bytes as human-readable size."""
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f}{unit}"
            size /= 1024
        return f"{size:.1f}TB"
    
    def _get_key_files(self) -> List[str]:
        """Get list of key/important files."""
        key_patterns = [
            "README", "LICENSE", "CONTRIBUTING", "CHANGELOG",
            "requirements.txt", "setup.py", "pyproject.toml",
            "package.json", "Cargo.toml", "go.mod", "pom.xml",
            "Makefile", "CMakeLists.txt",
            "main.py", "app.py", "index.js", "main.rs",
        ]
        
        key_files = []
        for f in self.files:
            basename = os.path.basename(f.path).lower()
            for pattern in key_patterns:
                if pattern.lower() in basename:
                    key_files.append(f.path)
                    break
        
        return sorted(key_files)


class RepoScanner:
    """
    Scans repositories to understand structure and content.
    
    Responsibilities:
    - Walk directory tree
    - Detect tech stack
    - Identify key files
    - Build compact context for LLM
    """
    
    def __init__(
        self,
        root: str,
        max_file_size: int = 1024 * 1024,  # 1MB max per file
        max_total_size: int = 10 * 1024 * 1024,  # 10MB total
    ):
        self.root = Path(root).resolve()
        self.max_file_size = max_file_size
        self.max_total_size = max_total_size
    
    def scan(self) -> RepoInfo:
        """Scan the repository and return info."""
        info = RepoInfo(root=str(self.root))
        total_size = 0
        
        for dirpath, dirnames, filenames in os.walk(self.root):
            # Filter out ignored directories
            dirnames[:] = [
                d for d in dirnames 
                if not self._should_ignore_dir(d)
            ]
            
            for filename in filenames:
                if self._should_ignore_file(filename):
                    continue
                
                filepath = Path(dirpath) / filename
                rel_path = str(filepath.relative_to(self.root))
                
                try:
                    stat = filepath.stat()
                    size = stat.st_size
                except OSError:
                    continue
                
                # Skip if too large
                if size > self.max_file_size:
                    continue
                
                # Check total size limit
                if total_size + size > self.max_total_size:
                    continue
                
                ext = filepath.suffix.lower()
                is_binary = ext in BINARY_EXTENSIONS or self._is_binary(filepath)
                
                file_info = FileInfo(
                    path=rel_path,
                    size=size,
                    extension=ext,
                    is_binary=is_binary,
                )
                
                info.files.append(file_info)
                info.file_count += 1
                total_size += size
        
        info.total_size = total_size
        info.stacks = self._detect_stacks(info.files)
        
        return info
    
    def _should_ignore_dir(self, dirname: str) -> bool:
        """Check if directory should be ignored."""
        return dirname in IGNORE_DIRS or dirname.startswith(".")
    
    def _should_ignore_file(self, filename: str) -> bool:
        """Check if file should be ignored."""
        import fnmatch
        for pattern in IGNORE_FILES:
            if fnmatch.fnmatch(filename, pattern):
                return True
        return False
    
    def _is_binary(self, filepath: Path) -> bool:
        """Check if file is binary by reading first bytes."""
        try:
            with open(filepath, "rb") as f:
                chunk = f.read(8192)
                # Check for null bytes (common in binary files)
                if b"\x00" in chunk:
                    return True
        except (IOError, OSError):
            return True
        return False
    
    def _detect_stacks(self, files: List[FileInfo]) -> List[str]:
        """Detect tech stacks from file patterns."""
        detected = set()
        
        for f in files:
            basename = os.path.basename(f.path).lower()
            ext = f.extension
            
            for stack, keywords in STACK_KEYWORDS.items():
                for keyword in keywords:
                    if keyword.startswith("."):
                        if ext == keyword.lower():
                            detected.add(stack)
                    elif keyword.lower() == basename:
                        detected.add(stack)
        
        return sorted(detected)
    
    def get_file_content(self, rel_path: str) -> Optional[str]:
        """Read content of a file relative to repo root."""
        filepath = self.root / rel_path
        
        if not filepath.exists():
            return None
        
        try:
            # Check if binary
            if filepath.suffix.lower() in BINARY_EXTENSIONS:
                return None
            
            return filepath.read_text(errors="replace")
        except (IOError, OSError):
            return None
    
    def build_context(
        self,
        include_files: Optional[List[str]] = None,
        max_context_tokens: int = 8000,
    ) -> str:
        """
        Build compact context for LLM prompts.
        
        Args:
            include_files: Specific files to include (optional)
            max_context_tokens: Approximate max tokens (4 chars ≈ 1 token)
            
        Returns:
            Formatted context string
        """
        info = self.scan()
        max_chars = max_context_tokens * 4
        
        lines = [info.to_summary(), ""]
        current_length = sum(len(l) for l in lines)
        
        # If specific files requested, include those
        if include_files:
            lines.append("=== Requested Files ===")
            for rel_path in include_files:
                content = self.get_file_content(rel_path)
                if content:
                    lines.append(f"\n--- {rel_path} ---")
                    lines.append(content[:max_chars // len(include_files)])
        else:
            # Include key source files
            lines.append("=== Source Files ===")
            source_extensions = {".py", ".js", ".ts", ".rs", ".go", ".java", ".c", ".cpp", ".h"}
            
            for f in info.files:
                if f.extension in source_extensions:
                    content = self.get_file_content(f.path)
                    if content:
                        entry = f"\n--- {f.path} ---\n{content}"
                        if current_length + len(entry) > max_chars:
                            break
                        lines.append(entry)
                        current_length += len(entry)
        
        return "\n".join(lines)
