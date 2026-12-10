import io
import json
import logging
import unittest
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from unittest.mock import patch

import config
import main
from agents.llm import openrouter
from agents.tools.backtester import run_backtest
from agents.tools.strategy_validator import StrategyDefinition
from agents.workflows.strategy_builder import build_strategy


TEST_API_KEY = "test-openrouter-secret"


class FakeResponse(io.BytesIO):
    def __init__(self, body, status=200):
        super().__init__(body)
        self.status = status

    def getcode(self):
        return self.status

def valid_provider_response(content, finish_reason="stop", **message_fields):
    message = {"content": content, **message_fields}
    return json.dumps(
        {"choices": [{"message": message, "finish_reason": finish_reason}]}
    ).encode("utf-8")


class OpenRouterClientTests(unittest.TestCase):
    def client_config(self, **overrides):
        values = {
            "OPENROUTER_API_KEY": TEST_API_KEY,
            "OPENROUTER_MODEL": "provider/test-model",
            "OPENROUTER_TIMEOUT_SECONDS": 12,
            "OPENROUTER_HTTP_REFERER": None,
            "OPENROUTER_APP_TITLE": None,
        }
        values.update(overrides)
        return patch.multiple(config, **values)

    def test_missing_api_key_fails_before_network_request(self):
        with (
            self.client_config(OPENROUTER_API_KEY=None),
            patch("agents.llm.openrouter.urlopen") as mock_urlopen,
        ):
            with self.assertRaisesRegex(openrouter.OpenRouterError, "OPENROUTER_API_KEY"):
                openrouter.complete("system", "user")

        mock_urlopen.assert_not_called()

    def test_sends_expected_chat_completions_request(self):
        with (
            self.client_config(OPENROUTER_TIMEOUT_SECONDS=12.5),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(valid_provider_response("generated text")),
            ) as mock_urlopen,
        ):
            result = openrouter.complete("system prompt", "user prompt")

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.full_url, openrouter.OPENROUTER_CHAT_COMPLETIONS_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(request.get_header("Authorization"), f"Bearer {TEST_API_KEY}")
        self.assertEqual(request.get_header("Content-type"), "application/json")
        self.assertEqual(
            json.loads(request.data),
            {
                "model": "provider/test-model",
                "temperature": 0.2,
                "max_tokens": 400,
                "messages": [
                    {"role": "system", "content": "system prompt"},
                    {"role": "user", "content": "user prompt"},
                ],
            },
        )
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 12.5)
        self.assertEqual(result, "generated text")

    def test_optional_attribution_headers_are_sent_when_configured(self):
        with (
            self.client_config(
                OPENROUTER_HTTP_REFERER="https://example.test",
                OPENROUTER_APP_TITLE="Trading Agent",
            ),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(valid_provider_response("ok")),
            ) as mock_urlopen,
        ):
            openrouter.complete("system", "user")

        request = mock_urlopen.call_args.args[0]
        self.assertEqual(request.get_header("Http-referer"), "https://example.test")
        self.assertEqual(request.get_header("X-title"), "Trading Agent")

    def test_provider_http_errors_are_actionable_and_sanitized(self):
        errors = [
            (
                400,
                json.dumps(
                    {"error": {"message": f"Invalid payload containing {TEST_API_KEY}"}}
                ).encode(),
                "HTTP 400",
                "Invalid payload containing",
            ),
            (
                401,
                json.dumps(
                    {"error": {"message": f"Invalid key {TEST_API_KEY}"}}
                ).encode(),
                "HTTP 401",
                "authentication",
            ),
            (
                429,
                b'{"error":{"message":"slow down"}}',
                "HTTP 429",
                "usage limit",
            ),
            (
                503,
                b'{"error":{"message":"provider unavailable"}}',
                "HTTP 503",
                "temporarily unavailable",
            ),
        ]

        for status, body, expected_status, expected_message in errors:
            with self.subTest(status=status):
                http_error = HTTPError(
                    openrouter.OPENROUTER_CHAT_COMPLETIONS_URL,
                    status,
                    "provider error",
                    {},
                    io.BytesIO(body),
                )
                with (
                    self.client_config(),
                    patch("agents.llm.openrouter.urlopen", side_effect=http_error),
                ):
                    with self.assertRaises(openrouter.OpenRouterError) as raised:
                        openrouter.complete("system", "user")

                self.assertIn(expected_status, str(raised.exception))
                self.assertIn(expected_message, str(raised.exception))
                self.assertNotIn(TEST_API_KEY, str(raised.exception))

    def test_logs_do_not_include_api_key_or_prompts(self):
        with (
            self.client_config(),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(valid_provider_response("ok")),
            ),
            self.assertLogs("agents.llm.openrouter", level=logging.INFO) as logs,
        ):
            openrouter.complete(
                "private system prompt",
                "private user prompt",
            )

        output = "\n".join(logs.output)
        self.assertNotIn(TEST_API_KEY, output)
        self.assertNotIn("private system prompt", output)
        self.assertNotIn("private user prompt", output)
        self.assertIn("model=provider/test-model", output)
        self.assertIn("status=200", output)
        self.assertIn("duration_ms=", output)

    def test_timeout_and_connection_failures_are_clear(self):
        failures = [
            (TimeoutError("timeout"), "timed out"),
            (URLError("connection refused"), "Could not connect"),
        ]
        for failure, expected in failures:
            with self.subTest(failure=type(failure).__name__):
                with (
                    self.client_config(),
                    patch("agents.llm.openrouter.urlopen", side_effect=failure),
                ):
                    with self.assertRaisesRegex(openrouter.OpenRouterError, expected):
                        openrouter.complete("system", "user")

    def test_invalid_json_and_invalid_message_shapes_are_rejected(self):
        bodies = [
            b"not-json",
            b"{}",
            b'{"choices":[]}',
            b'{"choices":[{"message":{"content":""}}]}',
            b'{"choices":[{"message":{"content":42}}]}',
        ]
        for body in bodies:
            with self.subTest(body=body):
                with (
                    self.client_config(),
                    patch(
                        "agents.llm.openrouter.urlopen",
                        return_value=FakeResponse(body),
                    ),
                ):
                    with self.assertRaises(openrouter.OpenRouterError):
                        openrouter.complete("system", "user")

    def test_reads_text_content_parts_and_reports_empty_response_metadata(self):
        with (
            self.client_config(),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(
                    valid_provider_response(
                        [{"type": "text", "text": "generated "}, {"text": "strategy"}]
                    )
                ),
            ),
        ):
            content = openrouter.complete("system", "user")
        self.assertEqual(content, "generated strategy")

        with (
            self.client_config(),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(
                    valid_provider_response(None, finish_reason="length")
                ),
            ),
        ):
            with self.assertRaisesRegex(openrouter.OpenRouterError, "output limit"):
                openrouter.complete("system", "user")

        with (
            self.client_config(),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(
                    valid_provider_response(
                        None,
                        refusal="I cannot provide personalized investment advice.",
                    )
                ),
            ),
        ):
            with self.assertRaisesRegex(openrouter.OpenRouterError, "refused"):
                openrouter.complete("system", "user")

    def test_agent_endpoint_runs_builder_parser_and_backtest_with_mocked_http(self):
        strategy_json = json.dumps(
            {
                "name": "Short/long SMA",
                "description": "Buy on cross up, exit on cross down.",
                "fast_window": 2,
                "slow_window": 3,
                "initial_capital": 1000,
            }
        )
        prices = [
            {"date": str(index), "close": close}
            for index, close in enumerate([5, 4, 3, 2, 3, 4, 5, 6, 7])
        ]
        tools = SimpleNamespace(
            fetch_daily_prices=lambda symbol: prices
            if symbol == "AAPL"
            else [],
            run_backtest=run_backtest,
        )

        with (
            self.client_config(),
            patch("agents.orchestrator.TOOLS", tools),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(valid_provider_response(strategy_json)),
            ),
        ):
            result = main.create_agent_strategy(
                main.StrategyAgentRequest(symbol="aapl", goal="Use a trend strategy.")
            )

        self.assertEqual(result["symbol"], "AAPL")
        self.assertEqual(result["strategy"]["fast_window"], 2)
        self.assertEqual(result["backtest"]["trade_count"], 1)
        self.assertEqual(result["backtest"]["ending_equity"], 1400.0)
        self.assertEqual(result["analysis_period"]["bars"], len(prices))

    def test_builder_returns_validated_strategy_from_client_string(self):
        strategy_json = json.dumps(
            {
                "name": "Test SMA",
                "description": "Test crossover.",
                "fast_window": 2,
                "slow_window": 3,
                "initial_capital": 1000,
            }
        )
        prices = [
            {"date": str(index), "close": float(index + 1)}
            for index in range(5)
        ]

        with (
            self.client_config(),
            patch(
                "agents.llm.openrouter.urlopen",
                return_value=FakeResponse(valid_provider_response(strategy_json)),
            ),
        ):
            parsed = build_strategy("AAPL", "Test strategy", prices)

        self.assertIsInstance(parsed, StrategyDefinition)
        self.assertEqual(parsed.name, "Test SMA")


if __name__ == "__main__":
    unittest.main()
