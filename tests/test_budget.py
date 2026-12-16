from unittest.mock import Mock

import pytest

from flowpilot.config import LLMConfig
from flowpilot.llm.client import LLMClient
from flowpilot.llm.exceptions import LLMError


def test_budget_precedes_sdk():
    sdk = Mock()
    reserve = Mock(side_effect=LLMError("exhausted"))
    client = LLMClient(LLMConfig("test"), client=sdk, reserve=reserve, max_tokens=512)
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "hello"}])
    sdk.chat.completions.create.assert_not_called()
