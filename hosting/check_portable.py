#!/usr/bin/env python3
"""Exercise the embedded and HTTP forms with Chromium (requires Playwright)."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import threading
import time

from playwright.sync_api import sync_playwright

DIST = Path(__file__).resolve().parent / "dist"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *_):
        pass


def click_evidence(page, expected_path):
    with page.expect_popup() as nav:
        page.locator(".source-link").first.click()
    evidence = nav.value
    evidence.wait_for_selector(".portable-evidence-note")
    assert expected_path in evidence.url
    assert "Fictional careers listing" in evidence.locator("main").inner_text()
    evidence.close()


def main():
    with TemporaryDirectory() as working, sync_playwright() as pw:
        root = Path(working)
        for name in ("published", "embedded"):
            (root / name).mkdir()
            shutil.copy(DIST / "index.html", root / name)
        source = root / "published" / "demo_records.json"
        shutil.copy(DIST / source.name, source)
        handler = partial(QuietHandler, directory=working)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        exe = os.environ.get("CHROMIUM_BIN") or shutil.which("chromium")
        browser = pw.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        errors = []
        try:
            page = browser.new_page(viewport={"width": 1440, "height": 820})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base + "/published/")
            page.wait_for_selector("#records tr")
            assert page.locator("#count-accounts").inner_text() == "3"
            assert page.locator("#count-evidence").inner_text() == "4"
            assert page.locator("#count-undated").inner_text() == "1"
            assert page.locator(".bar-count").all_inner_texts() == ["1"] * 4
            assert "Snapshot check every 5 seconds" == page.locator("#poll-interval").inner_text()
            assert page.locator(".portable-link").get_attribute("href") == "./materials.html"
            click_evidence(page, "/published/#evidence=demo-01")

            page.fill("#question", "Which Chennai BFSI GCCs have data engineer evidence in the past 30 days?")
            page.click("#ask-submit")
            page.wait_for_selector("#empty-state:not([hidden])")
            assert page.locator("#count-evidence").inner_text() == "0"
            page.fill("#question", "Which GCCs in Bengaluru and Hyderabad are hiring data engineers in the last 2 weeks?")
            page.click("#ask-submit")
            page.wait_for_selector('#interpretation[data-status="clarify"]')
            assert "more than one city" in page.locator("#interpretation").inner_text()

            page.click("#use-example")
            page.wait_for_selector("#records tr")
            fixture = json.loads(source.read_text())
            fixture["records"].append(dict(
                fixture["records"][0], id="hosted-update", company="Hosted Demo Addition",
                observedOn="2026-12-02", sourceUrl="/evidence/hosted-update",
            ))
            tic = time.perf_counter()
            source.write_text(json.dumps(fixture))
            page.wait_for_selector('[data-record-id="hosted-update"]', timeout=9500)
            delay = time.perf_counter() - tic
            assert page.locator("#count-accounts").inner_text() == "4"
            assert page.locator("#count-evidence").inner_text() == "5"
            source.write_text("{broken")
            page.wait_for_selector('#sync-status[data-status="stale"]', timeout=9500)
            assert page.locator("#count-evidence").inner_text() == "5"
            assert "Refresh failed" in page.locator("#stale-detail").inner_text()
            shutil.copy(DIST / source.name, source)
            page.click("#refresh-data")
            page.wait_for_selector('#sync-status[data-status="ok"]')
            assert page.locator("#count-evidence").inner_text() == "4"
            print(f"Published snapshot updated in {delay:.2f}s. No match, ambiguity, evidence, failed refresh and recovery passed.")

            for width in (1440, 390, 320):
                mobile = browser.new_page(viewport={"width": width, "height": 820})
                mobile.on("pageerror", lambda error: errors.append(str(error)))
                mobile.goto(base + "/embedded/index.html")
                mobile.wait_for_selector("#records tr")
                assert mobile.locator("#count-evidence").inner_text() == "4"
                assert mobile.locator("#data-source").inner_text() == "Bundled synthetic snapshot"
                assert "Bundled file" in mobile.locator("#poll-interval").inner_text()
                assert not mobile.evaluate("document.documentElement.scrollWidth > innerWidth"), width
                click_evidence(mobile, "/embedded/index.html#evidence=demo-01")
                mobile.close()
                print(f"Embedded fallback and evidence passed at {width}px.")
            assert not errors, errors
        finally:
            browser.close()
            server.shutdown()


if __name__ == "__main__":
    main()
