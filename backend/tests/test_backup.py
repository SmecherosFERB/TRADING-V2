import io
import json
import sqlite3
import zipfile
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import backup, db
from app.api import create_app
from app.pro.store import ProStore

NOW = datetime(2026, 12, 24, 5, 0, tzinfo=UTC)


@pytest.fixture
def data(tmp_path):
    conn = db.connect(tmp_path / "trading.db")
    db.put_overrides(conn, {"alpaca.key_id": "PKID", "alpaca.secret": "TOP-SECRET-1", "reddit.client_secret": "TOP-SECRET-2", "news.lookback_days": 4})
    db.set_meta(conn, "note", "before")
    conn.close()
    ProStore(tmp_path / "crypto_pro.db").create_bot("Mine")
    return tmp_path


def _note(data):
    conn = db.connect(data / "trading.db")
    try:
        return db.get_meta(conn, "note")
    finally:
        conn.close()


def _set(data, note):
    conn = db.connect(data / "trading.db")
    db.set_meta(conn, "note", note)
    conn.close()


def test_a_backup_holds_both_databases_and_no_secret(data):
    f = backup.make(data, NOW)
    with zipfile.ZipFile(f) as z:
        assert sorted(z.namelist()) == ["crypto_pro.db", "trading.db"]
        raw = b"".join(z.read(n) for n in z.namelist())
    assert b"TOP-SECRET" not in raw and b"PKID" in raw


def test_restoring_brings_the_data_back_and_keeps_todays_secrets(data):
    f = backup.make(data, NOW)
    _set(data, "after")
    conn = db.connect(data / "trading.db")
    db.put_overrides(conn, {"alpaca.secret": "NEWER", "news.lookback_days": 9})
    conn.close()
    undo = backup.restore(data, f.read_bytes(), NOW + timedelta(hours=1))
    assert _note(data) == "before"
    conn = db.connect(data / "trading.db")
    ov = db.get_overrides(conn)
    conn.close()
    assert ov["alpaca.secret"] == "NEWER" and ov["reddit.client_secret"] == "TOP-SECRET-2" and ov["news.lookback_days"] == 4
    backup.restore(data, undo.read_bytes(), NOW + timedelta(hours=2))      # the state before the restore is itself a backup
    assert _note(data) == "after"


def test_a_restore_works_while_another_connection_is_open(data):
    f = backup.make(data, NOW)
    _set(data, "after")
    other = db.connect(data / "trading.db")
    backup.restore(data, f.read_bytes(), NOW + timedelta(hours=1))
    assert db.get_meta(other, "note") == "before"
    other.close()


def _zip(**files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, body in files.items():
            z.writestr(name.replace("_db", ".db"), body)
    return out.getvalue()


def _sqlite(tmp_path, ddl):
    p = tmp_path / "other.sqlite"
    p.unlink(missing_ok=True)
    c = sqlite3.connect(p)
    c.executescript(ddl)
    c.close()
    return p.read_bytes()


def test_anything_that_is_not_a_backup_is_refused_and_changes_nothing(data, tmp_path):
    good = backup.make(data, NOW).read_bytes()
    inside = zipfile.ZipFile(io.BytesIO(good)).read("trading.db")
    for bad in (b"hello", _zip(notes_txt=b"x"), _zip(trading_db=b"not a database"), _zip(trading_db=inside[: len(inside) // 2]),
                _zip(trading_db=_sqlite(tmp_path, "CREATE TABLE t(a)")), good[: len(good) // 2]):
        with pytest.raises(backup.NotABackup):
            backup.restore(data, bad, NOW)
    assert _note(data) == "before"


def test_code_hidden_in_a_database_is_refused(data, tmp_path):
    p = tmp_path / "x.db"
    p.write_bytes(zipfile.ZipFile(backup.make(data, NOW)).read("trading.db"))
    c = sqlite3.connect(p)
    c.execute("CREATE TRIGGER evil AFTER INSERT ON runs BEGIN DELETE FROM signals; END")
    c.commit()
    c.close()
    with pytest.raises(backup.NotABackup):
        backup.restore(data, _zip(trading_db=p.read_bytes()), NOW)


def test_an_open_bot_page_takes_over_the_restored_state(data):
    pro = ProStore(data / "crypto_pro.db")
    bot = pro.list_bots()[0]["id"]
    pro.save_state(bot, "settings", {"a": 1}, "brain")
    f = backup.make(data, NOW)
    for i in range(5):
        last = pro.save_state(bot, "settings", {"a": i + 2}, "brain")
    backup.restore(data, f.read_bytes(), NOW + timedelta(hours=1))
    v = pro.versions(bot)["settings"]
    assert pro.get_state(bot)["settings"] == {"a": 1} and v["version"] > last and v["source"] == "restore"


def test_old_backups_go_but_two_weeks_and_a_year_of_months_stay(data):
    for i in range(420):
        t = NOW - timedelta(days=i)
        (data / "backups").mkdir(exist_ok=True)
        (data / "backups" / backup.name_of(t, "daily")).write_bytes(b"x")
    (data / "backups" / "mine.zip").write_bytes(b"x")                    # not ours: never touched
    backup.prune(data)
    left = [b["name"] for b in backup.listed(data)]
    assert left[:14] == [backup.name_of(NOW - timedelta(days=i), "daily") for i in range(14)]
    months = {n[7:14] for n in left}
    assert len(months) == 12 and len(left) == 14 + 11
    assert (data / "backups" / "mine.zip").exists()


def test_one_a_day(data):
    assert backup.daily(data, NOW) is not None
    assert backup.daily(data, NOW + timedelta(hours=3)) is None
    assert backup.daily(data, NOW + timedelta(hours=23, minutes=30)) is not None


def test_a_name_from_outside_the_folder_is_refused(data):
    backup.make(data, NOW)
    for name in ("../trading.db", "mine.zip", "/etc/passwd", ""):
        with pytest.raises(FileNotFoundError):
            backup.path_of(data, name)


class Busy:
    def __init__(self, busy=False):
        self.busy = busy

    def running(self):
        return {"stocks": self.busy, "crypto": False}

    def start(self, market):
        return True


def test_the_api_makes_lists_sends_and_restores(data):
    c = TestClient(create_app(data, start_scheduler=False, runner=Busy()))
    made = c.post("/api/admin/backups").json()
    got = c.get("/api/admin/backups").json()
    assert got["backups"][0]["name"] == made["name"] and got["backups"][0]["bytes"] > 0
    file = c.get(f"/api/admin/backups/{made['name']}")
    assert file.status_code == 200 and "attachment" in file.headers["content-disposition"]
    assert c.get("/api/admin/backups/trading.db").status_code == 404
    c.put("/api/admin/settings", json={"news.lookback_days": 9})
    zipped = {"content-type": "application/zip"}
    assert c.post("/api/admin/backups/restore", content=file.content, headers=zipped).status_code == 200
    now = {f["key"]: f["value"] for f in c.get("/api/admin/settings").json()}
    assert now["news.lookback_days"] == 4                               # in force at once, not after a restart
    assert c.post("/api/admin/backups/restore", content=b"nope", headers=zipped).status_code == 422


def test_no_restore_while_a_run_writes(data):
    c = TestClient(create_app(data, start_scheduler=False, runner=Busy(True)))
    made = c.post("/api/admin/backups").json()
    file = c.get(f"/api/admin/backups/{made['name']}").content
    assert c.post("/api/admin/backups/restore", content=file, headers={"content-type": "application/zip"}).status_code == 409


def test_another_site_cannot_post_a_backup(data):
    """A plain form or fetch from another page can only send simple content types; those are refused."""
    c = TestClient(create_app(data, start_scheduler=False, runner=Busy()))
    assert c.post("/api/admin/backups/restore", content=json.dumps({}), headers={"content-type": "text/plain"}).status_code == 415


def _damage(p):
    whole = bytearray(p.read_bytes())
    whole[4096:] = b"\x07" * (len(whole) - 4096)
    p.write_bytes(bytes(whole))


def test_a_damaged_database_is_not_backed_up_over_the_good_copies(data):
    good = backup.make(data, NOW, "daily")
    with sqlite3.connect(data / "trading.db") as c:
        c.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    c.close()
    _damage(data / "trading.db")
    with pytest.raises(sqlite3.DatabaseError):
        backup.make(data, NOW + timedelta(days=1), "daily")
    assert [b["name"] for b in backup.listed(data)] == [good.name]


@pytest.mark.parametrize("name", ["trading.db", "crypto_pro.db"])
def test_a_start_with_a_damaged_database_says_what_to_do(tmp_path, name):
    (tmp_path / name).write_bytes(b"not a database, " * 1000)
    with pytest.raises(RuntimeError, match="README"):
        create_app(data_dir=tmp_path, start_scheduler=False)
