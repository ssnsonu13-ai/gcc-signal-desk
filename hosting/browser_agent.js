"use strict";

(function () {
  const config = window.GCC_PORTABLE_CONFIG;
  const dimensions = {city: "cities", sector: "sectors", role: "roles"};
  const empty = {city: "", sector: "", role: "", days: null};
  const millisPerDay = 86400000;
  const asOf = Date.parse(config.asOf + "T00:00:00Z");
  const pollSeconds = 5;
  const neutral = new Set(config.neutralWords);
  let snapshot, inFlight;
  let nextRead = 0;
  let lastSuccess = 0;
  let dataset = "";
  let revision = 0;
  let error = "";
  let embeddedOnly = !["http:", "https:"].includes(location.protocol);
  const feedUrl = new URL("./demo_records.json", location.href);
  const dateFormatter = new Intl.DateTimeFormat("en-US", {month: "short", day: "numeric", timeZone: "UTC"});

  const normal = (text) => text.normalize("NFKD").toLocaleLowerCase("en").replace(/\p{M}/gu, "").match(/[\p{L}\p{N}]+/gu)?.join(" ") || "";
  const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
  const dayFlags = /(?:(?:in|during|over) (?:the )?)?(?:past|last|previous|within) (?:the )?(\d{1,4}) (days?|weeks?|months?)\b/gu;

  function evidenceLink(id) {
    const uri = new URL(location.href);
    uri.hash = "evidence=" + encodeURIComponent(id);
    return uri.href;
  }

  function ensureSnapshot(raw) {
    if (!raw || typeof raw.sourceName !== "string" || !Array.isArray(raw.records)) {
      throw new Error("The published demo snapshot has an invalid schema.");
    }
    const keys = ["id", "company", "city", "sector", "role", "sourceName", "sourceUrl", "excerpt"];
    const ids = new Set();
    const records = raw.records.map((record) => {
      if (!record || keys.some((key) => typeof record[key] !== "string" || !record[key].trim())
          || !/^[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}$/.test(record.id)
          || ids.has(record.id) || record.sourceUrl !== "/evidence/" + record.id
          || (record.observedOn !== null && (!/^\d{4}-\d{2}-\d{2}$/.test(record.observedOn)
             || Number.isNaN(Date.parse(record.observedOn)) || iso(Date.parse(record.observedOn)) !== record.observedOn))) {
        throw new Error("The published demo snapshot contains an invalid record.");
      }
      ids.add(record.id);
      return {...record, sourceUrl: evidenceLink(record.id)};
    });
    return {name: raw.sourceName, records};
  }

  function useSnapshot(raw) {
    const candidate = ensureSnapshot(raw);
    const signature = JSON.stringify(raw);
    if (signature !== dataset) {
      revision++;
      dataset = signature;
    }
    snapshot = candidate;
    lastSuccess = Date.now();
    error = "";
  }

  async function refresh(force = false) {
    if (inFlight) return inFlight;
    if (snapshot && !force && Date.now() < nextRead) return;
    inFlight = (async () => {
      try {
        if (embeddedOnly) {
          useSnapshot(config.fixture);
          return;
        }
        let response;
        try {
          response = await fetch(feedUrl, {cache: "no-store", credentials: "same-origin", signal: AbortSignal.timeout(3500)});
        } catch {
          throw new Error("The published demo snapshot could not be reached.");
        }
        if (!response.ok || response.headers.get("content-type")?.includes("text/html")) {
          throw new Error("The published demo snapshot could not be opened.");
        }
        let decoded;
        try {
          decoded = await response.json();
        } catch {
          throw new Error("The published demo snapshot is not valid JSON.");
        }
        useSnapshot(decoded);
      } catch (cause) {
        if (!snapshot) {
          embeddedOnly = true;
          useSnapshot(config.fixture);
        } else {
          error = cause.message;
        }
      } finally {
        nextRead = Date.now() + pollSeconds * 1000 - 160;
      }
    })();
    try {
      await inFlight;
    } finally {
      inFlight = null;
    }
  }

  function matchSpans(text, field, records) {
    const names = new Map(records.map((row) => [normal(row[field]), row[field]]));
    const terms = new Map(Object.entries(config.vocabulary[field]));
    for (const label of names.values()) if (!terms.has(label)) terms.set(label, []);
    const hits = [];
    for (const [label, extras] of terms) {
      const aliases = [label, ...extras];
      const categoricalAliases = [...new Set(aliases.map((word) => names.get(normal(word))).filter(Boolean))];
      const resolved = names.get(normal(label)) || (categoricalAliases.length === 1 ? categoricalAliases[0] : label);
      for (const word of aliases) {
        const phrase = normal(word);
        if (!phrase) continue;
        const pattern = new RegExp("(?<![\\p{L}\\p{N}])" + phrase + "(?![\\p{L}\\p{N}])", "gu");
        for (const match of text.matchAll(pattern)) hits.push([match.index, match.index + match[0].length, names.get(phrase) || resolved]);
      }
    }
    const chosen = [];
    for (const hit of hits.sort((a, b) => ((b[1] - b[0]) - (a[1] - a[0])) || a[0] - b[0])) {
      if (!chosen.some(([start, end]) => hit[0] < end && hit[1] > start)) chosen.push(hit);
    }
    return chosen;
  }

  function interpret(question, records) {
    const q = normal(question);
    if (!q) return {issue: "Enter a question with a city, industry, role or date window."};
    if (/\b(?:not|without|except|exclude|excluding|before|after|since|between)\b/u.test(q)) {
      return {issue: "Use inclusive filters and a relative window such as “past 30 days”. Try a single city, sector and role."};
    }
    const filters = {...empty};
    const consumed = Array(q.length).fill(false);
    const cover = (start, end) => consumed.fill(true, start, end);
    const spans = [];
    for (const field of Object.keys(dimensions)) {
      const hits = matchSpans(q, field, records);
      const labels = [...new Set(hits.map((hit) => hit[2]))].sort();
      if (labels.length > 1) return {issue: "I found more than one " + field + " (" + labels.join(", ") + "). Choose one " + field + " for this search."};
      if (labels.length) {
        filters[field] = labels[0];
        for (const [start, end] of hits) {
          if (spans.some(([a, b]) => start < b && end > a)) return {issue: "A phrase matched more than one filter. Rephrase using distinct terms or choose filters directly."};
          spans.push([start, end]);
          cover(start, end);
        }
      }
    }

    const dates = [...q.matchAll(dayFlags)];
    if (dates.length > 1) return {issue: "I found more than one date window. Choose just one."};
    if (dates.length) {
      const [match, amount, units] = dates[0];
      if (units.startsWith("month")) return {issue: "Use an exact number of days or weeks so the date window is unambiguous."};
      filters.days = Number(amount) * (units.startsWith("week") ? 7 : 1);
      if (filters.days < 1 || filters.days > 365) return {issue: "Use a look-back window from 1 to 365 days."};
      cover(dates[0].index, dates[0].index + match.length);
    }
    const all = q.match(/\b(?:all time|all dates|any time|any date|ever)\b/u);
    if (all) {
      if (dates.length) return {issue: "Choose a date window or all dates, not both."};
      cover(all.index, all.index + all[0].length);
    }
    const unmatched = q.split("").map((char, i) => consumed[i] ? " " : char).join("").split(/\s+/).filter((term) => term && !neutral.has(term));
    if (unmatched.length) {
      const tail = [...new Set(unmatched)].join(" ").slice(0, 105).trim();
      return {issue: "I couldn't map “" + tail + "” to a supported filter. Use one city, one industry, one role and an explicit window in days or weeks."};
    }
    if (!Object.values(filters).some(Boolean) && !all) return {issue: "Add at least one city, industry, role or date window so I know which evidence you want."};
    return {filters};
  }

  function optionsFor(records, filters) {
    const options = {};
    for (const [key, plural] of Object.entries(dimensions)) {
      options[plural] = [...new Set(records.map((row) => row[key]).concat(filters[key] || []).filter(Boolean))].sort((a, b) => a.localeCompare(b, "en"));
    }
    options.days = [...new Set(config.dateOptions.concat(filters.days || []))].sort((a, b) => a - b);
    return options;
  }

  function chart(records, activeDays) {
    const relevant = records.map((row) => row.observedOn).filter(Boolean).sort();
    const start = activeDays ? asOf - (activeDays - 1) * millisPerDay : relevant.length ? Date.parse(relevant[0]) : asOf - 29 * millisPerDay;
    const length = (asOf - start) / millisPerDay + 1;
    const bins = Math.min(4, length);
    return [...Array(bins)].map((_, i) => {
      const first = start + Math.floor(i * length / bins) * millisPerDay;
      const last = start + (Math.floor((i + 1) * length / bins) - 1) * millisPerDay;
      const lower = iso(first), upper = iso(last);
      const label = first === last ? dateFormatter.format(first) : dateFormatter.format(first) + "–" + dateFormatter.format(last);
      return {label, start: lower, end: upper, count: relevant.filter((x) => lower <= x && x <= upper).length};
    });
  }

  function answer(question, rawFilters) {
    const records = snapshot.records;
    const parsed = question == null ? {filters: rawFilters} : interpret(question, records);
    const filters = {...empty, ...parsed.filters};
    const categorical = parsed.issue ? [] : records.filter((row) => Object.keys(dimensions).every(
      (field) => !filters[field] || row[field].toLowerCase() === filters[field].toLowerCase()));
    const lower = filters.days ? iso(asOf - (filters.days - 1) * millisPerDay) : null;
    const matches = categorical.filter((row) => row.observedOn
      ? row.observedOn <= config.asOf && (!lower || lower <= row.observedOn) : !lower)
      .sort((a, b) => (b.observedOn || "").localeCompare(a.observedOn || ""));
    const summary = {
      accounts: new Set(matches.map((row) => normal(row.company) || row.company.toLowerCase())).size,
      evidence: matches.length,
      missingDates: categorical.filter((row) => !row.observedOn).length,
      futureDates: categorical.filter((row) => row.observedOn && row.observedOn > config.asOf).length,
      seriesScope: filters.days ? "Past " + filters.days + " days" : "All dated matches",
    };
    return {
      filters, options: optionsFor(records, filters), summary, records: matches, series: chart(matches, filters.days),
      interpretation: {status: parsed.issue ? "clarify" : matches.length ? "ready" : "empty", message: parsed.issue || "", question},
      sync: {
        mode: "demo", source: embeddedOnly ? "Bundled synthetic snapshot" : "Published synthetic snapshot",
        latestRecordAt: records.map((row) => row.observedOn).filter((day) => day && day <= config.asOf).sort().at(-1),
        lastSuccessAt: new Date(lastSuccess).toISOString(), status: error ? "stale" : "ok", error,
        pollSeconds: embeddedOnly ? 0 : pollSeconds, clockDate: config.asOf,
        ageSeconds: (Date.now() - lastSuccess) / 1000, revision,
      },
    };
  }

  async function readResponse(route, options) {
    const url = new URL(route, "https://portable.invalid/");
    if (url.pathname === "/api/ask") {
      const {question} = JSON.parse(options.body);
      if (typeof question !== "string" || question.trim().length > 500) throw new Error("Enter a question of up to 500 characters.");
      await refresh();
      return answer(question, null);
    }
    const params = url.searchParams;
    const filters = {...empty};
    const days = params.get("days");
    for (const key of Object.keys(dimensions)) filters[key] = params.get(key) || "";
    if (days) {
      if (!/^\d+$/.test(days) || Number(days) < 1 || Number(days) > 365) throw new Error("Days must be a number from 1 to 365.");
      filters.days = Number(days);
    }
    await refresh(params.get("refresh") === "1");
    return answer(null, filters);
  }

  function evidenceMode() {
    return location.hash.startsWith("#evidence=");
  }

  async function showEvidence() {
    const id = new URLSearchParams(location.hash.slice(1)).get("evidence");
    const home = new URL(location.href);
    home.hash = "";
    const make = (tag, text) => {
      const node = document.createElement(tag);
      node.textContent = text;
      return node;
    };
    const header = make("header", "GCC SIGNAL DESK / DEMO EVIDENCE");
    header.className = "portable-card-header";
    const main = make("main", "");
    main.className = "portable-card";
    const back = make("a", "Back to dashboard");
    back.href = home.href;
    main.append(header, back, make("p", "Loading synthetic evidence…"));
    document.body.replaceChildren(main);
    await refresh();
    const record = snapshot.records.find((row) => row.id === id);
    if (!record) {
      main.replaceChildren(header, make("h1", "Evidence not found"), make("p", "This record is not in the current demo snapshot."), back);
      return;
    }
    document.title = record.company + " · Fictional evidence";
    const facts = make("dl", "");
    for (const [key, value] of [
      ["Location", record.city], ["Industry", record.sector], ["Hiring signal", record.role],
      ["Observed date", record.observedOn || "Undated"], ["Source type", record.sourceName], ["Record ID", record.id]
    ]) {
      const group = make("div", "");
      group.append(make("dt", key), make("dd", value));
      facts.append(group);
    }
    const note = make("p", "Synthetic demo. This card is fictional and does not verify an opening at a real employer.");
    note.className = "portable-evidence-note";
    main.replaceChildren(header, make("h1", record.company), note, facts, make("blockquote", record.excerpt), back);
  }

  window.addEventListener("hashchange", () => location.reload());
  window.GCC_PORTABLE = {readResponse, evidenceMode, showEvidence};
})();
