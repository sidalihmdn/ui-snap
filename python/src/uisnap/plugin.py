"""pytest integration: the `ui_snapshot` fixture and the --ui-update option."""

import os
import platform
import warnings
from pathlib import Path

import pytest

from . import report
from .capture import UnstableScreen, capture
from .compare import compare
from .store import Store


def pytest_addoption(parser):
    parser.addoption("--ui-update", action="store_true", help="Replace the UI references with the current screens")
    parser.addini("ui_widths", "Screen widths to check, in CSS pixels", type="args", default=[])
    parser.addini("ui_breakpoints", "Widths where the layout changes", type="args", default=["768", "1024"])


class UISnapshot:
    def __init__(self, config, test_file: Path):
        self.update = config.getoption("--ui-update")
        self.widths = [int(w) for w in config.getini("ui_widths")]
        self.breakpoints = [int(b) for b in config.getini("ui_breakpoints")]
        self.root = test_file.parent / "__ui__"
        self.reports = config.rootpath / "ui-report"

    def check(self, page, name, ignore=(), widths=None):
        """Compare the page with its reference at every width, then fail once with all the issues."""
        __tracebackhide__ = True
        browser = page.context.browser
        kind = browser.browser_type.name if browser else "chromium"
        env = {"os": platform.system(), "browser": f"{kind} {browser.version if browser else '?'}"}
        store = Store(self.root / f"web-{kind}", name)
        initial = page.viewport_size
        failures = []
        try:
            for width in widths or self.widths or [None]:
                if width and initial:
                    page.set_viewport_size({"width": width, "height": initial["height"]})
                failures += self._check_one(page, store, name, kind, env, ignore)
        finally:
            if initial:
                page.set_viewport_size(initial)
        if failures:
            if store.env and store.env != env:
                failures.append(f"Attention : référence créée avec {store.env}, test lancé avec {env}. Le rendu peut différer.")
            pytest.fail("\n".join(failures), pytrace=False)

    def _check_one(self, page, store, name, kind, env, ignore):
        current = capture(page, ignore)
        reference = store.nearest(current.width, self.breakpoints)
        if self.update or reference is None:
            if not self.update and os.environ.get("CI"):
                return [f"{name} à {current.width} px : aucune référence. La créer avec --ui-update."]
            again = capture(page, ignore)
            moving = compare(current, again, current.images.get)
            if moving:
                raise UnstableScreen("Écran instable, à figer ou à passer dans ignore=[...] :\n"
                                     + "\n".join(f"  - {i.message}" for i in moving))
            store.save(current, env)
            if not self.update:
                warnings.warn(f"Référence créée pour {name} à {current.width} px : à relire avant commit", stacklevel=3)
            return []
        issues = compare(reference, current, store.load_image)
        if not issues:
            return []
        path = self.reports / f"web-{kind}" / f"{name}-{current.width}.html"
        title = f"{name} à {current.width} px (référence : {reference.width} px)"
        report.write(path, title, issues, store.load_image, current)
        return [f"{title} : {len(issues)} anomalie(s)", *(f"  - {i.message}" for i in issues), f"  Rapport : {path}"]


@pytest.fixture
def ui_snapshot(request):
    return UISnapshot(request.config, request.path)
