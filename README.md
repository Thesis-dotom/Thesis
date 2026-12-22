# Thesis 1.5.2

Thesis is a Flask site for company research. Model 3.2 calculates Quality and Opportunity separately. All rankings and screening decisions use unrounded scores. The methodology page shows the growth formula, examples and data requirements.

## Evaluations in 1.5

- The saved universe includes 128 companies. Industry-based ratings get an additional sector comparison where coverage allows. The score and rank still use the original group. A change in screen status is flagged. Four-quarter windows older than 120 days get a separate notice.
- Visitors can enter an exact scenario price and select an earnings decline. Provider rate limits pause new live requests for five minutes per web worker while dated reports remain available.

- Annual Quality still uses three aligned years. Opportunity uses four consecutive quarters when newer and complete, with the most recent cash and debt balances. The fiscal-year fallback is labeled. See `valuation.py`.
- For valuation yields only, full credit starts at the higher of twice the peer median or the peer 90th percentile. Quality ≥60 and combined ≥150 remain the unrounded thresholds. A 20% stress case and company-specific flags are separate from scoring.
- `/search?q=MSFT&refresh=1` checks a single company. The five-minute cache and 30-second timeout bound provider requests. Saved and date-pinned ranking links never overwrite their snapshot. The peer universe remains the most recent usable publication.
- `eps_data.py` checks missing annual EPS using a separate dated provider series. The identifiers are documented in [yfinance issue 3083](https://github.com/ranaroussi/yfinance/issues/3083) and [the field mapping](https://github.com/ranaroussi/yfinance/pull/3086). Test them after changing provider versions. An unavailable series can use a matched, dated archive for 90 days. A conflicting series cannot silently fall back to the archive.
- The publishing job is scheduled for 22:37 UTC Monday through Friday. Check `/data-status` for the collection ID, quote range, four-quarter coverage, verified and archived EPS counts. Research older than five days is marked historical. A schedule does not guarantee delivery.
- Inputs and outputs are provisional research data. Neither a passing test nor a screen match establishes investment performance.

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

## Weekday research

The scheduled workflow in [ThesisRailway](https://github.com/Thesis-dotom/ThesisRailway) collects the financials. The public service ships with a matching copy of the last verified snapshot, its date-pinned history and a search directory. On Render, the first research request starts a background check for newer snapshots. Checks run at most once every 15 minutes per process. The site checks the model, universe, dates, coverage and ranking against a fresh calculation before publishing the data locally. It keeps the previous snapshot on failure. Set THESIS_WEEKLY_FEED=off to use only local data. Render's local filesystem may reset at restart. The site checks for new data again on the next request.

The December 14, 2026 snapshot uses the original collection time from [the provider run](https://github.com/Thesis-dotom/ThesisRailway/actions/runs/49269142109). The provider omitted annual diluted EPS. Previously downloaded EPS was used only where the three annual statements passed the matching checks in financials.py. See /methodology#eps for details.

Scores are provisional research filters. The tests check implementation and coverage. Investment performance has not been backtested. The underlying provider can revise or omit financial data.
