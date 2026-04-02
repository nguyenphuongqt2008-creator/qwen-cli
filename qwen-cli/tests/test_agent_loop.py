"""
Integration-style test for the agent loop.

This test demonstrates the full flow without requiring
an actual API connection by using mocked responses.
"""
import pytest
from pathlib import Path

from src.provider.client import ProviderClient, ProviderConfig, ChatMessage, ChatResponse
from src.agent.loop import AgentLoop, AgentState
from src.repo.scanner import RepoScanner


class MockProviderClient:
    """Mock provider client for testing."""
    
    def __init__(self, responses=None):
        self.responses = responses or []
        self.call_count = 0
        self.config = ProviderConfig()
    
    def chat(self, messages, **kwargs):
        """Return canned responses."""
        if self.call_count < len(self.responses):
            content = self.responses[self.call_count]
        else:
            content = "Task completed successfully."
        
        self.call_count += 1
        
        return ChatResponse(
            content=content,
            model="test-model",
            usage={"prompt_tokens": 10, "completion_tokens": 5},
        )


class TestAgentLoop:
    """Test the agent loop with mocked components."""
    
    def test_agent_initialization(self, sample_repo):
        """Test agent loop initialization."""
        mock_client = MockProviderClient()
        
        agent = AgentLoop(
            provider_client=mock_client,
            working_dir=str(sample_repo),
            max_iterations=3,
            dry_run=True,
        )
        
        assert agent.working_dir == sample_repo
        assert agent.max_iterations == 3
        assert agent.dry_run is True
    
    def test_agent_run_basic(self, sample_repo):
        """Test basic agent run."""
        # Provide responses for each step
        responses = [
            "# Plan\n1. Review code\n2. Make changes\n3. Test",
            "```patch main.py\ndef hello():\n    print(\"Hello, Updated World!\")\n```",
        ]
        mock_client = MockProviderClient(responses)
        
        agent = AgentLoop(
            provider_client=mock_client,
            working_dir=str(sample_repo),
            max_iterations=2,
            dry_run=True,
        )
        
        state = agent.run("Update the greeting message")
        
        assert state.task == "Update the greeting message"
        assert state.iteration <= 2
        assert state.plan is not None
    
    def test_agent_state_serialization(self):
        """Test agent state can be serialized."""
        state = AgentState(
            task="Test task",
            iteration=1,
            max_iterations=5,
            plan="Step 1, Step 2",
            success=True,
        )
        
        data = state.to_dict()
        
        assert data["task"] == "Test task"
        assert data["iteration"] == 1
        assert data["success"] is True
        assert "duration" in data
    
    def test_dry_run_mode(self, sample_repo):
        """Test that dry run doesn't modify files."""
        mock_client = MockProviderClient([
            "```patch new_file.txt\nNew content\n```",
        ])
        
        agent = AgentLoop(
            provider_client=mock_client,
            working_dir=str(sample_repo),
            dry_run=True,
        )
        
        original_files = set(f.name for f in sample_repo.iterdir() if f.is_file())
        
        agent.run("Create a new file")
        
        # In dry run mode, no files should be created
        new_files = set(f.name for f in sample_repo.iterdir() if f.is_file())
        assert original_files == new_files


class TestRepoScanner:
    """Test repository scanner."""
    
    def test_scan_repo(self, sample_repo):
        """Test scanning a repository."""
        scanner = RepoScanner(str(sample_repo))
        info = scanner.scan()
        
        assert info.file_count > 0
        assert info.total_size > 0
        assert "python" in info.stacks
    
    def test_ignore_git_dirs(self, temp_dir):
        """Test that .git directories are ignored."""
        git_dir = temp_dir / ".git"
        git_dir.mkdir()
        (git_dir / "config").write_text("[core]")
        
        scanner = RepoScanner(str(temp_dir))
        info = scanner.scan()
        
        # .git files should not be included
        for f in info.files:
            assert ".git" not in f.path
    
    def test_get_file_content(self, sample_repo):
        """Test reading file content."""
        scanner = RepoScanner(str(sample_repo))
        
        content = scanner.get_file_content("main.py")
        
        assert content is not None
        assert "def hello" in content
    
    def test_build_context(self, sample_repo):
        """Test building context for LLM."""
        scanner = RepoScanner(str(sample_repo))
        
        context = scanner.build_context(max_context_tokens=1000)
        
        assert "Repository:" in context
        assert "Total files:" in context
    
    def test_binary_file_detection(self, temp_dir):
        """Test that binary files are detected."""
        # Create a binary-like file
        binary_file = temp_dir / "data.bin"
        binary_file.write_bytes(b"\x00\x01\x02\x03")
        
        scanner = RepoScanner(str(temp_dir))
        info = scanner.scan()
        
        # Binary file should be marked
        for f in info.files:
            if f.path == "data.bin":
                assert f.is_binary


class TestDemoRepoWithBug:
    """Integration test with demo repository containing a bug."""
    
    def test_detect_bug_in_tests(self, demo_repo_with_bug):
        """Test that tests detect the bug."""
        import subprocess
        
        result = subprocess.run(
            ["python", "-m", "pytest", "tests/test_app.py", "-v"],
            cwd=demo_repo_with_bug,
            capture_output=True,
            text=True,
        )
        
        # Tests should fail because of the bug
        assert result.returncode != 0
        assert "FAILED" in result.stdout or "AssertionError" in result.stderr
    
    def test_fix_bug_manually(self, demo_repo_with_bug):
        """Test manually fixing the bug."""
        app_file = demo_repo_with_bug / "app.py"
        
        # Fix the bug
        fixed_content = """
def add(a, b):
    return a + b

def multiply(a, b):
    return a * b
"""
        app_file.write_text(fixed_content)
        
        # Run tests - should pass now
        import subprocess
        result = subprocess.run(
            ["python", "-m", "pytest", "tests/test_app.py", "-v"],
            cwd=demo_repo_with_bug,
            capture_output=True,
            text=True,
        )
        
        assert result.returncode == 0
        assert "PASSED" in result.stdout
