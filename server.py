#!/usr/bin/env python3
"""An independent GCC hiring-evidence dashboard and deterministic question agent."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import hashlib
import html
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import threading
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
DEMO_FILE = ROOT / "data" / "demo_records.json"
DEMO_CLOCK = date(2026, 12, 3)
INDIA_TIME = timezone(timedelta(hours=5, minutes=30), "IST")
BFSI = "Banking, financial services & insurance"
MAX_SOURCE = 3_000_000
DATE_OPTIONS = (7, 14, 30, 60, 90, 180, 365)
DIMENSIONS = {"city": "cities", "sector": "sectors", "role": "roles"}
ID_PATTERN = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$")
EMPTY_FILTERS = {"city": "", "sector": "", "role": "", "days": None}

KNOWN = {
    "city": {
        "Bengaluru": ("Bangalore",),
        "Chennai": ("Madras",),
        "Hyderabad": (),
        "Pune": (),
        "Mumbai": ("Bombay",),
        "Delhi NCR": ("NCR", "National Capital Region"),
        "Kolkata": ("Calcutta",),
        "Ahmedabad": (),
        "Kochi": ("Cochin",),
    },
    "sector": {
        BFSI: ("BFSI", "banking financial services and insurance", "banking financial services insurance", "banking financial services and insurance sector"),
        "Healthcare": ("health care",),
        "Manufacturing": ("industrial",),
        "Technology": ("tech",),
        "Retail": (),
        "Professional services": ("consulting",),
        "Telecommunications": ("telecom",),
    },
    "role": {
        "Data engineer": ("data engineers", "data engineering"),
        "Cloud engineer": ("cloud engineers", "cloud engineering"),
        "Software engineer": ("software engineers", "software engineering", "software developer", "software developers"),
        "Data analyst": ("data analysts", "data analytics"),
        "Data scientist": ("data scientists", "data science"),
        "Platform engineer": ("platform engineers", "platform engineering"),
    },
}
NEUTRAL_WORDS = set("""
a an and any are at below by capability center centers centre centres companies company
could did do does evidence find for from gcc gccs give global had has have having hiring
how i in india is job jobs list look looking many match matches me of open opening openings
please position positions posting postings provide recruiting role roles sector sectors show
signals shortlist some supporting the there to want were what which who with would you
all date dates time available among based candidate candidates account accounts find hirings
currently active quickly latest recent today yesterday shown data example check review
""".split()) - {"currently", "active", "latest", "recent", "today", "yesterday", "data", "shown", "example"}
RELATIVE_DATE = re.compile(r"(?:(?:in|during|over) (?:the )?)?(?:past|last|previous|within) (?:the )?(\d{1,4}) (days?|weeks?|months?)\b")


def utc_now():
    return datetime.now(timezone.utc)


def iso_time(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z") if value else None


def normalize(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(re.findall(r"[^\W_]+", value))


def parse_day(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("must be a date in YYYY-MM-DD format or null")
    return date.fromisoformat(value)


def source_label(value):
    """Expose a safe, human-friendly fallback without paths, tokens or query strings."""
    if value.startswith(("http://", "https://")):
        return urlsplit(value).hostname or "Configured HTTP feed"
    return Path(value).name or "Configured JSON file"


def clean_record(value, demo):
    if not isinstance(value, dict):
        raise ValueError("every source record must be an object")
    output = {}
    for field in ("id", "company", "city", "sector", "role", "sourceName", "sourceUrl", "excerpt"):
        item = value.get(field)
        limit = 2000 if field in ("sourceUrl", "excerpt") else 160
        if (not isinstance(item, str) or not 1 <= len(item.strip()) <= limit
            or any(unicodedata.category(char) == "Cs" for char in item)):
            raise ValueError(f"a record has an invalid {field}")
        output[field] = item.strip()

    record_id = output["id"]
    if not ID_PATTERN.fullmatch(record_id):
        raise ValueError("a record id must use only letters, digits, dashes or underscores")
    uri = output["sourceUrl"]
    parsed = urlsplit(uri)
    if demo:
        if uri != f"/evidence/{record_id}":
            raise ValueError(f"{record_id}: demo sources must point to their local fixture cards")
    elif (parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password
          or any(char.isspace() or ord(char) < 32 for char in uri)):
        raise ValueError(f"{record_id}: sourceUrl must be an HTTP(S) evidence URL without embedded credentials")

    raw_day = value.get("observedOn")
    try:
        output["observedOn"] = None if raw_day in (None, "") else parse_day(raw_day).isoformat()
    except ValueError as error:
        raise ValueError(f"{record_id}: invalid observedOn") from error
    return output


class Feed:
    def __init__(self, path, demo, poll):
        self.path = str(path)
        self.demo = demo
        self.poll = poll
        self._state_lock = threading.Lock()
        self._load_lock = threading.Lock()
        self._stop = threading.Event()
        self._state = {
            "records": (), "source": source_label(self.path), "lastSuccess": None,
            "digest": None, "revision": 0, "error": None,
        }
        self._worker = None

    def clock_date(self):
        return DEMO_CLOCK if self.demo else utc_now().astimezone(INDIA_TIME).date()

    def _read(self):
        if self.path.startswith(("http://", "https://")):
            req = Request(self.path, headers={"Accept": "application/json", "User-Agent": "GCC-Signal-Desk/1.0"})
            with urlopen(req, timeout=4) as stream:
                data = stream.read(MAX_SOURCE + 1)
        else:
            with open(self.path, "rb") as stream:
                data = stream.read(MAX_SOURCE + 1)
        if len(data) > MAX_SOURCE:
            raise ValueError("feed exceeds the 3 MB limit")
        doc = json.loads(data)
        if not isinstance(doc, dict) or not isinstance(doc.get("records"), list):
            raise ValueError("feed must be a JSON object with a records array")
        if len(doc["records"]) > 5000:
            raise ValueError("feed exceeds the 5,000-record limit")
        name = doc.get("sourceName") or source_label(self.path)
        if (not isinstance(name, str) or len(name) > 160
            or any(unicodedata.category(char) == "Cs" for char in name)):
            raise ValueError("invalid sourceName")
        records = tuple(clean_record(record, self.demo) for record in doc["records"])
        if len({record["id"] for record in records}) != len(records):
            raise ValueError("duplicate record ids")
        records = tuple(sorted(records, key=lambda record: record["id"]))
        digest = hashlib.sha256(json.dumps([name, records], sort_keys=True, ensure_ascii=False).encode()).digest()
        return name, records, digest

    def refresh(self):
        with self._load_lock:
            try:
                name, records, digest = self._read()
            except (OSError, ValueError, HTTPException) as error:
                if isinstance(error, HTTPError):
                    label = f"Configured feed returned HTTP {error.code}."
                elif isinstance(error, URLError):
                    label = "Configured feed could not be reached."
                elif isinstance(error, FileNotFoundError):
                    label = "Source file is missing or was moved."
                elif isinstance(error, PermissionError):
                    label = "Source file is not readable."
                elif isinstance(error, (json.JSONDecodeError, UnicodeDecodeError)):
                    label = "Source did not return valid UTF-8 JSON."
                elif isinstance(error, ValueError):
                    label = f"Source validation failed. {error}"
                else:
                    label = "Source could not be read."
                with self._state_lock:
                    self._state["error"] = label
            else:
                with self._state_lock:
                    old = self._state
                    self._state = {
                        "source": name, "records": records, "lastSuccess": utc_now(),
                        "digest": digest, "revision": old["revision"] + (digest != old["digest"]),
                        "error": None,
                    }

    def start(self):
        self.refresh()
        self._worker = threading.Thread(target=self._run, name="source-poller", daemon=True)
        self._worker.start()

    def _run(self):
        while not self._stop.wait(self.poll):
            self.refresh()

    def stop(self):
        self._stop.set()
        if self._worker:
            self._worker.join(timeout=5)

    def snapshot(self):
        with self._state_lock:
            return dict(self._state)

    def meta(self, snap, today):
        last = snap["lastSuccess"]
        error = snap["error"]
        return {
            "mode": "demo" if self.demo else "connected",
            "source": snap["source"],
            "latestRecordAt": max((r["observedOn"] for r in snap["records"] if r["observedOn"] and r["observedOn"] <= today.isoformat()), default=None),
            "lastSuccessAt": iso_time(last),
            "status": "stale" if error and last else "unavailable" if not last else "ok",
            "error": error,
            "pollSeconds": self.poll,
            "clockDate": today.isoformat(),
            "ageSeconds": max(0, int((utc_now() - last).total_seconds())) if last else None,
            "revision": snap["revision"],
        }


def options_for(records, filters=None):
    result = {}
    for field, plural in DIMENSIONS.items():
        available = {r[field] for r in records}
        if filters and filters[field]:
            available.add(filters[field])
        result[plural] = sorted(available, key=str.casefold)
    result["days"] = sorted(set(DATE_OPTIONS) | ({filters["days"]} if filters and filters["days"] else set()))
    return result


def find_dimension(q, field, records):
    names = {normalize(r[field]): r[field] for r in records}
    variants = dict(KNOWN[field])
    variants.update({label: variants.get(label, ()) for label in names.values()})
    candidates = []
    for label, aliases in variants.items():
        terms = (label, *aliases)
        existing_aliases = {names[normalize(term)] for term in terms if normalize(term) in names}
        resolved = names.get(normalize(label), next(iter(existing_aliases)) if len(existing_aliases) == 1 else label)
        for term in (label, *aliases):
            phrase = normalize(term)
            if not phrase:
                continue
            exact = names.get(phrase, resolved)
            for match in re.finditer(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", q):
                candidates.append((match.start(), match.end(), exact))
    chosen = []
    for start, end, label in sorted(candidates, key=lambda x: (-(x[1] - x[0]), x[0])):
        if not any(start < used_end and end > used_start for used_start, used_end, _ in chosen):
            chosen.append((start, end, label))
    return chosen


def interpret(question, records):
    q = normalize(question)
    if not q:
        return None, "Enter a question with a city, industry, role or date window."
    if re.search(r"\b(?:not|without|except|exclude|excluding|but not|before|after|since|between)\b", q):
        return None, "This demo supports inclusive filters and relative windows such as “past 30 days”. Try a single city, sector and role."

    filters = dict(EMPTY_FILTERS)
    consumed = [False] * len(q)

    def cover(start, end):
        consumed[start:end] = [True] * (end - start)

    scoped_spans = []
    for field in DIMENSIONS:
        matches = find_dimension(q, field, records)
        labels = {label for _, _, label in matches}
        if len(labels) > 1:
            return None, f"I found more than one {field} ({', '.join(sorted(labels))}). Choose one {field} for this search."
        if labels:
            filters[field] = next(iter(labels))
            for start, end, _ in matches:
                if any(start < b and end > a for a, b in scoped_spans):
                    return None, "A phrase matched more than one filter in the source vocabulary. Rephrase using distinct terms or choose filters directly."
                scoped_spans.append((start, end))
                cover(start, end)

    spans = list(RELATIVE_DATE.finditer(q))
    if len(spans) > 1:
        return None, "I found more than one date window. Choose just one."
    if spans:
        match = spans[0]
        units = match.group(2)
        if units.startswith("month"):
            return None, "Use an exact number of days or weeks so the date window is unambiguous."
        days = int(match.group(1)) * (7 if units.startswith("week") else 1)
        if not 1 <= days <= 365:
            return None, "Use a look-back window from 1 to 365 days."
        filters["days"] = days
        cover(*match.span())
    explicitly_all_time = re.search(r"\b(?:all time|all dates|any time|any date|ever)\b", q)
    if explicitly_all_time:
        if spans:
            return None, "Choose a date window or all dates, not both."
        cover(*explicitly_all_time.span())

    rest = [w for w in "".join(" " if used else char for char, used in zip(q, consumed)).split() if w not in NEUTRAL_WORDS]
    if rest:
        words = " ".join(dict.fromkeys(rest))[:105].strip()
        return None, f"I couldn't map “{words}” to a supported filter. Use one city, one industry, one role and an explicit window in days or weeks."
    if not any(filters.values()) and not explicitly_all_time:
        return None, "Add at least one city, industry, role or date window so I know which evidence you want."
    return filters, None


def validate_filters(raw, records):
    result = dict(EMPTY_FILTERS)
    for field in DIMENSIONS:
        value = raw.get(field) or ""
        if not isinstance(value, str) or len(value) > 160:
            raise ValueError(f"Invalid {field} filter.")
        result[field] = next((r[field] for r in records if r[field].casefold() == value.casefold()), value)
    value = raw.get("days")
    if value not in ("", None):
        if not str(value).isascii() or not str(value).isdigit() or not 1 <= int(value) <= 365:
            raise ValueError("Days must be an integer from 1 to 365.")
        result["days"] = int(value)
    return result


def chart(records, today, filters):
    day_count = filters["days"]
    if day_count:
        start = today - timedelta(days=day_count - 1)
        scope = f"Past {day_count} days"
    else:
        valid = [parse_day(r["observedOn"]) for r in records if r["observedOn"] and r["observedOn"] <= today.isoformat()]
        start = min(valid, default=today - timedelta(days=29))
        scope = "All dated matches"
    counts = Counter(r["observedOn"] for r in records)
    length = (today - start).days + 1
    bins = min(4, length)
    series = []
    for index in range(bins):
        first = start + timedelta(days=index * length // bins)
        last = start + timedelta(days=(index + 1) * length // bins - 1)
        first_label = f"{first:%b} {first.day}"
        last_label = f"{last:%b} {last.day}"
        label = first_label if first == last else f"{first_label}–{last_label}"
        series.append({
            "label": label, "start": first.isoformat(), "end": last.isoformat(),
            "count": sum(count for day, count in counts.items() if day and first.isoformat() <= day <= last.isoformat()),
        })
    return series, scope


def answer(feed, snap, filters=None, question=None):
    records = snap["records"]
    today = feed.clock_date()
    meta = feed.meta(snap, today)
    problem = None
    if question is not None:
        filters, problem = interpret(question, records)
    filters = validate_filters(filters or {}, records)
    categorical = [
        r for r in records
        if all(not filters[field] or r[field].casefold() == filters[field].casefold() for field in DIMENSIONS)
    ] if not problem else []
    missing = sum(r["observedOn"] is None for r in categorical)
    future = sum(bool(r["observedOn"] and r["observedOn"] > today.isoformat()) for r in categorical)
    if filters["days"]:
        lower = (today - timedelta(days=filters["days"] - 1)).isoformat()
        matches = [r for r in categorical if r["observedOn"] and lower <= r["observedOn"] <= today.isoformat()]
    else:
        matches = [r for r in categorical if not r["observedOn"] or r["observedOn"] <= today.isoformat()]
    matches.sort(key=lambda r: r["observedOn"] or "", reverse=True)
    accounts = len({normalize(r["company"]) or r["company"].casefold() for r in matches})
    series, series_scope = chart(matches, today, filters)
    if problem:
        status, message = "clarify", problem
    elif meta["status"] == "unavailable":
        status, message = "unavailable", "The source has not synced successfully yet. No results can be verified."
    elif not matches:
        status, message = "empty", "No evidence matches these filters in the latest successful source snapshot. This does not prove that no hiring occurred."
    else:
        status = "ready"
        company_noun = "account" if accounts == 1 else "accounts"
        record_noun = "record" if len(matches) == 1 else "records"
        ending = f" in the past {filters['days']} days" if filters["days"] else " with no date limit"
        message = f"Found {accounts} {company_noun} backed by {len(matches)} evidence {record_noun}{ending}."
    if not problem and meta["status"] != "unavailable":
        if missing:
            extra = "excluded from this date window" if filters["days"] else "included but not charted"
            message += f" Undated evidence {extra}: {missing}."
        if future:
            message += f" Future-dated records excluded: {future}."
    return {
        "filters": filters,
        "options": options_for(records, filters),
        "summary": {"accounts": accounts, "evidence": len(matches), "missingDates": missing,
                    "futureDates": future, "seriesScope": series_scope},
        "series": series,
        "records": matches,
        "sync": meta,
        "interpretation": {"status": status, "message": message, "question": question},
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "GCCSignalDesk/1.0"

    def send(self, payload, status=200, content_type="application/json; charset=utf-8"):
        data = json.dumps(payload, ensure_ascii=False).encode() if isinstance(payload, dict) else payload
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlsplit(self.path)
        feed = self.server.feed
        if url.path == "/api/state":
            query = parse_qs(url.query, keep_blank_values=True)
            if any(len(values) != 1 for values in query.values()):
                self.send({"error": "Pass each filter at most once."}, 400)
                return
            if query.get("refresh") == ["1"]:
                feed.refresh()
            try:
                self.send(answer(feed, feed.snapshot(), filters={k: v[0] for k, v in query.items()}))
            except ValueError as error:
                self.send({"error": str(error)}, 400)
        elif url.path == "/health":
            self.send({"service": "gcc-signal-desk", "sync": feed.meta(feed.snapshot(), feed.clock_date())})
        elif url.path.startswith("/evidence/") and feed.demo:
            self.evidence(url.path[len("/evidence/"):])
        else:
            relative = url.path.removeprefix("/static/") if url.path.startswith("/static/") else url.path.lstrip("/")
            if not relative:
                relative = "index.html"
            suffixes = {".html": "text/html", ".js": "text/javascript", ".css": "text/css",
                        ".svg": "image/svg+xml", ".ico": "image/x-icon", ".png": "image/png",
                        ".woff2": "font/woff2"}
            if "/" not in relative and re.fullmatch(r"[A-Za-z0-9._-]+", relative):
                path = ROOT / "static" / relative
                if path.suffix in suffixes and path.is_file():
                    self.send(path.read_bytes(), content_type=f"{suffixes[path.suffix]}; charset=utf-8")
                    return
            self.send({"error": "Not found."}, 404)

    def do_POST(self):
        if urlsplit(self.path).path != "/api/ask":
            self.send({"error": "Not found."}, 404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 8192:
                raise ValueError("Expected a short JSON question.")
            body = json.loads(self.rfile.read(size))
            question = body.get("question") if isinstance(body, dict) else None
            if (not isinstance(question, str) or len(question.strip()) > 500
                or any(unicodedata.category(char) == "Cs" for char in question)):
                raise ValueError("Expected a question string with at most 500 characters.")
        except (ValueError, UnicodeDecodeError):
            self.send({"error": "Send JSON with a question string of at most 500 characters."}, 400)
            return
        feed = self.server.feed
        self.send(answer(feed, feed.snapshot(), question=question.strip()))

    def evidence(self, record_id):
        snap = self.server.feed.snapshot()
        record = next((r for r in snap["records"] if r["id"] == record_id), None)
        if record is None:
            self.send({"error": "Evidence record not found in the latest successful source snapshot."}, 404)
            return
        escape = lambda value: html.escape(str(value), quote=True)
        company, role, city, source, excerpt, sector = (escape(record[k]) for k in ("company", "role", "city", "sourceName", "excerpt", "sector"))
        published = escape(record["observedOn"] or "Undated")
        stale = "<p><strong>Stale source</strong> &middot; Showing the most recent successful snapshot.</p>" if snap["error"] else ""
        page = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <title>{company} | Synthetic evidence card</title>
        <style>
        *{{box-sizing:border-box}}body{{margin:0;background:#eff2f7;color:#101d32;font:16px/1.55 system-ui,sans-serif}}
        main{{max-width:730px;margin:60px auto;padding:36px;background:white;border:1px solid #dfe6f0;border-radius:22px}}
        h1{{margin-bottom:0;line-height:1.15}}h2{{font-size:19px}}.badge{{display:inline-block;padding:4px 10px;border-radius:999px;background:#ffedcf;color:#753f00;font-size:12px;font-weight:800;letter-spacing:.06em}}
        dl{{display:grid;grid-template-columns:max-content 1fr;gap:8px 20px}}dd{{margin:0}}blockquote{{border-left:4px solid #2b6884;margin-left:0;padding-left:16px}}
        .muted{{color:#465a75}} a{{color:#105070}}@media(max-width:760px){{main{{margin:12px;padding:20px}}}}
        </style><main><span class="badge">SYNTHETIC DEMO EVIDENCE</span>
        <h1>{company}</h1><p class="muted">{role} &middot; {city}</p>
        <dl><dt>Source type</dt><dd>{source}</dd><dt>Evidence date</dt><dd>{published}</dd><dt>Industry</dt><dd>{sector}</dd><dt>Record ID</dt><dd>{escape(record_id)}</dd></dl>
        <h2>What this fixture says</h2><blockquote>{excerpt}</blockquote>{stale}
        <p class="muted">The record, employer and date are invented for this demonstration. This is a local fixture, not a real hiring notice or a lead.</p>
        <p><a href="/">Back to dashboard</a></p></main></html>"""
        self.send(page.encode(), content_type="text/html; charset=utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=3000)
    parser.add_argument("--poll", type=int, default=5, help="Source polling interval in seconds (default: 5)")
    src = parser.add_mutually_exclusive_group()
    src.add_argument("--source", help="Permitted JSON file path or HTTP(S) feed. See docs for the schema.")
    src.add_argument("--demo-file", type=Path, help="Alternative copy of the synthetic demo JSON.")
    args = parser.parse_args()
    if not 1 <= args.poll <= 3600:
        parser.error("--poll must be from 1 to 3600 seconds")
    feed = Feed(args.source or args.demo_file or DEMO_FILE, not bool(args.source), args.poll)
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.feed = feed
        feed.start()
        host, port = server.server_address[:2]
        print(f"GCC Signal Desk running at http://{host}:{port} ({'demo' if feed.demo else 'connected'} data, {args.poll}s source poll)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            feed.stop()


if __name__ == "__main__":
    main()
