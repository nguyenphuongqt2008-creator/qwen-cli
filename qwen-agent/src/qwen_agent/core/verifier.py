"""Verification module for checking task completion."""

from typing import Dict, Any, List
from .shell_runner import ShellRunner


class Verifier:
    """Verifies that tasks have been completed successfully."""
    
    def __init__(self, shell_runner: ShellRunner):
        self.shell_runner = shell_runner
    
    def verify(self, task: str, cwd: str) -> Dict[str, Any]:
        """
        Verify that the task has been completed successfully.
        
        Returns a dictionary with:
        - success: bool
        - error_message: str (if failed)
        - command: str (the verification command run)
        - command_output: str (full output from verification)
        - test_results: dict (detailed test results if available)
        """
        # Determine what kind of verification to run based on the task and directory
        verification_strategies = self._get_verification_strategies(cwd)
        
        for strategy in verification_strategies:
            result = self._run_verification_strategy(strategy, cwd)
            
            if result['success']:
                return {
                    'success': True,
                    'error_message': '',
                    'command': result['command'],
                    'command_output': f"Command: {result['command']}\n\n{result['stdout']}",
                    'test_results': result.get('test_results', {})
                }
        
        # If we get here, all strategies failed
        # Return the last failure
        if result:
            return {
                'success': False,
                'error_message': result.get('stderr', 'All verification strategies failed'),
                'command': result.get('command', ''),
                'command_output': f"Command: {result.get('command', '')}\n\nStdout: {result.get('stdout', '')}\n\nStderr: {result.get('stderr', '')}",
                'test_results': {}
            }
        
        return {
            'success': False,
            'error_message': 'No verification strategies available',
            'command': '',
            'command_output': '',
            'test_results': {}
        }
    
    def _get_verification_strategies(self, cwd: str) -> List[Dict[str, Any]]:
        """Get list of verification strategies to try."""
        import os
        from pathlib import Path
        
        strategies = []
        cwd_path = Path(cwd)
        
        # Check for pytest
        if (cwd_path / 'pytest.ini').exists() or \
           (cwd_path / 'pyproject.toml').exists() or \
           any(f.name.startswith('test_') for f in cwd_path.iterdir() if f.is_file()):
            strategies.append({
                'name': 'pytest',
                'command': 'python -m pytest -v --tb=short',
                'type': 'test'
            })
        
        # Check for unittest
        if (cwd_path / 'unittest.cfg').exists() or \
           any('unittest' in f.read_text() for f in cwd_path.glob('test*.py') if f.is_file()):
            strategies.append({
                'name': 'unittest',
                'command': 'python -m unittest discover -v',
                'type': 'test'
            })
        
        # Check for npm/yarn
        if (cwd_path / 'package.json').exists():
            strategies.append({
                'name': 'npm test',
                'command': 'npm test',
                'type': 'test'
            })
            strategies.append({
                'name': 'yarn test',
                'command': 'yarn test',
                'type': 'test'
            })
        
        # Check for Makefile
        if (cwd_path / 'Makefile').exists():
            strategies.append({
                'name': 'make test',
                'command': 'make test',
                'type': 'test'
            })
        
        # Fallback: try to run any Python tests
        test_files = list(cwd_path.glob('test*.py')) + list(cwd_path.glob('*_test.py'))
        if test_files:
            strategies.append({
                'name': 'pytest (fallback)',
                'command': f'python -m pytest -v --tb=short {" ".join(str(f) for f in test_files[:5])}',
                'type': 'test'
            })
        
        # If no test strategies, try basic syntax check
        py_files = list(cwd_path.glob('*.py'))
        if py_files:
            strategies.append({
                'name': 'Python syntax check',
                'command': f'python -m py_compile {" ".join(str(f) for f in py_files[:5])}',
                'type': 'syntax'
            })
        
        return strategies
    
    def _run_verification_strategy(self, strategy: Dict[str, Any], cwd: str) -> Dict[str, Any]:
        """Run a single verification strategy."""
        result = self.shell_runner.run_command(
            strategy['command'],
            cwd=cwd,
            capture_output=True
        )
        
        result['strategy_name'] = strategy['name']
        result['strategy_type'] = strategy['type']
        
        # Parse test results if it's a test strategy
        if strategy['type'] == 'test' and result['success']:
            result['test_results'] = self._parse_test_output(result['stdout'])
        
        return result
    
    def _parse_test_output(self, output: str) -> Dict[str, Any]:
        """Parse test output to extract results."""
        results = {
            'passed': 0,
            'failed': 0,
            'errors': 0,
            'skipped': 0,
            'total': 0
        }
        
        # Common pytest/unittest patterns
        import re
        
        # Pattern: "X passed, Y failed, Z errors"
        passed_match = re.search(r'(\d+) passed', output)
        failed_match = re.search(r'(\d+) failed', output)
        error_match = re.search(r'(\d+) errors?', output)
        skipped_match = re.search(r'(\d+) skipped', output)
        
        if passed_match:
            results['passed'] = int(passed_match.group(1))
        if failed_match:
            results['failed'] = int(failed_match.group(1))
        if error_match:
            results['errors'] = int(error_match.group(1))
        if skipped_match:
            results['skipped'] = int(skipped_match.group(1))
        
        results['total'] = results['passed'] + results['failed'] + results['errors'] + results['skipped']
        
        # If we couldn't parse, try simple patterns
        if results['total'] == 0:
            if 'PASSED' in output or 'OK' in output:
                results['passed'] = 1
                results['total'] = 1
            elif 'FAILED' in output or 'ERROR' in output:
                results['failed'] = 1
                results['total'] = 1
        
        return results
