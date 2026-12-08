"""
LLM Manager for JARVIS.
Supports multiple providers: Ollama (local), OpenAI, Anthropic, and local models.
"""

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional

from application.config_loader import get_config
from application.logging_setup import get_logger

logger = get_logger(__name__)


@dataclass
class LLMResponse:
    """Response from LLM."""
    text: str
    model: str
    usage: Dict[str, int]
    latency_ms: int
    finish_reason: str = "stop"


@dataclass
class LLMMessage:
    """Message in conversation."""
    role: str  # system, user, assistant
    content: str


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    async def initialize(self) -> bool:
        pass

    @abstractmethod
    async def generate(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        stream: bool = False
    ) -> LLMResponse:
        pass

    @abstractmethod
    async def generate_stream(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048
    ) -> AsyncGenerator[str, None]:
        pass

    @abstractmethod
    async def shutdown(self) -> None:
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        pass

    @property
    @abstractmethod
    def is_local(self) -> bool:
        pass


class OllamaProvider(LLMProvider):
    """Ollama local LLM provider."""

    def __init__(self, config):
        self.config = config
        self.llm_config = config.llm
        self._client = None
        self._model = self.llm_config.model
        self._base_url = self.llm_config.base_url
        self._initialized = False

    async def initialize(self) -> bool:
        try:
            import ollama
            self._ollama = ollama
            self._client = ollama.AsyncClient(host=self._base_url)
            
            # Check if model exists, pull if needed
            models = await self._client.list()
            model_names = [m['name'] for m in models.get('models', [])]
            
            if self._model not in model_names:
                logger.info(f"Model {self._model} not found, pulling...")
                await self._client.pull(self._model)
            
            self._initialized = True
            logger.info(f"Ollama provider initialized with model: {self._model}")
            return True
        except ImportError:
            logger.warning("Ollama not installed. Install with: pip install ollama")
            return False
        except Exception as e:
            logger.error(f"Ollama initialization error: {e}")
            return False

    async def generate(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        stream: bool = False
    ) -> LLMResponse:
        if not self._initialized:
            raise RuntimeError("Ollama provider not initialized")

        start_time = time.time()
        
        # Convert messages to Ollama format
        ollama_messages = [
            {"role": m.role, "content": m.content} for m in messages
        ]

        try:
            response = await self._client.chat(
                model=self._model,
                messages=ollama_messages,
                options={
                    "temperature": temperature,
                    "num_predict": max_tokens,
                },
                stream=stream
            )

            latency_ms = int((time.time() - start_time) * 1000)

            if stream:
                # For streaming, we'd use generate_stream instead
                text = response['message']['content']
            else:
                text = response['message']['content']

            return LLMResponse(
                text=text,
                model=self._model,
                usage={
                    "prompt_tokens": response.get('prompt_eval_count', 0),
                    "completion_tokens": response.get('eval_count', 0),
                    "total_tokens": response.get('prompt_eval_count', 0) + response.get('eval_count', 0)
                },
                latency_ms=latency_ms,
                finish_reason=response.get('done_reason', 'stop')
            )

        except Exception as e:
            logger.error(f"Ollama generation error: {e}")
            raise

    async def generate_stream(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048
    ) -> AsyncGenerator[str, None]:
        if not self._initialized:
            raise RuntimeError("Ollama provider not initialized")

        ollama_messages = [
            {"role": m.role, "content": m.content} for m in messages
        ]

        try:
            stream = await self._client.chat(
                model=self._model,
                messages=ollama_messages,
                options={
                    "temperature": temperature,
                    "num_predict": max_tokens,
                },
                stream=True
            )

            async for chunk in stream:
                if 'message' in chunk and 'content' in chunk['message']:
                    yield chunk['message']['content']

        except Exception as e:
            logger.error(f"Ollama streaming error: {e}")
            raise

    async def shutdown(self) -> None:
        self._initialized = False
        self._client = None

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_local(self) -> bool:
        return True


class OpenAIProvider(LLMProvider):
    """OpenAI API provider."""

    def __init__(self, config):
        self.config = config
        self.llm_config = config.llm
        self._client = None
        self._model = self.llm_config.model
        self._api_key = getattr(self.llm_config, 'api_key', '')
        self._initialized = False

    async def initialize(self) -> bool:
        try:
            from openai import AsyncOpenAI
        except ImportError:
            logger.warning("OpenAI not installed. Install with: pip install openai")
            return False

        if not self._api_key:
            logger.warning("OpenAI API key not configured")
            return False

        try:
            self._client = AsyncOpenAI(api_key=self._api_key)
            self._initialized = True
            logger.info(f"OpenAI provider initialized with model: {self._model}")
            return True
        except Exception as e:
            logger.error(f"OpenAI initialization error: {e}")
            return False

    async def generate(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        stream: bool = False
    ) -> LLMResponse:
        if not self._initialized:
            raise RuntimeError("OpenAI provider not initialized")

        start_time = time.time()
        openai_messages = [{"role": m.role, "content": m.content} for m in messages]

        try:
            response = await self._client.chat.completions.create(
                model=self._model,
                messages=openai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream
            )

            latency_ms = int((time.time() - start_time) * 1000)

            if stream:
                # Use generate_stream for streaming
                text = ""
            else:
                text = response.choices[0].message.content or ""

            return LLMResponse(
                text=text,
                model=self._model,
                usage={
                    "prompt_tokens": response.usage.prompt_tokens if response.usage else 0,
                    "completion_tokens": response.usage.completion_tokens if response.usage else 0,
                    "total_tokens": response.usage.total_tokens if response.usage else 0
                },
                latency_ms=latency_ms,
                finish_reason=response.choices[0].finish_reason or "stop"
            )

        except Exception as e:
            logger.error(f"OpenAI generation error: {e}")
            raise

    async def generate_stream(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048
    ) -> AsyncGenerator[str, None]:
        if not self._initialized:
            raise RuntimeError("OpenAI provider not initialized")

        openai_messages = [{"role": m.role, "content": m.content} for m in messages]

        try:
            stream = await self._client.chat.completions.create(
                model=self._model,
                messages=openai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True
            )

            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except Exception as e:
            logger.error(f"OpenAI streaming error: {e}")
            raise

    async def shutdown(self) -> None:
        if self._client:
            await self._client.close()
        self._initialized = False

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_local(self) -> bool:
        return False


class AnthropicProvider(LLMProvider):
    """Anthropic Claude API provider."""

    def __init__(self, config):
        self.config = config
        self.llm_config = config.llm
        self._client = None
        self._model = self.llm_config.model
        self._api_key = getattr(self.llm_config, 'api_key', '')
        self._initialized = False

    async def initialize(self) -> bool:
        try:
            from anthropic import AsyncAnthropic
        except ImportError:
            logger.warning("Anthropic not installed. Install with: pip install anthropic")
            return False

        if not self._api_key:
            logger.warning("Anthropic API key not configured")
            return False

        try:
            self._client = AsyncAnthropic(api_key=self._api_key)
            self._initialized = True
            logger.info(f"Anthropic provider initialized with model: {self._model}")
            return True
        except Exception as e:
            logger.error(f"Anthropic initialization error: {e}")
            return False

    async def generate(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        stream: bool = False
    ) -> LLMResponse:
        if not self._initialized:
            raise RuntimeError("Anthropic provider not initialized")

        start_time = time.time()

        # Convert to Anthropic format (system message separate)
        system_msg = ""
        anth_messages = []
        for m in messages:
            if m.role == "system":
                system_msg = m.content
            else:
                anth_messages.append({"role": m.role, "content": m.content})

        try:
            response = await self._client.messages.create(
                model=self._model,
                system=system_msg if system_msg else None,
                messages=anth_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=stream
            )

            latency_ms = int((time.time() - start_time) * 1000)

            if stream:
                text = ""
            else:
                text = response.content[0].text if response.content else ""

            return LLMResponse(
                text=text,
                model=self._model,
                usage={
                    "prompt_tokens": response.usage.input_tokens if response.usage else 0,
                    "completion_tokens": response.usage.output_tokens if response.usage else 0,
                    "total_tokens": (response.usage.input_tokens + response.usage.output_tokens) if response.usage else 0
                },
                latency_ms=latency_ms,
                finish_reason=response.stop_reason or "stop"
            )

        except Exception as e:
            logger.error(f"Anthropic generation error: {e}")
            raise

    async def generate_stream(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048
    ) -> AsyncGenerator[str, None]:
        if not self._initialized:
            raise RuntimeError("Anthropic provider not initialized")

        system_msg = ""
        anth_messages = []
        for m in messages:
            if m.role == "system":
                system_msg = m.content
            else:
                anth_messages.append({"role": m.role, "content": m.content})

        try:
            stream = await self._client.messages.create(
                model=self._model,
                system=system_msg if system_msg else None,
                messages=anth_messages,
                temperature=temperature,
                max_tokens=max_tokens,
                stream=True
            )

            async for chunk in stream:
                if chunk.type == "content_block_delta" and chunk.delta.text:
                    yield chunk.delta.text

        except Exception as e:
            logger.error(f"Anthropic streaming error: {e}")
            raise

    async def shutdown(self) -> None:
        self._initialized = False

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def is_local(self) -> bool:
        return False


class MockLLMProvider(LLMProvider):
    """Mock LLM provider for testing without external dependencies."""
    
    def __init__(self, config):
        self.config = config
        self._initialized = False
        self._model = "mock"
    
    async def initialize(self) -> bool:
        self._initialized = True
        logger.info("Mock LLM provider initialized (for testing)")
        return True
    
    async def generate(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048,
        stream: bool = False
    ) -> LLMResponse:
        if not self._initialized:
            raise RuntimeError("Mock LLM provider not initialized")
        
        # Simple mock responses based on user message
        user_msg = ""
        for m in messages:
            if m.role == "user":
                user_msg = m.content
                break
        
        # Generate a simple response
        if "hello" in user_msg.lower() or "hi" in user_msg.lower():
            response = "Hello! I'm JARVIS running in mock mode. How can I help you?"
        elif "help" in user_msg.lower():
            response = "I'm running in mock mode. For full functionality, configure an LLM provider (Ollama, OpenAI, or Anthropic)."
        else:
            response = f"I received: '{user_msg}'. This is a mock response. Configure a real LLM provider for actual AI responses."
        
        return LLMResponse(
            text=response,
            model=self._model,
            usage={"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30},
            latency_ms=10,
            finish_reason="stop"
        )
    
    async def generate_stream(
        self,
        messages: List[LLMMessage],
        temperature: float = 0.3,
        max_tokens: int = 2048
    ) -> AsyncGenerator[str, None]:
        if not self._initialized:
            raise RuntimeError("Mock LLM provider not initialized")
        
        response = await self.generate(messages, temperature, max_tokens)
        # Yield in chunks
        words = response.text.split()
        for i, word in enumerate(words):
            yield word + (" " if i < len(words) - 1 else "")
    
    async def shutdown(self) -> None:
        self._initialized = False
    
    @property
    def model_name(self) -> str:
        return self._model
    
    @property
    def is_local(self) -> bool:
        return True


class LLMManager:
    """Main LLM manager that handles provider selection and fallback."""

    def __init__(self, config=None):
        self.config = config or get_config()
        self.llm_config = self.config.llm
        self._provider: Optional[LLMProvider] = None
        self._initialized = False
        self._system_prompt = self._get_system_prompt()

    def _get_system_prompt(self) -> str:
        return """You are JARVIS, a personal AI assistant for macOS. You are helpful, concise, and natural in conversation.
You can control the user's Mac, browse the web, play music, manage files, and perform various tasks.
Keep responses brief and conversational. Ask clarifying questions when needed.
Never claim to perform actions you cannot actually execute. Be honest about capabilities and limitations."""

    async def initialize(self) -> bool:
        """Initialize the configured LLM provider."""
        provider_name = self.llm_config.provider.lower()
        
        providers = {
            'ollama': OllamaProvider,
            'openai': OpenAIProvider,
            'anthropic': AnthropicProvider,
        }

        provider_class = providers.get(provider_name)
        if not provider_class:
            logger.error(f"Unknown LLM provider: {provider_name}")
            return False

        self._provider = provider_class(self.config)
        if await self._provider.initialize():
            self._initialized = True
            return True
        
        # Try fallback providers
        for name, cls in providers.items():
            if name == provider_name:
                continue
            logger.info(f"Trying fallback provider: {name}")
            self._provider = cls(self.config)
            if await self._provider.initialize():
                self._initialized = True
                logger.info(f"Fallback provider {name} initialized")
                return True

        # Final fallback: mock provider for testing
        logger.warning("No real LLM provider available, using mock provider")
        self._provider = MockLLMProvider(self.config)
        if await self._provider.initialize():
            self._initialized = True
            logger.info("Mock LLM provider initialized")
            return True

        logger.error("No LLM provider could be initialized")
        return False

    async def generate(
        self,
        user_message: str,
        context: str = "",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        system_prompt: Optional[str] = None
    ) -> LLMResponse:
        """Generate a response from the LLM."""
        if not self._initialized:
            raise RuntimeError("LLM not initialized")

        messages = []
        
        # System prompt
        sys_prompt = system_prompt or self._system_prompt
        if context:
            sys_prompt += f"\n\nContext:\n{context}"
        messages.append(LLMMessage(role="system", content=sys_prompt))
        
        # User message
        messages.append(LLMMessage(role="user", content=user_message))

        temp = temperature if temperature is not None else self.llm_config.temperature
        tokens = max_tokens if max_tokens is not None else self.llm_config.max_tokens

        return await self._provider.generate(messages, temp, tokens)

    async def generate_stream(
        self,
        user_message: str,
        context: str = "",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        system_prompt: Optional[str] = None
    ) -> AsyncGenerator[str, None]:
        """Generate streaming response."""
        if not self._initialized:
            raise RuntimeError("LLM not initialized")

        messages = []
        sys_prompt = system_prompt or self._system_prompt
        if context:
            sys_prompt += f"\n\nContext:\n{context}"
        messages.append(LLMMessage(role="system", content=sys_prompt))
        messages.append(LLMMessage(role="user", content=user_message))

        temp = temperature if temperature is not None else self.llm_config.temperature
        tokens = max_tokens if max_tokens is not None else self.llm_config.max_tokens

        async for chunk in self._provider.generate_stream(messages, temp, tokens):
            yield chunk

    async def quick_response(self, prompt: str, max_tokens: int = 100) -> str:
        """Get a quick, short response for simple tasks."""
        if not self._initialized:
            return ""
        
        try:
            response = await self.generate(
                prompt,
                temperature=0.1,
                max_tokens=max_tokens,
                system_prompt="Give a brief, direct answer. No conversation filler."
            )
            return response.text.strip()
        except Exception as e:
            logger.error(f"Quick response error: {e}")
            return ""

    def is_available(self) -> bool:
        return self._initialized and self._provider is not None

    @property
    def provider_name(self) -> str:
        return self._provider.model_name if self._provider else "none"

    @property
    def is_local(self) -> bool:
        return self._provider.is_local if self._provider else False

    async def shutdown(self) -> None:
        if self._provider:
            await self._provider.shutdown()
        self._provider = None
        self._initialized = False