"""Context builder module."""

from pathlib import Path
from typing import Dict, Any, List


class ContextBuilder:
    """Builds context for the AI model based on repository information."""
    
    MAX_FILE_SIZE = 50000  # 50KB max per file
    MAX_FILES_IN_CONTEXT = 20
    
    def __init__(self, scanner):
        self.scanner = scanner
    
    def build_context(self, repo_info: Dict[str, Any]) -> str:
        """Build context string from repository information."""
        context_parts = []
        
        # Repository overview
        context_parts.append("=" * 60)
        context_parts.append("REPOSITORY OVERVIEW")
        context_parts.append("=" * 60)
        context_parts.append(f"Root Path: {repo_info['root_path']}")
        context_parts.append(f"Git Branch: {repo_info['git_info']['branch']}")
        context_parts.append(f"Git Commit: {repo_info['git_info']['commit']}")
        context_parts.append("")
        
        # File statistics
        context_parts.append("FILE STATISTICS")
        context_parts.append("-" * 40)
        context_parts.append(f"Total Files: {len(repo_info['files'])}")
        context_parts.append(f"Source Files: {len(repo_info['source_files'])}")
        context_parts.append(f"Test Files: {len(repo_info['test_files'])}")
        context_parts.append(f"Config Files: {len(repo_info['config_files'])}")
        context_parts.append("")
        
        # Directory structure
        context_parts.append("DIRECTORY STRUCTURE")
        context_parts.append("-" * 40)
        for dir_name in sorted(repo_info['directories'])[:15]:
            context_parts.append(f"  {dir_name}/")
        if len(repo_info['directories']) > 15:
            context_parts.append(f"  ... and {len(repo_info['directories']) - 15} more directories")
        context_parts.append("")
        
        # Source files listing
        context_parts.append("SOURCE FILES")
        context_parts.append("-" * 40)
        for file_path in sorted(repo_info['source_files'])[:20]:
            context_parts.append(f"  {file_path}")
        if len(repo_info['source_files']) > 20:
            context_parts.append(f"  ... and {len(repo_info['source_files']) - 20} more source files")
        context_parts.append("")
        
        # Test files
        if repo_info['test_files']:
            context_parts.append("TEST FILES")
            context_parts.append("-" * 40)
            for file_path in sorted(repo_info['test_files']):
                context_parts.append(f"  {file_path}")
            context_parts.append("")
        
        # Config files
        if repo_info['config_files']:
            context_parts.append("CONFIGURATION FILES")
            context_parts.append("-" * 40)
            for file_path in sorted(repo_info['config_files']):
                context_parts.append(f"  {file_path}")
            context_parts.append("")
        
        # Dependencies
        if repo_info.get('dependencies'):
            context_parts.append("DEPENDENCIES")
            context_parts.append("-" * 40)
            for dep_type, deps in repo_info['dependencies'].items():
                if isinstance(deps, list):
                    context_parts.append(f"{dep_type}:")
                    for dep in deps[:10]:
                        context_parts.append(f"  - {dep}")
                    if len(deps) > 10:
                        context_parts.append(f"  ... and {len(deps) - 10} more")
            context_parts.append("")
        
        # File contents (first few source files)
        context_parts.append("FILE CONTENTS (Preview)")
        context_parts.append("-" * 40)
        
        root_path = Path(repo_info['root_path'])
        files_added = 0
        
        # Prioritize test files and then source files
        priority_files = repo_info['test_files'] + repo_info['source_files']
        
        for file_path in priority_files[:self.MAX_FILES_IN_CONTEXT]:
            full_path = root_path / file_path
            if full_path.exists():
                try:
                    content = full_path.read_text(encoding='utf-8', errors='ignore')
                    
                    # Truncate if too long
                    if len(content) > self.MAX_FILE_SIZE:
                        content = content[:self.MAX_FILE_SIZE] + "\n\n... [truncated]"
                    
                    context_parts.append(f"\n--- {file_path} ---")
                    context_parts.append(content)
                    files_added += 1
                    
                except Exception as e:
                    context_parts.append(f"\n--- {file_path} ---")
                    context_parts.append(f"[Could not read file: {e}]")
        
        if files_added < len(priority_files):
            context_parts.append(f"\n... and {len(priority_files) - files_added} more files not shown")
        
        return "\n".join(context_parts)
