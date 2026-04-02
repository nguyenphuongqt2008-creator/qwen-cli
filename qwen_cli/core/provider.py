"""Provider client for interacting with Qwen-style APIs.

This module provides a robust, production-ready client for communicating
with LLM providers. It supports:
- Standard request/response
- Streaming responses
- Structured JSON output
- Automatic retries with exponential backoff
- Timeout handling
- Error classification and recovery
"""

import json
import time
import logging
from typing import Dict, Any, Generator, Optional, List, Tuple
from dataclasses import dataclass
from enum import Enum
import requests
from requests.exceptions import RequestException, Timeout, ConnectionError


logger = logging.getLogger(__name__)


class ErrorType(Enum):
    """Classification of API errors for appropriate handling."""
    NETWORK_ERROR = "network_error"
    RATE_LIMIT = "rate_limit"
    AUTH_ERROR = "auth_error"
    SERVER_ERROR = "server_error"
    CLIENT_ERROR = "client_error"
    TIMEOUT = "timeout"
    UNKNOWN = "unknown"


@dataclass
class RetryPolicy:
    """Configuration for retry behavior."""
    max_retries: int = 3
    initial_delay: float = 1.0
    max_delay: float = 60.0
    exponential_base: float = 2.0
    jitter: bool = True
    retry_on: List[ErrorType] = None
    
    def __post_init__(self):
        if self.retry_on is None:
            self.retry_on = [
                ErrorType.NETWORK_ERROR,
                ErrorType.RATE_LIMIT,
                ErrorType.TIMEOUT,
                ErrorType.SERVER_ERROR,
            ]


@dataclass
class ProviderResponse:
    """Structured response from the provider."""
    content: str
    model: str
    usage: Dict[str, int]
    finish_reason: str
    raw_response: Dict[str, Any]


class ProviderClient:
    """Production-ready client for interacting with LLM provider APIs.
    
    Features:
    - Configurable base URL and model
    - Timeout and retry management
    - Streaming and non-streaming modes
    - Structured JSON output
    - Error classification and recovery
    - Token usage tracking
    """
    
    def __init__(
        self,
        base_url: str,
        model: str,
        timeout: int = 60,
        max_retries: int = 3,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens
        
        self.retry_policy = RetryPolicy(
            max_retries=max_retries,
        )
        
        # Session for connection pooling
        self._session = requests.Session()
        self._session.headers.update({
            'Content-Type': 'application/json',
            'Accept': 'application/json',
        })
    
    def send_request(
        self,
        prompt: str,
        token: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Send a standard request and return the response content.
        
        Args:
            prompt: The user's prompt
            token: API authentication token
            system_prompt: Optional system prompt to set behavior
            temperature: Override default temperature
            max_tokens: Override default max tokens
            
        Returns:
            The model's response content as a string
        """
        response = self._make_request(
            token=token,
            messages=self._build_messages(prompt, system_prompt),
            stream=False,
            temperature=temperature or self.temperature,
            max_tokens=max_tokens or self.max_tokens,
        )
        
        return response.content
    
    def send_streaming_request(
        self,
        prompt: str,
        token: str,
        system_prompt: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Generator[str, None, None]:
        """Send a streaming request and yield response chunks.
        
        Args:
            prompt: The user's prompt
            token: API authentication token
            system_prompt: Optional system prompt
            temperature: Override default temperature
            max_tokens: Override default max tokens
            
        Yields:
            Chunks of the model's response as they arrive
        """
        try:
            headers = self._build_headers(token)
            payload = self._build_payload(
                messages=self._build_messages(prompt, system_prompt),
                stream=True,
                temperature=temperature or self.temperature,
                max_tokens=max_tokens or self.max_tokens,
            )
            
            url = f"{self.base_url}/chat/completions"
            
            with self._session.post(
                url,
                headers=headers,
                json=payload,
                stream=True,
                timeout=self.timeout,
            ) as response:
                response.raise_for_status()
                
                for line in response.iter_lines():
                    if line:
                        line_str = line.decode('utf-8').strip()
                        
                        # Handle SSE format
                        if line_str.startswith('data: '):
                            data_str = line_str[6:]
                            
                            if data_str.strip() == '[DONE]':
                                break
                            
                            try:
                                data = json.loads(data_str)
                                choices = data.get('choices', [])
                                if choices:
                                    delta = choices[0].get('delta', {})
                                    content = delta.get('content', '')
                                    if content:
                                        yield content
                            except json.JSONDecodeError:
                                logger.warning(f"Failed to parse SSE data: {data_str}")
                                
        except Exception as e:
            logger.error(f"Streaming request failed: {e}")
            raise
    
    def send_structured_request(
        self,
        prompt: str,
        token: str,
        schema: Dict[str, Any],
        system_prompt: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Send a request expecting structured JSON output.
        
        Args:
            prompt: The user's prompt
            token: API authentication token
            schema: JSON schema for the expected output
            system_prompt: Optional system prompt
            
        Returns:
            Parsed JSON response matching the schema
        """
        # Enhance system prompt to enforce JSON output
        json_system_prompt = (
            "You must respond with valid JSON only. No markdown, no explanations. "
            f"The response must conform to this schema: {json.dumps(schema)}"
        )
        
        if system_prompt:
            json_system_prompt = f"{system_prompt}\n\n{json_system_prompt}"
        
        # Try with response_format if supported
        try:
            response = self._make_request(
                token=token,
                messages=self._build_messages(prompt, json_system_prompt),
                stream=False,
                response_format={"type": "json_object"},
            )
        except Exception:
            # Fallback without response_format
            response = self._make_request(
                token=token,
                messages=self._build_messages(prompt, json_system_prompt),
                stream=False,
            )
        
        # Parse the JSON response
        try:
            # Try to extract JSON from the response
            content = response.content.strip()
            
            # Handle markdown code blocks
            if content.startswith('```'):
                lines = content.split('\n')
                content = '\n'.join(lines[1:-1])  # Remove ```json and ```
            
            return json.loads(content)
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON response: {e}")
            logger.debug(f"Raw response: {response.content[:500]}")
            raise ValueError(f"Invalid JSON response: {str(e)}")
    
    def _make_request(
        self,
        token: str,
        messages: List[Dict[str, str]],
        stream: bool = False,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Optional[Dict[str, str]] = None,
    ) -> ProviderResponse:
        """Make an API request with retry logic.
        
        This is the core request method that handles retries, error
        classification, and response parsing.
        """
        headers = self._build_headers(token)
        payload = self._build_payload(
            messages=messages,
            stream=stream,
            temperature=temperature or self.temperature,
            max_tokens=max_tokens or self.max_tokens,
            response_format=response_format,
        )
        
        url = f"{self.base_url}/chat/completions"
        
        last_exception = None
        attempt = 0
        
        while attempt <= self.retry_policy.max_retries:
            try:
                logger.debug(f"Making request (attempt {attempt + 1})")
                
                response = self._session.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.timeout,
                    stream=stream,
                )
                
                # Classify the response
                error_type = self._classify_response(response)
                
                if error_type is None:
                    # Success
                    return self._parse_response(response)
                
                # Check if we should retry
                if error_type not in self.retry_policy.retry_on:
                    raise self._create_error_from_response(response)
                
                if attempt >= self.retry_policy.max_retries:
                    raise self._create_error_from_response(response)
                
                # Calculate delay with exponential backoff and jitter
                delay = self._calculate_delay(attempt)
                logger.info(f"Retrying in {delay:.1f}s due to {error_type.value}")
                time.sleep(delay)
                
                attempt += 1
                
            except (Timeout, ConnectionError) as e:
                last_exception = e
                error_type = ErrorType.TIMEOUT if isinstance(e, Timeout) else ErrorType.NETWORK_ERROR
                
                if error_type not in self.retry_policy.retry_on:
                    raise
                if attempt >= self.retry_policy.max_retries:
                    raise
                
                delay = self._calculate_delay(attempt)
                logger.info(f"Retrying in {delay:.1f}s due to {error_type.value}")
                time.sleep(delay)
                attempt += 1
                
            except RequestException as e:
                last_exception = e
                raise
        
        raise last_exception or RuntimeError("Request failed after all retries")
    
    def _build_headers(self, token: str) -> Dict[str, str]:
        """Build request headers."""
        headers = self._session.headers.copy()
        headers['Authorization'] = f'Bearer {token}'
        return headers
    
    def _build_payload(
        self,
        messages: List[Dict[str, str]],
        stream: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 4096,
        response_format: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        """Build the request payload."""
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
            'stream': stream,
        }
        
        if response_format:
            payload['response_format'] = response_format
        
        return payload
    
    def _build_messages(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
    ) -> List[Dict[str, str]]:
        """Build the messages array for the API."""
        messages = []
        
        if system_prompt:
            messages.append({'role': 'system', 'content': system_prompt})
        
        messages.append({'role': 'user', 'content': prompt})
        
        return messages
    
    def _classify_response(self, response: requests.Response) -> Optional[ErrorType]:
        """Classify the response status code into an error type.
        
        Returns None for successful responses.
        """
        status_code = response.status_code
        
        if 200 <= status_code < 300:
            return None
        
        if status_code == 401 or status_code == 403:
            return ErrorType.AUTH_ERROR
        
        if status_code == 429:
            return ErrorType.RATE_LIMIT
        
        if status_code == 408 or status_code == 499:
            return ErrorType.TIMEOUT
        
        if 500 <= status_code < 600:
            return ErrorType.SERVER_ERROR
        
        if 400 <= status_code < 500:
            return ErrorType.CLIENT_ERROR
        
        return ErrorType.UNKNOWN
    
    def _parse_response(self, response: requests.Response) -> ProviderResponse:
        """Parse a successful API response."""
        data = response.json()
        
        choices = data.get('choices', [])
        if not choices:
            raise ValueError("No choices in response")
        
        message = choices[0].get('message', {})
        content = message.get('content', '')
        
        usage = data.get('usage', {})
        
        return ProviderResponse(
            content=content,
            model=data.get('model', self.model),
            usage={
                'prompt_tokens': usage.get('prompt_tokens', 0),
                'completion_tokens': usage.get('completion_tokens', 0),
                'total_tokens': usage.get('total_tokens', 0),
            },
            finish_reason=choices[0].get('finish_reason', 'unknown'),
            raw_response=data,
        )
    
    def _create_error_from_response(self, response: requests.Response) -> Exception:
        """Create an appropriate exception from a failed response."""
        status_code = response.status_code
        
        try:
            error_data = response.json()
            error_message = error_data.get('error', {}).get('message', str(error_data))
        except Exception:
            error_message = response.text[:200] or f"HTTP {status_code}"
        
        if status_code == 401:
            return AuthenticationError(f"Authentication failed: {error_message}")
        elif status_code == 403:
            return PermissionError(f"Access forbidden: {error_message}")
        elif status_code == 429:
            return RateLimitError(f"Rate limited: {error_message}")
        elif status_code >= 500:
            return ServerError(f"Server error ({status_code}): {error_message}")
        else:
            return APIError(f"API error ({status_code}): {error_message}")
    
    def _calculate_delay(self, attempt: int) -> float:
        """Calculate delay for exponential backoff with jitter."""
        import random
        
        delay = self.retry_policy.initial_delay * (
            self.retry_policy.exponential_base ** attempt
        )
        delay = min(delay, self.retry_policy.max_delay)
        
        if self.retry_policy.jitter:
            delay = delay * (0.5 + random.random())
        
        return delay
    
    def close(self):
        """Close the session and release resources."""
        self._session.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


# Custom exceptions for better error handling

class APIError(Exception):
    """Base exception for API errors."""
    pass


class AuthenticationError(APIError):
    """Raised when authentication fails."""
    pass


class RateLimitError(APIError):
    """Raised when rate limited."""
    pass


class ServerError(APIError):
    """Raised on server errors."""
    pass


class TimeoutError(APIError):
    """Raised on request timeout."""
    pass
