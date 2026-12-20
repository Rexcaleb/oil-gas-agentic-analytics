import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import fetch_nigeria_eia as f


class Reply:
    def __init__(self, response):
        self.response = response

    def json(self):
        return {"response": self.response}


def test_saves_rows(tmp_path, monkeypatch, capsys):
    rows = [{"period": "2026-01", "productName": "Crude oil", "unit": "TBPD", "value": "1500"},
            {"period": "2026-02", "productName": "Crude oil", "unit": "TBPD", "value": "1510"}]
    monkeypatch.setattr(f, "RAW", tmp_path)
    monkeypatch.setattr(f, "eia_key", lambda: "k")
    monkeypatch.setattr(f, "get", lambda url, **kw: Reply({"data": rows}))
    assert f.main() == 0
    assert (tmp_path / "eia" / "nigeria_production.json").exists()
    assert "2026-01 to 2026-02" in capsys.readouterr().out


def test_prints_options_when_empty(monkeypatch, capsys):
    def fake(url, **kw):
        if url.endswith("facet/productId"):
            return Reply({"facets": [{"id": "57", "name": "Crude oil"}]})
        return Reply({"data": [], "frequency": [{"id": "monthly"}]})

    monkeypatch.setattr(f, "eia_key", lambda: "k")
    monkeypatch.setattr(f, "get", fake)
    assert f.main() == 1
    out = capsys.readouterr().out
    assert "57=Crude oil" in out and "monthly" in out
