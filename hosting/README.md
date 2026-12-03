# Portable GCC Signal Desk

`dist/index.html` is a standalone browser demo of the GCC Signal Desk question, filter and evidence flow. The companies and evidence are fictional. Date windows are anchored to December 3, 2026. This version does not connect to live hiring data. For permitted data sources and production-style refresh verification, use the Python app in the parent folder.

## Run or deploy

- Open `dist/index.html` in a browser for the bundled snapshot. The question agent, evidence view, filters, counts and chart run locally. No setup is required.
- Serve all of `dist` from any static HTTP(S) host for the dashboard, leadership materials and the published synthetic snapshot. To check on your machine, run `python -m http.server 8070 --directory hosting/dist` from the project root, then open `http://localhost:8070`.
- When `demo_records.json` is available next to the page, the browser checks it every five seconds without a page reload. A failed check after a successful read keeps the last good snapshot and shows its age. If the adjacent snapshot cannot be read on the first load, the page uses the bundled copy and does not say it is polling.
- Evidence links work in the standalone file and on HTTP(S), including deployments below the hostname root. Any linked leadership files must remain alongside `materials.html` in the same deployment if that page is shipped.

## Rebuild

From the project root, run `python hosting/build_static.py`. The build inlines the shared frontend and browser adapter and bundles the same fixture and vocabulary as the Python app. It regenerates `dist/index.html` and `dist/demo_records.json` without touching other hosting files.
