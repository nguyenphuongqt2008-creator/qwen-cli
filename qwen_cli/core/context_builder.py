"""Context builder module for constructing AI-friendly repository context."""

from typing import Dict, Any, List
from pathlib import Path


class ContextBuilder:
    """Builds comprehensive context for the AI model based on repository information.
    
    This module transforms raw repository scan data into a well-structured,
    token-efficient context that helps the AI understand the codebase.
    """
    
    # Maximum context size (tokens approximation)
    MAX_CONTEXT_TOKENS = 8000
    
    # Approximate characters per token
    CHARS_PER_TOKEN = 4
    
    def build_context(self, repo_info: Dict[str, Any], task: str = None) -> str:
        """Build a comprehensive context string from repository information.
        
        Args:
            repo_info: Dictionary from RepoScanner.scan_repo()
            task: Optional task description to tailor context
            
        Returns:
            Formatted context string for the AI model
        """
        sections = []
        
        # Task context (if provided)
        if task:
            sections.append(self._build_task_section(task))
        
        # Repository overview
        sections.append(self._build_overview_section(repo_info))
        
        # Git information
        if repo_info.get('git_info', {}).get('is_git_repo'):
            sections.append(self._build_git_section(repo_info['git_info']))
        
        # Language breakdown
        if repo_info.get('languages'):
            sections.append(self._build_languages_section(repo_info['languages']))
        
        # Dependencies
        if repo_info.get('dependencies'):
            sections.append(self._build_dependencies_section(repo_info['dependencies']))
        
        # Project structure (condensed)
        if repo_info.get('file_tree'):
            sections.append(self._build_structure_section(repo_info['file_tree']))
        
        # Configuration files
        if repo_info.get('config_files'):
            sections.append(self._build_config_section(repo_info['config_files']))
        
        # Test structure
        if repo_info.get('test_structure'):
            sections.append(self._build_tests_section(repo_info['test_structure']))
        
        # Entry points
        if repo_info.get('entry_points'):
            sections.append(self._build_entry_points_section(repo_info['entry_points']))
        
        context = "\n\n".join(sections)
        
        # Truncate if too long
        max_chars = self.MAX_CONTEXT_TOKENS * self.CHARS_PER_TOKEN
        if len(context) > max_chars:
            context = self._truncate_context(context, max_chars)
        
        return context
    
    def _build_task_section(self, task: str) -> str:
        """Build the task description section."""
        return f"""## TASK

{task}"""
    
    def _build_overview_section(self, repo_info: Dict[str, Any]) -> str:
        """Build repository overview section."""
        root_path = Path(repo_info['root_path'])
        tree = repo_info.get('file_tree', {})
        
        file_count = tree.get('file_count', 0)
        dir_count = tree.get('dir_count', 0)
        
        # Count total files recursively
        def count_items(tree_dict):
            files = tree_dict.get('file_count', 0)
            dirs = tree_dict.get('dir_count', 0)
            for child in tree_dict.get('children', []):
                if child.get('type') == 'directory':
                    sub_files, sub_dirs = count_items(child)
                    files += sub_files
                    dirs += sub_dirs
            return files, dirs
        
        total_files, total_dirs = count_items(tree)
        
        return f"""## REPOSITORY OVERVIEW

**Path:** {repo_info['root_path']}
**Name:** {root_path.name}
**Total Files:** ~{total_files}
**Total Directories:** ~{total_dirs}"""
    
    def _build_git_section(self, git_info: Dict[str, str]) -> str:
        """Build git information section."""
        lines = [
            "## VERSION CONTROL",
            f"**Branch:** {git_info.get('branch', 'unknown')}",
            f"**Commit:** {git_info.get('commit', 'unknown')}",
        ]
        
        if git_info.get('remote_url'):
            # Redact credentials from URL
            url = git_info['remote_url']
            if '@' in url:
                url = url.split('@')[-1]
            lines.append(f"**Remote:** {url}")
        
        if git_info.get('status'):
            lines.append(f"**Status:** {git_info['status']}")
        
        return "\n".join(lines)
    
    def _build_languages_section(self, languages: Dict[str, Dict[str, int]]) -> str:
        """Build programming languages section."""
        lines = ["## LANGUAGES"]
        
        # Sort by file count
        sorted_langs = sorted(
            languages.items(),
            key=lambda x: x[1].get('count', 0),
            reverse=True
        )
        
        for lang, stats in sorted_langs[:15]:  # Top 15 languages
            count = stats.get('count', 0)
            size = stats.get('size', 0)
            size_str = self._format_size(size)
            lines.append(f"- **{lang}:** {count} files ({size_str})")
        
        return "\n".join(lines)
    
    def _build_dependencies_section(self, dependencies: Dict[str, List[str]]) -> str:
        """Build dependencies section."""
        lines = ["## DEPENDENCIES"]
        
        for dep_type, deps in dependencies.items():
            type_name = dep_type.replace('_', ' ').title()
            lines.append(f"\n**{type_name}:**")
            
            if isinstance(deps, list):
                for dep in deps[:20]:  # Limit displayed dependencies
                    lines.append(f"  - {dep}")
                if len(deps) > 20:
                    lines.append(f"  ... and {len(deps) - 20} more")
            else:
                lines.append(f"  {deps}")
        
        return "\n".join(lines)
    
    def _build_structure_section(self, file_tree: Dict[str, Any], indent: int = 0) -> str:
        """Build condensed project structure section."""
        lines = ["## PROJECT STRUCTURE"]
        
        def render_tree(tree, level=0, max_children=8):
            result = []
            prefix = "  " * level
            
            name = tree.get('name', '')
            children = tree.get('children', [])[:max_children]
            
            if level == 0:
                result.append(f"{prefix}{name}/")
            else:
                result.append(f"{prefix}{name}")
            
            for i, child in enumerate(children):
                if child.get('type') == 'directory':
                    result.extend(render_tree(child, level + 1, max_children))
                else:
                    ext = child.get('extension', '')
                    result.append(f"{prefix}  {child['name']}")
            
            if len(tree.get('children', [])) > max_children:
                remaining = len(tree['children']) - max_children
                result.append(f"{prefix}  ... ({remaining} more)")
            
            return result
        
        lines.extend(render_tree(file_tree))
        return "\n".join(lines)
    
    def _build_config_section(self, config_files: List[str]) -> str:
        """Build configuration files section."""
        lines = ["## CONFIGURATION FILES"]
        
        # Group by type
        docker_files = [f for f in config_files if 'docker' in f.lower()]
        ci_files = [f for f in config_files if any(x in f for x in ['github', 'gitlab', 'jenkins', 'ci'])]
        python_files = [f for f in config_files if any(f.endswith(ext) for ext in ['.toml', '.cfg', '.ini'])]
        js_files = [f for f in config_files if any(x in f for x in ['eslint', 'prettier', 'webpack', 'vite', 'tsconfig'])]
        other_files = [f for f in config_files if f not in docker_files + ci_files + python_files + js_files]
        
        if docker_files:
            lines.append("\n**Docker:**")
            for f in docker_files[:5]:
                lines.append(f"  - {f}")
        
        if ci_files:
            lines.append("\n**CI/CD:**")
            for f in ci_files[:5]:
                lines.append(f"  - {f}")
        
        if python_files:
            lines.append("\n**Python:**")
            for f in python_files[:5]:
                lines.append(f"  - {f}")
        
        if js_files:
            lines.append("\n**JavaScript/TypeScript:**")
            for f in js_files[:5]:
                lines.append(f"  - {f}")
        
        if other_files:
            lines.append("\n**Other:**")
            for f in other_files[:10]:
                lines.append(f"  - {f}")
        
        return "\n".join(lines)
    
    def _build_tests_section(self, test_info: Dict[str, Any]) -> str:
        """Build test structure section."""
        lines = ["## TEST STRUCTURE"]
        
        if not test_info.get('has_tests'):
            lines.append("No test structure detected.")
            return "\n".join(lines)
        
        if test_info.get('test_dirs'):
            lines.append("\n**Test Directories:**")
            for d in test_info['test_dirs']:
                lines.append(f"  - {d}/")
        
        if test_info.get('test_frameworks'):
            lines.append("\n**Detected Frameworks:**")
            for fw in test_info['test_frameworks']:
                lines.append(f"  - {fw}")
        
        if test_info.get('test_files'):
            lines.append(f"\n**Test Files:** ({len(test_info['test_files'])} found)")
            for f in test_info['test_files'][:10]:
                lines.append(f"  - {f}")
            if len(test_info['test_files']) > 10:
                lines.append(f"  ... and {len(test_info['test_files']) - 10} more")
        
        return "\n".join(lines)
    
    def _build_entry_points_section(self, entry_points: List[Dict[str, str]]) -> str:
        """Build entry points section."""
        lines = ["## ENTRY POINTS"]
        
        for ep in entry_points:
            lines.append(f"- `{ep['path']}` ({ep['type']})")
        
        return "\n".join(lines)
    
    def _format_size(self, size_bytes: int) -> str:
        """Format byte size as human-readable string."""
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024
        return f"{size_bytes:.1f} TB"
    
    def _truncate_context(self, context: str, max_chars: int) -> str:
        """Truncate context while preserving important sections."""
        if len(context) <= max_chars:
            return context
        
        # Keep the beginning and add truncation notice
        truncated = context[:max_chars - 200]
        truncated += "\n\n... [context truncated due to length] ..."
        
        return truncated
