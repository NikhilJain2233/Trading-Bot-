from math import isfinite

from agents.tools.strategy_validator import StrategyDefinition


def run_backtest(
    prices: list[dict[str, object]],
    strategy: StrategyDefinition,
) -> dict[str, object]:
    if len(prices) < strategy.slow_window + 2:
        raise ValueError(
            f"At least {strategy.slow_window + 2} price bars are required "
            "to backtest this strategy."
        )

    dates = [str(price["date"]) for price in prices]
    closes = [float(price["close"]) for price in prices]
    if any(not isfinite(close) or close <= 0 for close in closes):
        raise ValueError("Price bars must have finite, positive closing prices.")

    def sma(index: int, window: int) -> float | None:
        start = index - window + 1
        if start < 0:
            return None
        return sum(closes[start : index + 1]) / window

    capital = strategy.initial_capital
    peak_equity = capital
    max_drawdown = 0.0
    in_position = False
    entry_price = 0.0
    entry_date = ""
    trades: list[dict[str, object]] = []

    for index in range(1, len(closes)):
        if in_position:
            capital *= closes[index] / closes[index - 1]

        signal_index = index - 1
        fast_now = sma(signal_index, strategy.fast_window)
        slow_now = sma(signal_index, strategy.slow_window)
        fast_before = sma(signal_index - 1, strategy.fast_window)
        slow_before = sma(signal_index - 1, strategy.slow_window)

        crossed_up = (
            fast_before is not None
            and slow_before is not None
            and fast_now is not None
            and slow_now is not None
            and fast_before <= slow_before
            and fast_now > slow_now
        )
        crossed_down = (
            fast_before is not None
            and slow_before is not None
            and fast_now is not None
            and slow_now is not None
            and fast_before >= slow_before
            and fast_now < slow_now
        )

        if crossed_up and not in_position:
            in_position = True
            entry_price = closes[index]
            entry_date = dates[index]
        elif crossed_down and in_position:
            trade_return = closes[index] / entry_price - 1
            trades.append(
                {
                    "entry_date": entry_date,
                    "exit_date": dates[index],
                    "return_pct": round(trade_return * 100, 4),
                    "open": False,
                }
            )
            in_position = False

        peak_equity = max(peak_equity, capital)
        max_drawdown = min(max_drawdown, capital / peak_equity - 1)

    if in_position:
        trade_return = closes[-1] / entry_price - 1
        trades.append(
            {
                "entry_date": entry_date,
                "exit_date": None,
                "return_pct": round(trade_return * 100, 4),
                "open": True,
            }
        )

    winning_trades = sum(1 for trade in trades if trade["return_pct"] > 0)
    return {
        "starting_capital": strategy.initial_capital,
        "ending_equity": round(capital, 2),
        "total_return_pct": round((capital / strategy.initial_capital - 1) * 100, 4),
        "max_drawdown_pct": round(max_drawdown * 100, 4),
        "trade_count": len(trades),
        "win_rate_pct": round(winning_trades / len(trades) * 100, 2)
        if trades
        else 0.0,
        "trades": trades,
        "note": (
            "Historical backtest only; excludes fees, slippage, taxes, and "
            "execution effects. Results do not predict future performance."
        ),
    }
