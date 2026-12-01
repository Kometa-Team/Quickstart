import json
import re

from modules import database, helpers


def test_network_eligibility_uses_current_library_telemetry(client, isolated_config_dir, monkeypatch, qs_module):
    compatible = {"scanner": "Plex TV Series", "agent": "tv.plex.agents.series", "type": "show"}
    incompatible = {**compatible, "agent": "legacy.agent"}
    names = {"2": "Shows", "3": "Other Shows", "4": "Missing Shows"}

    def seed(name, libraries):
        database.save_section_data(
            name=name,
            section="plex",
            validated=True,
            user_entered=True,
            data={"plex": {"tmp_show_libraries": "2,3,4", "tmp_library_names": json.dumps(names)}},
        )
        database.save_section_data(
            name=name,
            section="plex_telemetry",
            validated=True,
            user_entered=False,
            data={"plex_telemetry": {"plex_pass": True, "libraries": libraries}},
        )
        database.save_section_data(
            name=name,
            section="libraries",
            validated=True,
            user_entered=True,
            data={"libraries": {"sho-library_2-library": "Shows", "sho-library_2-collection_network": True, "sho-library_2-template_collection_network_style": "custom"}},
        )

    seed("network_a", {"2": {**compatible, "name": "Shows"}, "3": {**incompatible, "name": "Other Shows"}})
    seed("network_b", {"2": {**incompatible, "name": "Shows"}})
    groups = helpers.load_quickstart_config("quickstart_collections.json")
    group_index = next(i for i, group in enumerate(groups) if any(c["id"] == "collection_network" for c in group.get("collections", [])))

    def render(config, library_id, detail=False):
        with client.session_transaction() as session:
            session["config_name"] = config
        suffix = "/detail/collection_network" if detail else ""
        response = client.get(f"/library_fragment/sho-library_{library_id}/section/collections/group/{group_index}{suffix}")
        assert response.status_code == 200
        html = response.get_data(as_text=True)
        match = re.search(r'<input\s+[^>]*id="sho-library_' + library_id + r'-collection_network"[^>]*>', html)
        assert match
        return match.group(), html

    toggle, html = render("network_a", "2")
    assert "disabled" not in toggle and "readonly-toggle" not in toggle and "checked" in toggle
    assert "Good to go!" in html
    assert "disabled" in render("network_a", "3")[0]
    assert "disabled" in render("network_a", "4")[0]
    assert "Unknown" in render("network_a", "4")[1]
    assert "disabled" in render("network_b", "2")[0]

    monkeypatch.setattr(qs_module.validations, "validate_plex_server", lambda _data: {"validated": True, "has_plex_pass": True})
    monkeypatch.setattr(qs_module.helpers, "get_plex_metadata", lambda **_kwargs: {"libraries": {"2": {**compatible, "name": "Shows"}}})
    response = client.post("/validate_plex", json={"plex_url": "http://localhost:32400", "plex_token": "token"})
    assert response.status_code == 200 and response.get_json()["validated"]
    toggle, _ = render("network_b", "2", detail=True)
    assert "disabled" not in toggle and "checked" in toggle
    assert "disabled" in render("network_a", "3")[0]
    stored = database.retrieve_section_data("network_b", "libraries")[2]["libraries"]
    assert stored["sho-library_2-collection_network"] is True
    assert stored["sho-library_2-template_collection_network_style"] == "custom"
