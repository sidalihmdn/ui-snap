"""The library entry point: compare a live screen with its saved reference."""

import os
import platform
import warnings
from pathlib import Path

from . import report
from .capture import UnstableScreen, capture
from .compare import Issue, compare
from .native import capture_native, is_native, platform_of
from .store import Store


class UIRegression(AssertionError):
    """The screen differs from its reference, or has no reference in CI. `issues` lists the differences."""

    def __init__(self, message: str, issues: list[Issue]):
        super().__init__(message)
        self.issues = issues


class UISnap:
    """References live in `folder`, before/after reports of failed checks in `reports`."""

    def __init__(self, folder="__ui__", *, reports="ui-report", widths=(), breakpoints=(), update=False):
        self.folder = Path(folder).resolve()  # `uisnap accept` may run from another directory
        self.reports = Path(reports).resolve()
        self.widths = list(widths)
        self.breakpoints = list(breakpoints)
        self.update = update

    def check(self, page, name, ignore=(), widths=None) -> None:
        """Compare the screen with its reference at every width, then raise UIRegression once with all the issues.

        `page` is a Playwright page, or an Appium driver on a native app. With Appium, `ignore` lists
        accessibility ids or resource ids, and the screen size is the one of the device.
        """
        __tracebackhide__ = True  # pytest then points at the caller's line
        native = is_native(page)
        if native:
            if widths:
                raise ValueError("widths n'existe pas sur une app native : lancer le test sur un autre appareil.")
            folder = platform_of(page)
            env = {"os": f"{folder} {page.capabilities.get('platformVersion', '?')}"}
        else:
            browser = page.context.browser
            kind = browser.browser_type.name if browser else "chromium"
            folder = f"web-{kind}"
            env = {"os": platform.system(), "browser": f"{kind} {browser.version if browser else '?'}"}
        take = capture_native if native else capture
        # Usual limits: phone / tablet / desktop on the web, window size classes on mobile.
        breakpoints = self.breakpoints or ([600, 840] if native else [768, 1024])
        store = Store(self.folder / folder, name)
        pending = Store(self.reports / folder / "pending", name)
        pending.delete()
        pending.captures.clear()
        initial = None if native else page.viewport_size
        failures, issues = [], []
        try:
            for width in [None] if native else widths or self.widths or [None]:
                if width and initial:
                    page.set_viewport_size({"width": width, "height": initial["height"]})
                lines, found = self._check_one(lambda: take(page, ignore), store, pending, name, env, breakpoints)
                failures += lines
                issues += found
        finally:
            if initial:
                page.set_viewport_size(initial)
        if failures:
            if store.env and store.env != env:
                failures.append(f"Attention : référence créée avec {store.env}, test lancé avec {env}. Le rendu peut différer.")
            raise UIRegression("\n".join(failures), issues)

    def _check_one(self, take, store, pending, name, env, breakpoints) -> tuple[list[str], list[Issue]]:
        current = take()
        reference = store.nearest(current, breakpoints)
        if self.update or reference is None:
            if not self.update and os.environ.get("CI"):
                return [f"{name} à {current.key} px : aucune référence. La créer avec --ui-update (pytest) ou update=True."], []
            again = take()
            moving = compare(current, again, current.images.get)
            if moving:
                raise UnstableScreen("Écran instable, à figer ou à passer dans ignore=[...] :\n"
                                     + "\n".join(f"  - {i.message}" for i in moving))
            store.save(current, env)
            if not self.update:
                warnings.warn(f"Référence créée pour {name} à {current.key} px : à relire avant commit", stacklevel=3)
            return [], []
        issues = compare(reference, current, store.load_image)
        if not issues:
            return [], []
        pending.save(current, {**env, "reference": str(store.path.parent)})
        path = pending.path.parent.parent / f"{name}-{current.key}.html"
        title = f"{name} à {current.key} px (référence : {reference.key} px)"
        report.write(path, title, issues, store.load_image, current)
        return [f"{title} : {len(issues)} anomalie(s)", *(f"  - {i.message}" for i in issues), f"  Rapport : {path}"], issues
