# Thesis — Upload-Ready v1.0

Thesis is a Flask-based public-company research platform that separates:

- **Business Quality Rating**
- **Opportunity Rating**
- **Would We Invest?**
- **Top Opportunities editorial watchlist**
- **How to Invest education**
- **Methodology and disclosures**

Last reviewed: July 15, 2026.

## Run locally on Windows

Open this folder in Terminal.

Run this line first:

```bash
python -m pip install -r requirements.txt
```

Then run this line:

```bash
python app.py
```

Open:

```text
http://127.0.0.1:5000
```

## Test before deployment

Install pytest:

```bash
python -m pip install pytest
```

Run the tests:

```bash
python -m pytest
```

## Deploy on Render

This package includes:

- `render.yaml`
- `Procfile`
- `gunicorn`
- `/health` health-check route
- production-safe host and port handling

Basic process:

1. Create a GitHub repository.
2. Upload all files from this folder to the repository root.
3. In Render, create a new Blueprint or Web Service from the repository.
4. Render can use `render.yaml`, or use:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app`
5. Deploy and test `/health`, company search, autocomplete, and all navigation pages.

## Important limitation

The current market-data layer uses `yfinance`, an unofficial wrapper around public Yahoo Finance data. It is acceptable for an early educational prototype, but it can fail, change, or encounter rate limits. Before promoting Thesis heavily, migrate to a licensed, production-grade market-data provider.
