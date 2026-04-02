"""Planning module for the agent."""

from typing import Dict, Any
from .provider import ProviderClient


class Planner:
    """Generates high-level plans for tasks."""
    
    def __init__(self, provider: ProviderClient):
        self.provider = provider
    
    def generate_plan(self, task: str, context: str, token: str) -> str:
        """Generate a step-by-step plan for the given task."""
        
        prompt = f"""You are an expert software engineer. Analyze the repository context and create a detailed plan to complete the specified task.

REPOSITORY CONTEXT:
{context}

TASK:
{task}

Create a clear, executable plan with specific steps. Focus on:
1. What files need to be modified and why
2. What specific changes need to be made to each file
3. What tests or verification steps should be performed
4. Potential risks or edge cases to consider

Format your response as a numbered list with detailed steps. Be specific about code changes needed."""

        plan = self.provider.send_request(
            prompt, 
            token,
            temperature=0.1,
            max_tokens=2048
        )
        
        return plan
