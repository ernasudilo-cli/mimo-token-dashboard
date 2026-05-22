# MiMo Token Dashboard

API usage monitoring and analytics for Xiaomi MiMo v2.5 Pro. Track token consumption, estimate costs, monitor usage patterns, and set alerts.

![Python](https://img.shields.io/badge/python-3.11+-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-green)
![License](https://img.shields.io/badge/license-MIT-green)

## Features

- Real-time token usage tracking per request
- Cost estimation with MiMo API pricing models
- Daily/weekly/monthly usage analytics
- Token distribution by model and reasoning mode
- API key management with usage limits
- Alert system for threshold violations
- Hourly usage distribution charts
- Top conversations by token usage
- Request-level detail table
- Interactive charts (Chart.js)

## Architecture

```
┌──────────────┐     REST API      ┌──────────────┐
│   Frontend   │ ←───────────────→ │   FastAPI     │
│  (HTML/JS)   │   Chart.js        │   Backend     │
└──────────────┘                   └──────┬───────┘
                                          │
                                    ┌─────▼─────┐
                                    │  SQLite    │
                                    │  Database  │
                                    └───────────┘
```

## Quick Start

```bash
git clone https://github.com/ernasudilo-cli/mimo-token-dashboard.git
cd mimo-token-dashboard
pip install -r requirements.txt

# Seed with demo data (30 days, ~3000+ requests)
python seed.py

# Run
uvicorn backend.app:app --host 0.0.0.0 --port 8000 --reload
```

Open `http://localhost:8000`

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/analytics/overview` | 30-day usage summary |
| GET | `/api/analytics/daily` | Daily token usage |
| GET | `/api/analytics/models` | Usage by model |
| GET | `/api/analytics/reasoning-modes` | Usage by reasoning mode |
| GET | `/api/analytics/hourly` | Hourly distribution |
| GET | `/api/analytics/top-conversations` | Top conversations |
| GET | `/api/keys` | List API keys |
| POST | `/api/keys` | Create API key |
| DELETE | `/api/keys/{id}` | Delete API key |
| POST | `/api/requests` | Log a request |
| GET | `/api/requests` | List requests |
| GET | `/api/alerts` | List alerts |
| POST | `/api/alerts/{id}/resolve` | Resolve alert |
| GET | `/api/pricing` | Get model pricing |
| POST | `/api/estimate` | Estimate monthly cost |

## MiMo API Pricing

| Model | Input | Output | Reasoning |
|-------|-------|--------|-----------|
| MiMo v2.5 Pro | $0.60/1M | $2.40/1M | $2.40/1M |
| MiMo v2.5 Flash | $0.15/1M | $0.60/1M | $0.60/1M |
| MiMo v2.5 Reasoning | $0.80/1M | $3.20/1M | $3.20/1M |

## Project Structure

```
mimo-token-dashboard/
├── backend/
│   ├── __init__.py
│   ├── app.py          # FastAPI routes
│   ├── database.py     # SQLAlchemy models
│   └── pricing.py      # Token pricing calculator
├── frontend/
│   ├── index.html      # Dashboard HTML
│   ├── css/style.css   # Stylesheet
│   └── js/app.js       # Chart.js + client logic
├── tests/
│   └── test_dashboard.py
├── seed.py             # Demo data seeder
├── requirements.txt
├── LICENSE
└── README.md
```

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, SQLAlchemy
- **Frontend:** Vanilla HTML/CSS/JS, Chart.js
- **Database:** SQLite
- **Charts:** Chart.js 4.4

## Integration

To use with MiMo Chat or any MiMo API client, log each request:

```python
import httpx

httpx.post("http://localhost:8000/api/requests", json={
    "model": "mimo-v2.5-pro",
    "prompt_tokens": 500,
    "completion_tokens": 1500,
    "reasoning_tokens": 800,
    "latency_ms": 2300,
    "conversation_id": "chat-123",
    "reasoning_mode": "step-by-step",
})
```

## License

MIT
