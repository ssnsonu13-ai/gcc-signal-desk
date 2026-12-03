# Verification record

**Pass on the independent demo.** The browser returned three fictional companies backed by four recent observations. An added source record reached the already-open dashboard in **5.34 seconds**, and a forced failure preserved the last successful snapshot. This validates the prototype workflow on controlled data. It does not establish hiring coverage or production performance.

## Browser acceptance run

Executed in Chromium 156 on 3 December 2026. The source was a disposable copy of the synthetic JSON fixture. The showcase query was “Which Bengaluru GCCs in banking, financial services and insurance have evidence of hiring data engineers in the past 30 days?” The demo clock was fixed to 3 December 2026. The 30 calendar dates included 4 November through 3 December, inclusive.

| Check | Observed result |
|---|---|
| Query, filters and evidence | Confirmed Bengaluru, BFSI, Data engineer and past 30 days. The browser displayed 3 distinct companies and 4 dated records, with 1 undated record excluded. The result IDs, displayed dates and chart values matched the filtered source file. |
| Detail and source link | Opened the first record’s detail and compared its excerpt. Followed its source link into a new tab and confirmed the fictional evidence label. The 27 November observation was for Aster Meridian Bank, a fictional company. |
| No match | The same question scoped to Chennai reported 0 companies and 0 evidence records, with an explicit empty state. Changing the city selector reproduced the result. |
| Ambiguity | “Who is hiring?” prompted for a narrower question. It did not silently apply a wider search. |
| Automatic update | Atomically added the fictional Copper Fern Risk record dated 3 December. The open view changed to 4 companies and 5 dated records in 5.34 seconds. A page-state marker confirmed no reload. The configured source and dashboard polling interval was 5 seconds. |
| Failed refresh | Replaced the isolated file with malformed JSON. The dashboard displayed a stale warning and age in 4.81 seconds, retaining the 4 companies, 5 dated records, the same revision and the most recent successful sync timestamp. |
| Recovery | Restored the original source file. The same page recovered to a healthy sync with 3 companies and 4 dated records. |

Timing was measured from completion of each atomic fixture change to the relevant browser state. This is one observed run, not a latency guarantee. The screenshot in slide 4 shows the baseline state before deliberate source changes. Raw measurements are in `browser-results.json` in the source bundle.

## Other executed checks

- Nine backend tests passed, covering query interpretation, no-match behavior, exact date boundaries, missing and future dates, consistent metrics, source validation, refresh failure and recovery.
- The connector was separately tested with an isolated JSON file and a local HTTP JSON feed. Both used newly dated controlled records, loaded in connected mode, updated after polling, retained results through a forced failure and recovered. No production or commercial feed was connected.
- The final dashboard was inspected in Chromium at desktop and mobile sizes. The browser checks also covered keyboard dismissal of the detail dialog and no page-level horizontal overflow at 390 and 320 pixels.
- LibreOffice opened and rendered exactly five readable widescreen slides. Each has speaker notes. Slide titles, diagrams and other slide text are editable. The running-dashboard capture on slide 4 is an image. The standalone mind map was checked for editable nodes and connected edges.

## Limits

The signed-in reference Overview and Ask query were not replayed. The published example is evidence of the screen the vendor chose to show, not a current market result. The controlled app did not use GCC Explorer data and did not measure productivity, account coverage or sales lift.
