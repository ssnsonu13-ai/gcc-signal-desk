"""Run the app and verify its dashboard against an isolated fictional fixture.

Requires Python Playwright and a local Chromium. The demo app itself needs neither.
Run from any directory. Set CHROMIUM if the executable is not on PATH.
"""

import argparse
from datetime import date, timedelta
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit
from urllib.request import urlopen

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "data" / "demo_records.json"
QUESTION = (
    "Which Bengaluru GCCs in banking, financial services and insurance have "
    "evidence of hiring data engineers in the past 30 days?"
)
NO_MATCH = (
    "Which Chennai GCCs in BFSI have evidence of hiring data engineers in the past 30 days?"
)


def api(base, route):
    with urlopen(base + route, timeout=2) as handle:
        return json.load(handle)


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def wait_ready(base, server):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"Demo server exited with status {server.returncode}")
        try:
            return api(base, "/api/state")
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("Demo server did not become ready")


def qualifying_file_rows(source, state):
    """Independently reconcile the initial and updated recent result sets."""
    data = json.loads(source.read_text())
    source_rows = data["records"] if isinstance(data, dict) else data
    f = state["filters"]
    as_of = date.fromisoformat(state["sync"]["clockDate"])
    # Last N calendar dates includes the as-of day.
    from_date = as_of - timedelta(days=int(f["days"]) - 1)
    scoped = [row for row in source_rows if all(row[key] == f[key] for key in ("city", "sector", "role"))]
    matching = [row for row in scoped if row["observedOn"] and from_date <= date.fromisoformat(row["observedOn"]) <= as_of]
    undated = [row for row in scoped if not row.get("observedOn")]
    return matching, undated


def submit(page, value):
    page.locator("#question").fill(value)
    page.locator("#ask-submit").click()


def count(page, name, value):
    expect(page.locator(f"#count-{name}")).to_have_text(re.compile(rf"^\s*{value}\s*$"), timeout=17000)


def booked_state(base, city):
    from urllib.parse import urlencode
    return api(base, "/api/state?" + urlencode(dict(city=city, sector="Banking, financial services & insurance", role="Data engineer", days=30)))


def check_reconciliation(page, expected, state):
    rows, undated = expected
    count(page, "evidence", len(rows))
    count(page, "accounts", len({row["company"] for row in rows}))
    count(page, "undated", len(undated))
    expect(page.locator("#records tr[data-record-id]")).to_have_count(len(rows))
    actual = page.locator("#records tr[data-record-id]").evaluate_all("els => els.map(e => e.dataset.recordId)")
    assert set(actual) == {row["id"] for row in rows}, (actual, rows)
    assert set(actual) == {row["id"] for row in state["records"]}
    assert sum(item["count"] for item in state["series"]) == len(rows), state["series"]
    assert [int(value) for value in page.locator("#series .bar-count").all_text_contents()] == [item["count"] for item in state["series"]]
    for row in rows:
        actual_day = page.locator(f"#records tr[data-record-id='{row['id']}'] time").get_attribute("datetime")
        assert actual_day == row["observedOn"], (actual_day, row)
    return {"accounts": len({row["company"] for row in rows}), "evidence": len(rows), "undated": len(undated)}


def newest_evidence(page):
    link = page.locator("#records .source-link").first
    expect(link).to_be_visible()
    href = link.get_attribute("href")
    assert href, "Expected a click-through evidence URL"
    with page.expect_popup() as popup:
        link.click()
    evidence = popup.value
    evidence.wait_for_load_state("domcontentloaded")
    expect(evidence.locator("body")).to_contain_text(re.compile(r"(fictional|synthetic)", re.I))
    evidence.close()
    return urlsplit(href).path


def check(base, fixture, capture=None):
    chromium = os.getenv("CHROMIUM") or shutil.which("chromium") or shutil.which("google-chrome")
    if not chromium:
        raise SystemExit("Chromium not found. Set CHROMIUM to its executable path.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=chromium, args=["--no-sandbox"], headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 810}, device_scale_factor=1)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base, wait_until="networkidle")
        submit(page, QUESTION)
        expect(page.locator("#interpretation")).to_contain_text(re.compile("Bengaluru", re.I))
        baseline_state = booked_state(base, "Bengaluru")
        assert baseline_state["sync"]["status"] == "ok", baseline_state["sync"]
        assert baseline_state["sync"]["mode"] == "demo", baseline_state["sync"]
        baseline = check_reconciliation(page, qualifying_file_rows(fixture, baseline_state), baseline_state)
        assert baseline["evidence"] > 0
        expect(page.locator("#mode-label")).to_have_text("Demo data")
        expect(page.locator("#latest-record")).to_have_attribute("title", baseline_state["sync"]["latestRecordAt"])
        expect(page.locator("#last-sync")).to_have_attribute("title", re.compile(r"\d{4}-\d{2}-\d{2}T"))
        page.locator("#records .company-button").first.click()
        expect(page.locator("#record-dialog")).to_be_visible()
        expect(page.locator("#detail-title")).to_have_text(baseline_state["records"][0]["company"])
        expect(page.locator("#detail-excerpt")).to_have_text(baseline_state["records"][0]["excerpt"])
        page.locator("#close-detail").click()
        expect(page.locator("#record-dialog")).to_be_hidden()
        evidence_href = newest_evidence(page)
        if capture:
            page.evaluate("document.activeElement.blur()")
            page.screenshot(path=str(capture), animations="disabled")

        submit(page, NO_MATCH)
        count(page, "accounts", 0)
        count(page, "evidence", 0)
        expect(page.locator("#records tr[data-record-id]")).to_have_count(0)
        expect(page.locator("#interpretation")).to_contain_text(re.compile("Chennai", re.I))
        expect(page.locator("#empty-title")).to_have_text("No evidence matches these filters")

        submit(page, "Who is hiring?")
        expect(page.locator("#interpretation")).to_contain_text(re.compile(r"(specify|include|choose|tell|which|add|need|mention|unclear|clarif|looking for)", re.I))

        submit(page, QUESTION)
        count(page, "evidence", baseline["evidence"])
        page.locator("#city").select_option(label="Chennai")
        count(page, "evidence", 0)
        page.locator("#city").select_option(label="Bengaluru")
        count(page, "evidence", baseline["evidence"])

        page.evaluate("window.gccOpenView = 'refresh-check'")
        subprocess.run([sys.executable, str(ROOT / "demo_control.py"), "--file", str(fixture), "add"], check=True, capture_output=True)
        changed_at = time.monotonic()
        count(page, "evidence", baseline["evidence"] + 1)
        update_seconds = round(time.monotonic() - changed_at, 2)
        assert page.evaluate("window.gccOpenView") == "refresh-check", "A reload would reset the open-view sentinel"
        updated_state = booked_state(base, "Bengaluru")
        changed = check_reconciliation(page, qualifying_file_rows(fixture, updated_state), updated_state)
        assert baseline_state["sync"]["revision"] != updated_state["sync"]["revision"]

        subprocess.run([sys.executable, str(ROOT / "demo_control.py"), "--file", str(fixture), "break"], check=True, capture_output=True)
        failed_at = time.monotonic()
        expect(page.locator("#sync-status")).to_contain_text(re.compile(r"(stale|failed|last good|refresh issue|last successful|retained|kept)", re.I), timeout=17000)
        failure_seconds = round(time.monotonic() - failed_at, 2)
        expect(page.locator("#stale-detail")).to_be_visible()
        expect(page.locator("#stale-detail")).to_contain_text(re.compile(r"\d+\s*(?:s|m|h|d)"))
        assert page.evaluate("window.gccOpenView") == "refresh-check"
        failure_state = booked_state(base, "Bengaluru")
        assert failure_state["sync"]["status"] == "stale", failure_state["sync"]
        assert failure_state["sync"]["lastSuccessAt"] == updated_state["sync"]["lastSuccessAt"] or failure_state["sync"]["lastSuccessAt"] > updated_state["sync"]["lastSuccessAt"]
        assert failure_state["sync"]["ageSeconds"] >= 0
        assert failure_state["sync"]["revision"] == updated_state["sync"]["revision"]
        assert failure_state["records"] == updated_state["records"]
        count(page, "evidence", changed["evidence"])

        subprocess.run([sys.executable, str(ROOT / "demo_control.py"), "--file", str(fixture), "reset"], check=True, capture_output=True)
        count(page, "evidence", baseline["evidence"])
        assert booked_state(base, "Bengaluru")["sync"]["status"] == "ok"
        assert page.evaluate("window.gccOpenView") == "refresh-check"

        assert not errors, errors
        return dict(
            mode=baseline_state["sync"]["mode"],
            baseline=baseline,
            updated=changed,
            evidenceHref=evidence_href,
            noMatchEvidence=0,
            clarificationShown=True,
            filterChangedSameView=True,
            asOf=baseline_state["sync"]["clockDate"],
            pollSeconds=baseline_state["sync"]["pollSeconds"],
            automaticUpdateSeconds=update_seconds,
            failedRefreshShownSeconds=failure_seconds,
            snapshotRetained=True,
            recoveredWithoutReload=True,
            browserVersion=browser.version,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--screenshot", type=Path, help="Optional 1440×810 running-dashboard capture")
    parser.add_argument("--output", type=Path, help="Optional machine-readable results JSON")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="gcc-e2e-") as directory:
        fixture = Path(directory) / "demo.json"
        shutil.copy2(SEED, fixture)
        port = free_port()
        base = f"http://127.0.0.1:{port}"
        with (Path(directory) / "server.log").open("w+") as logs:
            server = subprocess.Popen([sys.executable, str(ROOT / "server.py"), "--port", str(port), "--demo-file", str(fixture)], cwd=ROOT, stdout=logs, stderr=logs)
            try:
                wait_ready(base, server)
                result = check(base, fixture, args.screenshot)
                payload = json.dumps(result, indent=2) + "\n"
                if args.output:
                    args.output.write_text(payload)
                print(payload, end="")
            except Exception:
                logs.seek(0)
                print(logs.read()[-1200:], file=sys.stderr, end="")
                raise
            finally:
                server.terminate()
                try:
                    server.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    main()
