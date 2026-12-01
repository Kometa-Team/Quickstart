import json

import pytest
from playwright.sync_api import expect

from modules import database


@pytest.mark.e2e
def test_unused_report_lazy_path_override_and_scoped_reset(page, live_server, app, library_poster_preview_stub):
    page.add_init_script("""document.addEventListener('DOMContentLoaded', () => {
      const Tooltip = window.bootstrap.Tooltip;
      Tooltip.getInstance ||= () => null;
      Tooltip.getOrCreateInstance ||= () => ({setContent() {}, hide() {}, dispose() {}});
      window.Sortable ||= class { static create() { return new this(); } destroy() {} };
    })""")
    name = "unused_report_e2e"
    first = "mov-library_1"
    second = "mov-library_2"
    database.save_section_data("start", True, True, {"start": {}}, name=name)
    database.save_section_data("plex", False, True, {"plex": {"tmp_movie_libraries": "1,2", "tmp_library_names": json.dumps({"1": "Movies", "2": "Other"})}}, name=name)
    database.save_section_data(
        "libraries",
        False,
        True,
        {"libraries": {f"{first}-library": "Movies", f"{second}-library": "Other", f"{second}-attribute_unused_assets_report_enabled": True}},
        name=name,
    )
    page.goto(f"{live_server}/step/001-start", wait_until="domcontentloaded")
    page.evaluate(
        """async name => {
      const r = await fetch('/switch-config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name})});
      if (!r.ok) throw new Error('Unable to select config');
    }""",
        name,
    )
    page.goto(f"{live_server}/step/025-libraries", wait_until="networkidle")
    page.locator("#libraryPicker").select_option(first)
    card = page.locator(f'.library-settings-card[data-library-id="{first}"]')
    expect(card).to_be_visible(timeout=15000)
    section = card.locator(f'[id="{first}-unused_assets_report-body"]')
    section.evaluate("el => { for (let node = el; node; node = node.parentElement) if (node.classList.contains('collapse')) node.classList.add('show') }")
    toggle = section.locator(f'[name="{first}-attribute_unused_assets_report_enabled"][type="checkbox"]')
    path = section.locator(f'[name="{first}-attribute_unused_assets_report_path"]')
    expect(section).to_have_attribute("data-library-override-scope-bound", "true")
    expect(path).to_have_attribute("data-path-validation-bound", "true")
    toggle.check()
    path.fill("reports/unused.yml")
    expect(section).to_have_attribute("data-override-count", "2")
    section.locator('[data-library-override-reset="true"]').click()
    expect(toggle).not_to_be_checked()
    expect(path).to_have_value("")
    expect(section).to_have_attribute("data-override-count", "0")
    with page.expect_response(lambda response: response.url.endswith(f"/autosave_library/{first}") and response.request.method == "POST", timeout=15000):
        page.locator("#libraryPicker").select_option(second)
    with app.app_context():
        stored = database.retrieve_section_data(name, "libraries")[2]["libraries"]
    assert stored[f"{second}-attribute_unused_assets_report_enabled"] is True
    assert not stored.get(f"{first}-attribute_unused_assets_report_enabled")
    assert not stored.get(f"{first}-attribute_unused_assets_report_path")
