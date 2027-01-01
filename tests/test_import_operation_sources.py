import json

from modules import importer


def _import(operations):
    payload, report = importer.prepare_import_payload({"libraries": {"Movies": {"operations": operations}}}, {"Movies"}, set())
    return payload["libraries"]["libraries"], str(vars(report))


def _order(libraries, operation):
    return json.loads(next(value for key, value in libraries.items() if key.endswith(f"-attribute_{operation}_order")))


def test_mass_update_sources_keep_their_priority_order():
    libraries, _report = _import({"mass_audience_rating_update": ["serializd", "silo_imdb", "imdb", 7.5], "mass_genre_update": ["serializd_all", "tmdb"]})

    assert _order(libraries, "mass_audience_rating_update") == ["serializd", "silo_imdb", "imdb"]
    assert _order(libraries, "mass_genre_update") == ["serializd_all", "tmdb"]


def test_operation_schedule_is_reported():
    _libraries, report = _import({"schedule": "weekly(monday)", "mass_metadata_update": {"studio": {"source": "tmdb", "schedule": "daily"}}})

    assert "operations.schedule" in report
    assert "mass_metadata_update.studio.schedule" in report
