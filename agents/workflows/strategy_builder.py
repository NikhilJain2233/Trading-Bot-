from agents.llm import openrouter
from agents.prompts import SYSTEM_PROMPT, strategy_request
from agents.tools.strategy_validator import StrategyDefinition
from agents.workflows.strategy_parser import parse_strategy


def build_strategy(
    symbol: str,
    goal: str,
    prices: list[dict[str, object]],
) -> StrategyDefinition:
    if len(prices) < 5:
        raise ValueError("At least five historical price bars are required.")

    content = openrouter.complete(
        SYSTEM_PROMPT,
        strategy_request(
            symbol=symbol,
            goal=goal,
            first_date=str(prices[0]["date"]),
            last_date=str(prices[-1]["date"]),
            bar_count=len(prices),
        ),
    )
    strategy = parse_strategy(content)
    if len(prices) < strategy.slow_window + 2:
        raise ValueError(
            f"The strategy needs at least {strategy.slow_window + 2} price bars; "
            f"only {len(prices)} are available."
        )
    return strategy
