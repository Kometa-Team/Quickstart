import pytest

from modules.helpers import _schema


@pytest.mark.parametrize("quickstart_branch,kometa_branch", [("master", "master"), ("develop", "develop"), ("fix/x", "develop")])
def test_schema_sync_follows_the_kometa_branch(tmp_path, monkeypatch, quickstart_branch, kometa_branch):
    urls = []

    class Response:
        text = "{}"

        def raise_for_status(self):
            return None

    monkeypatch.setattr(_schema, "get_branch", lambda: quickstart_branch)
    monkeypatch.setattr(_schema, "JSON_SCHEMA_DIR", str(tmp_path))
    monkeypatch.setattr(_schema, "HASH_FILE", str(tmp_path / "file_hashes.txt"))
    monkeypatch.setattr(_schema, "_JSON_SCHEMA_LAST_REFRESH_AT", 0.0)
    monkeypatch.setattr(_schema.requests, "get", lambda url, **_kwargs: urls.append(url) or Response())

    _schema.ensure_json_schema()

    assert urls and all(f"/{kometa_branch}/" in url for url in urls)
