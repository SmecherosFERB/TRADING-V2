import responses

from app.providers import http


@responses.activate
def test_retry_after_is_honoured_and_capped(monkeypatch):
    slept = []
    monkeypatch.setattr(http.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setattr(http.random, "uniform", lambda a, b: 1.0)
    responses.add(responses.GET, "https://x.test/a", status=429, headers={"Retry-After": "4"})
    responses.add(responses.GET, "https://x.test/a", status=429, headers={"Retry-After": "120"})
    responses.add(responses.GET, "https://x.test/a", body="ok")
    assert http.get("https://x.test/a").text == "ok"
    assert slept == [4.0, http.MAX_RETRY_AFTER]


@responses.activate
def test_bad_or_date_retry_after_falls_back_to_backoff(monkeypatch):
    slept = []
    monkeypatch.setattr(http.time, "sleep", lambda s: slept.append(s))
    monkeypatch.setattr(http.random, "uniform", lambda a, b: 1.0)
    responses.add(responses.GET, "https://x.test/b", status=503, headers={"Retry-After": "-1"})
    responses.add(responses.GET, "https://x.test/b", status=503, headers={"Retry-After": "nan"})
    responses.add(responses.GET, "https://x.test/b", body="ok")
    assert http.get("https://x.test/b").text == "ok"
    assert slept == [http.BACKOFF[0], http.BACKOFF[1]]
