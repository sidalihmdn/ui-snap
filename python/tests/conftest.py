from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

pytest_plugins = ["pytester"]


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def shop(browser):
    page = browser.new_page(viewport={"width": 390, "height": 800})
    page.goto(Path(__file__).with_name("shop.html").as_uri())
    yield page
    page.close()
