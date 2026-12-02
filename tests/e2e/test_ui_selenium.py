"""End-to-end browser tests. The server runs in fake mode, so no model or API key is needed."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / "samples" / "how_tea_is_made.md"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = free_port()
    env = {**os.environ, "AUDIOBOOK_FAKE": "1", "AUDIOBOOK_DATA": str(tmp_path_factory.mktemp("data"))}
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:create_app", "--factory", "--port", str(port)],
                            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(url + "/api/info")
            break
        except OSError:
            time.sleep(0.2)
    else:
        proc.kill()
        pytest.fail("server did not start")
    yield url
    proc.terminate()
    proc.wait()


@pytest.fixture(scope="module")
def browser():
    options = webdriver.ChromeOptions()
    for flag in ("--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--window-size=1280,1000"):
        options.add_argument(flag)
    driver = webdriver.Chrome(options=options)
    yield driver
    driver.quit()


def wait(driver, seconds=15):
    return WebDriverWait(driver, seconds)


def open_page(browser, server):
    browser.get(server)
    wait(browser).until(lambda d: d.find_elements(By.CSS_SELECTOR, "#voices .voice"))


def test_page_loads_with_modes_and_voices(browser, server):
    open_page(browser, server)
    assert browser.find_element(By.TAG_NAME, "h1").text == "Audiobook Builder"
    assert len(browser.find_elements(By.CSS_SELECTOR, "#modes .mode")) == 3
    assert len(browser.find_elements(By.CSS_SELECTOR, "#voices .voice")) == 4
    assert not browser.find_element(By.ID, "go").is_enabled()


def test_switching_language_changes_voices(browser, server):
    open_page(browser, server)
    browser.find_element(By.CSS_SELECTOR, '#lang button[data-v="en"]').click()
    wait(browser).until(lambda d: "US female" in d.find_element(By.ID, "voices").text)


def test_custom_mode_needs_instructions(browser, server):
    open_page(browser, server)
    browser.find_element(By.ID, "file").send_keys(str(SAMPLE))
    assert browser.find_element(By.ID, "go").is_enabled()
    browser.find_element(By.CSS_SELECTOR, '#modes input[value="custom"]').click()
    assert browser.find_element(By.ID, "customBox").is_displayed()
    assert not browser.find_element(By.ID, "go").is_enabled()
    browser.find_element(By.ID, "instructions").send_keys("Make it a short quiz")
    assert browser.find_element(By.ID, "go").is_enabled()


def test_build_play_read_script_and_delete(browser, server):
    open_page(browser, server)
    browser.find_element(By.CSS_SELECTOR, '#lang button[data-v="en"]').click()
    wait(browser).until(lambda d: "US female" in d.find_element(By.ID, "voices").text)
    browser.find_element(By.ID, "file").send_keys(str(SAMPLE))
    browser.find_element(By.CSS_SELECTOR, '#modes input[value="listener"]').click()
    browser.find_element(By.ID, "title").send_keys("Tea notes")
    browser.find_element(By.ID, "go").click()

    book = wait(browser, 30).until(EC.presence_of_element_located((By.CSS_SELECTOR, "#books .book")))
    assert book.find_element(By.CSS_SELECTOR, ".book-title").text == "Tea notes"
    assert "Done" in browser.find_element(By.ID, "status").text
    assert "English" in book.find_element(By.CSS_SELECTOR, ".meta").text
    assert book.find_element(By.TAG_NAME, "audio").get_attribute("src").endswith("/audio")

    book.find_element(By.CSS_SELECTOR, ".toggle").click()
    assert "Camellia sinensis" in book.find_element(By.CSS_SELECTOR, ".script").text

    lines = book.find_elements(By.CSS_SELECTOR, ".script p")
    lines[1].click()
    assert "now" in lines[1].get_attribute("class")
    assert browser.execute_script("return arguments[0].currentTime", book.find_element(By.TAG_NAME, "audio")) > 0

    book.find_element(By.CSS_SELECTOR, ".change").click()
    options = book.find_elements(By.CSS_SELECTOR, ".revoice select option")
    assert len(options) == 3 and "US female" not in [o.text.split(",")[0] for o in options]   # same language, other voices
    options[0].click()
    book.find_element(By.CSS_SELECTOR, ".revoice button").click()
    wait(browser, 30).until(lambda d: len(d.find_elements(By.CSS_SELECTOR, "#books .book")) == 2)
    titles = [t.text for t in browser.find_elements(By.CSS_SELECTOR, "#books .book-title")]
    assert "Tea notes" in titles and any(t.startswith("Tea notes (") for t in titles)

    for _ in range(2):
        browser.find_element(By.CSS_SELECTOR, "#books .book .del").click()
        browser.switch_to.alert.accept()
        time.sleep(0.5)
    wait(browser).until(lambda d: not d.find_elements(By.CSS_SELECTOR, "#books .book"))


def test_unsupported_file_is_refused_in_the_browser(browser, server, tmp_path):
    bad = tmp_path / "photo.png"
    bad.write_bytes(b"\x89PNG")
    open_page(browser, server)
    browser.find_element(By.ID, "file").send_keys(str(bad))
    assert "not supported" in browser.find_element(By.ID, "status").text
    assert not browser.find_element(By.ID, "go").is_enabled()
