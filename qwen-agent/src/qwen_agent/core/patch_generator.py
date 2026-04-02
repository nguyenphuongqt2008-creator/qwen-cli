"""Patch generation module."""

import json
import re
from typing import Dict, Any, List
from .provider import ProviderClient


class PatchGenerator:
    """Generates code patches for implementing planned changes."""
    
    def __init__(self, provider: ProviderClient):
        self.provider = provider
    
    def generate_patches(self, task: str, context: str, token: str) -> List[Dict[str, str]]:
        """
        Generate patches for the given task.
        Returns a list of patches with file paths, original content, and new content.
        """
        
        prompt = f"""You are an expert software engineer. Based on the repository context and task, generate specific code patches.

REPOSITORY CONTEXT:
{context}

TASK:
{task}

Generate patches in JSON format. Each patch should include:
- file_path: The path to the file to modify
- original_content: The current content of the file (or relevant portion)
- new_content: The modified content with your changes
- reason: Brief explanation of what changed and why

IMPORTANT: Return ONLY valid JSON in this exact format:
[
  {{
    "file_path": "path/to/file.py",
    "original_content": "...",
    "new_content": "...",
    "reason": "..."
  }}
]

Do not include markdown formatting, explanations, or any text outside the JSON array."""

        response = self.provider.send_request(
            prompt,
            token,
            temperature=0.1,
            max_tokens=4096
        )
        
        # Try to extract JSON from response
        patches_data = self._extract_json(response)
        
        if not patches_data:
            return []
        
        # Convert to patch format with diff
        patches = []
        for patch_data in patches_data:
            try:
                diff = self._generate_diff(
                    patch_data.get('original_content', ''),
                    patch_data.get('new_content', '')
                )
                
                patches.append({
                    'file_path': patch_data['file_path'],
                    'original_content': patch_data.get('original_content', ''),
                    'new_content': patch_data['new_content'],
                    'diff': diff,
                    'reason': patch_data.get('reason', '')
                })
            except KeyError as e:
                # Skip invalid patch entries
                continue
        
        return patches
    
    def _extract_json(self, response: str) -> List[Dict]:
        """Extract JSON array from response."""
        # Try direct parsing first
        try:
            data = json.loads(response.strip())
            if isinstance(data, list):
                return data
        except json.JSONDecodeError:
            pass
        
        # Try to find JSON array in response
        start_idx = response.find('[')
        end_idx = response.rfind(']') + 1
        
        if start_idx != -1 and end_idx > start_idx:
            json_str = response[start_idx:end_idx]
            try:
                data = json.loads(json_str)
                if isinstance(data, list):
                    return data
            except json.JSONDecodeError:
                pass
        
        # Try to find JSON object (single patch)
        start_idx = response.find('{')
        end_idx = response.rfind('}') + 1
        
        if start_idx != -1 and end_idx > start_idx:
            json_str = response[start_idx:end_idx]
            try:
                data = json.loads(json_str)
                if isinstance(data, dict):
                    return [data]
                elif isinstance(data, list):
                    return data
            except json.JSONDecodeError:
                pass
        
        return []
    
    def _generate_diff(self, original: str, new: str) -> str:
        """Generate a simple unified diff."""
        orig_lines = original.splitlines(keepends=True)
        new_lines = new.splitlines(keepends=True)
        
        # Simple line-by-line comparison
        diff_lines = ["--- original", "+++ new"]
        
        # Find common prefix
        prefix_len = 0
        for i in range(min(len(orig_lines), len(new_lines))):
            if orig_lines[i] == new_lines[i]:
                prefix_len += 1
            else:
                break
        
        # Find common suffix
        suffix_orig = len(orig_lines) - 1
        suffix_new = len(new_lines) - 1
        
        while (suffix_orig >= prefix_len and 
               suffix_new >= prefix_len and 
               orig_lines[suffix_orig] == new_lines[suffix_new]):
            suffix_orig -= 1
            suffix_new -= 1
        
        # Generate diff
        if prefix_len == 0 and suffix_orig == len(orig_lines) - 1:
            # Complete replacement
            for line in orig_lines:
                diff_lines.append(f"-{line.rstrip()}")
            for line in new_lines:
                diff_lines.append(f"+{line.rstrip()}")
        else:
            # Partial change
            for i in range(prefix_len):
                diff_lines.append(f" {orig_lines[i].rstrip()}")
            
            for i in range(prefix_len, suffix_orig + 1):
                diff_lines.append(f"-{orig_lines[i].rstrip()}")
            
            for i in range(prefix_len, suffix_new + 1):
                diff_lines.append(f"+{new_lines[i].rstrip()}")
            
            for i in range(suffix_orig + 1, len(orig_lines)):
                diff_lines.append(f" {orig_lines[i].rstrip()}")
        
        return "\n".join(diff_lines)
