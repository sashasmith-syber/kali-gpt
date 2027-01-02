"""
Module for Local LLM Integration (Ollama, LM Studio)
"""

from datetime import datetime, timezone
import json
import logging
import os
from typing import Any, Dict, List, Optional

from pydantic import BaseModel
import requests

logger = logging.getLogger(__name__)

# --- Configuration ---
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "ollama")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
LM_STUDIO_HOST = os.getenv("LM_STUDIO_HOST", "http://127.0.0.1:1234")
LLM_MODEL = os.getenv("LLM_MODEL", "llama3:latest")
LLM_TIMEOUT = int(os.getenv("LLM_TIMEOUT", "120"))
LLM_STREAM = os.getenv("LLM_STREAM", "false").lower() == "true"
LLM_TEMPERATURE = float(os.getenv("LLM_TEMPERATURE", "0.7"))
LLM_MAX_TOKENS = int(os.getenv("LLM_MAX_TOKENS", "2048"))
# Context window sent as num_ctx so prompts are not truncated at Ollama's 4K default
LLM_NUM_CTX = int(os.getenv("OLLAMA_CONTEXT_LENGTH", "65536"))


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class LLMConfig(BaseModel):
    provider: str = LLM_PROVIDER
    host: str
    model: str = LLM_MODEL
    timeout: int = LLM_TIMEOUT
    stream: bool = LLM_STREAM
    temperature: float = LLM_TEMPERATURE
    max_tokens: int = LLM_MAX_TOKENS
    num_ctx: int = LLM_NUM_CTX


class LLMResponse(BaseModel):
    content: str
    model: str
    generated_at: str
    error: Optional[str] = None


class LLMProvider:
    def __init__(self, config: LLMConfig):
        self.config = config
        self.session = requests.Session()

    def generate(self, prompt: str, history: List[Dict[str, Any]]) -> LLMResponse:
        raise NotImplementedError

    def _prepare_headers(self) -> Dict[str, str]:
        return {"Content-Type": "application/json"}


class OllamaProvider(LLMProvider):
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self.api_url = f"{self.config.host.rstrip('/')}/api/chat"

    def generate(self, prompt: str, history: List[Dict[str, Any]]) -> LLMResponse:
        messages = [
            {"role": str(m.get("role", "user")), "content": str(m.get("content", ""))}
            for m in history
        ]
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": self.config.stream,
            "options": {
                "temperature": self.config.temperature,
                "num_predict": self.config.max_tokens,
            },
        }
        try:
            with self.session.post(
                self.api_url,
                json=payload,
                headers=self._prepare_headers(),
                timeout=self.config.timeout,
                stream=self.config.stream,
            ) as response:
                response.raise_for_status()

                if self.config.stream:
                    final_content = ""
                    for line in response.iter_lines():
                        if line:
                            json_line = json.loads(line)
                            msg = json_line.get("message") or {}
                            final_content += msg.get("content", json_line.get("response", ""))
                            if json_line.get("done"):
                                return LLMResponse(
                                    content=final_content,
                                    model=json_line.get("model", self.config.model),
                                    generated_at=json_line.get("created_at", _utc_now_iso()),
                                )
                    return LLMResponse(
                        content=final_content,
                        model=self.config.model,
                        generated_at=_utc_now_iso(),
                    )

                result = response.json()
                msg = result.get("message") or {}
                return LLMResponse(
                    content=msg.get("content", result.get("response", "")),
                    model=result.get("model", self.config.model),
                    generated_at=result.get("created_at", _utc_now_iso()),
                )

        except requests.exceptions.RequestException as e:
            logger.error("Ollama request failed: %s", type(e).__name__)
            return LLMResponse(
                content="",
                model=self.config.model,
                generated_at=_utc_now_iso(),
                error="LLM provider unavailable",
            )
        except json.JSONDecodeError:
            logger.error("Failed to decode Ollama response")
            return LLMResponse(
                content="",
                model=self.config.model,
                generated_at=_utc_now_iso(),
                error="Invalid JSON response",
            )


class LMStudioProvider(LLMProvider):
    def __init__(self, config: LLMConfig):
        super().__init__(config)
        self.api_url = f"{self.config.host.rstrip('/')}/v1/chat/completions"

    def generate(self, prompt: str, history: List[Dict[str, Any]]) -> LLMResponse:
        messages = history + [{"role": "user", "content": prompt}]
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
            "stream": self.config.stream,
        }
        try:
            response = self.session.post(
                self.api_url,
                json=payload,
                headers=self._prepare_headers(),
                timeout=self.config.timeout,
            )
            response.raise_for_status()
            result = response.json()

            content = result["choices"][0]["message"]["content"]
            model_name = result.get("model", self.config.model)

            return LLMResponse(
                content=content,
                model=model_name,
                generated_at=_utc_now_iso(),
            )

        except requests.exceptions.RequestException as e:
            logger.error("LM Studio request failed: %s", type(e).__name__)
            return LLMResponse(
                content="",
                model=self.config.model,
                generated_at=_utc_now_iso(),
                error="LLM provider unavailable",
            )
        except (KeyError, IndexError, ValueError):
            logger.error("Invalid LM Studio response format")
            return LLMResponse(
                content="",
                model=self.config.model,
                generated_at=_utc_now_iso(),
                error="Invalid response format",
            )


def get_llm_provider() -> Optional[LLMProvider]:
    """Factory to get the configured LLM provider"""
    provider = os.getenv("LLM_PROVIDER", LLM_PROVIDER).strip().lower()
    if provider == "ollama":
        config = LLMConfig(provider="ollama", host=os.getenv("OLLAMA_HOST", OLLAMA_HOST))
        logger.info("Using Ollama provider with model: %s", config.model)
        return OllamaProvider(config)
    if provider == "lm_studio":
        config = LLMConfig(
            provider="lm_studio",
            host=os.getenv("LM_STUDIO_HOST", LM_STUDIO_HOST),
            model=os.getenv("LLM_MODEL", "local-model"),
        )
        logger.info("Using LM Studio provider with model: %s", config.model)
        return LMStudioProvider(config)

    logger.warning("No valid LLM_PROVIDER configured. LLM features will be disabled.")
    return None


class LLMService:
    def __init__(self):
        self.provider = get_llm_provider()

    def generate_response(
        self, prompt: str, history: Optional[List[Dict[str, Any]]] = None
    ) -> LLMResponse:
        safe_history = list(history) if history else []
        if not self.provider:
            return LLMResponse(
                content="Local LLM is not configured. Please set LLM_PROVIDER in your .env file.",
                model="local-fallback",
                generated_at=_utc_now_iso(),
                error="LLM not configured",
            )

        try:
            return self.provider.generate(prompt, safe_history)
        except Exception as e:
            logger.error("Error during LLM generation: %s", type(e).__name__, exc_info=True)
            return LLMResponse(
                content="An unexpected error occurred while communicating with the LLM.",
                model=self.provider.config.model,
                generated_at=_utc_now_iso(),
                error="LLM generation failed",
            )
