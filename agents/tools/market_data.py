import sqlite3
from contextlib import closing

import config

HISTORY_YEARS = 5
MAX_DAILY_BARS = 2000


def fetch_daily_prices(
    symbol: str,
    limit: int = MAX_DAILY_BARS,
) -> list[dict[str, object]]:
    normalized_symbol = symbol.strip().upper()
    with closing(sqlite3.connect(config.DATABASE_URL)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT price.date, price.close
            FROM stock_price AS price
            JOIN stocks AS stock ON stock.id = price.stock_id
            WHERE stock.symbol = ?
                AND date(price.date) >= date('now', ?)
            ORDER BY price.date DESC
            LIMIT ?
            """,
            (normalized_symbol, f"-{HISTORY_YEARS} years", limit),
        ).fetchall()

    return [
        {"date": row["date"], "close": float(row["close"])}
        for row in reversed(rows)
    ]
