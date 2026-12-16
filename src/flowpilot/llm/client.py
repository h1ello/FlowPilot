"""Synchronous, non-streaming chat completions."""

import ssl
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from time import perf_counter
from types import TracebackType
from typing import Self
from urllib.parse import urlsplit

import openai
from openai.types.chat import ChatCompletion, ChatCompletionMessageParam

from flowpilot.config import LLMConfig
from flowpilot.llm.exceptions import (
    AuthenticationError,
    InvalidResponseError,
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    RateLimitError,
)
from flowpilot.llm.types import LLMResponse, TokenUsage


class LLMClient:
    @classmethod
    @contextmanager
    def live(
        cls, *, reserve: Callable[[], None] | None = None, deepseek_only: bool = False
    ) -> Iterator[Self]:
        """Use the OS trust store and disable redirects for interactive requests."""
        config = LLMConfig.from_env()
        if deepseek_only and urlsplit(config.base_url).hostname != "api.deepseek.com":
            raise LLMError("Expected the DeepSeek API host.")
        with openai.OpenAI(
            api_key=config.api_key,
            base_url=config.base_url,
            timeout=config.timeout,
            max_retries=0,
            http_client=openai.DefaultHttpxClient(
                follow_redirects=False, verify=ssl.create_default_context()
            ),
        ) as sdk:
            yield cls(config, client=sdk, reserve=reserve, max_tokens=512)

    def __init__(
        self,
        config: LLMConfig | None = None,
        *,
        client: openai.OpenAI | None = None,
        reserve: Callable[[], None] | None = None,
        max_tokens: int | None = None,
    ) -> None:
        self.config = config if config is not None else LLMConfig.from_env()
        self._owns_client = client is None
        self._reserve = reserve
        self._max_tokens = max_tokens
        self.metrics: list[dict] = []
        self._client = (
            client
            if client is not None
            else openai.OpenAI(
                api_key=self.config.api_key,
                base_url=self.config.base_url,
                timeout=self.config.timeout,
                max_retries=0,
            )
        )

    def close(self) -> None:
        """Release an internally created SDK client at most once."""
        if self._owns_client:
            self._client.close()
            self._owns_client = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def chat(self, messages: Sequence[ChatCompletionMessageParam]) -> LLMResponse:
        if not messages:
            raise ValueError("At least one message is required.")
        for message in messages:
            if message.get("role") not in ("system", "user", "assistant"):
                raise ValueError("Unsupported message role.")
            content = message.get("content")
            if not isinstance(content, str) or not content.strip():
                raise ValueError("Each message must contain non-empty text.")

        return _parse_response(self._complete(messages))

    def tool_turn(self, messages: list[dict], tools: list[dict]) -> dict:
        """Request one assistant turn, preserving function calls for replay."""
        response = self._complete(messages, tools=tools)
        try:
            message = response.choices[0].message
            if not message.tool_calls:
                return {
                    "role": "assistant",
                    "content": _parse_response(response).content,
                }
            return {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.function.name,
                            "arguments": call.function.arguments,
                        },
                    }
                    for call in message.tool_calls
                ],
            }
        except (AttributeError, IndexError, TypeError):
            raise InvalidResponseError("Malformed tool completion.") from None

    def _complete(self, messages: Sequence, **options) -> ChatCompletion:
        # An injected SDK client may target a different provider.
        host = urlsplit(self.config.base_url).hostname
        sdk_host = getattr(getattr(self._client, "base_url", None), "host", None)
        if host == "api.deepseek.com" and (
            not isinstance(sdk_host, str) or sdk_host == host
        ):
            options["extra_body"] = {"thinking": {"type": "disabled"}}

        if self._max_tokens is not None:
            options["max_tokens"] = self._max_tokens
        if self._reserve:
            self._reserve()
        start = perf_counter()
        try:
            response = self._client.chat.completions.create(
                model=self.config.model,
                messages=list(messages),
                stream=False,
                **options,
            )
        except openai.AuthenticationError:
            raise AuthenticationError("LLM authentication failed.") from None
        except openai.APITimeoutError:
            raise LLMTimeoutError("LLM request timed out.") from None
        except openai.RateLimitError:
            raise RateLimitError("LLM rate limit reached.") from None
        except openai.APIConnectionError:
            raise LLMConnectionError("Could not connect to the LLM provider.") from None
        except (openai.APIResponseValidationError, ValueError):
            raise InvalidResponseError("Invalid LLM response.") from None
        except openai.OpenAIError:
            raise LLMError("LLM request failed.") from None

        choices = getattr(response, "choices", None)
        usage = getattr(response, "usage", None)
        self.metrics.append(
            {
                "model": getattr(response, "model", None),
                "elapsed_ms": round((perf_counter() - start) * 1000),
                "finish_reason": getattr(choices[0], "finish_reason", None)
                if isinstance(choices, list) and choices
                else None,
                "usage": {
                    key: getattr(usage, key, None)
                    for key in ("prompt_tokens", "completion_tokens", "total_tokens")
                }
                if usage
                else None,
            }
        )
        return response


def _parse_response(response: ChatCompletion) -> LLMResponse:
    if not getattr(response, "choices", None):
        raise InvalidResponseError("LLM response has no choices.")
    try:
        choice = response.choices[0]
        content = choice.message.content
        model = response.model
        if not isinstance(content, str) or not content.strip():
            raise InvalidResponseError("LLM response contains no text.")
        if not isinstance(model, str) or not model.strip():
            raise InvalidResponseError("LLM response has no model name.")

        usage = None
        raw = getattr(response, "usage", None)
        if raw is not None:
            counts = (raw.prompt_tokens, raw.completion_tokens, raw.total_tokens)
            if any(type(count) is not int or count < 0 for count in counts):
                raise InvalidResponseError("Invalid token usage.")
            usage = TokenUsage(*counts)
        return LLMResponse(
            content, model, usage, getattr(choice, "finish_reason", None)
        )
    except (AttributeError, IndexError, KeyError, TypeError):
        raise InvalidResponseError("Malformed LLM response.") from None
