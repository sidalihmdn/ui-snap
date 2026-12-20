"""Native adapter, checked on the fake driver: same bugs, on the reference device and on others."""

import pytest
from fake_appium import FakeDriver, find

from uisnap.compare import compare
from uisnap.native import capture_native

DEVICES = {
    "iOS": [(402, 874, 3), (375, 667, 2), (440, 956, 3)],
    "Android": [(411, 914, 2.625), (360, 800, 3), (412, 732, 3.5)],
}
CASES = [(p, d) for p, devices in DEVICES.items() for d in devices]


def put(ident, n=0, **values):
    return lambda widgets, width: find(widgets, ident, n).update(values)


def shift(ident, dx=0, dy=0, n=0):
    def change(widgets, width):
        box = find(widgets, ident, n)["box"]
        box[0] += dx
        box[1] += dy
    return change


def remove(ident):
    def change(widgets, width):
        widgets[:] = [w for w in widgets if w["id"] != ident]
    return change


def remove_row(widgets, width):
    rows = find(widgets, "list")["children"]
    del rows[3:6]


BUGS = {
    "button off screen": ("cut", shift("pay", dx=60)),
    "button color": ("color", put("pay", fill="#0066ff")),
    "button under a veil": ("color", put("pay", veil=True)),
    "button text color": ("color", put("pay", color="#222222")),
    "button text": ("text", put("pay", text="Valider")),
    "button removed": ("missing", remove("pay")),
    "price color": ("color", put("row_price", color="#cc2222")),
    "price text": ("text", put("row_price", text="94 €")),
    "icon replaced": ("pixels", put("menu", shape="cross")),
    "icon not drawn": ("pixels", put("menu", shape="none")),
    "icon color": ("color", put("menu", color="#cc2222")),
    "image not drawn": ("pixels", put("banner", color="#dde3f0")),
    "switch state": ("state", put("row_switch", on=False)),
    "row removed": ("missing", remove_row),
    "title over the menu": ("layout", lambda w, width: find(w, "title").update(box=[width - 100, 64, 90, 30])),
}


@pytest.fixture(scope="module")
def references():
    return {p: capture_native(FakeDriver(p, *devices[0])) for p, devices in DEVICES.items()}


def messages(references, platform, device, change=None):
    reference = references[platform]
    return compare(reference, capture_native(FakeDriver(platform, *device, change)), reference.images.get)


@pytest.mark.parametrize("platform,device", CASES)
def test_healthy_screen_raises_nothing(references, platform, device):
    assert [i.message for i in messages(references, platform, device)] == []


@pytest.mark.parametrize("platform,device", CASES)
@pytest.mark.parametrize("bug", BUGS)
def test_bug_is_detected(references, platform, device, bug):
    code, change = BUGS[bug]
    issues = messages(references, platform, device, change)
    assert code in {i.code for i in issues}, [i.message for i in issues]


def test_status_bar_mask_stops_at_its_edge(references):
    def move_up(widgets, width):  # the menu then starts right where the bar ends
        for ident in ("title", "menu"):
            find(widgets, ident)["box"][1] -= 8
    assert [i.message for i in messages(references, "iOS", (440, 956, 3), move_up)] == []


def test_web_context_is_refused():
    driver = FakeDriver("iOS", 402, 874, 3)
    driver.current_context = "WEBVIEW_1"
    with pytest.raises(ValueError, match="NATIVE_APP"):
        capture_native(driver)


def test_ignored_element_is_not_compared(references):
    change = put("banner", color="#ff0000")
    reference = capture_native(FakeDriver("iOS", 402, 874, 3), ["banner"])
    current = capture_native(FakeDriver("iOS", 402, 874, 3, change), ["banner"])
    assert compare(reference, current, reference.images.get) == []


NATIVE_TEST = """
import sys
sys.path.insert(0, {folder!r})
from fake_appium import FakeDriver, find
def test_shop(ui_snapshot):
    driver = FakeDriver("iOS", {size}, 3, lambda w, _: find(w, "pay").update(fill={fill!r}))
    ui_snapshot.check(driver, "boutique")
"""


def test_plugin_accepts_an_appium_driver(pytester, monkeypatch):
    from pathlib import Path
    monkeypatch.delenv("CI", raising=False)

    def run(size="402, 874", fill="#0055ff"):
        pytester.makepyfile(test_shop=NATIVE_TEST.format(folder=str(Path(__file__).parent), size=size, fill=fill))
        return pytester.runpytest_subprocess("-p", "no:cacheprovider")
    run().assert_outcomes(passed=1, warnings=1)
    assert '"402x874"' in (pytester.path / "__ui__/ios/boutique.json").read_text()
    run().assert_outcomes(passed=1)
    run(size="440, 956").assert_outcomes(passed=1)
    broken = run(fill="#ff0000")
    broken.assert_outcomes(failed=1)
    broken.stdout.fnmatch_lines(["*Payer*#0055FF*#FF0000*"])
    assert (pytester.path / "ui-report/ios/boutique-402x874.html").exists()
