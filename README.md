# GCC Signal Desk · Independent demo

GCC Signal Desk turns a sales research question about Indian Global Capability Centres into a shortlist with dated evidence. It is an independent prototype, not a GCC Explorer integration. The included companies, hiring signals and source cards are fictional. Do not use them for outreach or market conclusions.

## Launch

Unzip the project and open a terminal in the extracted project folder. The app runs on Python 3.10+ with no third-party runtime dependencies.

```sh
python3 server.py --port 3000
```

Open <http://localhost:3000/> after launching on your own machine. In Codex Cloud, use the owner-only preview supplied in the chat. Leave the server running while testing.

Try **“Which Bengaluru GCCs in banking, financial services and insurance have evidence of hiring data engineers in the past 30 days?”** Review the applied filters, compare the account and evidence totals, and open a source card. Change a filter and the shortlist, counts and breakdowns should stay in sync. An account can have more than one evidence record.

The agent uses a bounded, deterministic phrase parser, not a general language model. It recognizes supported cities, sectors, job families and lookback windows. It asks for clarification when it cannot safely apply the question and distinguishes missing dates from recent evidence. With a 30-day filter, the date is the recorded observation date and the window includes the as-of day. No match means no matching dated evidence in the configured source and scope, not proof that a company is not hiring.

## Reproduce the refresh demo

From the project folder, create an isolated copy of the fictional fixture and launch a second server against it.

```sh
cp data/demo_records.json /tmp/gcc-demo.json
python3 server.py --port 3030 --demo-file /tmp/gcc-demo.json
```

Open <http://localhost:3030/> on the machine running that server, then run these in a second terminal. Allow polling to catch up between steps.

```sh
python3 demo_control.py --file /tmp/gcc-demo.json add
python3 demo_control.py --file /tmp/gcc-demo.json break
python3 demo_control.py --file /tmp/gcc-demo.json reset
```

`add` inserts a fictional qualifying evidence row. `break` makes the feed invalid so you can see the warning, age and retained results. `reset` restores the original demo snapshot. The default demo uses a fixed 3 December 2026 as-of date so the time-window exercise remains reproducible.

## Use an authorized feed

Point the server at an organization-owned or licensed snapshot you are allowed to use. An adapter can materialize your source into a JSON file or serve it over HTTPS. This prototype sends a plain GET to a remote feed. It does not implement vendor-specific authentication, pagination or streaming. Run locally on a machine with access to the feed.

```sh
python3 server.py --host 127.0.0.1 --port 3000 --source /path/to/permitted-snapshot.json --poll 30
python3 server.py --host 127.0.0.1 --port 3000 --source https://feed.example.org/snapshot.json --poll 30
```

Use one command, not both. Each response is a full JSON snapshot using this shape. The row below illustrates the schema and is not a real source.

```json
{
  "sourceName": "Approved internal hiring feed",
  "records": [{
    "id": "signal-123",
    "company": "Example Company",
    "city": "Bengaluru",
    "sector": "Banking, financial services & insurance",
    "role": "Data engineer",
    "observedOn": "2026-12-03",
    "sourceName": "Approved careers listing",
    "sourceUrl": "https://example.org/careers/123",
    "excerpt": "Short, licensed description of this observation."
  }]
}
```

Use a unique ID per observation, canonical labels for the same city, company, sector and role, and an HTTP(S) source URL for each record. `observedOn` uses `YYYY-MM-DD` or `null`. Connected mode uses the current India date. The connector reads up to 5,000 records and 3 MB per snapshot. New files should be written atomically. Failed syncs preserve the last successful in-memory snapshot, with freshness and failure shown separately. If the process restarts before any successful load, it reports the source as unavailable. No GCC Explorer login, private endpoint, data or assets are used.

## Materials

- [Reference analysis](deliverables/Reference_Analysis.md) distinguishes observed, publisher-documented and inferred behavior.
- `deliverables/` contains the editable leadership deck and mind map, plus the dashboard capture and verification record. Open the `.drawio` file in diagrams.net to edit the graph.
- `verification/` contains the repeatable integration check for an isolated fixture.

For the browser check, install Python Playwright in your test environment and use a Chromium executable. This dependency is not needed to run the app.

```sh
python3 -m pip install playwright
CHROMIUM=/path/to/chromium python3 verification/browser_check.py
python3 -m unittest discover -s tests -v
```

To rebuild the PowerPoint and mind map from their editable generation source, install `python-pptx` and `Pillow` in your authoring environment and run `python3 presentation/build_deck.py`. The enclosed dashboard capture and browser measurement inputs are used for slide 4.

## Proposed pilot

Pair sales researchers on the same account questions using manual research and the agent in counterbalanced order. Measure elapsed time to an accepted shortlist, evidence validity, and the share of independently verified matches found. Have a reviewer open each cited source and apply the same title, location and date rules. Operate on a permitted feed and agree the threshold for speed and evidence quality before starting. The demo shows workflow and refresh behavior. It does not measure productivity, coverage or sales impact.
