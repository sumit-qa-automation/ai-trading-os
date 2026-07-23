# AI Trading OS

A personal, modular **Trading Operating System** for Delta Exchange.

> **Status: Phase 1 - Scaffolding.** No exchange connection, no strategies, no AI
> logic exist yet. This phase only establishes the architecture, configuration
> system, and logging so every future phase has a solid, testable foundation.

---

## 1. Vision

AI Trading OS is being built as a **single-user, config-driven automation
framework** that will eventually:

- Trade BTC on Delta Exchange, only within a fixed daily window (6:00 PM -
  9:00 PM IST)
- Auto Buy / Auto Sell based on defined strategies (future phase)
- Enforce Auto Stop Loss and Auto Take Profit on every position
- Enforce hard risk-management limits (max risk per trade, max daily loss,
  max open positions)
- Maintain a full Trade Journal for every action taken
- Remain modular enough that new capabilities (multi-coin, AI agents, a
  dashboard, a strategy optimizer) can be added later **without rewriting
  the core**

## 2. Guiding Principles

- **Clean Architecture** - dependencies point inward; core business rules
  never depend on external frameworks or the exchange SDK.
- **SOLID** - each module has one responsibility and is open for extension,
  closed for modification.
- **Config-Driven** - nothing that might need to change (risk %, symbol,
  trading hours) is hard-coded; it lives in `.env` / `config/config.py`.
- **Fail Fast** - invalid configuration should crash at startup, not at
  8:59 PM while a position is open.
- **Auditable** - every meaningful action is logged, both to console and to
  a rotating log file.

## 3. Project Structure

```
ai-trading-os/
├── agents/          # (Future) AI/LLM-driven decision agents
├── config/          # Typed, env-driven configuration (the "control panel")
├── core/            # Core domain models & orchestration (engine, entities)
├── dashboard/        # (Future) UI/monitoring layer
├── data/            # Market data storage, journal DB, local datasets
├── exchange/        # Delta Exchange client & adapters (not implemented yet)
├── execution/       # Order execution layer (auto buy/sell/SL/TP) (future)
├── indicators/      # Technical indicators (RSI, EMA, MACD, etc.) (future)
├── logs/            # Rotating log files (gitignored, .gitkeep tracked)
├── memory/          # (Future) persistent state/context for agents
├── reports/         # Generated trade reports / journal exports
├── risk/            # Risk management rules & enforcement (future)
├── strategies/      # Trading strategies (future - NOT implemented in Phase 1)
├── tests/           # Unit & integration tests
├── utils/           # Shared utilities (logger, helpers)
├── main.py          # Application entry point
├── .env.example     # Template for required environment variables
├── .gitignore
├── requirements.txt
└── README.md
```

### Why each folder exists

| Folder | Responsibility | Phase |
|---|---|---|
| `agents/` | Houses AI/LLM-based decision-making agents (e.g. Claude/OpenAI-driven trade reasoning). Kept isolated so AI logic never directly touches execution. | Future |
| `config/` | Single source of truth for all runtime settings, loaded from environment variables and validated with Pydantic. | Phase 1 |
| `core/` | Domain-level orchestration: the "engine" that will eventually coordinate strategies, risk, and execution. No I/O or exchange-specific code lives here. | Phase 1+ |
| `dashboard/` | Future web/UI layer for monitoring positions, P&L, and system health. | Future |
| `data/` | Local persistence: market data cache, the trade journal database. | Phase 1+ |
| `exchange/` | Adapters for Delta Exchange's REST/WebSocket APIs. Isolated behind an interface so the exchange could theoretically be swapped. | Phase 2+ |
| `execution/` | Translates strategy decisions into real orders (buy/sell/stop-loss/take-profit), with all safety checks applied. | Phase 3+ |
| `indicators/` | Pure, stateless technical-analysis functions (RSI, MACD, EMA, etc.), reusable by any strategy. | Phase 3+ |
| `logs/` | Rotating, timestamped log files for auditability. Log contents are gitignored; folder presence is tracked via `.gitkeep`. | Phase 1 |
| `memory/` | Future persistent memory/context store for AI agents (e.g. past decisions, learned patterns). | Future |
| `reports/` | Generated human-readable reports (daily P&L, trade summaries) exported from the journal. | Phase 1+ |
| `risk/` | Enforces hard limits (max risk per trade, max daily loss, max open positions) independently of strategy logic - a strategy should never be able to bypass risk rules. | Phase 3+ |
| `strategies/` | Trading strategy implementations. Deliberately empty in Phase 1 per project scope. | Phase 4+ |
| `tests/` | Unit and integration tests, mirroring the package structure. | Phase 1+ |
| `utils/` | Shared, cross-cutting utilities such as the logger, that don't belong to any single domain module. | Phase 1 |

## 4. Phase 1 Deliverables (this phase)

- [x] Full project folder structure with `__init__.py` packages
- [x] `.gitignore` tuned for secrets, logs, and generated reports
- [x] `.env.example` describing every configuration variable
- [x] `requirements.txt` with only what Phase 1 actually needs
- [x] `config/config.py` - typed, validated, env-driven settings
- [x] `utils/logger.py` - centralized rotating logger (console + file)
- [x] `main.py` - entry point that boots config + logging and prints a
      startup banner
- [x] `tests/` - unit tests for config and logger

**Explicitly NOT built in Phase 1** (per project scope): trading
strategies, AI/agent code, and any live connection to the Delta
Exchange API.

## 5. Getting Started

```bash
# 1. Clone and enter the project
cd ai-trading-os

# 2. Create and activate a virtual environment
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Create your local environment file
cp .env.example .env
# (edit .env if you want non-default values - Delta keys can stay blank in Phase 1)

# 5. Run the app
python main.py

# 6. Run tests
pytest
```

Expected output from `python main.py` is a startup banner confirming the
active configuration (symbol, trading window, risk limits, log settings) -
nothing else happens in Phase 1.

## 6. Roadmap

| Phase | Focus |
|---|---|
| **Phase 1** (this phase) | Project scaffolding, config system, logging |
| **Phase 2** | Delta Exchange connectivity (read-only: auth, market data, account balance) |
| **Phase 3** | Core domain models + Risk Management module (position sizing, SL/TP calculation, daily loss circuit breaker) |
| **Phase 4** | Trade Journal (persistent storage of every signal/order/fill) |
| **Phase 5** | First strategy + execution engine (auto buy/sell/SL/TP), restricted to the 6-9 PM IST window, paper-trading mode first |
| **Phase 6+** | Live trading toggle, then future scope: AI agents, multi-coin, dashboard, strategy optimizer |

## 7. Safety Notes

This system is designed to place real orders with real money once later
phases are complete. Every phase from Phase 5 onward should be validated
in a paper-trading / sandbox mode before being pointed at a live account,
and the risk module's limits should be treated as non-negotiable circuit
breakers, not suggestions.
