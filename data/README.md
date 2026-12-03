# Source connector

The bundled mode uses [demo_records.json](demo_records.json). Every employer, listing, excerpt and evidence date is fictional. Evidence links resolve to labelled local fixture cards. Demo queries use **3 December 2026** as their fixed analysis date so the same data stays useful on future launches. The last successful sync is still a real runtime timestamp.

## Connect an authorized feed

From the project folder, use a JSON file or HTTP(S) endpoint that you are authorized to access, store and display.

```bash
python3 server.py --host 127.0.0.1 --port 3000 --source /path/to/approved-evidence.json --poll 30
python3 server.py --host 127.0.0.1 --port 3000 --source https://approved.example/evidence.json --poll 30
```

Use one command. For a Cloud preview, bind to `0.0.0.0` only in the approved environment. The connector fetches the whole feed at each polling interval and does not manage upstream authentication. Use an authorized file export or an approved upstream adapter if the provider requires OAuth, headers or a proprietary schema. Do not put secrets in source or evidence URLs.

Example shape using a placeholder domain and fictional labels. Do not use it as live evidence.

```json
{
  "sourceName": "Approved hiring evidence export",
  "records": [
    {
      "id": "example-2371",
      "company": "Example Centre",
      "city": "Bengaluru",
      "sector": "Banking, financial services & insurance",
      "role": "Data engineer",
      "observedOn": "2026-11-27",
      "sourceName": "Example careers publication",
      "sourceUrl": "https://example.org/jobs/example-2371",
      "excerpt": "Example snippet from the source, if its terms permit this reuse."
    }
  ]
}
```

- Use a stable and unique `id` for each evidence item. Use letters, digits, hyphens or underscores. One company can have several records.
- Supply consistent city, sector, role and company labels. Dashboard filters use exact labels (case-insensitive). Accounts are deduplicated by normalized company name, not by a separate company registry.
- Supply the evidence's actual date as `YYYY-MM-DD`. Use `null` if unknown. An undated item is never proof of activity within a date window, and a future-dated item is never counted. Connected mode interprets “today” in India time.
- Provide a specific HTTP(S) evidence URL and a short, reuse-permitted excerpt. The connector does not fetch or copy the linked page. Links are pointers, not a guarantee that the page remains available or proves a role is currently open.
- The inclusive look-back counts the as-of day as day one. The chart uses the same matched dated records as the result list, excluding undated or future-dated items. A configurable source's as-of day is not affected by its latest record.
- A failed fetch, invalid JSON, duplicate IDs or invalid dates leave the prior successful snapshot available in memory with a stale status. A restarted process needs another successful fetch. A valid empty feed is a successful sync with no records.
- Limits are 3 MB and 5,000 evidence items. The connector is intended for a bounded demonstration or pilot.

## Run an isolated update demonstration

Do not mutate the bundled seed. From the project folder, use a throwaway file and a free port.

```bash
cp data/demo_records.json /tmp/gcc-demo-fixture.json
python3 server.py --host 127.0.0.1 --port 3030 --demo-file /tmp/gcc-demo-fixture.json
```

With that dashboard open, run a mutation from a separate terminal.

```bash
python3 demo_control.py --file /tmp/gcc-demo-fixture.json add
python3 demo_control.py --file /tmp/gcc-demo-fixture.json break
python3 demo_control.py --file /tmp/gcc-demo-fixture.json reset
```

Wait for the dashboard to poll between commands. With the default Bengaluru/BFSI/data-engineer/30-day filters, the added fixture should lift the account count from 3 to 4 and evidence from 4 to 5. The malformed edit should preserve those results and mark them stale. Reset should restore the original counts and a successful sync.

## Agent API

```bash
curl -s http://127.0.0.1:3000/api/ask -H 'Content-Type: application/json' \
  --data '{"question":"Which Bengaluru GCCs in BFSI have evidence of hiring data engineers in the past 30 days?"}'
```

`POST /api/ask` uses deterministic phrase matching for one city, industry and role, and one inclusive window of 1–365 days (days or weeks). Unknown qualifiers, exclusions and multiple values prompt for clarification instead of widening the query. `GET /api/state` applies explicit filters and returns the same records and rollups. Supply `city`, `sector`, `role` or `days` as URL parameters, plus optional `refresh=1` to reread the source immediately. `GET /health` reports source sync metadata. No external model, package install or secret is required for the demo.
