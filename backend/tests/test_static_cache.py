"""Pages must always be re-checked by the browser, or an update in Dockge keeps showing the old page for hours."""
from fastapi.testclient import TestClient

from app.api import create_app
from app.scheduler import Runner


def make(tmp_path):
    static = tmp_path / "dist"
    (static / "crypto-pro").mkdir(parents=True)
    (static / "assets").mkdir()
    (static / "index.html").write_text("<html>app</html>")
    (static / "crypto-pro" / "index.html").write_text("<html>pro</html>")
    (static / "assets" / "app-1a2b3c.js").write_text("x")
    return TestClient(create_app(data_dir=tmp_path / "data", start_scheduler=False, runner=Runner(lambda m: None),
                                 static_dir=static))


def test_html_pages_are_revalidated_on_every_load(tmp_path):
    c = make(tmp_path)
    for path in ("/crypto-pro/index.html", "/", "/pro"):
        r = c.get(path)
        assert r.status_code == 200 and r.headers["cache-control"] == "no-cache", path


def test_hashed_assets_can_be_cached(tmp_path):
    assert "no-cache" not in make(tmp_path).get("/assets/app-1a2b3c.js").headers.get("cache-control", "")
