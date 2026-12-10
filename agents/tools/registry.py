from dataclasses import dataclass
from typing import Callable

from agents.tools.backtester import run_backtest
from agents.tools.market_data import fetch_daily_prices
from agents.tools.strategy_validator import StrategyDefinition


@dataclass(frozen=True)
class AgentToolRegistry:
    fetch_daily_prices: Callable[[str], list[dict[str, object]]]
    run_backtest: Callable[
        [list[dict[str, object]], StrategyDefinition],
        dict[str, object],
    ]


TOOLS = AgentToolRegistry(
    fetch_daily_prices=fetch_daily_prices,
    run_backtest=run_backtest,
)
