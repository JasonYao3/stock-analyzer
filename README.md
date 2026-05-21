# Stock Analyzer — Multi-Agent AI Analysis Platform

A full-stack stock analysis application powered by an 11-agent AI pipeline that delivers institutional-grade research reports. Each ticker goes through fundamental analysis, news sentiment, social media scanning, macro indicators, technical charting, red-team critique, and thesis judging — all orchestrated in a 5-phase pipeline.

## Architecture

```
Frontend (React 19 + Vite + TypeScript + Tailwind v4)
    │
    ▼
FastAPI Backend
    │
    ├── Phase 1: Data Collection (Fundamentals, News, Social, Market agents)
    ├── Phase 2: Research Synthesis
    ├── Phase 3: Thesis Generation + Red Team Critique
    ├── Phase 4: Thesis Judging + Debate
    └── Phase 5: Final Summary + Trade Plan
    │
    ▼
SQLite (analysis storage) + yfinance (market data) + LLM (via LiteLLM)
```

## Features

- **11 Specialized AI Agents** — each handles a distinct analytical domain (fundamentals, news, social sentiment, macro, technicals, research, red-team, thesis judge, debate, summary, trade plan)
- **5-Phase Orchestrator** — serial pipeline that builds context progressively for deeper analysis
- **Interactive Dashboard** — real-time price charts (TradingView lightweight-charts), analyst ratings, financial metrics
- **Risk Analysis** — dedicated risk breakdown with severity scoring and mitigation strategies
- **Macro Indicators** — FRED economic data with 7-day cache
- **Portfolio View** — IBKR CSV import support for tracking positions
- **Responsive UI** — lazy-loaded routes, 85 kB gzip initial bundle

## Tech Stack

| Layer        | Technologies                                                                |
| ------------ | --------------------------------------------------------------------------- |
| Frontend     | React 19, TypeScript, Vite 8, Tailwind CSS v4, Recharts, lightweight-charts |
| Backend      | Python, FastAPI, SQLite (aiosqlite), LiteLLM                                |
| LLM          | OpenRouter / Ollama (configurable via LiteLLM)                              |
| Data Sources | yfinance, Alpha Vantage, FRED, Reddit API                                   |

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js 20+
- An LLM provider (OpenRouter API key or local Ollama instance)

### Backend Setup

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your API keys and LLM provider settings

# Start the server
uvicorn app.main:app --reload --port 8000
```

### Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The frontend runs on `http://localhost:5173` and proxies API calls to the backend on port 8000.

### Environment Variables

See `backend/.env.example` for all configurable options:

- **LLM_PROVIDER** — `openrouter` or `ollama`
- **LLM_MODEL** — model identifier (e.g., `google/gemini-2.5-flash`)
- **ALPHA_VANTAGE_KEY** — free tier available at alphavantage.co
- **FRED_API_KEY** — free at fred.stlouisfed.org
- **REDDIT_CLIENT_ID / SECRET** — for social sentiment (create a "script" app at reddit.com/prefs/apps)

## Usage

1. Enter a ticker symbol on the home page
2. Click **Analyze** to kick off the multi-agent pipeline
3. View the full report across tabs: Summary, Fundamentals, Risk, News, Social, Macro, Trade Plan
4. Historical analyses are saved and accessible from the dashboard

## Project Structure

```
stock-analyzer/
├── backend/
│   ├── app/
│   │   ├── agents/          # 11 specialized AI agents
│   │   ├── data_sources/    # yfinance, Alpha Vantage, FRED, Reddit
│   │   ├── llm/             # LiteLLM integration
│   │   ├── models/          # Pydantic schemas
│   │   ├── routes/          # FastAPI endpoints
│   │   ├── orchestrator.py  # 5-phase pipeline coordinator
│   │   └── config.py        # Environment/settings
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/      # Reusable UI components
│   │   ├── pages/           # Route-level pages
│   │   └── App.tsx
│   ├── package.json
│   └── vite.config.ts
└── README.md
```

## License

MIT
