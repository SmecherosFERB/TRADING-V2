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
