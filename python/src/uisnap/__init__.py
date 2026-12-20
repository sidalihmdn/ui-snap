"""Visual regression testing by element, for Playwright pages and native Appium apps."""

from .capture import UnstableScreen
from .compare import Issue
from .snapshot import UIRegression, UISnap

__all__ = ["Issue", "UIRegression", "UISnap", "UnstableScreen"]
