"""Integration tests for MiniMax model in MindSearch.

These tests require a valid MINIMAX_API_KEY environment variable.
Skip with: pytest -m "not integration"
"""
import os
import unittest

import pytest

MINIMAX_API_KEY = os.environ.get("MINIMAX_API_KEY", "")
SKIP_REASON = "MINIMAX_API_KEY not set"


@pytest.mark.integration
@unittest.skipUnless(MINIMAX_API_KEY, SKIP_REASON)
class TestMiniMaxAPIIntegration(unittest.TestCase):
    """Integration tests that call the MiniMax API."""

    def test_minimax_gptapi_basic_chat(self):
        """Test that MiniMax GPTAPI can complete a basic chat request."""
        from copy import deepcopy

        from lagent.utils import create_object

        from mindsearch.agent import models as llm_factory

        cfg = deepcopy(llm_factory.minimax)
        llm = create_object(cfg)
        # GPTAPI.chat expects a list of message dicts
        response = llm.chat(
            [{"role": "user", "content": "Say hello in one word."}]
        )
        self.assertIsInstance(response, str)
        self.assertGreater(len(response.strip()), 0)

    def test_minimax_gptapi_streaming(self):
        """Test that MiniMax GPTAPI supports streaming responses."""
        from copy import deepcopy

        from lagent.utils import create_object

        from mindsearch.agent import models as llm_factory

        cfg = deepcopy(llm_factory.minimax)
        llm = create_object(cfg)
        chunks = []
        for chunk in llm.stream_chat(
            [{"role": "user", "content": "Count from 1 to 3."}]
        ):
            chunks.append(chunk)
        self.assertGreater(len(chunks), 0)

    def test_minimax_init_agent_resolves(self):
        """Test that init_agent can create an LLM object for minimax format."""
        from copy import deepcopy

        from lagent.utils import create_object

        from mindsearch.agent import models as llm_factory

        cfg = deepcopy(getattr(llm_factory, "minimax"))
        llm = create_object(cfg)
        self.assertIsNotNone(llm)


if __name__ == "__main__":
    unittest.main()
