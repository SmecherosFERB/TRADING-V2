"""The optional password: off by default; when on, nothing but the login page answers without it."""
import re

import pytest
from fastapi.testclient import TestClient

from app import access, backup, db
from app.api import create_app
from app.scheduler import Runner

WORD = "correct horse"


@pytest.fixture
def site(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<title>the app</title>")
    (static / "assets" / "a.js").write_text("x")

    def client(**kw):
        return TestClient(create_app(tmp_path / "data", start_scheduler=False, runner=Runner(lambda m: None), static_dir=static), **kw)
    return client, tmp_path / "data"


def _login(c, word=WORD, to="/"):
    return c.post(f"/api/access/login?to={to}", content=f"password={word.replace(' ', '+')}",
                  headers={"content-type": "application/x-www-form-urlencoded"}, follow_redirects=False)


def test_without_a_password_everything_is_as_before(site):
    c = site[0]()
    assert c.get("/api/settings").status_code == 200 and "the app" in c.get("/").text
    assert c.get("/api/access").json() == {"password": False}


def test_with_a_password_only_the_login_page_answers(site):
    make, _ = site
    c = make()
    assert c.post("/api/access/password", json={"new": WORD}).status_code == 200
    assert c.get("/api/settings").status_code == 200                          # whoever set it stays in
    for other in (TestClient(c.app), make()):                                 # another device, and after a restart
        for path in ("/api/settings", "/api/admin/backups", "/api/pro/bots", "/api/access", "/openapi.json", "/api/nothing"):
            r = other.get(path)
            assert r.status_code == 401 and "capital" not in r.text, path
        assert other.put("/api/settings", json={"capital": 1}).status_code == 401
        for path in ("/", "/positions", "/crypto-pro/index.html", "/docs"):
            page = other.get(path)
            assert page.status_code == 401 and 'type="password"' in page.text and "the app" not in page.text
        assert other.get("/api/health").status_code == 200 and other.get("/assets/a.js").status_code == 200
        assert _login(other, "wrong").status_code == 401
        r = _login(other, to="/positions")
        assert r.status_code == 303 and r.headers["location"] == "/positions"
        assert "HttpOnly" in r.headers["set-cookie"] and "samesite=lax" in r.headers["set-cookie"].lower()
        assert other.get("/api/settings").status_code == 200


def test_only_pages_of_this_app_are_opened_after_the_login(site):
    c = site[0]()
    c.post("/api/access/password", json={"new": WORD})
    for bad in ("https://evil.example", "//evil.example", "/\\evil.example", "javascript:alert(1)"):
        assert _login(c, to=bad).headers["location"] == "/"
    page = TestClient(c.app).get('/"><script>alert(1)</script>').text
    assert "<script>alert" not in page


def test_changing_or_removing_it_needs_the_old_one_and_ends_the_other_logins(site):
    c = site[0]()
    c.post("/api/access/password", json={"new": WORD})
    other = TestClient(c.app)
    _login(other)
    assert c.post("/api/access/password", json={"new": "short"}).status_code == 422
    assert c.post("/api/access/password", json={"new": "another one"}).status_code == 403
    assert c.post("/api/access/password", json={"new": "another one", "current": WORD}).status_code == 200
    assert other.get("/api/settings").status_code == 401 and c.get("/api/settings").status_code == 200
    assert c.post("/api/access/password", json={"new": "", "current": "another one"}).status_code == 200
    assert TestClient(c.app).get("/api/settings").status_code == 200


def test_guessing_is_slowed_down(site, monkeypatch):
    c = site[0]()
    c.post("/api/access/password", json={"new": WORD})
    other = TestClient(c.app)
    clock = [1000.0]
    monkeypatch.setattr(access, "_clock", lambda: clock[0])
    assert [_login(other, "x").status_code for _ in range(access.TRIES + 1)] == [401] * access.TRIES + [429]
    assert _login(other).status_code == 429
    clock[0] += access.WAIT + 1
    assert _login(other).status_code == 303


def test_a_forged_or_old_cookie_is_refused(site, monkeypatch):
    c = site[0]()
    c.post("/api/access/password", json={"new": WORD})
    good = c.cookies.get(access.COOKIE)
    end, mark = good.split(".")
    for bad in (f"{int(end) + 1}.{mark}", f"{end}.{'0' * len(mark)}", "x", "", ".", f"{end}."):
        assert TestClient(c.app, cookies={access.COOKIE: bad}).get("/api/settings").status_code == 401
    monkeypatch.setattr(access.time, "time", lambda: int(end) + 1)
    assert TestClient(c.app, cookies={access.COOKIE: good}).get("/api/settings").status_code == 401


def test_the_brain_gets_in_with_its_own_key_but_only_to_crypto_pro(site):
    make, data = site
    c = make()
    c.post("/api/access/password", json={"new": WORD})
    token = (data / "brain" / "token").read_text()
    brain = TestClient(c.app, cookies={access.COOKIE: token})
    assert brain.get("/api/pro/bots").status_code == 200 and brain.get("/api/pro/enabled").status_code == 200
    assert "the app" in brain.get("/crypto-pro/index.html").text or brain.get("/crypto-pro/index.html").status_code == 200
    assert brain.get("/api/settings").status_code == 401 and brain.get("/api/admin/backups").status_code == 401
    assert brain.get("/crypto-pro/../api/settings").status_code == 401 and brain.get("/api/pro/%2e%2e/settings").status_code != 200
    c.post("/api/access/password", json={"new": "", "current": WORD})
    assert not (data / "brain" / "token").exists()


def test_a_backup_holds_neither_the_password_nor_the_key_and_a_restore_keeps_them(site):
    import io
    import zipfile
    make, data = site
    c = make()
    plain = c.get(f"/api/admin/backups/{c.post('/api/admin/backups').json()['name']}").content
    c.post("/api/access/password", json={"new": WORD})
    conn = db.connect(data / "trading.db")
    key = db.get_meta(conn, "access")["key"]
    conn.close()
    made = zipfile.ZipFile(io.BytesIO(backup.make(data, access.datetime.now(access.UTC)).read_bytes())).read("trading.db")
    assert key.encode() not in made
    assert c.post("/api/admin/backups/restore", content=plain, headers={"content-type": "application/zip"}).status_code == 200
    assert TestClient(c.app).get("/api/settings").status_code == 401 and make().get("/api/settings").status_code == 401
    assert _login(make()).status_code == 303


def test_a_forgotten_password_is_removed_on_the_server(site, monkeypatch, capsys):
    make, data = site
    make().post("/api/access/password", json={"new": WORD})
    monkeypatch.setenv("TV2_DATA_DIR", str(data))
    access.main(["remove"])
    assert re.search("removed", capsys.readouterr().out) and make().get("/api/settings").status_code == 200


@pytest.mark.parametrize("headers, status", [
    ({}, 200),                                                                          # a program, the brain
    ({"origin": "http://testserver:8321"}, 200),                                        # the app's own page; a proxy may drop the port
    ({"origin": "https://home.example", "x-forwarded-host": "home.example"}, 200),      # behind a proxy that says where it stands
    ({"origin": "https://home.example", "sec-fetch-site": "same-origin"}, 200),         # behind one that doesn't
    ({"origin": "https://evil.example"}, 403),
    ({"origin": "null"}, 403),                                                          # a page hidden in a frame
    ({"origin": "http://testserver.evil.example"}, 403),
    ({"origin": "https://evil.example", "sec-fetch-site": "cross-site"}, 403),
])
def test_another_website_cannot_press_a_button_here(site, headers, status):
    r = site[0]().post("/api/access/password", json={"new": ""}, headers=headers)
    assert r.status_code == status, r.text
    assert site[0]().get("/api/settings", headers={"origin": "https://evil.example"}).status_code == 200     # it can't read the answer anyway


def test_many_guesses_at_the_same_moment_do_not_get_past_the_limit(site, monkeypatch):
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    c = site[0]()
    c.post("/api/access/password", json={"new": WORD})
    other, tried, lock = TestClient(c.app), [], threading.Lock()

    def slow(self, password):
        with lock:
            tried.append(password)
        time.sleep(0.05)
        return False

    monkeypatch.setattr(access.Access, "is_right", slow)
    with other, ThreadPoolExecutor(20) as ex:
        codes = list(ex.map(lambda i: _login(other, f"guess{i}").status_code, range(20)))
    assert len(tried) == access.TRIES and codes.count(429) == 20 - access.TRIES
