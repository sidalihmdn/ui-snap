"""pytest integration: the `ui_snapshot` fixture and the --ui-update option."""

import pytest

from .snapshot import UISnap


def pytest_addoption(parser):
    parser.addoption("--ui-update", action="store_true", help="Replace the UI references with the current screens")
    parser.addini("ui_widths", "Screen widths to check, in CSS pixels", type="args", default=[])
    parser.addini("ui_breakpoints", "Widths where the layout changes", type="args", default=[])


@pytest.fixture
def ui_snapshot(request) -> UISnap:
    config, folder = request.config, request.path.parent
    reports = config.rootpath / "ui-report"
    if folder.is_relative_to(config.rootpath):
        reports /= folder.relative_to(config.rootpath)
    return UISnap(folder / "__ui__", reports=reports, update=config.getoption("--ui-update"),
                  widths=map(int, config.getini("ui_widths")), breakpoints=map(int, config.getini("ui_breakpoints")))
