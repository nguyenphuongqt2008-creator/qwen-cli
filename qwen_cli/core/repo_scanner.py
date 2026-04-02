"""Repository scanning module for codebase analysis."""

import os
import subprocess
from pathlib import Path
from typing import Dict, List, Any, Optional, Set
import json
import fnmatch


class RepoScanner:
    """Scans repository to gather comprehensive information about the codebase.
    
    This module is responsible for:
    - Detecting project structure and files
    - Identifying programming languages
    - Finding dependencies from various package managers
    - Locating configuration files
    - Gathering git information
    - Filtering out irrelevant files (binaries, large generated dirs)
    """
    
    # Directories to skip during scanning
    SKIP_DIRS = {
        '.git', '__pycache__', '.venv', 'venv', 'node_modules',
        '.pytest_cache', '.coverage', 'htmlcov', 'dist', 'build',
        'target', '.vscode', '.idea', '.tox', 'eggs', '*.egg-info',
        'vendor', 'Pods', '.gradle', '.maven', 'bin', 'obj',
        '.DS_Store', 'Thumbs.db', '.terraform', '.serverless',
    }
    
    # File patterns to skip
    SKIP_PATTERNS = {
        '*.pyc', '*.pyo', '*.so', '*.dll', '*.dylib', '*.exe',
        '*.bin', '*.dat', '*.db', '*.sqlite', '*.sqlite3',
        '*.zip', '*.tar', '*.gz', '*.rar', '*.7z', '*.bz2',
        '*.jpg', '*.jpeg', '*.png', '*.gif', '*.svg', '*.ico',
        '*.pdf', '*.doc', '*.docx', '*.xls', '*.xlsx', '*.ppt',
        '*.pptx', '*.mp3', '*.mp4', '*.avi', '*.mov', '*.wav',
        '*.flac', '*.webm', '*.mkv', '*.psd', '*.ai', '*.eps',
        '*.jar', '*.war', '*.ear', '*.class', '*.o', '*.a',
        '*.lock', '*.min.js', '*.min.css', 'package-lock.json',
    }
    
    # Maximum file size to read (in bytes)
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    
    # Binary file extensions
    BINARY_EXTENSIONS = {
        '.pyc', '.pyo', '.so', '.dll', '.dylib', '.exe', '.bin',
        '.dat', '.db', '.sqlite', '.zip', '.tar', '.gz', '.rar',
        '.jpg', '.jpeg', '.png', '.gif', '.pdf', '.doc', '.docx',
        '.xls', '.xlsx', '.ppt', '.pptx', '.mp3', '.mp4', '.avi',
        '.jar', '.war', '.class', '.o', '.a', '.woff', '.woff2',
        '.ttf', '.eot', '.ico', '.psd', '.ai', '.eps',
    }
    
    def scan_repo(self, root_path: str = ".") -> Dict[str, Any]:
        """Scan the repository and return structured information.
        
        Args:
            root_path: Path to the repository root
            
        Returns:
            Dictionary containing comprehensive repo information
        """
        root = Path(root_path).resolve()
        
        if not root.exists():
            raise ValueError(f"Path does not exist: {root}")
        
        if not root.is_dir():
            raise ValueError(f"Path is not a directory: {root}")
        
        repo_info = {
            'root_path': str(root),
            'git_info': self._get_git_info(root),
            'file_tree': self._build_file_tree(root),
            'languages': self._detect_languages(root),
            'dependencies': self._detect_dependencies(root),
            'config_files': self._find_config_files(root),
            'entry_points': self._find_entry_points(root),
            'test_structure': self._analyze_test_structure(root),
        }
        
        return repo_info
    
    def _should_skip_dir(self, dir_name: str) -> bool:
        """Check if a directory should be skipped."""
        for pattern in self.SKIP_DIRS:
            if fnmatch.fnmatch(dir_name, pattern):
                return True
        return False
    
    def _should_skip_file(self, file_name: str) -> bool:
        """Check if a file should be skipped."""
        for pattern in self.SKIP_PATTERNS:
            if fnmatch.fnmatch(file_name, pattern):
                return True
        return False
    
    def _is_binary_file(self, file_path: Path) -> bool:
        """Check if a file is binary."""
        if file_path.suffix.lower() in self.BINARY_EXTENSIONS:
            return True
        
        try:
            with open(file_path, 'rb') as f:
                chunk = f.read(8192)
                if b'\x00' in chunk:
                    return True
        except (IOError, OSError):
            return True
        
        return False
    
    def _get_git_info(self, root: Path) -> Dict[str, str]:
        """Get git repository information."""
        git_info = {
            'is_git_repo': False,
            'branch': None,
            'commit': None,
            'remote_url': None,
            'status': None,
        }
        
        try:
            # Check if it's a git repo
            git_dir = root / '.git'
            if not git_dir.exists():
                return git_info
            
            git_info['is_git_repo'] = True
            
            # Get current branch
            result = subprocess.run(
                ['git', 'branch', '--show-current'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                git_info['branch'] = result.stdout.strip() or 'HEAD (detached)'
            
            # Get commit hash
            result = subprocess.run(
                ['git', 'rev-parse', 'HEAD'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                git_info['commit'] = result.stdout.strip()[:10]
            
            # Get remote URL
            result = subprocess.run(
                ['git', 'remote', 'get-url', 'origin'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                git_info['remote_url'] = result.stdout.strip()
            
            # Get status summary
            result = subprocess.run(
                ['git', 'status', '--short'],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')
                modified = len([l for l in lines if l.strip()])
                git_info['status'] = f"{modified} changed files" if modified else "clean"
                
        except (subprocess.SubprocessError, FileNotFoundError):
            pass
        
        return git_info
    
    def _build_file_tree(self, root: Path, max_depth: int = 4) -> Dict[str, Any]:
        """Build a hierarchical file tree representation."""
        tree = {
            'name': root.name or str(root),
            'type': 'directory',
            'children': [],
            'file_count': 0,
            'dir_count': 0,
        }
        
        try:
            items = sorted(root.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            
            for item in items:
                if self._should_skip_dir(item.name) or self._should_skip_file(item.name):
                    continue
                
                if item.is_dir():
                    tree['dir_count'] += 1
                    
                    # Recurse into subdirectory
                    child_tree = self._build_file_tree(item, max_depth - 1)
                    tree['children'].append(child_tree)
                    
                elif item.is_file():
                    tree['file_count'] += 1
                    
                    # Only include file details up to max_depth
                    if max_depth > 0:
                        tree['children'].append({
                            'name': item.name,
                            'type': 'file',
                            'size': item.stat().st_size,
                            'extension': item.suffix.lower(),
                        })
                        
        except PermissionError:
            pass
        
        return tree
    
    def _detect_languages(self, root: Path) -> Dict[str, Dict[str, int]]:
        """Detect programming languages and their file counts/sizes."""
        languages = {}
        
        # Common language extension mappings
        lang_extensions = {
            'Python': {'.py', '.pyw', '.pyx', '.pxd'},
            'JavaScript': {'.js', '.jsx', '.mjs'},
            'TypeScript': {'.ts', '.tsx'},
            'Java': {'.java', '.jsp', '.jspx'},
            'C': {'.c', '.h'},
            'C++': {'.cpp', '.hpp', '.cc', '.cxx', '.hxx'},
            'C#': {'.cs', '.csx'},
            'Go': {'.go'},
            'Rust': {'.rs'},
            'Ruby': {'.rb', '.erb'},
            'PHP': {'.php', '.phtml'},
            'Swift': {'.swift'},
            'Kotlin': {'.kt', '.kts'},
            'Scala': {'.scala', '.sc'},
            'HTML': {'.html', '.htm', '.xhtml'},
            'CSS': {'.css', '.scss', '.sass', '.less', '.styl'},
            'Shell': {'.sh', '.bash', '.zsh', '.fish'},
            'SQL': {'.sql', '.sqlite'},
            'YAML': {'.yaml', '.yml'},
            'JSON': {'.json'},
            'XML': {'.xml', '.xsd', '.xslt'},
            'Markdown': {'.md', '.markdown', '.rst'},
            'Dockerfile': {'Dockerfile'},
            'Makefile': {'Makefile', '.mk'},
        }
        
        for dirpath, dirnames, filenames in os.walk(root):
            # Skip ignored directories
            dirnames[:] = [d for d in dirnames if not self._should_skip_dir(d)]
            
            for filename in filenames:
                if self._should_skip_file(filename):
                    continue
                
                filepath = Path(dirpath) / filename
                
                # Determine language
                detected_lang = None
                for lang, extensions in lang_extensions.items():
                    if filename in extensions or filepath.suffix.lower() in extensions:
                        detected_lang = lang
                        break
                
                if detected_lang is None:
                    ext = filepath.suffix.lower()
                    if ext:
                        detected_lang = f"Other ({ext})"
                    else:
                        detected_lang = "Other"
                
                if detected_lang not in languages:
                    languages[detected_lang] = {'count': 0, 'size': 0}
                
                try:
                    size = filepath.stat().st_size
                    languages[detected_lang]['count'] += 1
                    languages[detected_lang]['size'] += size
                except OSError:
                    pass
        
        return languages
    
    def _detect_dependencies(self, root: Path) -> Dict[str, List[str]]:
        """Detect project dependencies from various package managers."""
        deps = {}
        
        # Python - requirements.txt
        req_file = root / 'requirements.txt'
        if req_file.exists():
            try:
                with open(req_file, 'r', encoding='utf-8', errors='ignore') as f:
                    lines = [
                        line.strip() for line in f.readlines()
                        if line.strip() and not line.startswith('#') and not line.startswith('-')
                    ]
                    deps['python_requirements'] = lines[:50]  # Limit to first 50
            except Exception:
                pass
        
        # Python - setup.py
        setup_file = root / 'setup.py'
        if setup_file.exists():
            deps['python_setup'] = ['setup.py found']
        
        # Python - pyproject.toml
        pyproject = root / 'pyproject.toml'
        if pyproject.exists():
            try:
                content = pyproject.read_text(encoding='utf-8', errors='ignore')
                if '[tool.poetry.dependencies]' in content or '[project.dependencies]' in content:
                    deps['python_pyproject'] = ['pyproject.toml with dependencies']
            except Exception:
                pass
        
        # JavaScript/Node - package.json
        pkg_json = root / 'package.json'
        if pkg_json.exists():
            try:
                with open(pkg_json, 'r', encoding='utf-8', errors='ignore') as f:
                    pkg_data = json.load(f)
                    deps['javascript_dependencies'] = list(pkg_data.get('dependencies', {}).keys())[:30]
                    deps['javascript_dev_dependencies'] = list(pkg_data.get('devDependencies', {}).keys())[:30]
            except Exception:
                pass
        
        # Go - go.mod
        go_mod = root / 'go.mod'
        if go_mod.exists():
            deps['go_modules'] = ['go.mod found']
        
        # Rust - Cargo.toml
        cargo_toml = root / 'Cargo.toml'
        if cargo_toml.exists():
            deps['rust_cargo'] = ['Cargo.toml found']
        
        # Java - pom.xml
        pom_xml = root / 'pom.xml'
        if pom_xml.exists():
            deps['java_maven'] = ['pom.xml found']
        
        # Ruby - Gemfile
        gemfile = root / 'Gemfile'
        if gemfile.exists():
            deps['ruby_bundler'] = ['Gemfile found']
        
        return deps
    
    def _find_config_files(self, root: Path) -> List[str]:
        """Find common configuration files in the repository."""
        config_patterns = [
            'Dockerfile', 'docker-compose.yml', 'docker-compose.yaml',
            '.env', '.env.example', '.env.template',
            'Makefile', '*.mk',
            'Jenkinsfile', '.gitlab-ci.yml', '.github/workflows/*',
            '.gitignore', '.dockerignore', '.prettierignore', '.eslintignore',
            'README*', 'LICENSE*', 'CHANGELOG*', 'CONTRIBUTING*',
            '.eslintrc*', '.prettierrc*', 'tsconfig*.json',
            'pyproject.toml', 'setup.cfg', '.flake8', 'mypy.ini',
            'pytest.ini', 'tox.ini', '.coveragerc',
            'Cargo.toml', 'Cargo.lock', 'go.mod', 'go.sum',
            'pom.xml', 'build.gradle', 'settings.gradle',
            'Gemfile', 'Gemfile.lock',
            'webpack.config.*', 'vite.config.*', 'rollup.config.*',
            'babel.config.*', '.babelrc',
            'nginx.conf', 'apache.conf',
        ]
        
        configs = []
        for pattern in config_patterns:
            matches = list(root.glob(pattern))
            for match in matches[:5]:  # Limit per pattern
                rel_path = str(match.relative_to(root))
                configs.append(rel_path)
        
        return sorted(set(configs))[:100]  # Overall limit
    
    def _find_entry_points(self, root: Path) -> List[Dict[str, str]]:
        """Find potential entry points for the application."""
        entry_points = []
        
        # Common entry point patterns
        patterns = [
            ('main.py', 'Python main'),
            ('app.py', 'Python app'),
            ('index.js', 'JavaScript index'),
            ('index.ts', 'TypeScript index'),
            ('src/main.py', 'Python src main'),
            ('src/index.js', 'JavaScript src index'),
            ('src/main.java', 'Java main'),
            ('Program.cs', 'C# program'),
            ('main.go', 'Go main'),
            ('src/main.rs', 'Rust main'),
        ]
        
        for pattern, description in patterns:
            path = root / pattern
            if path.exists() and path.is_file():
                entry_points.append({
                    'path': pattern,
                    'type': description,
                })
        
        return entry_points
    
    def _analyze_test_structure(self, root: Path) -> Dict[str, Any]:
        """Analyze the test structure of the repository."""
        test_info = {
            'has_tests': False,
            'test_dirs': [],
            'test_files': [],
            'test_frameworks': [],
        }
        
        # Look for test directories
        test_dir_names = ['test', 'tests', 'spec', 'specs', '__tests__', 'testing']
        
        for item in root.iterdir():
            if item.is_dir() and item.name.lower() in test_dir_names:
                test_info['test_dirs'].append(str(item.relative_to(root)))
                test_info['has_tests'] = True
        
        # Look for test files
        test_patterns = ['test_*.py', '*_test.py', '*.test.js', '*.spec.js', '*.test.ts']
        
        for pattern in test_patterns:
            for match in root.rglob(pattern):
                if not any(skip in str(match) for skip in self.SKIP_DIRS):
                    test_info['test_files'].append(str(match.relative_to(root)))
                    test_info['has_tests'] = True
        
        # Limit test files list
        test_info['test_files'] = test_info['test_files'][:50]
        
        # Detect test frameworks
        framework_indicators = {
            'pytest': ['pytest.ini', 'conftest.py', 'pytest'],
            'unittest': ['unittest'],
            'jest': ['jest.config', 'jest.config.js'],
            'mocha': ['mocha.opts', 'mocha'],
            'rspec': ['.rspec', 'spec_helper.rb'],
            'junit': ['pom.xml'],  # Heuristic
        }
        
        for framework, indicators in framework_indicators.items():
            for indicator in indicators:
                if any(indicator in f for f in test_info['test_files']) or \
                   any(indicator in str(root / d) for d in test_info['test_dirs']):
                    test_info['test_frameworks'].append(framework)
                    break
        
        return test_info
