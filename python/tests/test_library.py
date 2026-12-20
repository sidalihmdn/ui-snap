"""The library alone, the way a script or another test framework uses it."""

import subprocess
import sys

import pytest

from uisnap import UIRegression, UISnap

PAGE = '<body style="background:#fff"><h1>Panier</h1><button style="background:%s;border:0;padding:12px">Payer</button></body>'


@pytest.fixture
def page(browser, monkeypatch):
    monkeypatch.delenv("CI", raising=False)
    page = browser.new_page(viewport={"width": 400, "height": 600})
    page.set_content(PAGE % "#0055ff")
    yield page
    page.close()


def test_create_pass_fail_update(page, tmp_path):
    folder, reports = tmp_path / "refs", tmp_path / "reports"
    snap = UISnap(folder, reports=reports)
    with pytest.warns(UserWarning, match="Référence créée") as caught:
        snap.check(page, "panier")
    assert caught[0].filename == __file__
    snap.check(page, "panier")

    page.set_content(PAGE % "#ff0000")
    with pytest.raises(UIRegression, match="#0055FF devenue #FF0000") as error:
        snap.check(page, "panier")
    assert [i.code for i in error.value.issues] == ["color"]
    assert (reports / "web-chromium/panier-400.html").exists()

    UISnap(folder, reports=reports, update=True).check(page, "panier")
    snap.check(page, "panier")


def test_missing_reference_fails_in_ci(page, tmp_path, monkeypatch):
    monkeypatch.setenv("CI", "1")
    with pytest.raises(UIRegression, match="aucune référence"):
        UISnap(tmp_path / "refs", reports=tmp_path / "reports").check(page, "panier")
    assert not (tmp_path / "refs").exists()


def test_import_does_not_need_pytest():
    code = "import sys; sys.modules['pytest'] = None; from uisnap import UISnap; UISnap()"
    subprocess.run([sys.executable, "-c", code], check=True)


def test_mask_stops_at_its_edge(page, tmp_path):
    """What touches an ignored element must still be captured whole."""
    from uisnap.capture import capture
    page.set_content('<body style="margin:0;background:#fff"><div id="date" style="height:20px">x</div>'
                     '<button style="display:block;border:0;width:100px;height:40px;background:#0055ff">Payer</button></body>')
    shot = capture(page, ["#date"])
    button = next(i for i in shot.items if i["tag"] == "button")
    assert shot.images[button["image"]].getpixel((50, 0)) == (0, 85, 255)
