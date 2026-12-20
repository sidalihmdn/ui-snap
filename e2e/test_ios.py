"""Native adapter on real iOS simulators, with the demo app.

Boot one or more simulators, then from python/: uv run pytest ../e2e/test_ios.py
The first booted simulator gives the reference, the others check the same screen at another size.
"""

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from appium import webdriver
from appium.options.ios import XCUITestOptions

from uisnap import UIRegression, UISnap
from uisnap.compare import compare
from uisnap.native import capture_native

HERE = Path(__file__).parent
APP = HERE / "ios/build/Demo.app"
PORT = 4733
ENV = {**os.environ, "DEVELOPER_DIR": os.environ.get("DEVELOPER_DIR", "/Applications/Xcode.app/Contents/Developer")}
BUGS = {
    "button-cut": "cut", "button-color": "color", "button-text-color": "color", "button-veil": "color",
    "button-text": "text", "button-missing": "missing", "button-shape": "pixels",
    "icon-changed": "pixels", "icon-color": "color", "icon-missing": "pixels",
    "price-text": "text", "price-color": "color", "row-missing": "missing",
}


def booted():
    try:
        out = subprocess.run(["xcrun", "simctl", "list", "devices", "booted", "-j"], env=ENV, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return []
    return [d["udid"] for devices in json.loads(out.stdout)["devices"].values() for d in devices]


DEVICES = booted()
pytestmark = pytest.mark.skipif(not DEVICES, reason="no booted iOS simulator")


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    subprocess.run([HERE / "ios/build.sh"], check=True, env=ENV)
    log = tmp_path_factory.mktemp("appium") / "appium.log"
    with log.open("w") as out:
        process = subprocess.Popen([HERE / "node_modules/.bin/appium", "--address", "127.0.0.1", "--port", str(PORT)],
                                   cwd=HERE, env=ENV, stdout=out, stderr=out)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{PORT}/status", timeout=1)
                    break
                except OSError:
                    time.sleep(0.5)
            else:
                pytest.fail(f"Appium did not start: {log.read_text()[-2000:]}")
            yield f"http://127.0.0.1:{PORT}"
        finally:
            process.terminate()
            process.wait()


@pytest.fixture(scope="session")
def drivers(server):
    opened = {}
    for n, udid in enumerate(DEVICES):
        options = XCUITestOptions()
        options.udid = udid
        options.app = str(APP)
        options.wda_local_port = 8100 + n
        options.set_capability("appium:wdaLaunchTimeout", 400_000)
        options.new_command_timeout = 900  # opening the other simulators takes longer than the default 60 s
        opened[udid] = webdriver.Remote(server, options=options)
    yield opened
    for driver in opened.values():
        driver.quit()


def show(driver, bug=""):
    driver.terminate_app("dev.uisnap.demo")
    driver.execute_script("mobile: launchApp", {"bundleId": "dev.uisnap.demo", "arguments": ["-bug", bug or "none"]})
    return capture_native(driver)


@pytest.fixture(scope="session")
def reference(drivers):
    return show(drivers[DEVICES[0]])


@pytest.mark.parametrize("udid", DEVICES)
def test_healthy_screen_raises_nothing(drivers, reference, udid):
    assert [i.message for i in compare(reference, show(drivers[udid]), reference.images.get)] == []


@pytest.mark.parametrize("udid", DEVICES)
@pytest.mark.parametrize("bug", BUGS)
def test_bug_is_detected(drivers, reference, udid, bug):
    issues = compare(reference, show(drivers[udid], bug), reference.images.get)
    assert BUGS[bug] in {i.code for i in issues}, [i.message for i in issues]


def test_reference_files_work_on_a_device(drivers, tmp_path):
    driver = drivers[DEVICES[0]]
    show(driver)
    UISnap(tmp_path / "refs", reports=tmp_path / "reports", update=True).check(driver, "shop")
    snap = UISnap(tmp_path / "refs", reports=tmp_path / "reports")
    snap.check(driver, "shop")
    show(driver, "button-color")
    with pytest.raises(UIRegression, match="#0054FF devenue #0066FF"):
        snap.check(driver, "shop")
    assert list((tmp_path / "reports/ios").glob("shop-*.html"))
