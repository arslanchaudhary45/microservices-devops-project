"""Selenium functional tests setup.

The browser runs in the selenium/standalone-chrome container (compose
profile "testing"); pytest connects to it through SELENIUM_URL and tells
it to open FRONTEND_URL. On failure a screenshot of the page is saved to
screenshots/functional/<test>.png for debugging.
"""
import os

import pytest
from selenium import webdriver

SELENIUM_URL = os.environ.get("SELENIUM_URL", "http://localhost:4444/wd/hub")
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:5000")

SCREENSHOT_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "screenshots", "functional"
)


@pytest.fixture
def driver():
    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,900")
    browser = webdriver.Remote(command_executor=SELENIUM_URL, options=options)
    browser.implicitly_wait(5)
    yield browser
    browser.quit()


@pytest.fixture
def frontend_url():
    return FRONTEND_URL


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.when == "call" and report.failed:
        browser = item.funcargs.get("driver")
        if browser is not None:
            os.makedirs(SCREENSHOT_DIR, exist_ok=True)
            browser.save_screenshot(os.path.join(SCREENSHOT_DIR, f"{item.name}.png"))
