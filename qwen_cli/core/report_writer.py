"""Report writer module for comprehensive execution artifacts."""

import json
import os
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime


class ReportWriter:
    """Writes comprehensive reports and artifacts for each agent run.
    
    Features:
    - Run-id based artifact directories
    - Structured JSON reports
    - Execution logs with timestamps
    - Patch history tracking
    - Verification results archiving
    - Summary statistics
    """
    
    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = Path(base_dir) if base_dir else Path.home() / ".qwen-cli" / "runs"
        self.base_dir.mkdir(parents=True, exist_ok=True)
    
    def create_run_directory(self, task: str) -> tuple[Path, str]:
        """Create a new run directory with unique ID.
        
        Returns:
            Tuple of (run_directory_path, run_id)
        """
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Create a readable run ID from task
        task_snippet = task[:30].replace(' ', '_').replace('/', '_')
        task_snippet = ''.join(c for c in task_snippet if c.isalnum() or c == '_')
        
        run_id = f"{timestamp}_{task_snippet}"
        run_dir = self.base_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        return run_dir, run_id
    
    def write_report(
        self,
        run_id: str,
        task: str,
        result: Dict[str, Any],
        patches: List[Dict[str, Any]] = None,
        verification_results: List[Dict[str, Any]] = None,
        execution_log: List[Dict[str, Any]] = None,
    ) -> Path:
        """Write a comprehensive report for an agent run.
        
        Args:
            run_id: Unique identifier for this run
            task: The original task description
            result: Final result dictionary
            patches: List of applied patches
            verification_results: List of verification results
            execution_log: Shell command execution log
            
        Returns:
            Path to the written report file
        """
        run_dir = self.base_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)
        
        report = {
            'run_id': run_id,
            'timestamp': datetime.now().isoformat(),
            'task': task,
            'final_result': result,
            'summary': self._generate_summary(result, patches, verification_results),
        }
        
        if patches:
            report['patches'] = patches
        
        if verification_results:
            report['verification_results'] = verification_results
        
        if execution_log:
            report['execution_log'] = execution_log
        
        # Write main report
        report_path = run_dir / "report.json"
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, default=str)
        
        # Write separate files for large data
        if patches:
            patches_path = run_dir / "patches.json"
            with open(patches_path, 'w', encoding='utf-8') as f:
                json.dump(patches, f, indent=2, default=str)
        
        if execution_log:
            log_path = run_dir / "shell_log.json"
            with open(log_path, 'w', encoding='utf-8') as f:
                json.dump(execution_log, f, indent=2, default=str)
        
        # Write human-readable summary
        summary_path = run_dir / "summary.md"
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(self._generate_markdown_summary(report))
        
        return report_path
    
    def _generate_summary(
        self,
        result: Dict[str, Any],
        patches: List[Dict[str, Any]] = None,
        verification_results: List[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate a concise summary of the run."""
        summary = {
            'success': result.get('success', False),
            'attempts': result.get('attempts', 1),
            'duration_seconds': result.get('duration', 0),
        }
        
        if patches:
            summary['patches_generated'] = len(patches)
            summary['files_modified'] = len(set(p.get('file_path') for p in patches))
        
        if verification_results:
            passed = sum(1 for v in verification_results if v.get('success', False))
            summary['verifications_passed'] = passed
            summary['verifications_total'] = len(verification_results)
        
        return summary
    
    def _generate_markdown_summary(self, report: Dict[str, Any]) -> str:
        """Generate a markdown summary for human reading."""
        lines = [
            f"# Agent Run Report",
            "",
            f"**Run ID:** `{report['run_id']}`",
            f"**Timestamp:** {report['timestamp']}",
            "",
            "## Task",
            "",
            report['task'],
            "",
            "## Result",
            "",
            f"**Status:** {'✓ Success' if report['final_result'].get('success') else '✗ Failed'}",
            f"**Attempts:** {report['summary'].get('attempts', 1)}",
            f"**Duration:** {report['summary'].get('duration_seconds', 0):.1f}s",
            "",
        ]
        
        if report.get('patches'):
            lines.append("## Patches Applied")
            lines.append("")
            for i, patch in enumerate(report['patches'][:10]):
                lines.append(f"### {i+1}. {patch.get('file_path', 'unknown')}")
                lines.append(f"**Reason:** {patch.get('reason', 'Not specified')}")
                lines.append(f"**Changes:** +{patch.get('changes', {}).get('additions', 0)} -{patch.get('changes', {}).get('deletions', 0)}")
                lines.append("")
            
            if len(report['patches']) > 10:
                lines.append(f"... and {len(report['patches']) - 10} more patches")
                lines.append("")
        
        if report.get('verification_results'):
            lines.append("## Verification Results")
            lines.append("")
            for i, vr in enumerate(report['verification_results']):
                status = "✓" if vr.get('success') else "✗"
                lines.append(f"{status} Check {i+1}: {vr.get('error_message', 'Passed')[:100]}")
            lines.append("")
        
        if report.get('execution_log'):
            lines.append("## Command Execution Log")
            lines.append("")
            lines.append("```")
            for entry in report['execution_log'][-20:]:  # Last 20 commands
                cmd = entry.get('command', '')[:60]
                status = "✓" if entry.get('success') else "✗"
                duration = entry.get('duration', 0)
                lines.append(f"{status} [{duration:.1f}s] {cmd}")
            lines.append("```")
        
        return "\n".join(lines)
    
    def list_reports(self, limit: int = 10) -> List[str]:
        """List recent run IDs.
        
        Args:
            limit: Maximum number of runs to return
            
        Returns:
            List of run IDs sorted by most recent first
        """
        runs = []
        
        for item in self.base_dir.iterdir():
            if item.is_dir() and item.name != '.gitkeep':
                runs.append(item.name)
        
        # Sort by name (which includes timestamp) descending
        runs.sort(reverse=True)
        
        return runs[:limit]
    
    def read_report(self, run_id: str) -> Dict[str, Any]:
        """Read a report by run ID.
        
        Args:
            run_id: The run identifier
            
        Returns:
            Report dictionary
        """
        report_path = self.base_dir / run_id / "report.json"
        
        if not report_path.exists():
            raise FileNotFoundError(f"Report not found: {run_id}")
        
        with open(report_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def get_artifact_paths(self, run_id: str) -> Dict[str, Path]:
        """Get paths to all artifacts for a run.
        
        Returns:
            Dictionary mapping artifact type to path
        """
        run_dir = self.base_dir / run_id
        
        if not run_dir.exists():
            raise FileNotFoundError(f"Run directory not found: {run_id}")
        
        artifacts = {
            'directory': run_dir,
        }
        
        for filename in ['report.json', 'patches.json', 'shell_log.json', 'summary.md']:
            path = run_dir / filename
            if path.exists():
                artifacts[filename] = path
        
        return artifacts
    
    def cleanup_old_runs(self, days: int = 30, keep_minimum: int = 10):
        """Clean up old run directories.
        
        Args:
            days: Remove runs older than this many days
            keep_minimum: Always keep at least this many recent runs
        """
        import shutil
        from datetime import timedelta
        
        cutoff = datetime.now() - timedelta(days=days)
        
        runs = []
        for item in self.base_dir.iterdir():
            if item.is_dir() and item.name != '.gitkeep':
                try:
                    # Parse timestamp from run ID
                    parts = item.name.split('_')
                    if len(parts) >= 2:
                        date_str = f"{parts[0]}_{parts[1]}"
                        run_time = datetime.strptime(date_str, "%Y%m%d_%H%M%S")
                        runs.append((item, run_time))
                except ValueError:
                    continue
        
        # Sort by time, newest first
        runs.sort(key=lambda x: x[1], reverse=True)
        
        # Keep minimum regardless of age
        for run_dir, run_time in runs[keep_minimum:]:
            if run_time < cutoff:
                try:
                    shutil.rmtree(run_dir)
                except Exception:
                    pass  # Skip if can't delete
