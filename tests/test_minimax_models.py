"""Unit tests for MiniMax model configuration in MindSearch."""
import os
import unittest
from unittest.mock import patch


class TestMiniMaxModelConfig(unittest.TestCase):
    """Test MiniMax model preset configuration."""

    def test_minimax_preset_exists(self):
        """Test that the minimax preset is defined in models module."""
        from mindsearch.agent import models as llm_factory

        self.assertTrue(
            hasattr(llm_factory, "minimax"),
            "minimax preset should be defined in models.py",
        )

    def test_minimax_preset_is_dict(self):
        """Test that the minimax preset is a dictionary."""
        from mindsearch.agent import models as llm_factory

        self.assertIsInstance(llm_factory.minimax, dict)

    def test_minimax_uses_minimaxapi_type(self):
        """Test that MiniMax preset uses the MiniMaxAPI subclass."""
        from mindsearch.agent import models as llm_factory
        from lagent.llms import GPTAPI

        self.assertTrue(
            issubclass(llm_factory.minimax["type"], GPTAPI),
            "MiniMaxAPI should be a subclass of GPTAPI",
        )
        self.assertEqual(llm_factory.minimax["type"].__name__, "MiniMaxAPI")

    def test_minimax_api_base(self):
        """Test that MiniMax preset uses the correct API endpoint."""
        from mindsearch.agent import models as llm_factory

        self.assertEqual(
            llm_factory.minimax["api_base"],
            "https://api.minimax.io/v1/chat/completions",
        )

    def test_minimax_default_model(self):
        """Test that MiniMax preset defaults to MiniMax-M1."""
        with patch.dict(os.environ, {}, clear=False):
            # Remove MINIMAX_MODEL if set
            env = os.environ.copy()
            env.pop("MINIMAX_MODEL", None)
            with patch.dict(os.environ, env, clear=True):
                # Re-import to pick up the env
                import importlib
                from mindsearch.agent import models

                importlib.reload(models)
                self.assertEqual(models.minimax["model_type"], "MiniMax-M1")

    def test_minimax_custom_model_via_env(self):
        """Test that MINIMAX_MODEL env var overrides the default model."""
        with patch.dict(os.environ, {"MINIMAX_MODEL": "MiniMax-M1-highspeed"}):
            import importlib
            from mindsearch.agent import models

            importlib.reload(models)
            self.assertEqual(
                models.minimax["model_type"], "MiniMax-M1-highspeed"
            )

    def test_minimax_api_key_from_env(self):
        """Test that MINIMAX_API_KEY env var is used for authentication."""
        test_key = "test-minimax-key-12345"
        with patch.dict(os.environ, {"MINIMAX_API_KEY": test_key}):
            import importlib
            from mindsearch.agent import models

            importlib.reload(models)
            self.assertEqual(models.minimax["key"], test_key)

    def test_minimax_meta_template(self):
        """Test that MiniMax preset has proper role mapping."""
        from mindsearch.agent import models as llm_factory

        meta = llm_factory.minimax["meta_template"]
        self.assertIsInstance(meta, list)
        roles = {item["role"] for item in meta}
        self.assertIn("system", roles)
        self.assertIn("user", roles)
        self.assertIn("assistant", roles)
        self.assertIn("environment", roles)

    def test_minimax_temperature_within_range(self):
        """Test that MiniMax temperature is within valid range (0, 1]."""
        from mindsearch.agent import models as llm_factory

        temp = llm_factory.minimax["temperature"]
        self.assertGreater(temp, 0)
        self.assertLessEqual(temp, 1)

    def test_minimax_has_max_new_tokens(self):
        """Test that MiniMax preset specifies max_new_tokens."""
        from mindsearch.agent import models as llm_factory

        self.assertIn("max_new_tokens", llm_factory.minimax)
        self.assertGreater(llm_factory.minimax["max_new_tokens"], 0)

    def test_minimax_no_unsupported_params(self):
        """Test that MiniMax preset does not include unsupported parameters."""
        from mindsearch.agent import models as llm_factory

        # MiniMax API doesn't support repetition_penalty or stop_words
        # in the same way as local InternLM models
        self.assertNotIn("repetition_penalty", llm_factory.minimax)
        self.assertNotIn("stop_words", llm_factory.minimax)


class TestMiniMaxInitAgent(unittest.TestCase):
    """Test that MiniMax can be used with the agent initialization flow."""

    def test_init_agent_accepts_minimax_format(self):
        """Test that init_agent can resolve the minimax model_format."""
        from mindsearch.agent import models as llm_factory

        # Verify getattr works as used in __init__.py
        cfg = getattr(llm_factory, "minimax", None)
        self.assertIsNotNone(cfg, "minimax should be resolvable via getattr")
        self.assertIn("type", cfg)
        self.assertIn("model_type", cfg)
        self.assertIn("key", cfg)
        self.assertIn("api_base", cfg)

    def test_all_model_presets_have_required_fields(self):
        """Test that all GPTAPI-based presets (including minimax) have required fields."""
        from mindsearch.agent import models as llm_factory
        from lagent.llms import GPTAPI

        gptapi_presets = ["gpt4", "qwen", "internlm_silicon", "minimax"]
        for name in gptapi_presets:
            cfg = getattr(llm_factory, name, None)
            if cfg is None:
                continue
            self.assertTrue(
                issubclass(cfg["type"], GPTAPI),
                f"{name} should use GPTAPI or a subclass",
            )
            self.assertIn("model_type", cfg, f"{name} missing model_type")
            self.assertIn("key", cfg, f"{name} missing key")
            self.assertIn("api_base", cfg, f"{name} missing api_base")

    def test_minimaxapi_generate_request_data(self):
        """Test that MiniMaxAPI generates correct request data."""
        from mindsearch.agent.models import MiniMaxAPI

        api = MiniMaxAPI.__new__(MiniMaxAPI)
        messages = [{"role": "user", "content": "hello"}]
        gen_params = {"max_new_tokens": 100, "temperature": 0.5}
        header, data = api.generate_request_data(
            "MiniMax-M1", messages, gen_params
        )
        self.assertEqual(header["content-type"], "application/json")
        self.assertEqual(data["model"], "MiniMax-M1")
        self.assertEqual(data["messages"], messages)
        self.assertEqual(data["max_tokens"], 100)
        self.assertNotIn("max_new_tokens", data)

    def test_minimaxapi_strips_unsupported_params(self):
        """Test that MiniMaxAPI removes unsupported parameters."""
        from mindsearch.agent.models import MiniMaxAPI

        api = MiniMaxAPI.__new__(MiniMaxAPI)
        gen_params = {
            "max_new_tokens": 100,
            "repetition_penalty": 1.02,
            "skip_special_tokens": True,
            "session_id": 123,
        }
        _, data = api.generate_request_data(
            "MiniMax-M1", [{"role": "user", "content": "hi"}], gen_params
        )
        self.assertNotIn("repetition_penalty", data)
        self.assertNotIn("skip_special_tokens", data)
        self.assertNotIn("session_id", data)


class TestEnvExample(unittest.TestCase):
    """Test that .env.example includes MiniMax configuration."""

    def test_env_example_has_minimax_keys(self):
        """Test that .env.example contains MINIMAX_API_KEY and MINIMAX_MODEL."""
        env_path = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), ".env.example"
        )
        with open(env_path) as f:
            content = f.read()
        self.assertIn("MINIMAX_API_KEY", content)
        self.assertIn("MINIMAX_MODEL", content)


if __name__ == "__main__":
    unittest.main()
