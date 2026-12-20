"""Full cycle through pytest, the way a user runs it."""

from pathlib import Path

import pytest

HOME = str(Path.home())

CONFTEST = """
import pytest
from playwright.sync_api import sync_playwright
@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser.new_page(viewport={"width": 400, "height": 600})
        browser.close()
"""
TEST = """
def test_pay(page, ui_snapshot):
    page.set_content('''<body style="background:#fff"><h1>Panier</h1><p id="date">%s</p>
    <button style="background:%s;border:0;padding:12px">Payer</button></body>''')
    ui_snapshot.check(page, "panier", ignore=["#date"], widths=[400, 900])
"""


@pytest.fixture
def project(pytester, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.setenv("HOME", HOME)  # pytester hides it, and Playwright finds its browsers there
    pytester.makeconftest(CONFTEST)

    def run(*args, date="lundi", color="#0055ff"):
        pytester.makepyfile(test_pay=TEST % (date, color))
        return pytester.runpytest_subprocess("-p", "no:cacheprovider", *args)
    run.path = pytester.path
    run.pytester = pytester
    run.env = monkeypatch
    return run


def test_create_compare_fail_update(project):
    project().assert_outcomes(passed=1, warnings=2)
    reference = project.path / "__ui__/web-chromium/panier.json"
    original = reference.read_text()

    project(date="mardi").assert_outcomes(passed=1)

    broken = project(color="#ff0000")
    broken.assert_outcomes(failed=1)
    broken.stdout.fnmatch_lines(["*Payer*#0055FF*#FF0000*"])
    assert (project.path / "ui-report/web-chromium/panier-900.html").exists()
    assert reference.read_text() == original

    project("--ui-update", color="#ff0000").assert_outcomes(passed=1)
    project(color="#ff0000").assert_outcomes(passed=1)
    used = reference.read_text()
    assert all(f.stem in used for f in (reference.parent / "panier").glob("*.png"))


def test_accept_only_what_was_chosen(project, capsys):
    from uisnap.cli import main
    project()
    reference = project.path / "__ui__/web-chromium/panier.json"
    two_changes = TEST.replace("<h1>Panier", "<h1 style=\"color:#c00\">Panier")

    def run():
        project.path.joinpath("test_pay.py").write_text(two_changes % ("lundi", "#ff0000"))
        return project.pytester.runpytest_subprocess("-p", "no:cacheprovider")
    run().assert_outcomes(failed=1)
    main(["accept", "panier", "#FF0000", "--report", str(project.path / "ui-report")])
    assert "2 restante(s)" in capsys.readouterr().out
    after = run()
    after.assert_outcomes(failed=1)
    after.stdout.fnmatch_lines(["*Panier*#CC0000*"])
    after.stdout.no_fnmatch_line("*#FF0000*")
    main(["accept", "panier", "#CC0000", "--report", str(project.path / "ui-report")])
    run().assert_outcomes(passed=1)
    assert reference.exists()


def test_accept_refuses_to_hide_a_missing_element(project):
    from uisnap.cli import main
    project()
    reference = project.path / "__ui__/web-chromium/panier.json"
    original = reference.read_text()
    broken = TEST.replace("<h1>Panier</h1>", "")
    project.path.joinpath("test_pay.py").write_text(broken % ("lundi", "#ff0000"))
    project.pytester.runpytest_subprocess("-p", "no:cacheprovider").assert_outcomes(failed=1)
    with pytest.raises(SystemExit, match="Rien n'a été accepté"):
        main(["accept", "panier", "Payer", "--report", str(project.path / "ui-report")])
    assert reference.read_text() == original


def test_missing_reference_fails_in_ci(project):
    project.env.setenv("CI", "1")
    result = project()
    result.assert_outcomes(failed=1)
    assert not (project.path / "__ui__").exists()


def test_screen_name_cannot_leave_the_folder(tmp_path):
    from uisnap.store import Store
    with pytest.raises(ValueError):
        Store(tmp_path, "../secret")
