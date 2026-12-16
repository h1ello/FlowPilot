import json
import os
import traceback
from unittest.mock import Mock, patch

import httpx
import openai
import pytest

from flowpilot import config
from flowpilot.config import LLMConfig
from flowpilot.llm.client import LLMClient
from flowpilot.llm.exceptions import (
    AuthenticationError,
    ConfigurationError,
    InvalidResponseError,
    LLMConnectionError,
    LLMError,
    LLMTimeoutError,
    RateLimitError,
)
from flowpilot.llm.types import LLMResponse, TokenUsage

KEY = "fake-key-for-offline-tests"
MESSAGES = [
    {"role": "system", "content": "Answer briefly."},
    {"role": "assistant", "content": "Ready."},
    {"role": "user", "content": "Hello"},
]


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "_PROJECT_ROOT", tmp_path)
    (tmp_path / "pyproject.toml").touch()
    with patch.dict(os.environ, {}, clear=True):
        yield


@pytest.fixture
def completion():
    return {
        "id": "test",
        "object": "chat.completion",
        "created": 1,
        "model": "returned-model",
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": "Hello!"},
                "finish_reason": "stop",
            }
        ],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
    }


@pytest.fixture
def transport():
    handler = Mock()
    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        sdk = openai.OpenAI(
            api_key=KEY,
            base_url="https://offline.invalid",
            http_client=http,
            max_retries=0,
        )
        yield sdk, handler


def test_chat(transport, completion):
    sdk, handler = transport
    sdk.base_url = "https://api.deepseek.com/v1"
    handler.return_value = httpx.Response(200, json=completion)
    result = LLMClient(LLMConfig(KEY), client=sdk).chat(MESSAGES)
    assert result == LLMResponse(
        "Hello!", "returned-model", TokenUsage(10, 3, 13), "stop"
    )
    handler.assert_called_once()
    body = json.loads(handler.call_args.args[0].content)
    assert body == {
        "messages": MESSAGES,
        "model": "deepseek-flash",
        "stream": False,
        "thinking": {"type": "disabled"},
    }


def test_sdk_tool_round_trip(transport, completion):
    from flowpilot.agent import Tool, run_agent

    sdk, handler = transport
    final = httpx.Response(200, json=completion)
    call = {
        "id": "c1",
        "type": "function",
        "function": {"name": "lookup", "arguments": '{"query":"Hello"}'},
    }
    completion["choices"][0].update(
        message={"role": "assistant", "content": None, "tool_calls": [call]},
        finish_reason="tool_calls",
    )
    handler.side_effect = [httpx.Response(200, json=completion), final]
    tool = Tool("lookup", "Look up text", "query", str.upper)
    history = run_agent(LLMClient(LLMConfig(KEY), client=sdk), "Hello", [tool])
    body = json.loads(handler.call_args.args[0].content)
    assert body["tools"] == [tool.schema()]
    assert body["messages"][1]["tool_calls"] == [call]
    assert json.loads(body["messages"][2]["content"]) == {"result": "HELLO"}
    assert history[-1]["content"] == "Hello!"


@pytest.mark.parametrize(
    "url",
    [
        "https://api.deepseek.com.example.org/v1",
        "https://api.deepseek.com",
    ],
)
def test_other_provider_and_missing_usage(transport, completion, url):
    sdk, handler = transport
    del completion["usage"]
    handler.return_value = httpx.Response(200, json=completion)
    settings = LLMConfig(KEY, url, "custom")
    assert LLMClient(settings, client=sdk).chat(MESSAGES).usage is None
    body = json.loads(handler.call_args.args[0].content)
    assert "thinking" not in body
    assert body["model"] == "custom"


def test_dotenv_and_environment_precedence(tmp_path):
    (tmp_path / ".env").write_text(
        "LLM_API_KEY=file-key\nLLM_MODEL=local\nLLM_TIMEOUT=4.5\n"
        "LLM_BASE_URL=https://offline.invalid/v1\n",
        encoding="utf-8",
    )
    os.environ["LLM_API_KEY"] = KEY
    with patch("flowpilot.llm.client.openai.OpenAI") as factory:
        client = LLMClient()
    factory.assert_called_once_with(
        api_key=KEY, base_url="https://offline.invalid/v1", timeout=4.5, max_retries=0
    )
    assert client.config.model == "local"
    assert "LLM_MODEL" not in os.environ
    assert KEY not in repr(client.config)
    assert KEY not in repr(client)


@pytest.mark.parametrize("key", [None, "", "  "])
def test_required_key(key, tmp_path):
    if key is not None:
        (tmp_path / ".env").write_text("LLM_API_KEY=file-key", encoding="utf-8")
        os.environ["LLM_API_KEY"] = key
    with pytest.raises(ConfigurationError, match="LLM_API_KEY"):
        LLMClient()


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "-inf", "", KEY])
def test_invalid_timeout(value):
    os.environ.update(LLM_API_KEY=KEY, LLM_TIMEOUT=value)
    with pytest.raises(ConfigurationError, match="LLM_TIMEOUT") as exc:
        LLMConfig.from_env()
    assert KEY not in "".join(traceback.format_exception(exc.value))


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"role": "tool", "content": "text"}],
        [{"role": "user", "content": " "}],
    ],
)
def test_invalid_messages(messages, transport):
    sdk, handler = transport
    with pytest.raises(ValueError):
        LLMClient(LLMConfig(KEY), client=sdk).chat(messages)
    handler.assert_not_called()


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (401, AuthenticationError),
        (429, RateLimitError),
        (500, LLMError),
        (httpx.ReadTimeout(KEY), LLMTimeoutError),
        (httpx.ConnectError(KEY), LLMConnectionError),
    ],
)
def test_provider_errors_are_sanitized(transport, failure, expected):
    sdk, handler = transport
    if isinstance(failure, int):
        handler.return_value = httpx.Response(failure, json={"error": {"message": KEY}})
    else:
        handler.side_effect = failure
    with pytest.raises(expected) as exc:
        LLMClient(LLMConfig(KEY), client=sdk).chat(MESSAGES)
    handler.assert_called_once()
    assert KEY not in repr(exc.value)
    assert KEY not in "".join(traceback.format_exception(exc.value))


@pytest.mark.parametrize(
    "choices",
    [
        [],
        None,
        [{}],
        [{"message": {"content": None}}],
        [{"message": {"content": "  "}}],
    ],
)
def test_invalid_response(transport, completion, choices):
    sdk, handler = transport
    completion["choices"] = choices
    handler.return_value = httpx.Response(200, json=completion)
    with pytest.raises(InvalidResponseError):
        LLMClient(LLMConfig(KEY), client=sdk).chat(MESSAGES)


def test_incomplete_usage(transport, completion):
    sdk, handler = transport
    del completion["usage"]["total_tokens"]
    handler.return_value = httpx.Response(200, json=completion)
    with pytest.raises(InvalidResponseError):
        LLMClient(LLMConfig(KEY), client=sdk).chat(MESSAGES)


@pytest.mark.parametrize(
    "url",
    [
        f"https://example.org:{KEY}/v1",
        "https://example.org:65536/v1",
        "https://example.org:-1",
        "https://example.org:0",
        "https://example.org:",
        f"https://user:{KEY}@example.org/v1",
        "https://user@example.org",
        "https://@example.org",
        f"https://example.org/v1?token={KEY}",
        f"https://example.org/v1#{KEY}",
        "https://example.org/v1?",
        "https://example.org/v1#",
        "http://example.org/v1",
        "http://localhost.example.org",
        "http://127.0.0.2",
        "http://[::1]example.org",
        "ftp://localhost",
        "https:///v1",
    ],
)
def test_invalid_base_url_is_sanitized(url):
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL") as exc:
        LLMConfig(KEY, base_url=url)
    rendered = "".join(traceback.format_exception(exc.value))
    assert KEY not in rendered
    assert url not in rendered


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost",
        "http://localhost:8080/v1",
        "http://127.0.0.1:8000/v1",
        "http://[::1]",
        "http://[::1]:8080/v1",
        "https://example.org/v1",
        "https://example.org:65535/api/v1",
    ],
)
def test_valid_base_url_is_preserved(url):
    with patch("flowpilot.llm.client.openai.OpenAI") as factory:
        with LLMClient(LLMConfig(KEY, base_url=url)):
            assert factory.call_args.kwargs["base_url"] == url


def test_owned_client_closes_once_on_exit():
    with patch("flowpilot.llm.client.openai.OpenAI") as factory:
        client = LLMClient(LLMConfig(KEY))
        with client as active:
            assert active is client
            factory.return_value.close.assert_not_called()
        factory.return_value.close.assert_called_once_with()
        client.close()
        client.close()
        factory.return_value.close.assert_called_once_with()


def test_explicit_close_is_idempotent():
    with patch("flowpilot.llm.client.openai.OpenAI") as factory:
        client = LLMClient(LLMConfig(KEY))
        client.close()
        client.close()
        factory.return_value.close.assert_called_once_with()


def test_owned_client_closes_on_exception():
    with patch("flowpilot.llm.client.openai.OpenAI") as factory:
        with pytest.raises(ValueError, match="At least one message"):
            with LLMClient(LLMConfig(KEY)) as client:
                client.chat([])
        factory.return_value.close.assert_called_once_with()


def test_injected_client_remains_open(transport, completion):
    sdk, handler = transport
    with LLMClient(LLMConfig(KEY), client=sdk) as client:
        assert not sdk.is_closed()
    client.close()
    client.close()
    assert not sdk.is_closed()
    handler.return_value = httpx.Response(200, json=completion)
    assert LLMClient(LLMConfig(KEY), client=sdk).chat(MESSAGES).content == "Hello!"
