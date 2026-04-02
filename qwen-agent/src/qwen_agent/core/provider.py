"""Provider client for interacting with Qwen-style APIs."""

import json
import time
from typing import Dict, Any, Generator, Optional
import requests


class ProviderClient:
    """Client for interacting with the provider API."""
    
    def __init__(self, base_url: str, model: str, timeout: int = 60):
        self.base_url = base_url.rstrip('/')
        self.model = model
        self.timeout = timeout
    
    def send_request(
        self, 
        prompt: str, 
        token: str, 
        stream: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 2048,
        max_retries: int = 3,
        backoff_factor: float = 1.0
    ) -> str:
        """Send a request to the provider API with retry logic."""
        
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream
        }
        
        last_error = None
        
        for attempt in range(max_retries):
            try:
                response = requests.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                    timeout=self.timeout
                )
                
                if response.status_code == 200:
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                
                elif response.status_code in [429, 502, 503, 504]:
                    # Rate limited or server error - retry after delay
                    wait_time = backoff_factor * (2 ** attempt)
                    time.sleep(wait_time)
                    continue
                
                else:
                    # Other errors - try to get error message
                    try:
                        error_data = response.json()
                        error_msg = error_data.get('error', {}).get('message', str(response.status_code))
                    except:
                        error_msg = str(response.status_code)
                    
                    raise Exception(f"API Error: {response.status_code} - {error_msg}")
            
            except requests.exceptions.Timeout as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait_time = backoff_factor * (2 ** attempt)
                    time.sleep(wait_time)
                continue
            
            except requests.exceptions.RequestException as e:
                last_error = e
                if attempt < max_retries - 1:
                    wait_time = backoff_factor * (2 ** attempt)
                    time.sleep(wait_time)
                continue
        
        raise Exception(f"Max retries ({max_retries}) exceeded. Last error: {last_error}")
    
    def send_streaming_request(
        self, 
        prompt: str, 
        token: str,
        temperature: float = 0.1,
        max_tokens: int = 2048
    ) -> Generator[str, None, None]:
        """Send a streaming request to the provider API."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True
        }
        
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
            stream=True
        )
        
        response.raise_for_status()
        
        for line in response.iter_lines():
            if line:
                line_str = line.decode('utf-8')
                if line_str.startswith("data: "):
                    data_str = line_str[6:]
                    if data_str.strip() != "[DONE]":
                        try:
                            data = json.loads(data_str)
                            if "choices" in data and len(data["choices"]) > 0:
                                delta = data["choices"][0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            continue
    
    def send_structured_request(
        self, 
        prompt: str, 
        token: str, 
        schema: Dict[str, Any],
        temperature: float = 0.1
    ) -> Dict[str, Any]:
        """Send a request expecting a structured JSON response."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        
        # Ask for JSON output
        full_prompt = f"{prompt}\n\nRespond with valid JSON only. No markdown, no explanations."
        
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": full_prompt}],
            "temperature": temperature,
            "max_tokens": 2048
        }
        
        response = requests.post(
            f"{self.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout
        )
        
        response.raise_for_status()
        data = response.json()
        
        content = data["choices"][0]["message"]["content"]
        
        # Try to extract JSON from response
        start_idx = content.find('{')
        end_idx = content.rfind('}') + 1
        
        if start_idx != -1 and end_idx != 0:
            json_str = content[start_idx:end_idx]
            return json.loads(json_str)
        
        return json.loads(content)
