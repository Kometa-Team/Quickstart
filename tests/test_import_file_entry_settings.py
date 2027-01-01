import json

from modules import importer, output_file_entries


def _import(library):
    payload, report = importer.prepare_import_payload({"libraries": {"Movies": library}}, {"Movies"}, set())
    return payload["libraries"]["libraries"], report


def test_file_entry_schedule_and_asset_directory_round_trip():
    entry = {"url": "https://example.com/a.yml", "schedule": "weekly(monday)", "asset_directory": "config/assets"}
    for block in ("collection_files", "metadata_files"):
        libraries, _report = _import({block: [dict(entry)]})
        saved = next(value for key, value in libraries.items() if key.endswith(f"-{block}"))
        assert output_file_entries._parse_metadata_file_entries(json.loads(saved)) == [entry]


def test_default_entry_settings_that_cannot_be_kept_are_reported():
    _libraries, report = _import({"collection_files": [{"default": "basic", "schedule": "daily"}, {"default": "basic"}]})
    text = str(report.to_dict() if hasattr(report, "to_dict") else vars(report))
    assert "collection_files[0].schedule" in text
    assert "listed more than once" in text
