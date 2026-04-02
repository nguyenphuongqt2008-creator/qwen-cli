"""Report writing module."""

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List


class ReportWriter:
    """Writes execution reports to disk with run-id based directory structure."""
    
    def __init__(self):
        self.reports_dir = Path.home() / ".qwen-agent" / "reports"
        self.reports_dir.mkdir(parents=True, exist_ok=True)
    
    def write_report(self, report_data: Dict[str, Any], run_id: str = None) -> str:
        """
        Write a report to disk and return its ID.
        
        Args:
            report_data: Dictionary containing report data
            run_id: Optional run ID to use (generated if not provided)
            
        Returns:
            Report ID
        """
        if not run_id:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            import secrets
            run_id = f"report_{timestamp}_{secrets.token_hex(4)}"
        
        report_path = self.reports_dir / f"{run_id}.json"
        
        report_with_metadata = {
            'id': run_id,
            'timestamp': datetime.now().isoformat(),
            **report_data
        }
        
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(report_with_metadata, f, indent=2, default=str)
        
        return run_id
    
    def list_reports(self, limit: int = 50) -> List[str]:
        """List all available report IDs, sorted by most recent first."""
        reports = []
        
        for file_path in sorted(self.reports_dir.glob("*.json"), reverse=True):
            reports.append(file_path.stem)
            
            if len(reports) >= limit:
                break
        
        return reports
    
    def read_report(self, report_id: str) -> Dict[str, Any]:
        """Read a specific report by ID."""
        report_path = self.reports_dir / f"{report_id}.json"
        
        if not report_path.exists():
            raise FileNotFoundError(f"Report {report_id} not found")
        
        with open(report_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def delete_report(self, report_id: str) -> bool:
        """Delete a specific report."""
        report_path = self.reports_dir / f"{report_id}.json"
        
        if report_path.exists():
            report_path.unlink()
            return True
        return False
    
    def get_report_summary(self, report_id: str) -> Dict[str, Any]:
        """Get a summary of a report without loading full content."""
        report = self.read_report(report_id)
        
        return {
            'id': report.get('id'),
            'timestamp': report.get('timestamp'),
            'task': report.get('task', '')[:100],
            'status': report.get('status'),
            'attempts': report.get('attempts'),
            'patches_count': len(report.get('patches_applied', [])),
        }
