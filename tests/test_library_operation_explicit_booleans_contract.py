"""When a library operation is written, every boolean setting it shows is written.

An unchecked toggle must reach the YAML as ``false``. Leaving it out lets
Kometa apply its own default, which is ``true`` for several of these settings.
"""


def _build_library(app, library_type, attributes):
    from modules import output

    if library_type == "sho":
        kwargs = {
            "show_libraries": {"sho-library_tv-library": "TV Shows"},
            "show_attributes": {"tv": {f"sho-library_tv-attribute_{key}": value for key, value in attributes.items()}},
        }
        name = "TV Shows"
    else:
        kwargs = {
            "movie_libraries": {"mov-library_movies-library": "Movies"},
            "movie_attributes": {"movies": {f"mov-library_movies-attribute_{key}": value for key, value in attributes.items()}},
        }
        name = "Movies"

    with app.app_context():
        libraries_section = output.build_libraries_section(**kwargs)
    return libraries_section["libraries"][name].get("operations") or {}


def _mass_metadata(app, library_type, attributes):
    return _build_library(app, library_type, attributes).get("mass_metadata_update") or {}


def test_show_background_writes_every_toggle_when_a_source_is_set(app):
    mass_metadata = _mass_metadata(
        app,
        "sho",
        {
            "mass_background_source": "tmdb",
            "mass_background_seasons": False,
            "mass_background_ignore_locked": True,
        },
    )

    assert mass_metadata["background"] == {"seasons": False, "episodes": False, "ignore_locked": True, "source": "tmdb"}


def test_show_poster_writes_every_toggle_when_a_source_is_set(app):
    mass_metadata = _mass_metadata(
        app,
        "sho",
        {
            "mass_poster_source": "tmdb",
            "mass_poster_seasons": True,
            "mass_poster_episodes": True,
        },
    )

    assert mass_metadata["poster"] == {"seasons": True, "episodes": True, "ignore_locked": False, "ignore_overlays": False, "source": "tmdb"}


def test_movie_image_updates_write_only_the_toggles_movies_show(app):
    mass_metadata = _mass_metadata(
        app,
        "mov",
        {
            "mass_poster_source": "tmdb",
            "mass_poster_ignore_overlays": True,
            "mass_background_source": "tmdb",
        },
    )

    assert mass_metadata["poster"] == {"ignore_locked": False, "ignore_overlays": True, "source": "tmdb"}
    assert mass_metadata["background"] == {"ignore_locked": False, "source": "tmdb"}


def test_logo_and_square_art_write_every_toggle_when_a_source_is_set(app):
    mass_metadata = _mass_metadata(
        app,
        "sho",
        {
            "mass_logo_source": "tmdb",
            "mass_square_art_source": "tvdb",
            "mass_square_art_ignore_locked": True,
        },
    )

    assert mass_metadata["logo"] == {"ignore_locked": False, "ignore_overlays": False, "source": "tmdb"}
    assert mass_metadata["square_art"] == {"ignore_locked": True, "ignore_overlays": False, "source": "tvdb"}


def test_image_update_with_any_value_set_writes_every_toggle(app):
    mass_metadata = _mass_metadata(app, "sho", {"mass_background_ignore_locked": True})

    assert mass_metadata["background"] == {"seasons": False, "episodes": False, "ignore_locked": True}


def test_image_update_with_nothing_set_is_not_written(app):
    mass_metadata = _mass_metadata(
        app,
        "sho",
        {
            "mass_background_seasons": False,
            "mass_background_episodes": False,
            "mass_background_ignore_locked": False,
            "mass_background_source": "",
        },
    )

    assert "background" not in mass_metadata


def test_metadata_backup_writes_both_toggles_when_enabled(app):
    mass_metadata = _mass_metadata(app, "mov", {"metadata_backup_path": "config/Movies_Backup.yml"})

    assert mass_metadata["backup"] == {"path": "config/Movies_Backup.yml", "sync_tags": False, "add_blank_entries": False}


def test_metadata_backup_toggles_alone_still_enable_the_backup(app):
    mass_metadata = _mass_metadata(app, "mov", {"sync_tags": True})

    assert mass_metadata["backup"] == {"sync_tags": True, "add_blank_entries": False}


def test_metadata_backup_is_not_written_when_nothing_is_set(app):
    mass_metadata = _mass_metadata(app, "mov", {"sync_tags": False, "add_blank_entries": False})

    assert "backup" not in mass_metadata


def test_delete_collections_writes_ignore_empty_smart_collections_when_enabled(app):
    operations = _build_library(app, "mov", {"delete_collections_less": "5"})

    assert operations["delete_collections"]["ignore_empty_smart_collections"] is False


def test_delete_collections_keeps_ignore_empty_smart_collections_on(app):
    operations = _build_library(app, "mov", {"delete_collections_less": "5", "delete_collections_ignore_empty_smart_collections": True})

    assert operations["delete_collections"]["ignore_empty_smart_collections"] is True
