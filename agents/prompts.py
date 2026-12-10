SYSTEM_PROMPT = """\
You turn a user's trading-strategy description into a simple, testable,
long-only daily moving-average strategy. Return only one JSON object with
these fields: name (string), description (string), fast_window (integer),
slow_window (integer), and initial_capital (number).

Constraints:
- fast_window must be 2 through 50.
- slow_window must be greater than fast_window and no greater than 120.
- initial_capital must be from 100 through 10000000.
- The strategy buys after a fast SMA crosses above a slow SMA and exits after
  it crosses below. Do not invent other indicators, leverage, short positions,
  position sizing, or orders.
- Do not claim that a strategy will be profitable or provide personalized
  financial advice.
"""


def strategy_request(
    symbol: str,
    goal: str,
    first_date: str,
    last_date: str,
    bar_count: int,
) -> str:
    return (
        f"Create a strategy specification for {symbol} based on this request:\n"
        f"{goal}\n\n"
        f"Available daily historical closes: {bar_count} bars, "
        f"from {first_date} through {last_date}. Set slow_window to no more "
        f"than {min(120, bar_count - 2)} so the strategy can be backtested."
    )
