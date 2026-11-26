"""Selenium bot for OrangeHRM. Called only from the Flask dashboard."""
import csv
import logging
import os
import re
import time
from datetime import datetime
from logging.handlers import RotatingFileHandler

from selenium import webdriver
from selenium.common.exceptions import (
    ElementClickInterceptedException, NoSuchElementException,
    StaleElementReferenceException, TimeoutException, WebDriverException,
)
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

BASE_URL = "https://opensource-demo.orangehrmlive.com"
CSV_PATH = "output/employees.csv"
MAX_PAGES = 10  # safety cap for pagination

os.makedirs("logs", exist_ok=True)
os.makedirs("output", exist_ok=True)

log = logging.getLogger("rpa")
if not log.handlers:
    log.setLevel(logging.INFO)
    handler = RotatingFileHandler("logs/automation.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    log.addHandler(handler)


class AutomationError(Exception):
    """Business-level failure with a message that is safe to show to the user."""


def validate(data):
    """Server-side validation. Returns a list of error strings."""
    errors = []
    if not data.get("username", "").strip():
        errors.append("Username is required.")
    if not data.get("password", ""):
        errors.append("Password is required.")
    for key, label in (("first_name", "First name"), ("last_name", "Last name")):
        value = data.get(key, "").strip()
        if not value:
            errors.append(f"{label} is required.")
        elif not re.fullmatch(r"[A-Za-z][A-Za-z .'-]{0,29}", value):
            errors.append(f"{label} may contain letters only (max 30 characters).")
    if not re.fullmatch(r"[A-Za-z0-9]{1,10}", data.get("emp_id", "").strip()):
        errors.append("Employee ID must be 1-10 letters or digits.")
    return errors


def _build_driver():
    opts = Options()
    if os.getenv("HEADLESS", "false").lower() == "true":
        opts.add_argument("--headless=new")
    opts.add_argument("--start-maximized")
    opts.add_argument("--window-size=1600,1000")
    return webdriver.Chrome(options=opts)  # Selenium Manager fetches the driver


def _wait_loader(driver, wait):
    """OrangeHRM shows a loader/spinner that can block clicks and re-render fields."""
    wait.until(EC.invisibility_of_element_located(
        (By.CSS_SELECTOR, ".oxd-form-loader, .oxd-loading-spinner")))


def _click(driver, wait, locator):
    """Click that survives stale elements and overlays (retry, then JS click)."""
    for _ in range(3):
        try:
            wait.until(EC.element_to_be_clickable(locator)).click()
            return
        except (StaleElementReferenceException, ElementClickInterceptedException):
            time.sleep(0.5)
    driver.execute_script("arguments[0].click();", driver.find_element(*locator))


def _type(driver, wait, locator, text, clear=False):
    """Type into a field, re-finding it if the page re-renders."""
    for attempt in range(3):
        try:
            el = wait.until(EC.visibility_of_element_located(locator))
            if clear:
                el.click()
                el.send_keys(Keys.END)
                el.send_keys(Keys.BACKSPACE * 20)  # works on Windows, Mac and Linux
            el.send_keys(text)
            return
        except StaleElementReferenceException:
            if attempt == 2:
                raise
            time.sleep(0.5)


def _screenshot(driver):
    if driver:
        path = f"logs/error_{datetime.now():%Y%m%d_%H%M%S}.png"
        try:
            driver.save_screenshot(path)
            log.info("Error screenshot saved: %s", path)
        except WebDriverException:
            pass


def _extract_page_rows(driver, wait):
    wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, ".oxd-table-card")))
    wait.until(EC.invisibility_of_element_located((By.CSS_SELECTOR, ".oxd-loading-spinner")))
    rows = []
    for card in driver.find_elements(By.CSS_SELECTOR, ".oxd-table-card"):
        cells = [c.text.strip() for c in card.find_elements(By.CSS_SELECTOR, "div[role='cell']")]
        if len(cells) >= 7:
            rows.append({
                "id": cells[1], "first_name": cells[2], "last_name": cells[3],
                "job_title": cells[4], "status": cells[5], "sub_unit": cells[6],
                "supervisor": cells[7] if len(cells) > 7 else "",
            })
    return rows


def _extract_all_rows(driver, wait, step):
    employees = []
    for page in range(1, MAX_PAGES + 1):
        employees.extend(_extract_page_rows(driver, wait))
        next_btns = driver.find_elements(By.XPATH, "//button[.//i[contains(@class,'bi-chevron-right')]]")
        if not next_btns:
            break
        first_card = driver.find_element(By.CSS_SELECTOR, ".oxd-table-card")
        next_btns[0].click()
        try:
            wait.until(EC.staleness_of(first_card))
        except TimeoutException:
            break
        step(f"Read page {page} of employee list")
    # de-duplicate while preserving order, then number rows by extraction order
    seen, unique = set(), []
    for e in employees:
        key = (e["id"], e["first_name"], e["last_name"])
        if key not in seen:
            seen.add(key)
            unique.append(e)
    for i, e in enumerate(unique, start=1):
        e["seq"] = i  # higher seq = added later (OrangeHRM lists oldest first)
    return unique


def _save_csv(rows):
    fields = ["id", "first_name", "last_name", "job_title", "status", "sub_unit", "supervisor"]
    with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def run_automation(username, password, first_name, last_name, emp_id):
    started = time.time()
    result = {
        "success": False, "message": "", "duration": 0,
        "employee": {"first_name": first_name, "last_name": last_name, "emp_id": emp_id},
        "employees": [], "steps": [], "csv_file": None,
    }

    def step(msg, level="ok"):
        getattr(log, "error" if level == "fail" else "info")(msg)
        result["steps"].append({"time": datetime.now().strftime("%H:%M:%S"), "text": msg, "level": level})

    driver = None
    try:
        driver = _build_driver()
        wait = WebDriverWait(driver, int(os.getenv("WAIT_TIME", "20")))

        driver.get(f"{BASE_URL}/web/index.php/auth/login")
        wait.until(EC.visibility_of_element_located((By.NAME, "username")))
        step("Opened OrangeHRM")

        driver.find_element(By.NAME, "username").send_keys(username)
        driver.find_element(By.NAME, "password").send_keys(password)
        driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        try:
            wait.until(EC.url_contains("dashboard"))
        except TimeoutException:
            raise AutomationError("Login failed. Check the username and password.")
        step(f"Logged in as {username}")

        wait.until(EC.element_to_be_clickable((By.XPATH, "//span[text()='PIM']"))).click()
        wait.until(EC.url_contains("pim"))
        step("Opened PIM section")

        # Open the Add Employee form directly: more reliable than clicking the tab
        driver.get(f"{BASE_URL}/web/index.php/pim/addEmployee")
        wait.until(EC.visibility_of_element_located((By.NAME, "firstName")))
        _wait_loader(driver, wait)
        step("Opened Add Employee form")

        _type(driver, wait, (By.NAME, "firstName"), first_name)
        _type(driver, wait, (By.NAME, "lastName"), last_name)
        _type(driver, wait, (By.XPATH,
              "//label[normalize-space()='Employee Id']"
              "/ancestor::div[contains(@class,'oxd-input-group')]//input"), emp_id, clear=True)
        _click(driver, wait, (By.CSS_SELECTOR, "button[type='submit']"))
        step(f"Submitted employee {first_name} {last_name} (ID {emp_id})")

        try:
            wait.until(EC.url_contains("viewPersonalDetails"))
        except TimeoutException:
            raise AutomationError("Employee was not created. The Employee ID probably already exists.")
        step("Verified: employee created")

        driver.get(f"{BASE_URL}/web/index.php/pim/viewEmployeeList")
        result["employees"] = _extract_all_rows(driver, wait, step)
        step(f"Extracted {len(result['employees'])} employee records")
        if result["employees"]:
            _save_csv(result["employees"])
            result["csv_file"] = CSV_PATH
            step(f"Saved {CSV_PATH}")

        wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".oxd-userdropdown-tab"))).click()
        wait.until(EC.element_to_be_clickable((By.XPATH, "//a[text()='Logout']"))).click()
        wait.until(EC.url_contains("auth/login"))
        step("Logged out")

        result["success"] = True
        result["message"] = "Automation completed successfully."

    except AutomationError as e:
        result["message"] = str(e)
        step(str(e), "fail")
        _screenshot(driver)
    except TimeoutException as e:
        result["message"] = "A page element did not load in time. The demo site may be slow; try again."
        step(result["message"], "fail")
        log.error("TimeoutException: %s", e)
        _screenshot(driver)
    except (ElementClickInterceptedException, StaleElementReferenceException, NoSuchElementException) as e:
        result["message"] = f"The page layout changed or an element was blocked ({type(e).__name__}). Please run again."
        step(result["message"], "fail")
        log.error("%s: %s", type(e).__name__, (e.msg or "")[:300])
        _screenshot(driver)
    except WebDriverException as e:
        result["message"] = f"Browser error: {(e.msg or type(e).__name__).splitlines()[0][:150]}"
        step(result["message"], "fail")
        log.error("WebDriverException: %s", e)
        _screenshot(driver)
    except Exception as e:  # last-resort guard so the dashboard never crashes
        result["message"] = f"Unexpected error: {e}"
        step(result["message"], "fail")
        log.exception("Unexpected error")
        _screenshot(driver)
    finally:
        if driver:
            driver.quit()
            log.info("Browser closed")
        result["duration"] = round(time.time() - started, 1)
    return result
