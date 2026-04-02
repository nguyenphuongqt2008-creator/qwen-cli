"""Patch generator module for creating code patches."""

import json
import re
from typing import Dict, Any, List, Optional
import difflib


class PatchGenerator:
    """Generates precise code patches using AI assistance.
    
    This module:
    - Requests structured patch data from the AI model
    - Parses and validates patch responses
    - Generates proper unified diffs
    - Handles multiple file modifications
    - Includes reasoning for each change
    """
    
    DEFAULT_SYSTEM_PROMPT = """You are an expert programmer tasked with generating precise code patches.

Your patches must:
1. Be syntactically correct and complete
2. Include both original and new content for accurate diffing
3. Preserve existing functionality unless explicitly changing it
4. Follow the project's coding style
5. Include clear explanations for each change

Always respond with valid JSON matching the expected schema."""

    def __init__(self, provider, token: str):
        self.provider = provider
        self.token = token
    
    def generate_patches(self, task: str, context: str, files_content: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
        """Generate patches for the given task.
        
        Args:
            task: The task description
            context: Repository context
            files_content: Optional dictionary of file paths to their contents
            
        Returns:
            List of patch dictionaries with file_path, diff, original_content, new_content, reason
        """
        # Build the prompt with file contents if provided
        files_section = ""
        if files_content:
            files_section = "\n## FILE CONTENTS\n"
            for path, content in list(files_content.items())[:5]:  # Limit to 5 files
                files_section += f"\n### {path}\n```\n{content[:2000]}\n```\n"  # Truncate long files
        
        prompt = f"""Based on the following repository context and task, generate specific code patches to implement the required changes.

## REPOSITORY CONTEXT
{context}
{files_section}
## TASK
{task}

Generate patches as a JSON array with this exact structure:
```json
[
  {{
    "file_path": "path/to/file.py",
    "original_content": "exact original code",
    "new_content": "modified code with changes",
    "reason": "brief explanation of why this change is needed"
  }}
]
```

Requirements:
- Only include files that actually need modification
- Provide COMPLETE file content for both original and new (not just snippets)
- Ensure the original_content matches what would be in the file
- Changes should be minimal and focused on the task
- Include all necessary imports, function definitions, etc.

Respond ONLY with the JSON array, no other text."""

        try:
            response = self.provider.send_structured_request(
                prompt=prompt,
                token=self.token,
                schema={
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "file_path": {"type": "string"},
                            "original_content": {"type": "string"},
                            "new_content": {"type": "string"},
                            "reason": {"type": "string"}
                        },
                        "required": ["file_path", "original_content", "new_content", "reason"]
                    }
                },
                system_prompt=self.DEFAULT_SYSTEM_PROMPT,
            )
            
            # Process patches
            patches = []
            for patch_data in response:
                try:
                    diff = self._generate_unified_diff(
                        patch_data['original_content'],
                        patch_data['new_content'],
                        patch_data['file_path']
                    )
                    
                    patches.append({
                        'file_path': patch_data['file_path'],
                        'diff': diff,
                        'original_content': patch_data['original_content'],
                        'new_content': patch_data['new_content'],
                        'reason': patch_data.get('reason', ''),
                    })
                except KeyError as e:
                    # Skip malformed patches
                    continue
            
            return patches
            
        except (json.JSONDecodeError, ValueError) as e:
            # Fallback: try to parse as plain text response
            return self._parse_fallback_response(str(e))
    
    def _generate_unified_diff(self, original: str, new: str, filepath: str) -> str:
        """Generate a proper unified diff between two strings."""
        original_lines = original.splitlines(keepends=True)
        new_lines = new.splitlines(keepends=True)
        
        # Ensure lines end with newline for diff
        if original_lines and not original_lines[-1].endswith('\n'):
            original_lines[-1] += '\n'
        if new_lines and not new_lines[-1].endswith('\n'):
            new_lines[-1] += '\n'
        
        diff = difflib.unified_diff(
            original_lines,
            new_lines,
            fromfile=f'a/{filepath}',
            tofile=f'b/{filepath}',
            lineterm='\n'
        )
        
        return ''.join(diff)
    
    def _parse_fallback_response(self, error_msg: str) -> List[Dict[str, Any]]:
        """Fallback parser when structured request fails."""
        # This is a simplified fallback - in practice you'd want more robust parsing
        patches = []
        
        # Try to find any JSON-like content in the error message
        json_match = re.search(r'\[\s*\{.*\}\s*\]', error_msg, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group())
                for item in data:
                    if isinstance(item, dict) and 'file_path' in item:
                        patches.append({
                            'file_path': item.get('file_path', 'unknown'),
                            'diff': f"# Could not generate proper diff\n# Error: {error_msg[:200]}",
                            'original_content': '',
                            'new_content': item.get('new_content', ''),
                            'reason': item.get('reason', 'Parsed from fallback'),
                        })
            except json.JSONDecodeError:
                pass
        
        return patches
    
    def generate_patch_for_file(
        self,
        task: str,
        context: str,
        file_path: str,
        file_content: str
    ) -> Optional[Dict[str, Any]]:
        """Generate a patch for a specific file.
        
        This is useful when you want to modify one file at a time
        with full knowledge of its contents.
        """
        prompt = f"""Modify the following file to accomplish this task.

## TASK
{task}

## CONTEXT
{context}

## FILE: {file_path}
```
{file_content}
```

Provide the modified version of this file. Respond with JSON:
{{
    "file_path": "{file_path}",
    "original_content": "...",
    "new_content": "...",
    "reason": "..."
}}
"""
        
        try:
            response = self.provider.send_structured_request(
                prompt=prompt,
                token=self.token,
                schema={
                    "type": "object",
                    "properties": {
                        "file_path": {"type": "string"},
                        "original_content": {"type": "string"},
                        "new_content": {"type": "string"},
                        "reason": {"type": "string"}
                    },
                    "required": ["file_path", "original_content", "new_content", "reason"]
                }
            )
            
            diff = self._generate_unified_diff(
                response['original_content'],
                response['new_content'],
                file_path
            )
            
            return {
                'file_path': file_path,
                'diff': diff,
                'original_content': response['original_content'],
                'new_content': response['new_content'],
                'reason': response.get('reason', ''),
            }
            
        except Exception:
            return None
