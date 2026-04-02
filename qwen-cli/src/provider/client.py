"""
Provider Client for Qwen-style API access.

Handles all communication with the LLM provider including:
- Chat completions
- Streaming responses
- Structured JSON output
- Retry logic with exponential backoff
"""
import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Generator, List, Optional

import requests


@dataclass
class ProviderConfig:
    """Configuration for the provider client."""
    base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    api_key: str = ""
    model: str = "qwen-plus"
    timeout: int = 60
    max_retries: int = 3
    temperature: float = 0.7
    max_tokens: int = 4096


@dataclass
class ChatMessage:
    """A single chat message."""
    role: str  # "system", "user", or "assistant"
    content: str


@dataclass
class ChatResponse:
    """Response from a chat completion request."""
    content: str
    model: str
    usage: Dict[str, int] = field(default_factory=dict)
    finish_reason: str = "stop"
    raw_response: Optional[Dict] = None
    
    @classmethod
    def from_api_response(cls, data: Dict[str, Any]) -> "ChatResponse":
        """Create ChatResponse from API response dict."""
        choice = data.get("choices", [{}])[0]
        message = choice.get("message", {})
        
        return cls(
            content=message.get("content", ""),
            model=data.get("model", "unknown"),
            usage=data.get("usage", {}),
            finish_reason=choice.get("finish_reason", "stop"),
            raw_response=data,
        )


class ProviderError(Exception):
    """Base exception for provider errors."""
    pass


class RateLimitError(ProviderError):
    """Raised when rate limited by the provider."""
    pass


class ProviderClient:
    """
    Client for communicating with Qwen-style API providers.
    
    Responsibilities:
    - Send chat completion requests
    - Handle streaming responses
    - Implement retry logic with exponential backoff
    - Parse and validate responses
    
    This class is isolated from the agent loop - it only handles
    HTTP communication and response parsing.
    """
    
    def __init__(self, config: Optional[ProviderConfig] = None):
        self.config = config or ProviderConfig()
        self._session = requests.Session()
        self._session.headers.update({
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        })
    
    def _get_url(self, endpoint: str) -> str:
        """Get full URL for an endpoint."""
        base = self.config.base_url.rstrip("/")
        return f"{base}/{endpoint.lstrip('/')}"
    
    def _make_request(
        self,
        method: str,
        endpoint: str,
        json_data: Optional[Dict] = None,
        stream: bool = False,
    ) -> requests.Response:
        """Make HTTP request with retry logic."""
        url = self._get_url(endpoint)
        
        last_error = None
        for attempt in range(self.config.max_retries + 1):
            try:
                response = self._session.request(
                    method=method,
                    url=url,
                    json=json_data,
                    stream=stream,
                    timeout=self.config.timeout,
                )
                
                # Check for rate limiting
                if response.status_code == 429:
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        wait_time = int(retry_after)
                    else:
                        # Exponential backoff
                        wait_time = (2 ** attempt) * 1
                    
                    if attempt < self.config.max_retries:
                        time.sleep(wait_time)
                        continue
                    else:
                        raise RateLimitError(f"Rate limited after {attempt + 1} attempts")
                
                # Raise for other HTTP errors
                response.raise_for_status()
                return response
                
            except requests.exceptions.Timeout as e:
                last_error = e
                if attempt < self.config.max_retries:
                    time.sleep((2 ** attempt) * 1)
                    continue
                    
            except requests.exceptions.RequestException as e:
                last_error = e
                if attempt < self.config.max_retries:
                    time.sleep((2 ** attempt) * 1)
                    continue
        
        if last_error:
            raise ProviderError(f"Request failed after retries: {last_error}")
        raise ProviderError("Request failed")
    
    def chat(
        self,
        messages: List[ChatMessage],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        json_mode: bool = False,
    ) -> ChatResponse:
        """
        Send a chat completion request.
        
        Args:
            messages: List of chat messages
            system_prompt: Optional system prompt to prepend
            temperature: Override default temperature
            max_tokens: Override default max tokens
            json_mode: Request JSON-formatted response
            
        Returns:
            ChatResponse with the model's reply
        """
        # Build messages list
        api_messages = []
        if system_prompt:
            api_messages.append({"role": "system", "content": system_prompt})
        
        for msg in messages:
            api_messages.append({"role": msg.role, "content": msg.content})
        
        # Build request payload
        payload = {
            "model": self.config.model,
            "messages": api_messages,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
        }
        
        # Add JSON mode if supported/requested
        if json_mode:
            # Some providers support response_format for JSON
            payload["response_format"] = {"type": "json_object"}
        
        # Make request
        response = self._make_request("POST", "chat/completions", json_data=payload)
        data = response.json()
        
        return ChatResponse.from_api_response(data)
    
    def chat_stream(
        self,
        messages: List[ChatMessage],
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Generator[str, None, None]:
        """
        Stream a chat completion response.
        
        Yields chunks of text as they arrive from the server.
        
        Args:
            messages: List of chat messages
            system_prompt: Optional system prompt
            temperature: Override default temperature
            max_tokens: Override default max tokens
            
        Yields:
            Text chunks from the streaming response
        """
        # Build messages list
        api_messages = []
        if system_prompt:
            api_messages.append({"role": "system", "content": system_prompt})
        
        for msg in messages:
            api_messages.append({"role": msg.role, "content": msg.content})
        
        # Build request payload
        payload = {
            "model": self.config.model,
            "messages": api_messages,
            "temperature": temperature if temperature is not None else self.config.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.config.max_tokens,
            "stream": True,
        }
        
        # Make streaming request
        response = self._make_request(
            "POST", "chat/completions", 
            json_data=payload, 
            stream=True
        )
        
        # Parse SSE stream
        for line in response.iter_lines():
            if line:
                line_str = line.decode("utf-8").strip()
                
                # Skip comments and keep-alive
                if line_str.startswith(":") or line_str == "data: [DONE]":
                    continue
                
                # Parse data lines
                if line_str.startswith("data:"):
                    data_str = line_str[5:].strip()
                    try:
                        data = json.loads(data_str)
                        choice = data.get("choices", [{}])[0]
                        delta = choice.get("delta", {})
                        content = delta.get("content", "")
                        if content:
                            yield content
                    except json.JSONDecodeError:
                        continue
    
    def set_api_key(self, api_key: str) -> None:
        """Update the API key."""
        self.config.api_key = api_key
        self._session.headers["Authorization"] = f"Bearer {api_key}"
