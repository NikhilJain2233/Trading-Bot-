from agents.tools.registry import TOOLS
from agents.workflows.strategy_builder import build_strategy


def run_strategy_agent(symbol: str, goal: str) -> dict[str, object]:
    normalized_symbol = symbol.strip().upper()
    prices = TOOLS.fetch_daily_prices(normalized_symbol)
    if not prices:
        raise ValueError(
            f"No historical prices found for {normalized_symbol}. "
            "Load price data before running the agent."
        )

    strategy = build_strategy(normalized_symbol, goal, prices)
    backtest = TOOLS.run_backtest(prices, strategy)
    return {
        "symbol": normalized_symbol,
        "analysis_period": {
            "start_date": str(prices[0]["date"]),
            "end_date": str(prices[-1]["date"]),
            "bars": len(prices),
        },
        "strategy": strategy.model_dump(),
        "backtest": backtest,
    }
