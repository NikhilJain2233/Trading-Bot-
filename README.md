# Trading Bot

## Setup

Create and activate a virtual environment, then install the project dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create local configuration files and add your Alpaca API credentials to `.env`:

```powershell
Copy-Item .env.example .env
Copy-Item config.example.py config.py
```

To enable the strategy agent, set `OPENROUTER_API_KEY` in the project-root
`.env`. The model is configurable with `OPENROUTER_MODEL` (defaults to
`openrouter/auto`); `OPENROUTER_TIMEOUT_SECONDS` defaults to 30. Optional
`OPENROUTER_HTTP_REFERER` and `OPENROUTER_APP_TITLE` values configure OpenRouter
attribution headers. Load historical prices into SQLite before requesting a
strategy.

Install and build the React frontend (requires Node.js and npm):

```powershell
Set-Location frontend
npm install
npm run build
Set-Location ..
```

Initialize the SQLite database, load stocks and five years of daily prices, and
start the dashboard:

```powershell
python createdb.py
python populate_stock.py
python populate_prices.py
python -m uvicorn main:app --reload --host 127.0.0.1 --port 18500
```

Open [http://127.0.0.1:18500/stocks](http://127.0.0.1:18500/stocks) in your browser.
For frontend development, run `npm run dev` from `frontend` while the FastAPI
server is running; Vite proxies API requests to port 18500. The local database,
`.env`, `config.py`, virtual environment, and frontend build output are
intentionally excluded from version control.

## Strategy agent

The strategy-only agent accepts a stock symbol and a plain-language strategy
goal, asks OpenRouter for a constrained daily moving-average strategy, checks
the result, and backtests it against locally stored prices. It never submits
paper or live orders. Backtest output excludes fees, slippage, taxes, and
execution effects; it is historical analysis, not a prediction.

On a stock detail page, use the **Chat with agent** button on the right.
Describe a strategy in plain language; the agent reports
the analyzed date range, generated strategy, and historical backtest results.
The agent currently supports daily moving-average crossover strategies only.
Keep historical prices refreshed with `python populate_prices.py` and set
`OPENROUTER_API_KEY` in `.env`. The agent never places trades.

Use the API through Swagger at [http://127.0.0.1:18500/docs](http://127.0.0.1:18500/docs)
or send a request:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:18500/api/agent/strategies `
  -ContentType "application/json" `
  -Body '{"symbol":"AAPL","goal":"Build a conservative trend-following strategy"}'
```
