import io
import json
from pathlib import Path

import jsonschema
from ruamel.yaml import YAML

from modules import importer
from modules import dependency_reasons


def test_prepare_import_payload_accepts_mass_metadata_update():
    payload, report = importer.prepare_import_payload(
        {
            "libraries": {
                "Movies": {
                    "operations": {
                        "mass_metadata_update": {
                            "genre": {
                                "source": ["tmdb", "imdb"],
                                "mappings": {"Action & Adventure": "Action"},
                            },
                            "content_rating": {"source": "omdb"},
                            "original_title": "mal_english",
                            "collections": {"mode": "hide"},
                            "labels": {"severity": "mild"},
                            "ratings": {"audience": "tmdb"},
                            "poster": {"source": ["trakt", "tmdb"], "ignore_locked": True},
                            "logo": {"source": "tvdb"},
                            "square_art": {"source": "tvdb"},
                            "backup": {"path": "config/Movies_Backup.yml", "exclude": ["title"]},
                        }
                    }
                }
            }
        },
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_mass_genre_update_order"] == '["tmdb", "imdb"]'
    assert json.loads(libraries["mov-library_movies-attribute_genre_mapper"]) == {"Action & Adventure": "Action"}
    assert libraries["mov-library_movies-attribute_mass_content_rating_update_order"] == '["omdb"]'
    assert libraries["mov-library_movies-attribute_mass_original_title_update_order"] == '["mal_english"]'
    assert libraries["mov-library_movies-attribute_mass_collection_mode"] == "hide"
    assert libraries["mov-library_movies-attribute_mass_imdb_parental_labels"] == "mild"
    assert libraries["mov-library_movies-attribute_mass_audience_rating_update_order"] == '["tmdb"]'
    assert libraries["mov-library_movies-attribute_mass_poster_source"] == "tmdb"
    assert libraries["mov-library_movies-attribute_mass_poster_ignore_locked"] is True
    assert libraries["mov-library_movies-attribute_mass_logo_source"] == "tvdb"
    assert libraries["mov-library_movies-attribute_mass_square_art_source"] == "tvdb"
    assert libraries["mov-library_movies-attribute_metadata_backup_path"] == "config/Movies_Backup.yml"
    assert libraries["mov-library_movies-attribute_metadata_backup_exclude"] == '["title"]'
    assert any("libraries.Movies.operations.mass_metadata_update" in line for line in report.lines)


def test_mal_all_genre_source_round_trips_in_order(app):
    from modules import output

    payload, report = importer.prepare_import_payload(
        {"libraries": {"Movies": {"operations": {"mass_metadata_update": {"genre": {"source": ["mal_all", "tmdb"]}}}}}},
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_mass_genre_update_order"] == '["mal_all", "tmdb"]'
    assert libraries["mov-library_movies-attribute_mass_genre_update_mal_all"] is True
    assert "mov-library_movies-attribute_mass_genre_update_custom" not in libraries
    assert "imported: libraries.Movies.operations.mass_metadata_update.genre.source" in report.lines

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_attributes={"movies": {"mov-library_movies-attribute_mass_genre_update_order": libraries["mov-library_movies-attribute_mass_genre_update_order"]}},
        )

    assert libraries_section["libraries"]["Movies"]["operations"]["mass_metadata_update"]["genre"]["source"] == ["mal_all", "tmdb"]


def test_custom_genre_still_exports_as_nested_list(app):
    from modules import output

    payload, _report = importer.prepare_import_payload(
        {"libraries": {"Movies": {"operations": {"mass_metadata_update": {"genre": {"source": ["tmdb", ["Thriller"]]}}}}}},
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_mass_genre_update_order"] == '["tmdb"]'
    assert json.loads(libraries["mov-library_movies-attribute_mass_genre_update_custom"]) == ["Thriller"]

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_attributes={"movies": {key: value for key, value in libraries.items() if key.startswith("mov-library_movies-attribute_mass_genre_update_")}},
        )

    source = libraries_section["libraries"]["Movies"]["operations"]["mass_metadata_update"]["genre"]["source"]
    assert list(source[:1]) == ["tmdb"]
    assert [list(item) for item in source[1:]] == [["Thriller"]]


def test_mass_metadata_update_source_lines_annotate_as_imported():
    raw_yaml = (
        "libraries:\n"
        "  Movies:\n"
        "    operations:\n"
        "      mass_metadata_update:\n"
        "        genre:\n"
        "          source:\n"
        "          - tmdb\n"
        "          - imdb\n"
        "          - tvdb\n"
        "        content_rating:\n"
        "          source:\n"
        "          - plex_csm\n"
        "          - mdb_commonsense\n"
        "          - omdb\n"
    )
    payload, report = importer.prepare_import_payload(
        importer.load_yaml_config(raw_yaml),
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_mass_genre_update_order"] == '["tmdb", "imdb", "tvdb"]'
    assert libraries["mov-library_movies-attribute_mass_content_rating_update_order"] == '["plex_csm", "mdb_commonsense", "omdb"]'
    assert "imported: libraries.Movies.operations.mass_metadata_update.genre.source" in report.lines
    assert "imported: libraries.Movies.operations.mass_metadata_update.content_rating.source" in report.lines

    annotated = importer.annotate_yaml_with_report(raw_yaml, report.lines, binary=True)

    assert "source:  # imported" in annotated
    assert "- tmdb  # imported" in annotated
    assert "- plex_csm  # imported" in annotated
    assert "not imported - No matching Quickstart mapping" not in annotated


def test_prepare_import_payload_accepts_legacy_metadata_backup():
    payload, report = importer.prepare_import_payload(
        {
            "libraries": {
                "Movies": {
                    "operations": {
                        "metadata_backup": {
                            "path": "config/Movies_Backup.yml",
                            "exclude": ["title", "summary"],
                            "sync_tags": True,
                        }
                    }
                }
            }
        },
        {"Movies"},
        set(),
    )

    libraries = payload["libraries"]["libraries"]
    assert libraries["mov-library_movies-attribute_metadata_backup_path"] == "config/Movies_Backup.yml"
    assert libraries["mov-library_movies-attribute_metadata_backup_exclude"] == '["title", "summary"]'
    assert libraries["mov-library_movies-attribute_sync_tags"] is True
    assert any("libraries.Movies.operations.metadata_backup" in line for line in report.lines)


def test_build_libraries_section_emits_mass_metadata_update(app):
    from modules import output

    with app.app_context():
        libraries_section = output.build_libraries_section(
            movie_libraries={"mov-library_movies-library": "Movies"},
            movie_attributes={
                "movies": {
                    "mov-library_movies-attribute_mass_genre_update_order": '["tmdb"]',
                    "mov-library_movies-attribute_genre_mapper": json.dumps({"Action & Adventure": "Action"}),
                    "mov-library_movies-attribute_mass_content_rating_update_order": '["omdb"]',
                    "mov-library_movies-attribute_mass_original_title_update_order": '["mal_english"]',
                    "mov-library_movies-attribute_mass_collection_mode": "hide",
                    "mov-library_movies-attribute_mass_imdb_parental_labels": "mild",
                    "mov-library_movies-attribute_mass_audience_rating_update_order": '["tmdb"]',
                    "mov-library_movies-attribute_mass_poster_source": "trakt",
                    "mov-library_movies-attribute_mass_poster_ignore_locked": True,
                    "mov-library_movies-attribute_mass_logo_source": "tvdb",
                    "mov-library_movies-attribute_mass_square_art_source": "tvdb",
                    "mov-library_movies-attribute_metadata_backup_path": "config/Movies_Backup.yml",
                    "mov-library_movies-attribute_metadata_backup_exclude": '["title"]',
                }
            },
        )

    operations = libraries_section["libraries"]["Movies"]["operations"]
    mass_metadata = operations["mass_metadata_update"]
    assert mass_metadata["genre"]["source"] == "tmdb"
    assert mass_metadata["genre"]["mappings"] == {"Action & Adventure": "Action"}
    assert mass_metadata["content_rating"]["source"] == "omdb"
    assert mass_metadata["original_title"] == "mal_english"
    assert mass_metadata["collections"] == {"mode": "hide"}
    assert mass_metadata["labels"] == "mild"
    assert mass_metadata["ratings"]["audience"] == "tmdb"
    assert mass_metadata["poster"] == {"ignore_locked": True, "ignore_overlays": False, "source": "trakt"}
    assert mass_metadata["logo"] == {"ignore_locked": False, "ignore_overlays": False, "source": "tvdb"}
    assert mass_metadata["square_art"] == {"ignore_locked": False, "ignore_overlays": False, "source": "tvdb"}
    assert mass_metadata["backup"] == {"path": "config/Movies_Backup.yml", "exclude": ["title"], "sync_tags": False, "add_blank_entries": False}
    assert "mass_genre_update" not in operations
    assert "mass_content_rating_update" not in operations
    assert "metadata_backup" not in operations

    # Validate the serialized result against the checked-in schema, independently
    # of the builder's internal field names and the runtime schema cache.
    stream = io.StringIO()
    yaml = YAML()
    yaml.dump(libraries_section, stream)
    config = yaml.load(stream.getvalue())
    config.update({"plex": {"url": "http://localhost:32400", "token": "test-token"}, "tmdb": {"apikey": "test-key"}})
    schema = json.loads((Path(__file__).parent / "fixtures/schema/config-schema.json").read_text())
    jsonschema.Draft7Validator(schema).validate(config)


def test_trakt_dependency_detects_mass_metadata_image_sources():
    reasons = dependency_reasons._libraries_data_trakt_dependency_reasons(
        {
            "mov-library_movies-library": "Movies",
            "mov-library_movies-attribute_mass_poster_source": "trakt",
        }
    )

    assert any("mass_poster uses trakt" in reason for reason in reasons)
