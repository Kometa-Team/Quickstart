from modules import importer, output_library_ops


def test_delete_collections_less_all_survives_import_and_output():
    config = {"libraries": {"Movies": {"operations": {"delete_collections": {"less": "all"}}}}}
    payload, _report = importer.prepare_import_payload(config, {"Movies"}, set())

    libraries = payload["libraries"]["libraries"]
    library_id = next(key.removesuffix("-library").removeprefix("mov-library_") for key in libraries if key.endswith("-library"))
    assert output_library_ops.build_delete_collections_operation(libraries, "mov", library_id)["less"] == "all"
