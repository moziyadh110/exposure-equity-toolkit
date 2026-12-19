from datetime import date

from src.ingest import download


class FakeResponse:
    def __init__(self, status, body=b""):
        self.status_code, self.body = status, body

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)

    def iter_content(self, n):
        yield self.body


def test_fetch_writes_file_and_skips_existing(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(download.SESSION, "get", lambda *a, **k: calls.append(1) or FakeResponse(200, b"abc"))
    dest = tmp_path / "new_dir" / "f.zip"
    assert download.fetch("u", dest) and dest.read_bytes() == b"abc"
    assert download.fetch("u", dest) and len(calls) == 1  # second call skipped
    assert not (tmp_path / "new_dir" / "f.zip.part").exists()


def test_fetch_returns_false_on_404(tmp_path, monkeypatch):
    monkeypatch.setattr(download.SESSION, "get", lambda *a, **k: FakeResponse(404))
    assert download.fetch("u", tmp_path / "f.zip") is False
    assert not (tmp_path / "f.zip").exists()


def test_season_dates_covers_may_to_september():
    days = download.season_dates(2023, [5, 6, 7, 8, 9])
    assert len(days) == 153 and days[0] == date(2023, 5, 1) and days[-1] == date(2023, 9, 30)
