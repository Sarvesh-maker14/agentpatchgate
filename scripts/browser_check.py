"""Drive the bundled demo through the UI. Needs both dev servers and Playwright.

    python -m pip install playwright
    python scripts/browser_check.py [path to a Chromium browser]

Without a path, Playwright uses its own Chromium (python -m playwright install chromium).
Each run adds one investigation to the local database. Screenshots go to .data/.
"""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

SHOTS = Path(__file__).resolve().parents[1] / ".data"


def check(page, url: str, mode: str, timeout: int):
    page.goto(url, wait_until="networkidle")
    if mode == "local":
        page.get_by_role("button", name="Run demo").click()
    else:
        page.get_by_role("button", name="New investigation").click()
        page.get_by_label("Execution environment").select_option("sprite")
        page.get_by_role("button", name="Start investigation").click()
    page.get_by_role("button", name="Execution logs").click()
    logs = page.locator(".terminal pre")
    expect(logs).to_contain_text("OSV-Scanner", timeout=60_000)
    expect(logs).to_contain_text("corrected \u2022 APPROVE", timeout=timeout)

    # The header follows the selected candidate.
    expect(page.locator(".heading .status")).to_have_text("REJECT")
    page.screenshot(path=SHOTS / "rejected.png", full_page=True)
    page.get_by_role("combobox", name="Candidate").select_option("1")
    expect(page.locator(".heading .status")).to_have_text("APPROVE")

    page.get_by_role("tab", name="Patch", exact=True).click()
    expect(page.locator(".diff")).to_contain_text("lodash")
    page.get_by_role("tab", name="Dependencies").click()
    expect(page.locator(".react-flow__node").last).to_contain_text("lodash")
    page.screenshot(path=SHOTS / "dependencies.png")

    with page.expect_download() as download:
        page.get_by_role("link", name="JSON").click()
    report = json.loads(download.value.path().read_text(encoding="utf-8"))
    assert report["status"] == "complete", report.get("error")
    assert [c["decision"] for c in report["candidates"]] == ["REJECT", "APPROVE"]

    page.get_by_role("tab", name="Governance").first.click()
    page.get_by_role("button", name="Validate and apply").click()
    expect(page.get_by_role("status")).to_contain_text("5 rules")
    page.screenshot(path=SHOTS / "governance.png", full_page=True)

    page.get_by_role("tab", name="Comparison").click()
    page.screenshot(path=SHOTS / "comparison.png")
    page.get_by_role("button", name="Toggle theme").click()
    page.set_viewport_size({"width": 390, "height": 850})
    page.get_by_role("tab", name="Overview").click()
    page.screenshot(path=SHOTS / "light.png", full_page=True)
    assert page.evaluate("document.documentElement.scrollWidth") == 390
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("browser", nargs="?", help="path to a Chromium-based browser")
    parser.add_argument("--url", default="http://127.0.0.1:5173/app/")
    parser.add_argument("--mode", choices=("local", "sprite"), default="local")
    args = parser.parse_args()
    SHOTS.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=args.browser)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        try:
            report = check(page, args.url, args.mode, 120_000 if args.mode == "local" else 600_000)
            assert not errors, errors
        except Exception:
            page.screenshot(path=SHOTS / "failure.png", full_page=True)
            raise
        finally:
            browser.close()
    print("Passed", report["id"], f"{len(report['events'])} events")


if __name__ == "__main__":
    main()
