"""
Patch Generator and Applier.

Handles:
- Generating patches from model responses
- Applying patches safely with backups
- Previewing diffs
- Rollback on failure
"""
import difflib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class FilePatch:
    """A patch for a single file."""
    filepath: str
    original_content: str
    new_content: str
    diff: str = ""
    
    def __post_init__(self):
        if not self.diff:
            self.diff = self._generate_diff()
    
    def _generate_diff(self) -> str:
        """Generate unified diff."""
        return "".join(difflib.unified_diff(
            self.original_content.splitlines(keepends=True),
            self.new_content.splitlines(keepends=True),
            fromfile=f"a/{self.filepath}",
            tofile=f"b/{self.filepath}",
        ))
    
    @property
    def changes_summary(self) -> str:
        """Summary of changes."""
        lines = self.diff.split("\n")
        additions = sum(1 for l in lines if l.startswith("+") and not l.startswith("+++"))
        deletions = sum(1 for l in lines if l.startswith("-") and not l.startswith("---"))
        return f"+{additions} -{deletions}"


@dataclass
class PatchResult:
    """Result of applying a patch."""
    success: bool
    patches: List[FilePatch]
    applied: List[str]
    failed: List[str]
    rolled_back: List[str]
    error: Optional[str] = None


class PatchParseError(Exception):
    """Raised when patch parsing fails."""
    pass


class PatchApplierError(Exception):
    """Raised when patch application fails."""
    pass


class PatchGenerator:
    """
    Generates patches from model responses.
    
    Expects model to return patches in a structured format:
    ```patch <filepath>
    <original content or context>
    ---
    <new content>
    ```
    
    Or unified diff format:
    ```diff
    --- a/file.py
    +++ b/file.py
    @@ -line,count +line,count @@
    -old line
    +new line
    ```
    """
    
    # Pattern for fenced patch blocks
    PATCH_FENCE_PATTERN = re.compile(
        r'```(?:patch|diff)?\s*(?P<filepath>[^\n`]+)\n(?P<content>.*?)```',
        re.DOTALL | re.IGNORECASE
    )
    
    # Pattern for SEARCH/REPLACE blocks (common in coding agents)
    SEARCH_REPLACE_PATTERN = re.compile(
        r'<<<<<<?\s*SEARCH\s*\n(?P<search>.*?)\n======?\s*\n(?P<replace>.*?)\n>>>>>>?\s*REPLACE',
        re.DOTALL | re.IGNORECASE
    )
    
    def parse_patch_response(self, response: str) -> List[Tuple[str, str]]:
        """
        Parse model response to extract file patches.
        
        Args:
            response: Raw model response text
            
        Returns:
            List of (filepath, new_content) tuples
            
        Raises:
            PatchParseError: If parsing fails
        """
        patches = []
        
        # Try fenced patch format first
        for match in self.PATCH_FENCE_PATTERN.finditer(response):
            filepath = match.group("filepath").strip().strip("`'\" ")
            content = match.group("content").strip()
            
            # Check if it's SEARCH/REPLACE format inside the fence
            sr_match = self.SEARCH_REPLACE_PATTERN.search(content)
            if sr_match:
                # This is a different format, handle separately
                continue
            
            patches.append((filepath, content))
        
        # Try SEARCH/REPLACE format
        if not patches:
            for match in self.SEARCH_REPLACE_PATTERN.finditer(response):
                # For SEARCH/REPLACE, we need more context to determine filepath
                # This is a simplified version - real impl would need better parsing
                replace_content = match.group("replace").strip()
                # We can't determine filepath from this format alone
                # Would need model to specify it differently
                pass
        
        # Fallback: try to detect unified diff
        if not patches and "---" in response and "+++" in response:
            patches = self._parse_unified_diff(response)
        
        if not patches:
            raise PatchParseError(
                "Could not parse patch from response. "
                "Please use the format:\n"
                "```patch <filepath>\n<new content>\n```\n"
                "or provide a unified diff."
            )
        
        return patches
    
    def _parse_unified_diff(self, diff_text: str) -> List[Tuple[str, str]]:
        """Parse unified diff format."""
        # This is a simplified parser
        # A full implementation would properly handle all diff cases
        patches = []
        current_file = None
        new_lines = []
        
        for line in diff_text.split("\n"):
            if line.startswith("+++ b/"):
                if current_file and new_lines:
                    patches.append((current_file, "\n".join(new_lines)))
                current_file = line[6:].strip()
                new_lines = []
            elif line.startswith("+") and not line.startswith("+++"):
                new_lines.append(line[1:])
        
        if current_file and new_lines:
            patches.append((current_file, "\n".join(new_lines)))
        
        return patches


class PatchApplier:
    """
    Applies patches to files safely.
    
    Responsibilities:
    - Create backups before modifying
    - Apply patches
    - Verify changes
    - Rollback on failure
    """
    
    def __init__(self, working_dir: str, backup_dir: Optional[str] = None):
        self.working_dir = Path(working_dir)
        self.backup_dir = Path(backup_dir) if backup_dir else self.working_dir / ".qwen_backups"
        self.backups: Dict[str, Path] = {}
    
    def preview_patch(self, filepath: str, new_content: str) -> FilePatch:
        """
        Preview a patch without applying it.
        
        Args:
            filepath: Relative path to file
            new_content: New content for the file
            
        Returns:
            FilePatch with diff
        """
        full_path = self.working_dir / filepath
        
        if not full_path.exists():
            # New file
            original = ""
        else:
            original = full_path.read_text()
        
        return FilePatch(
            filepath=filepath,
            original_content=original,
            new_content=new_content,
        )
    
    def apply_patch(self, filepath: str, new_content: str, create_backup: bool = True) -> bool:
        """
        Apply a patch to a file.
        
        Args:
            filepath: Relative path to file
            new_content: New content for the file
            create_backup: Whether to create a backup
            
        Returns:
            True if successful
        """
        full_path = self.working_dir / filepath
        
        # Read original if exists
        original = ""
        if full_path.exists():
            original = full_path.read_text()
        
        # Create backup
        if create_backup and original:
            self._create_backup(filepath, original)
        
        # Ensure parent directory exists
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Write new content
        try:
            full_path.write_text(new_content)
            return True
        except IOError as e:
            # Rollback if we created a backup
            if create_backup and filepath in self.backups:
                self.rollback(filepath)
            raise PatchApplierError(f"Failed to write file: {e}")
    
    def apply_patches(self, patches: List[Tuple[str, str]]) -> PatchResult:
        """
        Apply multiple patches.
        
        Args:
            patches: List of (filepath, new_content) tuples
            
        Returns:
            PatchResult with details
        """
        applied = []
        failed = []
        file_patches = []
        
        for filepath, new_content in patches:
            try:
                patch = self.preview_patch(filepath, new_content)
                file_patches.append(patch)
                
                if self.apply_patch(filepath, new_content):
                    applied.append(filepath)
                else:
                    failed.append(filepath)
            except Exception as e:
                failed.append(filepath)
                # Continue with other patches
        
        return PatchResult(
            success=len(failed) == 0,
            patches=file_patches,
            applied=applied,
            failed=failed,
            rolled_back=[],
            error=f"Failed to apply {len(failed)} patch(es)" if failed else None,
        )
    
    def _create_backup(self, filepath: str, content: str) -> Path:
        """Create a backup of a file."""
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        
        # Use timestamped backup name
        import datetime
        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_name = filepath.replace("/", "_").replace("\\", "_")
        backup_path = self.backup_dir / f"{safe_name}.{timestamp}.bak"
        
        backup_path.write_text(content)
        self.backups[filepath] = backup_path
        
        return backup_path
    
    def rollback(self, filepath: str) -> bool:
        """
        Rollback a file to its backup.
        
        Args:
            filepath: Relative path to file
            
        Returns:
            True if rollback successful
        """
        if filepath not in self.backups:
            return False
        
        backup_path = self.backups[filepath]
        if not backup_path.exists():
            return False
        
        full_path = self.working_dir / filepath
        
        try:
            content = backup_path.read_text()
            full_path.write_text(content)
            return True
        except IOError:
            return False
    
    def rollback_all(self) -> List[str]:
        """
        Rollback all patched files.
        
        Returns:
            List of files that were rolled back
        """
        rolled_back = []
        
        for filepath in list(self.backups.keys()):
            if self.rollback(filepath):
                rolled_back.append(filepath)
        
        return rolled_back
    
    def clear_backups(self) -> None:
        """Clear all backups."""
        self.backups.clear()
        if self.backup_dir.exists():
            import shutil
            shutil.rmtree(self.backup_dir)
