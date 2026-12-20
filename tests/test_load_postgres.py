import sqlite3

import load_postgres as lp


def make_source():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE prices (month TEXT, price REAL, days INTEGER)")
    con.executemany("INSERT INTO prices VALUES (?,?,?)", [("2026-01-01", 1.5, 31), ("2026-02-01", None, 28)])
    con.execute("CREATE TABLE empty_one (a TEXT)")
    con.execute("CREATE VIEW v_prices AS SELECT month, price * 2 AS double_price FROM prices")
    return con


def test_copy_all_copies_tables_views_and_nulls():
    source, target = make_source(), sqlite3.connect(":memory:")
    report = lp.copy_all(source, target, placeholder="?")
    assert {r[0]: (r[1], r[2]) for r in report} == {"empty_one": (0, 0), "prices": (2, 2), "v_prices": (2, 2)}
    assert target.execute("SELECT price FROM prices ORDER BY month").fetchall() == [(1.5,), (None,)]
    assert target.execute("SELECT double_price FROM v_prices ORDER BY month").fetchall() == [(3.0,), (None,)]


def test_copy_all_replaces_an_existing_table():
    source, target = make_source(), sqlite3.connect(":memory:")
    lp.copy_all(source, target, placeholder="?")
    lp.copy_all(source, target, placeholder="?")
    assert target.execute("SELECT COUNT(*) FROM prices").fetchone()[0] == 2


def test_settings_defaults_and_env_file(tmp_path, monkeypatch):
    for key in ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(lp, "ROOT", tmp_path)
    (tmp_path / ".env").write_text("POSTGRES_PASSWORD=secret\nPOSTGRES_PORT=5433\n", encoding="utf-8")
    cfg = lp.settings()
    assert cfg["password"] == "secret" and cfg["port"] == "5433"
    assert cfg["host"] == "localhost" and cfg["user"] == "postgres" and cfg["dbname"] == "oil_gas"


def test_main_stops_without_a_password(tmp_path, monkeypatch, capsys):
    for key in ("POSTGRES_PASSWORD",):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(lp, "ROOT", tmp_path)
    db = tmp_path / "x.db"
    sqlite3.connect(db).close()
    monkeypatch.setitem(__import__("sys").modules, "psycopg", type("P", (), {})())
    assert lp.main(db) == 1
    assert "POSTGRES_PASSWORD is empty" in capsys.readouterr().out
