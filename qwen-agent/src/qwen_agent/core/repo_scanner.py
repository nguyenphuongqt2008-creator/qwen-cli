"""Repository scanning module."""

import os
import subprocess
from pathlib import Path
from typing import Dict, List, Any


class RepoScanner:
    """Scans repository to gather information about the codebase."""
    
    # Patterns to skip during scanning
    SKIP_DIRS = {
        '.git', '__pycache__', '.venv', 'venv', 'node_modules',
        '.pytest_cache', '.coverage', 'htmlcov', 'dist', 'build',
        '.vscode', '.idea', 'target', '.tox', '.eggs'
    }
    
    SKIP_EXTENSIONS = {
        '.zip', '.tar', '.gz', '.exe', '.bin', '.so', '.dll', '.dylib',
        '.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.pdf',
        '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx',
        '.jar', '.war', '.ear', '.pyc', '.pyo', '.whl'
    }
    
    def scan_repo(self, root_path: str) -> Dict[str, Any]:
        """Scan the repository and return structured information."""
        root = Path(root_path).resolve()
        
        if not root.exists():
            raise ValueError(f"Path does not exist: {root}")
        
        repo_info = {
            'root_path': str(root),
            'files': [],
            'directories': [],
            'source_files': [],
            'test_files': [],
            'config_files': [],
            'git_info': self._get_git_info(root),
            'dependencies': self._detect_dependencies(root),
        }
        
        # Walk through directory
        for dirpath, dirnames, filenames in os.walk(root):
            # Skip certain directories
            dirnames[:] = [d for d in dirnames if d not in self.SKIP_DIRS]
            
            rel_dirpath = Path(dirpath).relative_to(root)
            
            for dirname in dirnames:
                repo_info['directories'].append(str(rel_dirpath / dirname))
            
            for filename in filenames:
                filepath = Path(dirpath) / filename
                rel_path = filepath.relative_to(root)
                ext = filepath.suffix.lower()
                
                # Skip binary files
                if ext in self.SKIP_EXTENSIONS:
                    continue
                
                # Check if binary by content
                if self._is_binary_file(filepath):
                    continue
                
                repo_info['files'].append(str(rel_path))
                
                # Categorize files
                if ext in ['.py', '.js', '.ts', '.java', '.cpp', '.c', '.h', '.go', '.rs']:
                    repo_info['source_files'].append(str(rel_path))
                
                if 'test' in filename.lower() or 'spec' in filename.lower():
                    repo_info['test_files'].append(str(rel_path))
                
                if filename in ['requirements.txt', 'setup.py', 'pyproject.toml', 
                               'package.json', 'Dockerfile', 'Makefile', 'Cargo.toml']:
                    repo_info['config_files'].append(str(rel_path))
        
        return repo_info
    
    def _get_git_info(self, root: Path) -> Dict[str, str]:
        """Get git repository information."""
        try:
            # Get current branch
            branch_result = subprocess.run(
                ['git', 'branch', '--show-current'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            current_branch = branch_result.stdout.strip() if branch_result.returncode == 0 else "unknown"
            
            # Get commit hash
            commit_result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            commit_hash = commit_result.stdout.strip()[:8] if commit_result.returncode == 0 else "unknown"
            
            return {
                'branch': current_branch,
                'commit': commit_hash
            }
        except Exception:
            return {'branch': 'unknown', 'commit': 'unknown'}
    
    def _detect_dependencies(self, root: Path) -> Dict[str, List[str]]:
        """Detect project dependencies from common config files."""
        deps = {}
        
        # Python - requirements.txt
        req_file = root / 'requirements.txt'
        if req_file.exists():
            try:
                with open(req_file, 'r') as f:
                    lines = [line.strip() for line in f.readlines() 
                            if line.strip() and not line.startswith('#')]
                    deps['python_requirements'] = lines
            except Exception:
                pass
        
        # Python - setup.py
        setup_file = root / 'setup.py'
        if setup_file.exists():
            deps['has_setup_py'] = True
        
        # Python - pyproject.toml
        pyproject_file = root / 'pyproject.toml'
        if pyproject_file.exists():
            deps['has_pyproject'] = True
        
        # JavaScript - package.json
        pkg_file = root / 'package.json'
        if pkg_file.exists():
            try:
                import json
                with open(pkg_file, 'r') as f:
                    pkg_data = json.load(f)
                    deps['javascript_packages'] = list(pkg_data.get('dependencies', {}).keys())
            except Exception:
                pass
        
        return deps
    
    def _is_binary_file(self, filepath: Path) -> bool:
        """Check if a file is binary."""
        try:
            with open(filepath, 'rb') as f:
                chunk = f.read(1024)
                return b'\0' in chunk
        except:
            return True
