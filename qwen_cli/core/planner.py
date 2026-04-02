"""Planner module for generating step-by-step plans."""

from typing import Optional


class Planner:
    """Generates detailed, executable plans for coding tasks.
    
    This module uses the AI model to create structured plans that:
    - Break down complex tasks into manageable steps
    - Identify files that need modification
    - Specify what changes are needed
    - Include verification criteria
    - Consider potential risks and edge cases
    """
    
    DEFAULT_SYSTEM_PROMPT = """You are an expert software engineer tasked with creating detailed, executable plans for code modifications.

Your plans should:
1. Be specific and actionable
2. Reference actual file paths from the provided context
3. Include clear success criteria
4. Consider edge cases and potential issues
5. Suggest appropriate verification steps

Format your response as a numbered list with clear steps."""

    def __init__(self, provider, token: str):
        self.provider = provider
        self.token = token
    
    def generate_plan(self, task: str, context: str, system_prompt: Optional[str] = None) -> str:
        """Generate a step-by-step plan for the given task.
        
        Args:
            task: The task description
            context: Repository context from ContextBuilder
            system_prompt: Optional custom system prompt
            
        Returns:
            A detailed plan as a string
        """
        prompt = f"""Based on the following repository context, create a detailed step-by-step plan to complete the specified task.

## REPOSITORY CONTEXT
{context}

## TASK
{task}

Please provide a comprehensive plan that includes:
1. **Analysis**: What needs to be understood about the codebase
2. **Files to Modify**: Specific files that will likely need changes
3. **Changes Required**: What modifications are needed in each file
4. **Verification**: How to verify the changes work correctly
5. **Risks**: Any potential issues or considerations

Format your response clearly with sections and numbered steps."""

        response = self.provider.send_request(
            prompt=prompt,
            token=self.token,
            system_prompt=system_prompt or self.DEFAULT_SYSTEM_PROMPT,
        )
        
        return response
