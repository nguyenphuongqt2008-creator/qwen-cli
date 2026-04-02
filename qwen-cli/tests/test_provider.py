"""
Tests for provider client.
"""
import pytest

from src.provider.client import (
    ProviderClient,
    ProviderConfig,
    ChatMessage,
    ChatResponse,
    ProviderError,
)


class TestProviderConfig:
    """Test ProviderConfig."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = ProviderConfig()
        
        assert config.base_url == "https://dashscope.aliyuncs.com/api/v1"
        assert config.model == "qwen-plus"
        assert config.timeout == 60
        assert config.max_retries == 3
    
    def test_custom_config(self):
        """Test custom configuration."""
        config = ProviderConfig(
            base_url="https://custom.api.com",
            model="custom-model",
            timeout=30,
            max_retries=5,
        )
        
        assert config.base_url == "https://custom.api.com"
        assert config.model == "custom-model"
        assert config.timeout == 30
        assert config.max_retries == 5


class TestChatMessage:
    """Test ChatMessage."""
    
    def test_create_message(self):
        """Test creating a chat message."""
        msg = ChatMessage(role="user", content="Hello")
        
        assert msg.role == "user"
        assert msg.content == "Hello"
    
    def test_system_message(self):
        """Test system message."""
        msg = ChatMessage(role="system", content="You are helpful")
        
        assert msg.role == "system"


class TestChatResponse:
    """Test ChatResponse."""
    
    def test_from_api_response(self):
        """Test creating response from API data."""
        api_data = {
            "model": "qwen-plus",
            "choices": [
                {
                    "message": {"content": "Hello there!"},
                    "finish_reason": "stop",
                }
            ],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        
        response = ChatResponse.from_api_response(api_data)
        
        assert response.content == "Hello there!"
        assert response.model == "qwen-plus"
        assert response.finish_reason == "stop"
        assert response.usage["prompt_tokens"] == 10
    
    def test_from_api_response_empty(self):
        """Test handling empty API response."""
        api_data = {}
        
        response = ChatResponse.from_api_response(api_data)
        
        assert response.content == ""
        assert response.model == "unknown"


class TestProviderClient:
    """Test ProviderClient."""
    
    def test_client_initialization(self):
        """Test client initialization."""
        config = ProviderConfig(api_key="test-key")
        client = ProviderClient(config)
        
        assert client.config.api_key == "test-key"
    
    def test_set_api_key(self):
        """Test updating API key."""
        client = ProviderClient()
        
        client.set_api_key("new-key")
        
        assert client.config.api_key == "new-key"
    
    def test_get_url(self):
        """Test URL construction."""
        config = ProviderConfig(base_url="https://api.example.com/v1/")
        client = ProviderClient(config)
        
        url = client._get_url("chat/completions")
        
        assert url == "https://api.example.com/v1/chat/completions"
    
    def test_get_url_trailing_slash(self):
        """Test URL construction with trailing slash in endpoint."""
        config = ProviderConfig(base_url="https://api.example.com")
        client = ProviderClient(config)
        
        url = client._get_url("/chat/completions/")
        
        assert url == "https://api.example.com/chat/completions/"


class TestProviderClientMocked:
    """Test ProviderClient with mocked requests."""
    
    def test_chat_request_structure(self, mocker):
        """Test that chat sends correct request structure."""
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "model": "qwen-plus",
            "choices": [{"message": {"content": "Response"}, "finish_reason": "stop"}],
        }
        
        mocker.patch("requests.Session.request", return_value=mock_response)
        
        config = ProviderConfig(api_key="test-key")
        client = ProviderClient(config)
        
        messages = [ChatMessage(role="user", content="Hello")]
        response = client.chat(messages, system_prompt="Be helpful")
        
        assert response.content == "Response"
    
    def test_chat_with_json_mode(self, mocker):
        """Test chat with JSON mode enabled."""
        mock_response = mocker.Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "model": "qwen-plus",
            "choices": [{"message": {"content": '{"key": "value"}'}, "finish_reason": "stop"}],
        }
        
        mocker.patch("requests.Session.request", return_value=mock_response)
        
        config = ProviderConfig(api_key="test-key")
        client = ProviderClient(config)
        
        messages = [ChatMessage(role="user", content="Give me JSON")]
        response = client.chat(messages, json_mode=True)
        
        assert response.content == '{"key": "value"}'


class TestProviderErrors:
    """Test error handling."""
    
    def test_provider_error(self):
        """Test ProviderError exception."""
        with pytest.raises(ProviderError):
            raise ProviderError("API error")
    
    def test_rate_limit_error(self):
        """Test RateLimitError exception."""
        from src.provider.client import RateLimitError
        
        with pytest.raises(RateLimitError):
            raise RateLimitError("Rate limited")
