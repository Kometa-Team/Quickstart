import json

from modules import importer


def test_comma_separated_remove_by_tag_imports_as_separate_tags():
    config = {"libraries": {"Movies": {"operations": {"radarr_remove_by_tag": "holiday, classic"}}}}
    payload, _report = importer.prepare_import_payload(config, {"Movies"}, set())

    libraries = payload["libraries"]["libraries"]
    saved = next(value for key, value in libraries.items() if key.endswith("-attribute_radarr_remove_by_tag_custom"))
    assert json.loads(saved) == ["holiday", "classic"]
