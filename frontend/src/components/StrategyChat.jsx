import { useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";

const greeting = {
  role: "assistant",
  content:
    "Hi! Choose a stock and describe the strategy you want to test. I’ll build it and backtest against the available daily price history from the past five years.",
};

function getErrorMessage(payload, status) {
  if (typeof payload?.detail === "string") {
    return payload.detail;
  }
  if (Array.isArray(payload?.detail)) {
    return payload.detail
      .map((item) => item.msg)
      .filter(Boolean)
      .join(" ");
  }
  return `The strategy agent request failed (${status}).`;
}

function formatCurrency(value) {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}

function AnalysisMessage({ result }) {
  const { strategy, backtest, analysis_period: analysisPeriod } = result;
  const recentTrades = backtest.trades.slice(-5).reverse();

  return (
    <div className="space-y-3">
      <p className="text-xs text-white/45">
        Analyzed {analysisPeriod.bars} daily bars from{" "}
        {analysisPeriod.start_date.slice(0, 10)} to{" "}
        {analysisPeriod.end_date.slice(0, 10)}.
      </p>
      <div className="rounded-xl border border-white/10 bg-black/25 p-3">
        <h3 className="font-semibold text-white">{strategy.name}</h3>
        <p className="mt-1 text-xs leading-5 text-white/65">
          {strategy.description}
        </p>
        <p className="mt-2 text-xs text-white/45">
          SMA {strategy.fast_window}/{strategy.slow_window} · Starting capital{" "}
          {formatCurrency(strategy.initial_capital)}
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-2">
        <div className="rounded-lg bg-white/[0.05] p-2.5">
          <dt className="text-[11px] text-white/45">Ending equity</dt>
          <dd className="mt-1 text-sm font-semibold tabular-nums">
            {formatCurrency(backtest.ending_equity)}
          </dd>
        </div>
        <div className="rounded-lg bg-white/[0.05] p-2.5">
          <dt className="text-[11px] text-white/45">Total return</dt>
          <dd className="mt-1 text-sm font-semibold tabular-nums">
            {backtest.total_return_pct}%
          </dd>
        </div>
        <div className="rounded-lg bg-white/[0.05] p-2.5">
          <dt className="text-[11px] text-white/45">Max drawdown</dt>
          <dd className="mt-1 text-sm font-semibold tabular-nums">
            {backtest.max_drawdown_pct}%
          </dd>
        </div>
        <div className="rounded-lg bg-white/[0.05] p-2.5">
          <dt className="text-[11px] text-white/45">Trades / win rate</dt>
          <dd className="mt-1 text-sm font-semibold tabular-nums">
            {backtest.trade_count} / {backtest.win_rate_pct}%
          </dd>
        </div>
      </dl>
      {recentTrades.length > 0 && (
        <div className="rounded-lg border border-white/10 px-3 py-2">
          <p className="mb-2 text-xs font-medium text-white/60">Recent trades</p>
          <ul className="space-y-1.5 text-xs text-white/50">
            {recentTrades.map((trade, index) => (
              <li
                key={`${trade.entry_date}-${index}`}
                className="flex justify-between gap-2"
              >
                <span>
                  {trade.entry_date} to {trade.exit_date ?? "Open"}
                </span>
                <span className="shrink-0 tabular-nums">
                  {trade.return_pct}%
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
      <p className="text-[11px] leading-4 text-white/40">{backtest.note}</p>
    </div>
  );
}

function StrategyChat() {
  const location = useLocation();
  const [isOpen, setIsOpen] = useState(false);
  const [stocks, setStocks] = useState([]);
  const [stocksLoading, setStocksLoading] = useState(true);
  const [stocksError, setStocksError] = useState("");
  const [symbol, setSymbol] = useState("");
  const [draft, setDraft] = useState("");
  const [messages, setMessages] = useState([greeting]);
  const [requestPending, setRequestPending] = useState(false);
  const transcriptRef = useRef(null);
  const messageInputRef = useRef(null);

  useEffect(() => {
    let cancelled = false;

    const fetchStocks = async () => {
      try {
        const response = await fetch("/api/stocks");
        if (!response.ok) {
          throw new Error(`Unable to load stocks (${response.status}).`);
        }

        const data = await response.json();
        if (!Array.isArray(data)) {
          throw new Error("The stocks response was not a list.");
        }
        if (!cancelled) {
          setStocks(data);
          setStocksError("");
        }
      } catch (error) {
        if (!cancelled) {
          setStocksError(
            error instanceof Error ? error.message : "Unable to load stocks."
          );
        }
      } finally {
        if (!cancelled) {
          setStocksLoading(false);
        }
      }
    };

    fetchStocks();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const match = location.pathname.match(/^\/stocks\/([^/]+)\/?$/);
    if (match) {
      setSymbol(decodeURIComponent(match[1]).toUpperCase());
    }
  }, [location.pathname]);

  useEffect(() => {
    if (isOpen) {
      transcriptRef.current?.scrollTo({
        top: transcriptRef.current.scrollHeight,
        behavior: "smooth",
      });
      messageInputRef.current?.focus();
    }
  }, [isOpen, messages, requestPending]);

  const submitMessage = async (event) => {
    event.preventDefault();
    const content = draft.trim();
    if (!content || !symbol || requestPending) {
      return;
    }

    setMessages((current) => [...current, { role: "user", content }]);
    setDraft("");
    setRequestPending(true);

    try {
      const response = await fetch("/api/agent/strategies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbol, goal: content }),
      });

      let payload;
      try {
        payload = await response.json();
      } catch {
        throw new Error("The strategy agent returned an invalid response.");
      }

      if (!response.ok) {
        throw new Error(getErrorMessage(payload, response.status));
      }
      if (!payload?.strategy || !payload?.backtest || !payload?.analysis_period) {
        throw new Error("The strategy agent returned an incomplete analysis.");
      }

      setMessages((current) => [
        ...current,
        { role: "assistant", result: payload },
      ]);
    } catch (error) {
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          error:
            error instanceof Error
              ? error.message
              : "Unable to run the strategy agent.",
        },
      ]);
    } finally {
      setRequestPending(false);
    }
  };

  return (
    <>
      {isOpen ? (
        <section
          id="strategy-agent-chat"
          aria-label="Strategy agent chat"
          className="fixed inset-y-0 right-0 z-50 flex h-dvh w-[min(26rem,100vw)] flex-col overflow-hidden border-l border-white/10 bg-[#1e1e1e] text-white shadow-2xl shadow-black/50"
        >
          <header className="flex items-center justify-between border-b border-white/10 bg-[#252526] px-4 py-3">
            <div>
              <h2 className="text-sm font-semibold">Chat</h2>
              <p className="mt-0.5 text-xs text-white/45">
                Strategy agent · five-year backtests
              </p>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              aria-label="Close strategy chat"
              className="rounded-lg px-2 py-1 text-lg leading-none text-white/55 hover:bg-white/10 hover:text-white focus-visible:outline-2 focus-visible:outline-white"
            >
              ×
            </button>
          </header>

          <div
            ref={transcriptRef}
            role="log"
            aria-live="polite"
            className="flex-1 space-y-4 overflow-y-auto px-4 py-5"
          >
            {messages.map((message, index) => (
              <div
                key={`${message.role}-${index}`}
                className={`flex ${
                  message.role === "user" ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[92%] rounded-2xl px-3 py-2.5 text-sm leading-5 ${
                    message.role === "user"
                      ? "rounded-br-md bg-[#264f78] text-white"
                      : "rounded-bl-md text-white/85"
                  }`}
                >
                  {message.result ? (
                    <AnalysisMessage result={message.result} />
                  ) : message.error ? (
                    <p role="alert" className="text-red-200">
                      {message.error}
                    </p>
                  ) : (
                    message.content
                  )}
                </div>
              </div>
            ))}
            {requestPending && (
              <div role="status" className="text-xs text-white/45">
                Analyzing the five-year price history...
              </div>
            )}
          </div>

          <form
            onSubmit={submitMessage}
            className="space-y-2 border-t border-white/10 bg-[#252526] p-3"
          >
            <label htmlFor="agent-stock" className="sr-only">
              Choose a stock
            </label>
            <select
              id="agent-stock"
              required
              value={symbol}
              onChange={(event) => setSymbol(event.target.value)}
              disabled={stocksLoading || stocks.length === 0}
              className="w-full rounded-lg border border-white/10 bg-[#3c3c3c] px-3 py-2 text-sm text-white outline-none focus:border-white/35 disabled:opacity-50"
            >
              <option value="">
                {stocksLoading ? "Loading stocks..." : "Choose a stock"}
              </option>
              {stocks.map((stock) => (
                <option key={stock.symbol} value={stock.symbol}>
                  {stock.symbol}
                </option>
              ))}
            </select>
            {stocksError && (
              <p role="alert" className="text-xs text-red-200">
                {stocksError}
              </p>
            )}
            <label htmlFor="agent-message" className="sr-only">
              Describe the strategy to test
            </label>
            <textarea
              ref={messageInputRef}
              id="agent-message"
              required
              maxLength={1000}
              rows={2}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              placeholder="What strategy would you like to test?"
              className="w-full resize-none rounded-lg border border-white/10 bg-[#3c3c3c] px-3 py-2 text-sm text-white outline-none placeholder:text-white/45 focus:border-white/35"
            />
            <div className="flex items-center justify-between gap-3">
              <p className="text-[10px] leading-4 text-white/35">
                SMA strategies only. No trades are placed.
              </p>
              <button
                type="submit"
                disabled={!symbol || !draft.trim() || requestPending}
                className="shrink-0 rounded-full bg-white px-4 py-2 text-xs font-semibold text-black transition-colors hover:bg-white/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white disabled:cursor-not-allowed disabled:opacity-45"
              >
                {requestPending ? "Working..." : "Send"}
              </button>
            </div>
          </form>
        </section>
      ) : (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          aria-expanded={false}
          aria-controls="strategy-agent-chat"
          className="fixed bottom-4 right-4 z-50 flex h-14 items-center gap-2 rounded-full border border-white/15 bg-white px-5 text-sm font-semibold text-black shadow-xl shadow-black/40 transition-transform hover:scale-[1.02] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
        >
          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            className="h-5 w-5"
          >
            <path
              d="M5 18.5 3.5 21l4.3-1.2A9 9 0 1 0 5 18.5Z"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              d="M8 10h8M8 14h5"
              stroke="currentColor"
              strokeWidth="1.7"
              strokeLinecap="round"
            />
          </svg>
          Chat with agent
        </button>
      )}
    </>
  );
}

export default StrategyChat;
