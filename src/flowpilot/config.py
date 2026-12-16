"""Load LLM settings only when requested."""

import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values

from flowpilot.llm.exceptions import ConfigurationError

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _validate_base_url(value: str) -> None:
    try:
        url = urlsplit(value)
        port = url.port  # Accessing this property validates syntax and range.
    except ValueError:
        raise ConfigurationError("Invalid LLM_BASE_URL host or port.") from None

    if (
        not url.hostname
        or url.username is not None
        or port == 0
        or url.netloc.endswith(":")
        or "?" in value
        or "#" in value
        or any(char.isspace() for char in value)
    ):
        raise ConfigurationError(
            "LLM_BASE_URL requires a valid host and port without credentials, "
            "query parameters or fragments."
        )

    # Match the entire host, including brackets for the IPv6 loopback address.
    host = url.netloc.rsplit(":", 1)[0] if port is not None else url.netloc
    if url.scheme == "http" and host.lower() in {"localhost", "127.0.0.1", "[::1]"}:
        return
    if url.scheme != "https":
        raise ConfigurationError("LLM_BASE_URL requires HTTPS outside localhost.")


@dataclass(frozen=True)
class LLMConfig:
    api_key: str = field(repr=False)
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    timeout: float = 30.0

    def __post_init__(self) -> None:
        if not self.api_key.strip():
            raise ConfigurationError("LLM_API_KEY is required.")
        if not math.isfinite(self.timeout) or self.timeout <= 0:
            raise ConfigurationError("LLM_TIMEOUT must be a finite positive number.")
        if not self.model.strip():
            raise ConfigurationError("LLM_MODEL cannot be empty.")
        _validate_base_url(self.base_url)

    @classmethod
    def from_env(cls) -> "LLMConfig":
        # Never search parent directories or load an unrelated .env from site-packages.
        values = {}
        if (_PROJECT_ROOT / "pyproject.toml").is_file():
            values = dotenv_values(_PROJECT_ROOT / ".env", interpolate=False)

        def setting(name: str, default: str = "") -> str:
            return os.environ.get(name, values.get(name, default) or "").strip()

        try:
            timeout = float(setting("LLM_TIMEOUT", str(cls.timeout)))
        except ValueError:
            raise ConfigurationError(
                "LLM_TIMEOUT must be a finite positive number."
            ) from None
        return cls(
            api_key=setting("LLM_API_KEY"),
            base_url=setting("LLM_BASE_URL", cls.base_url),
            model=setting("LLM_MODEL", cls.model),
            timeout=timeout,
        )
