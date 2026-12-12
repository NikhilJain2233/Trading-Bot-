# Trading Bot

A FastAPI and React application for loading historical market data, inspecting
stock prices, and testing constrained moving-average strategies against local
SQLite data.

## Problem

The project separates historical market-data storage from strategy evaluation.
It lets a user inspect stock prices and request an LLM-assisted strategy
without submitting paper or live orders.

## Implemented Features

- Alpaca-backed historical data ingestion
- SQLite storage for stocks and daily prices
- FastAPI stock and strategy endpoints
- React stock-detail interface
- OpenRouter-backed strategy generation
- Moving-average strategy validation
- Historical backtesting against local price bars
- Unit tests for API errors, orchestration, parsing, market-data filtering,
  and backtesting

The application does not place orders or claim real trading performance.
Backtest output excludes fees, slippage, and taxes.

## Architecture

```mermaid
flowchart LR
  React[React dashboard] --> API[FastAPI]
  API --> Market[SQLite market data]
  API --> Agent[Strategy orchestrator]
  Agent --> LLM[OpenRouter API]
  Agent --> Validator[Strategy validator]
  Agent --> Backtest[Backtest engine]
  Backtest --> Market
```

## Technology Stack

- Python and FastAPI
- SQLite
- React and Vite
- Alpaca market data
- OpenRouter
- Python unittest

## Directory Structure

```text
agents/
  llm/
  tools/
  workflows/
frontend/
  src/
tests/
createdb.py
etl.py
populate_stock.py
populate_prices.py
main.py
requirements.txt
config.example.py
.env.example
```

## Installation

Create and activate a virtual environment, then install dependencies:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Create local configuration files:

```powershell
Copy-Item .env.example .env
Copy-Item config.example.py config.py
```

To enable the strategy agent, set `OPENROUTER_API_KEY` in the project-root
`.env`. The model is configurable through `OPENROUTER_MODEL`.
Never commit `.env` or `config.py`.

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

## Environment Variables

Copy `.env.example` to `.env` and replace placeholders:

| Variable | Purpose |
| --- | --- |
| `APCA_API_KEY_ID` | Alpaca API key ID |
| `APCA_API_SECRET_KEY` | Alpaca API secret |
| `DATABASE_URL` | SQLite database path |
| `OPENROUTER_API_KEY` | OpenRouter API key for the strategy agent |
| `OPENROUTER_MODEL` | Optional OpenRouter model name |
| `OPENROUTER_TIMEOUT_SECONDS` | Optional API timeout |
| `OPENROUTER_HTTP_REFERER` | Optional attribution header |
| `OPENROUTER_APP_TITLE` | Optional attribution title |

## Testing

Run the unittest suite from the project root:

```bash
python -m unittest discover -s tests -v
```

The tests use temporary SQLite databases and mocks for external API calls.

## API

Swagger UI is available at `http://127.0.0.1:18500/docs`.

- `GET /api/stocks`
- `GET /api/stocks/{symbol}`
- `POST /api/agent/strategies`

## Known Limitations

- Backtests do not include fees, slippage, taxes, or market-impact effects.
- The agent supports daily moving-average crossover strategies only.
- Historical price collection and refresh depend on local scripts and external
  market-data credentials.
- The project does not place paper or live trades.

## Future Improvements

- Add CI execution for the existing test suite
- Add additional strategy types
- Improve API pagination and data provenance
- Add paper-trading integration only after a separate, reviewed design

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

## 🎥 Project Demo

![Trading Bot Demo](./assets/VideoProject1short-ezgif.com-video-to-gif-converter.gif)
```powershell

Invoke-RestMethod `
  -Method Post `
  -Uri http://127.0.0.1:18500/api/agent/strategies `
  -ContentType "application/json" `

  
  -Body '{"symbol":"AAPL","goal":"Build a conservative trend-following strategy"}'
```


