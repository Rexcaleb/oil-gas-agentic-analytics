import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import download


class Reply:
    def __init__(self, data=None, content=b"x", text=""):
        self.data, self.content, self.text = data, content, text

    def json(self):
        return self.data


def fake_get(url, **kwargs):
    if "api.eia.gov" in url:
        offset = kwargs["params"]["offset"]
        count = 5000 if offset == 0 else 3
        return Reply({"response": {"data": [{"value": 1}] * count}})
    if url == download.ZENODO_API:
        return Reply({"files": [{"key": "v.zip", "links": {"self": "https://z/v.zip"}}]})
    if url == download.WORLD_BANK_PAGE:
        return Reply(text='<a href="https://w/CMO-Historical-Data-Monthly.xlsx">')
    return Reply(content=b"%PDF-1.7")


def test_all_sources(tmp_path, monkeypatch):
    monkeypatch.setattr(download, "RAW", tmp_path)
    monkeypatch.setattr(download, "get", fake_get)
    monkeypatch.setenv("EIA_API_KEY", "test")
    assert download.main() == 0
    assert (tmp_path / "eia" / "brent.json").read_text().count("value") == 5003
    assert len((tmp_path / "download_log.jsonl").read_text().splitlines()) == 5
