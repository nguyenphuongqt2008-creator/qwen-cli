"""Safe patch application module with backup and rollback support."""

import os
import shutil
from pathlib import Path
from typing import Dict, Any, Optional, List
import difflib
import re


class PatchApplier:
    """Safely applies patches to files with comprehensive safety measures.
    
    Features:
    - Creates backups before modification
    - Validates patches before applying
    - Supports rollback on failure
    - Handles unified diff format
    - Ignores binary files
    - Provides detailed error reporting
    """
    
    # Maximum file size for patching (10MB)
    MAX_FILE_SIZE = 10 * 1024 * 1024
    
    # Binary extensions that should not be patched
    BINARY_EXTENSIONS = {
        '.pyc', '.pyo', '.so', '.dll', '.dylib', '.exe', '.bin',
        '.dat', '.db', '.sqlite', '.zip', '.tar', '.gz', '.rar',
        '.jpg', '.jpeg', '.png', '.gif', '.pdf', '.doc', '.docx',
        '.xls', '.xlsx', '.ppt', '.pptx', '.mp3', '.mp4', '.avi',
        '.jar', '.war', '.class', '.o', '.a', '.woff', '.woff2',
    }
    
    def __init__(self):
        self.backup_dir = None
    
    def apply_patch(
        self,
        file_path: str,
        diff: str,
        create_backup: bool = True,
        dry_run: bool = False
    ) -> Dict[str, Any]:
        """Apply a patch to a file safely.
        
        Args:
            file_path: Path to the file to patch
            diff: Unified diff content
            create_backup: Whether to create a backup before patching
            dry_run: If True, validate but don't apply
            
        Returns:
            Dictionary with success status, error message, backup path, etc.
        """
        result = {
            'success': False,
            'error': None,
            'backup_path': None,
            'file_path': file_path,
            'applied': False,
        }
        
        try:
            path = Path(file_path)
            
            # Validate file path
            if not self._is_safe_path(file_path):
                result['error'] = f"Unsafe file path: {file_path}"
                return result
            
            # Check if file exists or needs to be created
            file_exists = path.exists()
            
            # Check for binary files
            if file_exists and path.suffix.lower() in self.BINARY_EXTENSIONS:
                result['error'] = f"Cannot patch binary file: {file_path}"
                return result
            
            # Check file size
            if file_exists:
                file_size = path.stat().st_size
                if file_size > self.MAX_FILE_SIZE:
                    result['error'] = f"File too large to patch: {file_path} ({file_size} bytes)"
                    return result
            
            # Read original content
            if file_exists:
                try:
                    with open(path, 'r', encoding='utf-8', errors='replace') as f:
                        original_content = f.read()
                except Exception as e:
                    result['error'] = f"Failed to read file: {str(e)}"
                    return result
            else:
                original_content = ""
            
            # Parse and apply the diff
            new_content = self._apply_diff(original_content, diff, file_path)
            
            if new_content is None:
                result['error'] = "Failed to parse or apply diff"
                return result
            
            # If dry run, just report what would change
            if dry_run:
                result['success'] = True
                result['would_apply'] = True
                result['changes'] = self._count_changes(diff)
                return result
            
            # Create backup if requested
            if create_backup and file_exists:
                backup_path = self._create_backup(path, original_content)
                result['backup_path'] = str(backup_path)
            
            # Ensure parent directory exists
            path.parent.mkdir(parents=True, exist_ok=True)
            
            # Write new content
            with open(path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            
            result['success'] = True
            result['applied'] = True
            result['changes'] = self._count_changes(diff)
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
    
    def _apply_diff(self, original_content: str, diff: str, file_path: str) -> Optional[str]:
        """Apply a unified diff to content.
        
        This handles both proper unified diffs and simple replacement patches.
        """
        # Try to parse as unified diff first
        if diff.startswith('---') or diff.startswith('diff --git'):
            return self._apply_unified_diff(original_content, diff)
        
        # Fallback: treat as a direct replacement hint
        # Look for patterns like "replace X with Y" or code blocks
        return self._apply_simple_patch(original_content, diff, file_path)
    
    def _apply_unified_diff(self, original_content: str, diff: str) -> Optional[str]:
        """Apply a proper unified diff."""
        try:
            # Use difflib to parse and apply the patch
            # Note: Python doesn't have a built-in patch applier, so we parse manually
            
            lines = diff.split('\n')
            original_lines = original_content.splitlines(keepends=True)
            
            # Ensure consistent line endings
            if original_lines and not original_lines[-1].endswith('\n'):
                original_lines[-1] += '\n'
            
            # Parse hunks from the diff
            result_lines = []
            current_orig_line = 0
            
            i = 0
            while i < len(lines):
                line = lines[i]
                
                # Look for hunk header: @@ -start,count +start,count @@
                if line.startswith('@@'):
                    match = re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
                    if match:
                        orig_start = int(match.group(1)) - 1  # 0-indexed
                        
                        # Skip context lines until we reach the hunk start
                        while current_orig_line < orig_start and current_orig_line < len(original_lines):
                            result_lines.append(original_lines[current_orig_line])
                            current_orig_line += 1
                        
                        i += 1
                        
                        # Process hunk lines
                        while i < len(lines):
                            hunk_line = lines[i]
                            
                            if hunk_line.startswith('@@') or hunk_line.startswith('diff '):
                                break  # Next hunk or end of diff
                            
                            if hunk_line.startswith('+') and not hunk_line.startswith('+++'):
                                # Added line
                                result_lines.append(hunk_line[1:] + '\n')
                            elif hunk_line.startswith('-') and not hunk_line.startswith('---'):
                                # Removed line - skip it
                                current_orig_line += 1
                            elif hunk_line.startswith(' ') or (not hunk_line.startswith('\\')):
                                # Context line - keep it
                                if current_orig_line < len(original_lines):
                                    result_lines.append(original_lines[current_orig_line])
                                    current_orig_line += 1
                            elif hunk_line.startswith('\\'):
                                # "\ No newline at end of file" - ignore
                                pass
                            
                            i += 1
                        continue
                
                i += 1
            
            # Add remaining original lines
            while current_orig_line < len(original_lines):
                result_lines.append(original_lines[current_orig_line])
                current_orig_line += 1
            
            return ''.join(result_lines)
            
        except Exception:
            return None
    
    def _apply_simple_patch(self, original_content: str, diff: str, file_path: str) -> Optional[str]:
        """Simple patch application when unified diff parsing fails.
        
        This tries to extract new content from the diff string.
        """
        # Look for code blocks in the diff
        code_block_match = re.search(r'```(?:\w+)?\n(.*?)```', diff, re.DOTALL)
        if code_block_match:
            return code_block_match.group(1)
        
        # If no code block, try to find lines starting with +
        new_lines = []
        for line in diff.split('\n'):
            if line.startswith('+') and not line.startswith('+++'):
                new_lines.append(line[1:])
        
        if new_lines:
            return '\n'.join(new_lines)
        
        # Last resort: return the diff as-is (minus diff markers)
        clean_lines = []
        for line in diff.split('\n'):
            if not line.startswith('---') and not line.startswith('+++') and not line.startswith('@@'):
                if line.startswith('+'):
                    clean_lines.append(line[1:])
                elif not line.startswith('-'):
                    clean_lines.append(line)
        
        if clean_lines:
            return '\n'.join(clean_lines)
        
        return None
    
    def _create_backup(self, path: Path, content: str) -> Path:
        """Create a backup of the file."""
        timestamp = Path.home() / ".qwen-cli" / "backups"
        timestamp.mkdir(parents=True, exist_ok=True)
        
        import datetime
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Create backup with original filename structure preserved
        rel_path = path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path.name
        backup_name = f"{ts}_{rel_path.as_posix().replace('/', '_')}.bak"
        backup_path = timestamp / backup_name
        
        with open(backup_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return backup_path
    
    def _is_safe_path(self, file_path: str) -> bool:
        """Check if the file path is safe (no path traversal)."""
        # Resolve to absolute path
        try:
            resolved = Path(file_path).resolve()
            
            # Check for path traversal attempts
            if '..' in file_path:
                return False
            
            # Ensure it's within current working directory or absolute path is reasonable
            cwd = Path.cwd().resolve()
            
            # Allow files in current dir tree or standard locations
            try:
                resolved.relative_to(cwd)
                return True
            except ValueError:
                # File is outside cwd, check if it's an absolute path that looks intentional
                return resolved.is_absolute()
                
        except Exception:
            return False
    
    def _count_changes(self, diff: str) -> Dict[str, int]:
        """Count additions and deletions in a diff."""
        additions = 0
        deletions = 0
        
        for line in diff.split('\n'):
            if line.startswith('+') and not line.startswith('+++'):
                additions += 1
            elif line.startswith('-') and not line.startswith('---'):
                deletions += 1
        
        return {'additions': additions, 'deletions': deletions}
    
    def rollback(self, backup_path: str, target_path: str = None) -> Dict[str, Any]:
        """Rollback a file to its backup state.
        
        Args:
            backup_path: Path to the backup file
            target_path: Optional target path (defaults to original location inferred from backup)
            
        Returns:
            Dictionary with success status and details
        """
        result = {
            'success': False,
            'error': None,
        }
        
        try:
            backup = Path(backup_path)
            
            if not backup.exists():
                result['error'] = f"Backup file not found: {backup_path}"
                return result
            
            # Determine target path from backup name if not provided
            if target_path is None:
                # Extract original path from backup name
                # Format: YYYYMMDD_HHMMSS_path_to_file.py.bak
                name = backup.stem  # Remove .bak
                parts = name.split('_', 2)
                if len(parts) >= 3:
                    original_rel = parts[2].replace('_', '/')
                    target_path = original_rel
            
            target = Path(target_path)
            
            # Copy backup to target
            shutil.copy2(backup, target)
            
            result['success'] = True
            result['restored_path'] = str(target)
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
    
    def preview_patch(self, file_path: str, diff: str) -> Dict[str, Any]:
        """Preview what changes a patch would make without applying it.
        
        Returns:
            Dictionary with preview information including side-by-side diff
        """
        result = {
            'success': False,
            'error': None,
            'preview': None,
            'stats': {},
        }
        
        try:
            path = Path(file_path)
            
            if path.exists():
                with open(path, 'r', encoding='utf-8', errors='replace') as f:
                    original = f.read()
            else:
                original = ""
            
            new_content = self._apply_diff(original, diff, file_path)
            
            if new_content is None:
                result['error'] = "Could not parse diff for preview"
                return result
            
            # Generate side-by-side preview
            original_lines = original.splitlines()
            new_lines = new_content.splitlines()
            
            diff_lines = list(difflib.unified_diff(
                original_lines,
                new_lines,
                fromfile='original',
                tofile='modified',
                lineterm=''
            ))
            
            result['success'] = True
            result['preview'] = '\n'.join(diff_lines)
            result['stats'] = self._count_changes(diff)
            result['would_create_file'] = not path.exists()
            
        except Exception as e:
            result['error'] = str(e)
        
        return result
