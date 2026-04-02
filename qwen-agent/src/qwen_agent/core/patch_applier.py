"""Safe patch application module."""

import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional


class PatchApplier:
    """Safely applies patches to files with backup and verification."""
    
    def __init__(self):
        pass
    
    def apply_patch_with_backup(self, file_path: str, new_content: str) -> str:
        """
        Apply a patch to a file with automatic backup.
        
        Args:
            file_path: Path to the file to modify (relative or absolute)
            new_content: The new content to write to the file
            
        Returns:
            Path to the backup file
            
        Raises:
            FileNotFoundError: If the original file doesn't exist
            Exception: If writing fails
        """
        file_path = Path(file_path)
        
        # Handle relative paths - assume current directory
        if not file_path.is_absolute():
            file_path = Path.cwd() / file_path
        
        # Verify file exists
        if not file_path.exists():
            raise FileNotFoundError(f"File does not exist: {file_path}")
        
        # Create backup with timestamp
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"{file_path.name}.backup_{timestamp}"
        backup_path = file_path.parent / backup_name
        
        # Copy original to backup
        shutil.copy2(file_path, backup_path)
        
        try:
            # Write new content
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(new_content)
            
            return str(backup_path)
            
        except Exception as e:
            # Restore from backup on failure
            if backup_path.exists():
                shutil.move(backup_path, file_path)
            raise Exception(f"Failed to apply patch: {e}")
    
    def rollback(self, file_path: str, backup_path: Optional[str] = None) -> bool:
        """
        Rollback a file to its backup state.
        
        Args:
            file_path: Path to the file to restore
            backup_path: Optional specific backup path. If not provided, finds most recent backup.
            
        Returns:
            True if rollback succeeded, False otherwise
        """
        file_path = Path(file_path)
        
        if backup_path:
            backup = Path(backup_path)
        else:
            # Find most recent backup
            backups = sorted(
                file_path.parent.glob(f"{file_path.name}.backup_*"),
                reverse=True
            )
            if not backups:
                return False
            backup = backups[0]
        
        if not backup.exists():
            return False
        
        try:
            shutil.move(backup, file_path)
            return True
        except Exception:
            return False
    
    def get_backups(self, file_path: str) -> list:
        """Get all backup files for a given file."""
        file_path = Path(file_path)
        backups = list(file_path.parent.glob(f"{file_path.name}.backup_*"))
        return sorted([str(b) for b in backups], reverse=True)
