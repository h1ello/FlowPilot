"""Public errors with safe, provider-independent messages."""


class LLMError(Exception):
    """Base error for LLM operations."""


class ConfigurationError(LLMError):
    """Missing or invalid LLM settings."""


class AuthenticationError(LLMError):
    """The provider rejected the credentials."""


class LLMTimeoutError(LLMError):
    """The provider request timed out."""


class RateLimitError(LLMError):
    """The provider rate limit was reached."""


class LLMConnectionError(LLMError):
    """The provider could not be reached."""


class InvalidResponseError(LLMError):
    """The provider did not return a valid text completion."""
