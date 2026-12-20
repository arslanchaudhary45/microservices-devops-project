"""Functional tests for the Notes frontend, driven through a real browser."""
import uuid

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


def wait_for_text(driver, text, timeout=10):
    WebDriverWait(driver, timeout).until(
        EC.text_to_be_present_in_element((By.TAG_NAME, "body"), text)
    )


def test_home_page_loads(driver, frontend_url):
    driver.get(frontend_url)
    assert "Notes App" in driver.title
    heading = driver.find_element(By.TAG_NAME, "h1")
    assert heading.text == "Notes"


def test_add_note(driver, frontend_url):
    title = f"Selenium note {uuid.uuid4().hex[:8]}"
    driver.get(frontend_url)
    driver.find_element(By.NAME, "title").send_keys(title)
    driver.find_element(By.NAME, "content").send_keys("Added by the Selenium functional test")
    driver.find_element(By.XPATH, "//button[text()='Add Note']").click()
    wait_for_text(driver, title)


def test_delete_note(driver, frontend_url):
    title = f"Delete me {uuid.uuid4().hex[:8]}"
    driver.get(frontend_url)
    driver.find_element(By.NAME, "title").send_keys(title)
    driver.find_element(By.NAME, "content").send_keys("This note will be deleted")
    driver.find_element(By.XPATH, "//button[text()='Add Note']").click()
    wait_for_text(driver, title)

    # Find the Delete button inside this note's card and click it.
    card = driver.find_element(By.XPATH, f"//div[contains(@class,'note')][.//h3[text()='{title}']]")
    card.find_element(By.XPATH, ".//button[text()='Delete']").click()
    WebDriverWait(driver, 10).until_not(
        EC.text_to_be_present_in_element((By.TAG_NAME, "body"), title)
    )
