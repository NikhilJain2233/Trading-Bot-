import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

import config
import main
from agents.llm.openrouter import OpenRouterError
from agents.orchestrator import run_strategy_agent
from agents.tools.backtester import run_backtest
from agents.tools.market_data import fetch_daily_prices
from agents.tools.strategy_validator import StrategyDefinition
from agents.workflows.strategy_parser import parse_strategy
from fastapi import HTTPException


class StrategyAgentTests(unittest.TestCase):
    def test_api_surfaces_openrouter_failures_as_gateway_errors(self):
        request = main.StrategyAgentRequest(symbol="AAPL", goal="trend")

        with patch(
            "main.run_strategy_agent",
            side_effect=OpenRouterError("Set OPENROUTER_API_KEY in your .env file."),
        ):
            with self.assertRaises(HTTPException) as raised:
                main.create_agent_strategy(request)

        self.assertEqual(raised.exception.status_code, 502)

    def test_orchestrator_builds_strategy_and_backtest_from_local_prices(self):
        response = json.dumps(
            {
                "name": "Short/long SMA",
                "description": "Buy on cross up, exit on cross down.",
                "fast_window": 2,
                "slow_window": 3,
                "initial_capital": 1000,
            }
        )
        closes = [5, 4, 3, 2, 3, 4, 5, 6, 7]
        first_date = date.today() - timedelta(days=len(closes) - 1)

        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "prices.db"
            with closing(sqlite3.connect(database_path)) as connection:
                connection.executescript(
                    """
                    CREATE TABLE stocks (id INTEGER PRIMARY KEY, symbol TEXT);
                    CREATE TABLE stock_price (
                        stock_id INTEGER,
                        date TEXT,
                        close REAL
                    );
                    INSERT INTO stocks (id, symbol) VALUES (1, 'AAPL');
                    """
                )
                connection.executemany(
                    "INSERT INTO stock_price (stock_id, date, close) VALUES (1, ?, ?)",
                    [
                        ((first_date + timedelta(days=index)).isoformat(), close)
                        for index, close in enumerate(closes)
                    ],
                )
                connection.commit()

            with (
                patch.object(config, "DATABASE_URL", str(database_path)),
                patch(
                    "agents.llm.openrouter.complete",
                    return_value=response,
                ),
            ):
                result = run_strategy_agent("aapl", "Use a trend strategy.")

        self.assertEqual(result["symbol"], "AAPL")
        self.assertEqual(result["analysis_period"]["bars"], len(closes))
        self.assertEqual(
            result["analysis_period"]["start_date"],
            first_date.isoformat(),
        )
        self.assertEqual(result["backtest"]["ending_equity"], 1400.0)

    def test_market_data_includes_all_recent_bars_and_excludes_older_history(self):
        today = date.today()
        recent_start = today - timedelta(days=519)

        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "prices.db"
            with closing(sqlite3.connect(database_path)) as connection:
                connection.executescript(
                    """
                    CREATE TABLE stocks (id INTEGER PRIMARY KEY, symbol TEXT);
                    CREATE TABLE stock_price (
                        stock_id INTEGER,
                        date TEXT,
                        close REAL
                    );
                    INSERT INTO stocks (id, symbol) VALUES (1, 'AAPL');
                    """
                )
                connection.executemany(
                    "INSERT INTO stock_price (stock_id, date, close) VALUES (1, ?, ?)",
                    [
                        (
                            (today - timedelta(days=6 * 365)).isoformat()
                            + "T00:00:00+00:00",
                            1,
                        ),
                        *[
                            (
                                (recent_start + timedelta(days=index)).isoformat()
                                + "T00:00:00+00:00",
                                index + 1,
                            )
                            for index in range(520)
                        ],
                    ],
                )
                connection.commit()

            with patch.object(config, "DATABASE_URL", str(database_path)):
                prices = fetch_daily_prices("aapl")

        self.assertEqual(len(prices), 520)
        self.assertEqual(
            prices[0]["date"],
            recent_start.isoformat() + "T00:00:00+00:00",
        )
        self.assertEqual(
            prices[-1]["date"],
            today.isoformat() + "T00:00:00+00:00",
        )

    def test_parser_rejects_fast_window_not_less_than_slow_window(self):
        response = (
            '{"name":"Invalid","description":"Invalid crossover",'
            '"fast_window":5,"slow_window":5,"initial_capital":1000}'
        )

        with self.assertRaisesRegex(ValueError, "invalid strategy"):
            parse_strategy(response)

    def test_backtest_executes_crossover_on_following_bar(self):
        prices = [
            {"date": str(index), "close": close}
            for index, close in enumerate([5, 4, 3, 2, 3, 4, 5, 6, 7])
        ]
        strategy = StrategyDefinition(
            name="Short/long SMA",
            description="Buy on cross up, exit on cross down.",
            fast_window=2,
            slow_window=3,
            initial_capital=1000,
        )

        result = run_backtest(prices, strategy)

        self.assertEqual(result["trade_count"], 1)
        self.assertEqual(result["ending_equity"], 1400.0)
        self.assertEqual(result["trades"][0]["entry_date"], "6")
        self.assertTrue(result["trades"][0]["open"])

    def test_backtest_rejects_insufficient_history(self):
        strategy = StrategyDefinition(
            name="Short/long SMA",
            description="Buy on cross up, exit on cross down.",
            fast_window=2,
            slow_window=3,
            initial_capital=1000,
        )

        with self.assertRaisesRegex(ValueError, "At least 5 price bars"):
            run_backtest(
                [{"date": str(index), "close": 10} for index in range(4)],
                strategy,
            )

    def test_backtest_rejects_nonfinite_closing_prices(self):
        strategy = StrategyDefinition(
            name="Short/long SMA",
            description="Buy on cross up, exit on cross down.",
            fast_window=2,
            slow_window=3,
            initial_capital=1000,
        )
        prices = [
            {"date": str(index), "close": close}
            for index, close in enumerate([10, 10, 10, 10, float("nan")])
        ]

        with self.assertRaisesRegex(ValueError, "finite, positive"):
            run_backtest(prices, strategy)


if __name__ == "__main__":
    unittest.main()
