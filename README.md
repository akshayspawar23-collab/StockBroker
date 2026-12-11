# Stock Analyzer — AI-Powered NSE/BSE Signals

**7 professional strategies · Self-learning engine · Entry/Exit optimizer · 24/7 cloud-ready**

Built with institutional-grade technical analysis. Zero reliance on predictions — every signal is grounded in real (delayed) market data.

---

## 🚀 What It Does

Stock Analyzer scans **175 NSE stocks** every market day and delivers:

✅ **BUY** signals — high-conviction setups meeting 7 strategy criteria  
✅ **WATCH** signals — developing setups to monitor  
✅ **EXIT** signals — when to close positions  
✅ **Entry zones, stop-loss, 2 targets** — complete trade plan  
✅ **Self-learning** — strategy weights adjust nightly based on past outcomes

**All signals include**:

- Risk:Reward ratio (minimum 1.5:1)
- Suggested holding period (10–45 days)
- Position size recommendation (% of portfolio)
- AI explanation of _why_ the signal was generated

---

## 📐 Strategy Engine

### 7 Institutional Strategies (Composite Scoring)

1. **CAN SLIM** (William O'Neil) — Earnings momentum + RS + volume breakout
2. **Minervini Trend Template** — Stage 2 uptrend (8 criteria)
3. **Turtle / Trend Following** — Donchian breakout + ADX filter
4. **Momentum Factor** — Multi-timeframe relative strength
5. **Volume Accumulation** — OBV + delivery % (institutional buying)
6. **Quality-Value** (Greenblatt) — High ROCE + low P/E
7. **Mean Reversion** — Oversold RSI at support (counter-trend)

Each strategy scores 0–100. **Weighted composite** determines final signal.

### Self-Learning Performance Engine

- Tracks every recommendation outcome (target hit / stop-loss / expired)
- **Never hides or deletes losing trades** — all P&L is recorded
- Nightly recalculation: strategies with higher win rate + Sharpe get more weight
- Walk-forward validation prevents overfitting

---

## 📱 Mobile App (Android)

4-screen React Native app:

1. **Today's Picks** — Best 10 setups from latest scan
2. **My Signals** — All active BUY / WATCH / EXIT recommendations
3. **Performance** — Win rate, expectancy, strategy breakdown, all trades (wins + losses)
4. **AI Intelligence** — Ask questions about stocks/market (answers use real delayed data)

**APK built**: 75MB, works offline (last-fetched data cached)

---

## 🛠️ Tech Stack

### Backend

- **FastAPI** — async REST API
- **SQLAlchemy 2.0** — ORM with async support
- **SQLite** (local) or **PostgreSQL** (Railway cloud)
- **APScheduler** — embedded cron (scans run at IST market hours)
- **yfinance** — market data (15-min delayed, free, no API key)
- **pandas / numpy / ta** — technical indicators
- **OpenAI** (optional) — AI explanations

### Frontend

- **React Native / Expo SDK 52** — cross-platform mobile
- **TypeScript** — type-safe
- **Expo Router 4** — file-based navigation
- **React Query v5** — server state management
- **Custom UI** — dark theme, offline-first

### Infrastructure

- **Railway** — $5/month hosting (PostgreSQL included)
- **EAS Build** — cloud APK compilation (no local Android SDK needed)

---

## 📂 Project Structure

```
StockBroker/
├── backend/                       # FastAPI server
│   ├── app/
│   │   ├── main.py                # App entry + scheduler
│   │   ├── core/config.py         # Settings (SQLite/Postgres auto-detect)
│   │   ├── db/
│   │   │   ├── base.py            # SQLAlchemy async engine
│   │   │   └── seed.py            # Stock universe + default weights
│   │   ├── models/stock.py        # ORM models (Recommendation, Stock, StrategyWeight, etc.)
│   │   ├── api/v1/                # REST endpoints
│   │   │   ├── recommendations.py
│   │   │   ├── scanner.py
│   │   │   ├── stocks.py
│   │   │   └── ai.py
│   │   ├── services/
│   │   │   ├── scanner.py         # Market scanner orchestrator
│   │   │   ├── signals/
│   │   │   │   ├── strategy_scorer.py     # 7 strategies + composite
│   │   │   │   └── entry_exit_engine.py   # Trade plan calculator
│   │   │   ├── performance/
│   │   │   │   ├── outcome_tracker.py     # Monitors targets/stops
│   │   │   │   └── strategy_learner.py    # Self-learning weight updater
│   │   │   └── ai_intelligence.py         # AI Q&A service
│   │   ├── ml/features/technical.py       # All indicators (RSI, MACD, ADX, OBV, etc.)
│   │   └── data_providers/yfinance_provider.py
│   ├── requirements.txt           # All dependencies
│   ├── requirements-prod.txt      # Production-only (no SQLite driver)
│   ├── Procfile                   # Railway startup command
│   ├── railway.toml               # Railway config
│   └── .env                       # Local config (not committed)
│
├── frontend/                      # React Native app
│   ├── app/
│   │   ├── (tabs)/
│   │   │   ├── index.tsx          # Today's Picks
│   │   │   ├── recommendations.tsx
│   │   │   ├── performance.tsx
│   │   │   └── intelligence.tsx
│   │   └── recommendation/[id].tsx # Detail view
│   ├── components/                # Reusable UI
│   ├── services/api.ts            # API client
│   ├── constants/theme.ts         # Dark theme
│   ├── assets/                    # Icon, splash (custom-generated)
│   ├── package.json               # Expo SDK 52, React Query v5
│   ├── app.json                   # Expo config (name: Stock Analyzer)
│   ├── eas.json                   # EAS Build config
│   └── .env                       # API URL (local or Railway)
│
├── CODE_AUDIT_REPORT.md           # Full security & code review
├── RAILWAY_DEPLOYMENT.md          # Step-by-step deployment guide
└── README.md                      # This file
```

---

## 🏁 Quick Start (Local)

### 1. Backend (Python 3.11+)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Edit .env if needed (defaults work)
uvicorn app.main:app --reload
```

Backend runs at `http://localhost:8000` — visit `/docs` for interactive API.

**First scan**:

```bash
curl -X POST http://localhost:8000/api/v1/scanner/run
```

Wait 2–3 minutes (scanning 175 stocks). Then check:

```bash
curl http://localhost:8000/api/v1/recommendations/today
```

### 2. Frontend (Node 18+)

```bash
cd frontend
npm install

# Update .env with backend URL
echo "EXPO_PUBLIC_API_URL=http://192.168.1.10:8000/api/v1" > .env

# Start Expo dev server
npx expo start
```

Scan QR code with Expo Go app on your phone.

### 3. Build APK

```bash
npx eas-cli build --profile preview --platform android
```

Download from EAS dashboard once complete.

---

## ☁️ Deploy to Railway (Production)

**Cost**: ~$5/month (always-on + PostgreSQL)

### Quick Deploy

1. Push code to GitHub
2. Go to [railway.app/new](https://railway.app/new) → **Deploy from GitHub**
3. Select `StockBroker` repo
4. Add **PostgreSQL** database (Railway sets `DATABASE_URL` automatically)
5. Set environment variables:
   - `APP_ENV=production`
   - `SECRET_KEY=<generate 32-char random string>`
   - `OPENAI_API_KEY=<optional, for AI chat>`
6. Deploy — Railway gives you a public URL: `https://stockbroker-production-xxxx.up.railway.app`

**Full guide**: See `RAILWAY_DEPLOYMENT.md`

### Update Frontend to Use Railway

```bash
cd frontend
echo "EXPO_PUBLIC_API_URL=https://your-railway-url/api/v1" > .env
npx eas-cli build --profile preview --platform android
```

Now the app works from anywhere with internet. No laptop required.

---

## 📊 How It Works

### Market Scan Flow

1. **Scheduler triggers** (8:30 AM, 9:30 AM, 3:45 PM IST on weekdays)
2. **Fetch Nifty50 benchmark** (for RS calculation)
3. **Loop through 175 stocks**:
   - Fetch 1 year of daily OHLCV from yfinance
   - Compute 40+ technical features (RSI, ADX, EMA slopes, volume ratios, etc.)
   - Fetch fundamentals (P/E, ROE, revenue growth)
   - **Score via 7 strategies** → weighted composite 0–100
   - **Entry/Exit engine** → calculate zones, stop-loss, targets
   - **Filter**: only save if score >= 50 (WATCH) or >= 65 (BUY)
4. **Store recommendations** in DB with original signal locked
5. **Return** list of new recommendation IDs

### Outcome Tracking (every 30 min during market hours)

1. Load all ACTIVE recommendations
2. For each:
   - Fetch current price
   - Check if entry zone hit
   - Check if Target 1 / Target 2 / Stop-loss hit
   - Update `max_profit_pct`, `max_drawdown_pct`
   - If closed, record `realized_pnl_pct`, `close_reason`
3. **Never modifies original signal** — outcome fields are write-once

### Self-Learning (nightly at 8 PM IST)

1. Group all closed recommendations by strategy
2. For each strategy:
   - Calculate win rate, avg P&L, Sharpe ratio
   - Use **walk-forward validation** (train on last 90 days, validate on next 30)
   - Compute new weight (0.3–2.0x) based on out-of-sample performance
3. Update `strategy_weights` table
4. Next day's scans use updated weights

---

## 🧪 Testing

```bash
cd backend
pytest -v
```

**74 tests** covering:

- Strategy scorers (all 7)
- Entry/exit engine (R:R validation, position sizing)
- Technical indicators (RSI, MACD, ADX, OBV, etc.)
- Self-learning engine (weight adjustment logic)

**Missing**: Integration tests for scanner + outcome tracker (TODO)

---

## 📋 Code Audit

Full security & robustness review completed:

✅ **7 bugs found and fixed** (see `CODE_AUDIT_REPORT.md`):

1. Duplicate seed data → startup crash
2. Stale import → ImportError risk
3. Broken RS rank calculation → momentum strategies degraded
4. Python 3.10+ asyncio deprecation
5. React Query v5 breaking change → cache failure
6. Hardcoded UI value
7. Missing DB health check

✅ **Security**: SQL injection safe, secrets in env vars, CORS configured, input validated  
✅ **Performance**: Indexed queries, async I/O, semaphore-limited concurrency  
✅ **Production**: PostgreSQL support, Railway config, graceful degradation

**Verdict**: Production-ready after fixes applied.

---

## 🧩 Key Features

### Robust Signal Quality

- **Minimum R:R 1.5:1** enforced by entry/exit engine
- **Disqualifiers**: price below 200 EMA in downtrend, RSI > 80, etc.
- **Market regime filter**: bear markets reduce composite score by 30%
- **Data freshness**: every signal labeled "15-min delayed" with timestamp

### Transparency

- **All losing trades visible** — no cherry-picking in performance stats
- **Strategy attribution** — see which strategies contributed to each signal
- **Outcome tracking** — max profit, max drawdown, realized P&L recorded
- **Disclaimers** — every screen/endpoint includes SEBI compliance notice

### Self-Learning

- **Walk-forward validation** prevents overfitting
- **Minimum 20 signals** required before weight adjustment
- **Bounded weights** (0.3–2.0x) prevent over-/under-weighting
- **Out-of-sample penalty** if validation performance << training

### Offline-First Mobile

- **Cached data** survives network loss
- **Background refresh** on app open
- **Pull-to-refresh** manual trigger
- **Error states** show helpful messages (not generic "Network Error")

---

## ⚠️ Disclaimer

**This is NOT investment advice.**

Stock Analyzer is an educational tool. All signals are for informational purposes only. Market data is delayed ~15 minutes (Yahoo Finance free tier).

Past performance does not guarantee future results. All historical win rates include losing trades — no cherry-picking.

**Consult a SEBI-registered Research Analyst before investing real money.**

The app does not execute trades. It only generates signals. You are responsible for all investment decisions and outcomes.

---

## 📄 License

MIT License — use it, modify it, deploy it. No attribution required (but appreciated).

---

## 🤝 Contributing

Pull requests welcome. Areas needing improvement:

- [ ] Integration tests for scanner + outcome tracker
- [ ] Sector rotation strategy (8th strategy)
- [ ] Nifty500 universe expansion
- [ ] BSE stock support (currently NSE-only)
- [ ] Real-time data provider (paid API, e.g., Upstox)
- [ ] iOS app (Expo works, just needs EAS build config)
- [ ] Rate limiting middleware
- [ ] Webhook alerts (Telegram / Discord)

---

## 📧 Support

**Issues**: Open a GitHub issue  
**Questions**: See `CODE_AUDIT_REPORT.md` and `RAILWAY_DEPLOYMENT.md`

Built with ❤️ by an institutional-grade quant system, now open-sourced for retail traders.

**Star the repo** if this helps you!
