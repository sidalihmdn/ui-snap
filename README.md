# UI Snap

Visual regression testing for web and native mobile apps, with Playwright, Appium and pytest.

UI Snap compares the **elements** of a screen (text, color, shape, icon, relative position) instead of one full screenshot. The same reference works at several screen sizes.

![Elements recorded on an iPhone screen, and the image stored for each one](docs/overview.png)

It reports what changed in plain words: a button cut by the screen edge, a wrong color, a missing or replaced icon, a changed text, a removed row. Messages are in French for now:

```
bouton « Payer » : coupé de 44 px à droite
bouton « Payer » : couleur de fond #0054FF devenue #0066FF
```

**Status: prototype, not published on PyPI yet.** Playwright for Python (sync API) is tested on real pages. The Appium adapter is tested on iOS simulators (iPhone 17e, 18 Pro and 18 Pro Max, iOS 27.3) with a small SwiftUI app. Android is only tested with a fake driver, and **no physical device** has been used yet.

## Install

```bash
pip install "uisnap @ git+https://github.com/sidalihmdn/ui-snap#subdirectory=python"
```

For native apps:

```bash
pip install "uisnap[appium] @ git+https://github.com/sidalihmdn/ui-snap#subdirectory=python"
```

The package is both a pytest plugin and a plain Python library.

## Use it with pytest

The `ui_snapshot` fixture is available as soon as the package is installed.

```python
def test_checkout(page, ui_snapshot):
    page.goto("http://localhost:3000/checkout")
    ui_snapshot.check(page, "checkout", ignore=["[data-testid=date]"])
```

With Appium, on a native iOS or Android app:

```python
def test_checkout(driver, ui_snapshot):
    driver.find_element(AppiumBy.ACCESSIBILITY_ID, "cart").click()
    ui_snapshot.check(driver, "checkout", ignore=["date"])  # accessibility id or resource-id
```

`page` comes from `pytest-playwright` or your own fixture; `driver` is your own Appium fixture. Configuration in `pyproject.toml`:

```toml
[tool.pytest.ini_options]
ui_widths = ["390", "820", "1280"]   # widths to test
ui_breakpoints = ["768", "1024"]     # widths where your layout changes
```

- **First run**: creates the reference in `__ui__/`. Review it, then commit it. If the `CI` variable is set, the test fails instead.
- **One intended change**: `uisnap accept checkout "#0055FF"` accepts only the issues of the last failure whose message contains this text (element name, color) or whose `data-testid` matches. The command refuses if another issue would be hidden.
- **Many intended changes**: `pytest --ui-update`, then review the Git diff. This accepts **every** difference in the tests you run.
- **Failure**: a before/after HTML report is written to `ui-report/`.

## Use it as a library

Same checks without pytest: in a script, `unittest`, `behave`...

```python
from playwright.sync_api import sync_playwright
from uisnap import UIRegression, UISnap

snap = UISnap("snapshots", reports="ui-report", widths=[390, 1280])  # update=True replaces the references

with sync_playwright() as p:
    page = p.chromium.launch().new_page()
    page.goto("http://localhost:3000/checkout")
    try:
        snap.check(page, "checkout")
    except UIRegression as error:  # an AssertionError
        for issue in error.issues:
            print(issue.code, issue.message)
```

The first call creates the reference and emits a warning. An Appium driver works in place of `page`. A screen that never stops moving raises `UnstableScreen`.

## How references are chosen

A width that was never captured is compared with the closest reference between the same breakpoints, so `ui_breakpoints` must match your CSS.

References contain the texts and images of the screen: use fake test data.

## Native apps

- One reference per platform: `__ui__/ios/` and `__ui__/android/`. The tested size is the size of the device.
- Without `ui_breakpoints`, the limits are 600 and 840 points on mobile, 768 and 1024 px on the web.
- Appium does not give styles: colors and shapes are measured on the screenshot. The status bar is masked.
- Only the visible part of the screen is checked. On a screen of another height, rows missing **at the end of a list** are not reported, because they may be further down.
- Android does not say how much of an element is cut: the message says that it touches the screen edge.
- Containers without text or action (cards, backgrounds) are not compared themselves, only their content.
- Web views must be tested outside this mode: `check()` refuses a `WEBVIEW` context.

## Known limits

- Rendering depends on the OS and the browser: create references in the same environment as your CI.
- At a width that was never captured, a few false alarms remain possible. Text is compared there by its words, style and amount of ink, not pixel by pixel. At the reference width, the comparison is strict.
- The content of iframes is only compared as an image. JavaScript animations must be frozen or ignored.
- A page of 3,500 to 4,000 elements needs about 300 MB and several seconds per capture, mostly spent in the browser.

## Development

```bash
cd python && uv sync && uv run playwright install chromium && uv run pytest -n 4
```

To test the native adapter on iOS simulators (Xcode required), boot one or more of them. The first one gives the reference, the others are checked against it:

```bash
cd e2e && npm ci
cd ../python && uv run pytest ../e2e/test_ios.py
```

One repository for every language, because they share the reference format and the collector.

| Folder | Content |
|---|---|
| `python/` | Python package, current engine |
| `python/src/uisnap/collector.js` | script injected in the page, reusable as is by the future JavaScript package |
| `e2e/` | SwiftUI demo app with 13 defects, and tests on real iOS simulators |
| `core/`, `js/` | planned: Rust engine, npm package |

## License

[MIT](LICENSE)
