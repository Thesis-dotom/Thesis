from copy import deepcopy
from datetime import timedelta
import json
import pytest
from refresh_recommendations import prepare_snapshot
from scoring import utcnow
from test_refresh import report
import weekly_feed as feed


def pair():
    now = utcnow()
    reports = {f"T{i}": report(f"T{i}") for i in range(12)}
    # The source statements and prices must exist before each publication.
    for r in reports.values():
        r["annual_period_end"] = (now - timedelta(days=60)).isoformat()
        r["market_data_as_of"] = (now - timedelta(hours=12)).isoformat()
    current = prepare_snapshot(deepcopy(reports), list(reports), now=now - timedelta(hours=10))
    update = prepare_snapshot(reports, list(reports), current, now=now)
    return current, update, now


def test_saved_and_pinned_reports_are_identical(tmp_path):
    current, update, now = pair()
    assert feed.accept_update(update, current, tmp_path, now)
    latest = (tmp_path / 'recommendations.json').read_bytes()
    assert latest == (tmp_path / 'history' / (update["id"] + ".json")).read_bytes()
    assert json.loads(latest)["generated_at"] == update["generated_at"]


@pytest.mark.parametrize("field", ["id", "model_version", "universe", "complete_count", "generated_at",
                                   "rankings", "reports", "source"])
def test_bad_update_preserves_files(tmp_path, field):
    current, update, now = pair()
    path = tmp_path / 'recommendations.json'
    path.write_text("original")
    if field == 'rankings':
        update[field].reverse()
    elif field == 'reports':
        update[field] = []
    elif field == 'source':
        update['reports']['T0']['eps_source_at'] = (now - timedelta(days=95)).isoformat()
    else:
        update[field] = "invalid"
    assert not feed.accept_update(update, current, tmp_path, now)
    assert path.read_text() == "original"


def test_old_and_future_data_cannot_replace_a_good_snapshot(tmp_path):
    current, update, now = pair()
    assert not feed.accept_update(current, update, tmp_path, now)
    assert not feed.accept_update(update, current, tmp_path, now - timedelta(hours=1))
    assert not feed.accept_update(update, current, tmp_path, now + timedelta(days=9))


def test_failed_connection_keeps_saved_data(tmp_path, monkeypatch):
    path = tmp_path / 'recommendations.json'
    path.write_text("original")
    def offline():
        raise OSError("unavailable")
    monkeypatch.setattr(feed, "_download", offline)
    feed._refresh({}, tmp_path)
    assert path.read_text() == "original"


def test_tampered_points_cannot_pass_an_unchanged_ranking(tmp_path):
    current, update, now = pair()
    update["rankings"][0]["combined"] += 1
    assert not feed.accept_update(update, current, tmp_path, now)
    assert not (tmp_path / 'recommendations.json').exists()


def test_stale_prices_make_a_recently_generated_list_historical(tmp_path, monkeypatch):
    import recommendations as rec
    current, update, now = pair()
    update["oldest_quote"] = (now - timedelta(days=6)).isoformat()
    assert rec.is_stale(update)
    assert not feed.accept_update(update, current, tmp_path, now)
