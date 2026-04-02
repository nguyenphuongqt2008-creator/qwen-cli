"""
Artifact Store for run artifacts.

Handles saving and loading run artifacts including:
- Task description
- Context snapshots
- Plans
- Diffs
- Commands run
- Results
- Final reports
"""
import json
import os
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..config.paths import ensure_runs_dir


class ArtifactStore:
    """
    Stores artifacts from agent runs.
    
    Each run gets a unique ID-based directory containing:
    - metadata.json: Run metadata
    - task.txt: Original task
    - plan.md: Generated plan
    - patches/: Directory with patch files
    - commands.json: Shell command history
    - report.md: Final report
    - conversation.json: Full conversation with model
    """
    
    def __init__(self, runs_dir: Optional[Path] = None):
        self.runs_dir = runs_dir or ensure_runs_dir()
    
    def create_run_id(self) -> str:
        """Generate a unique run ID."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        # Add random suffix to avoid collisions
        import secrets
        suffix = secrets.token_hex(4)
        return f"run_{timestamp}_{suffix}"
    
    def save_run(
        self,
        run_id: str,
        task: str,
        artifacts: Dict[str, Any],
    ) -> Path:
        """
        Save all artifacts for a run.
        
        Args:
            run_id: Unique run identifier
            task: Original task description
            artifacts: Dictionary of artifacts to save
            
        Returns:
            Path to the run directory
        """
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        # Save metadata
        metadata = {
            "run_id": run_id,
            "task": task,
            "created_at": datetime.now().isoformat(),
            "status": artifacts.get("state", {}).get("success", False),
        }
        self._write_json(run_dir / "metadata.json", metadata)
        
        # Save task
        (run_dir / "task.txt").write_text(task)
        
        # Save plan if available
        if "plan" in artifacts:
            (run_dir / "plan.md").write_text(str(artifacts["plan"]))
        
        # Save state
        if "state" in artifacts:
            self._write_json(run_dir / "state.json", artifacts["state"])
        
        # Save conversation
        if "conversation" in artifacts:
            self._write_json(run_dir / "conversation.json", artifacts["conversation"])
        
        # Save shell history
        if "shell_history" in artifacts:
            self._write_json(run_dir / "commands.json", artifacts["shell_history"])
        
        # Save patches directory
        if "patches" in artifacts and artifacts["patches"]:
            patches_dir = run_dir / "patches"
            patches_dir.mkdir(exist_ok=True)
            
            for i, patch in enumerate(artifacts["patches"]):
                if isinstance(patch, dict) and "diff" in patch:
                    patch_file = patches_dir / f"{i:03d}_{patch.get('filepath', 'unknown').replace('/', '_')}.diff"
                    patch_file.write_text(patch["diff"])
        
        # Save report if available
        if "report" in artifacts:
            (run_dir / "report.md").write_text(str(artifacts["report"]))
        
        return run_dir
    
    def load_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        """
        Load artifacts for a run.
        
        Args:
            run_id: Run identifier
            
        Returns:
            Dictionary of artifacts or None if not found
        """
        run_dir = self.runs_dir / run_id
        
        if not run_dir.exists():
            return None
        
        artifacts = {}
        
        # Load metadata
        metadata_file = run_dir / "metadata.json"
        if metadata_file.exists():
            artifacts["metadata"] = self._read_json(metadata_file)
        
        # Load task
        task_file = run_dir / "task.txt"
        if task_file.exists():
            artifacts["task"] = task_file.read_text()
        
        # Load state
        state_file = run_dir / "state.json"
        if state_file.exists():
            artifacts["state"] = self._read_json(state_file)
        
        # Load conversation
        conv_file = run_dir / "conversation.json"
        if conv_file.exists():
            artifacts["conversation"] = self._read_json(conv_file)
        
        # Load commands
        cmd_file = run_dir / "commands.json"
        if cmd_file.exists():
            artifacts["commands"] = self._read_json(cmd_file)
        
        # Load report
        report_file = run_dir / "report.md"
        if report_file.exists():
            artifacts["report"] = report_file.read_text()
        
        return artifacts
    
    def list_runs(self) -> List[Dict[str, Any]]:
        """List all runs with basic info."""
        runs = []
        
        if not self.runs_dir.exists():
            return runs
        
        for run_dir in sorted(self.runs_dir.iterdir()):
            if not run_dir.is_dir():
                continue
            
            run_id = run_dir.name
            metadata = {}
            
            metadata_file = run_dir / "metadata.json"
            if metadata_file.exists():
                metadata = self._read_json(metadata_file)
            
            runs.append({
                "run_id": run_id,
                "created_at": metadata.get("created_at", "unknown"),
                "task": metadata.get("task", "")[:100],
                "status": metadata.get("status", False),
            })
        
        return runs
    
    def get_latest_run(self) -> Optional[str]:
        """Get the most recent run ID."""
        runs = self.list_runs()
        if runs:
            return runs[-1]["run_id"]
        return None
    
    def _write_json(self, path: Path, data: Any) -> None:
        """Write JSON file with formatting."""
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str)
    
    def _read_json(self, path: Path) -> Dict:
        """Read JSON file."""
        with open(path, "r") as f:
            return json.load(f)
