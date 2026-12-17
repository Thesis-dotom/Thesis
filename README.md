# Thesis 1.4.0

Thesis is a Flask site for company research. Model 3.1 calculates Quality and Opportunity separately. All rankings and screening decisions use unrounded scores. The methodology page shows the growth formula, examples and data requirements.

## Development

Install dependencies and start the app from the repository root.

```sh
python -m pip install -r requirements.txt pytest
python -m pytest -q
node --test tests/test_search_ui.cjs
python app.py
```

Open http://127.0.0.1:5000/. The server uses the bundled research snapshot by default.

## Render

Keep the build command `pip install -r requirements.txt` and start command `gunicorn app:app`. The application reads PORT from the environment. Check /health for the app and model versions. Check /data-status for the latest collection date, complete pairs, archived EPS count and screen matches. A stale collection gives a 503 at /data-status while dated reports remain available.

## Weekly research

The scheduled workflow in [ThesisRailway](https://github.com/Thesis-dotom/ThesisRailway) collects the financials. The public service ships with a matching copy of the last verified snapshot, its date-pinned history and a search directory. On Render, the first research request starts a background check for newer snapshots. Checks run at most once per hour per process. The site checks the model, universe, dates, coverage and ranking against a fresh calculation before publishing the data locally. It keeps the previous snapshot on failure. Set THESIS_WEEKLY_FEED=off to use only local data. Render's local filesystem may reset at restart. The site checks for new data again on the next request.

The December 14, 2026 snapshot uses the original collection time from [the provider run](https://github.com/Thesis-dotom/ThesisRailway/actions/runs/49269142109). The provider omitted annual diluted EPS. Previously downloaded EPS was used only where the three annual statements passed the matching checks in financials.py. See /methodology#eps for details.

Scores are provisional research filters. The tests check implementation and coverage. Investment performance has not been backtested. The underlying provider can revise or omit financial data.
