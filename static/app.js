"use strict";

const exampleQuestion = "Which Bengaluru GCCs in banking, financial services and insurance have evidence of hiring data engineers in the past 30 days?";
const byId = (id) => document.getElementById(id);
const controls = ["city", "sector", "role", "days"];
const allLabels = {city: "All cities", sector: "All sectors", role: "All roles", days: "Any date"};
const optionNames = {city: "cities", sector: "sectors", role: "roles", days: "days"};
const localDate = new Intl.DateTimeFormat("en-IN", {day: "numeric", month: "short", year: "numeric", timeZone: "UTC"});
const localSync = new Intl.DateTimeFormat("en-IN", {day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23", timeZone: "Asia/Kolkata"});
const state = {payload: null, view: "agent", clarification: null, version: 0, busy: false, timer: 0, lastFocus: null};

function make(tag, value = "", className = "") {
  const node = document.createElement(tag);
  if (className) node.className = className;
  node.textContent = String(value ?? "");
  return node;
}

function linkIcon() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "line-icon");
  svg.setAttribute("viewBox", "0 0 16 16");
  svg.setAttribute("fill", "none");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  for (const [key, value] of Object.entries({
    d: "M4 12 12 4M6 4h6v6", stroke: "currentColor",
    "stroke-width": "1.6", "stroke-linecap": "round", "stroke-linejoin": "round"
  })) path.setAttribute(key, value);
  svg.append(path);
  return svg;
}

function getControlFilters() {
  return Object.fromEntries(controls.map((key) => [key, byId(key).value]));
}

function dateLabel(value) {
  if (!value) return "";
  const stamp = new Date(value);
  return Number.isNaN(stamp.getTime()) ? "" : localDate.format(stamp);
}

function syncLabel(value) {
  if (!value) return "";
  const stamp = new Date(value);
  return Number.isNaN(stamp.getTime()) ? "" : localSync.format(stamp) + " IST";
}

function ageLabel(seconds) {
  if (!Number.isFinite(seconds)) return "age unknown";
  const safe = Math.max(0, Math.round(seconds));
  if (safe < 1) return "less than a second old";
  if (safe < 60) return safe + (safe === 1 ? " second old" : " seconds old");
  if (safe < 3600) return Math.floor(safe / 60) + " min old";
  if (safe < 86400) return Math.floor(safe / 3600) + " hr old";
  return Math.floor(safe / 86400) + (safe < 172800 ? " day old" : " days old");
}

function sourceURL(value) {
  if (!value) return null;
  try {
    const url = new URL(value, window.location.origin);
    if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;
  } catch {
    // A malformed URL remains visible as an unavailable evidence link.
  }
  return null;
}

function setLink(node, url) {
  if (url) {
    node.href = url;
    node.target = "_blank";
    node.rel = "noopener noreferrer";
  } else {
    node.removeAttribute("href");
  }
}

function updateControls(options, filters) {
  for (const key of controls) {
    const select = byId(key);
    const values = (options?.[optionNames[key]] || []).map(String);
    const selected = String(filters?.[key] ?? "");
    if (selected && !values.includes(selected)) values.push(selected);
    const signature = JSON.stringify(values);
    if (select.dataset.signature !== signature) {
      const entries = [new Option(allLabels[key], ""), ...values.map((value) =>
        new Option(key === "days" ? "Past " + value + " days" : value, value))];
      select.replaceChildren(...entries);
      select.dataset.signature = signature;
    }
    select.value = selected;
  }
  byId("clear-filters").disabled = controls.every((key) => !byId(key).value);
}

function filterSummary(filters) {
  if (!filters) return "No filters applied";
  return [filters.city, filters.sector, filters.role, filters.days ? "Past " + filters.days + " days" : null].filter(Boolean).join(" · ") || "All cities, sectors, roles and dates";
}

function renderInterpretation() {
  const node = byId("interpretation");
  if (state.clarification) {
    node.dataset.status = "clarify";
    node.replaceChildren(make("strong", "Please clarify"), document.createTextNode(" · " + state.clarification + (state.payload ? " Shortlist unchanged." : "")));
    return;
  }
  if (!state.payload) return;
  const {summary, filters, sync} = state.payload;
  const unavailable = sync.status === "unavailable";
  const empty = summary.evidence === 0;
  node.dataset.status = unavailable ? "unavailable" : empty ? "empty" : "ready";
  const caption = state.view === "manual" ? "Manual filters" : "Interpreted filters";
  const note = unavailable ? " · Awaiting a successful source sync" : empty ? " · No matches" : "";
  node.replaceChildren(make("strong", caption), document.createTextNode(" · " + filterSummary(filters) + note));
}

function openDetail(record, button) {
  state.lastFocus = button;
  const demo = state.payload?.sync?.mode === "demo";
  byId("detail-kicker").textContent = demo ? "DEMO EVIDENCE RECORD" : "EVIDENCE RECORD";
  byId("detail-title").textContent = record.company;
  byId("detail-note").textContent = demo
    ? "This fictional observation demonstrates the workflow. It is not evidence about a real employer."
    : "This source observation is a research signal. Verify it before relying on it.";
  const properties = [
    ["City", record.city], ["Sector", record.sector], ["Hiring signal", record.role], ["Observed", dateLabel(record.observedOn) || "Date unavailable"], ["Source", record.sourceName]
  ];
  byId("detail-fields").replaceChildren(...properties.map(([name, value]) => {
    const group = make("div");
    group.append(make("dt", name), make("dd", value || "—"));
    return group;
  }));
  byId("detail-excerpt").textContent = record.excerpt || "No source excerpt is supplied.";
  const link = byId("detail-source");
  const url = sourceURL(record.sourceUrl);
  setLink(link, url);
  link.hidden = !url;
  byId("record-dialog").showModal();
  byId("close-detail").focus();
}

function renderEvidence(records, mode) {
  // Polls with unchanged records keep table focus and scroll position stable.
  const signature = JSON.stringify([mode, records]);
  const body = byId("records");
  if (body.dataset.signature === signature) return;
  body.dataset.signature = signature;
  body.replaceChildren(...records.map((record) => {
    const row = make("tr");
    row.dataset.recordId = record.id;
    const company = make("td");
    const companyButton = make("button", record.company, "company-button");
    companyButton.type = "button";
    companyButton.setAttribute("aria-label", "Inspect evidence for " + record.company);
    companyButton.addEventListener("click", () => openDetail(record, companyButton));
    company.append(companyButton, make("span", record.city + " · " + record.sector, "evidence-sub"));
    const role = make("td");
    role.append(make("span", record.role, "role-label"));
    const when = make("td");
    const label = dateLabel(record.observedOn);
    const time = make(label ? "time" : "span", label || "Undated", "date-label" + (label ? "" : " undated"));
    if (label) time.dateTime = record.observedOn;
    when.append(time);
    const source = make("td");
    const url = sourceURL(record.sourceUrl);
    if (url) {
      const anchor = make("a", mode === "demo" ? "Demo evidence" : (record.sourceName || "View evidence"), "source-link");
      anchor.title = record.sourceName || "Supporting source";
      anchor.setAttribute("aria-label", "Open supporting source for " + record.company + " in a new tab");
      setLink(anchor, url);
      anchor.append(linkIcon());
      source.append(anchor);
    } else {
      source.append(make("span", "Source unavailable", "unavailable-link"));
    }
    row.append(company, role, when, source);
    return row;
  }));
}

function renderChart(series, scope) {
  byId("series-scope").textContent = scope ? String(scope) : "";
  const plot = byId("series");
  const peak = Math.max(1, ...series.map(({count}) => count));
  plot.setAttribute("aria-label", series.length
    ? "Dated evidence over time. " + series.map(({label, count}) => label + ": " + count).join(". ")
    : "No dated evidence to chart");
  plot.replaceChildren(...series.map(({label, count}) => {
    const item = make("div", "", "bar-item");
    item.title = label + " · " + count + (count === 1 ? " dated record" : " dated records");
    const track = make("div", "", "bar-track");
    const fill = make("div", "", "bar-fill");
    fill.style.setProperty("--bar-percent", (32 * count / peak) + "px");
    fill.dataset.empty = String(count === 0);
    track.append(fill, make("span", count, "bar-count"));
    item.append(track, make("span", label, "bar-label"));
    return item;
  }));
  plot.hidden = series.length === 0;
  byId("chart-note").textContent = series.length ? "Counts by observation date for the selected filters." : "No dated evidence to chart.";
}

function renderSync(sync, offline = false) {
  const {mode, source, latestRecordAt, lastSuccessAt, pollSeconds, status, ageSeconds, error, revision} = sync || {};
  const modeNode = byId("mode-badge");
  modeNode.dataset.mode = mode || "";
  byId("mode-label").textContent = mode === "demo" ? "Demo data" : mode === "connected" ? "Connected source" : "No source";
  byId("footer-note").textContent = mode === "demo"
    ? "Fictional companies and evidence. No live hiring claims."
    : "Source observations are signals, not proof of open positions.";
  const healthNode = byId("sync-status");
  const actualStatus = offline ? "offline" : status || "unavailable";
  healthNode.dataset.status = actualStatus;
  healthNode.dataset.revision = revision ?? "";
  const healthLabels = {ok: "Up to date", stale: "Stale", unavailable: "Unavailable", offline: "Offline"};
  byId("sync-label").textContent = healthLabels[actualStatus] || "Unknown";
  byId("data-source").textContent = source || "—";
  byId("latest-record").textContent = dateLabel(latestRecordAt) || "—";
  byId("latest-record").title = latestRecordAt || "";
  byId("last-sync").textContent = syncLabel(lastSuccessAt) || "—";
  byId("last-sync").title = lastSuccessAt || "";
  byId("poll-interval").textContent = pollSeconds ? "Auto-sync every " + pollSeconds + " seconds" : "Retrying connection";
  const detail = byId("stale-detail");
  detail.hidden = actualStatus === "ok";
  const seconds = offline && lastSuccessAt ? (Date.now() - new Date(lastSuccessAt).getTime()) / 1000 : ageSeconds;
  if (actualStatus === "offline") detail.textContent = lastSuccessAt
    ? "Connection lost. Keeping the last successful results (" + ageLabel(seconds) + ")."
    : "The dashboard cannot connect to the source service.";
  else if (actualStatus === "stale") detail.textContent = "Refresh failed. Keeping the last successful results (" + ageLabel(seconds) + ")." + (error ? " " + error : "");
  else if (actualStatus === "unavailable") detail.textContent = error || "No successful sync yet.";
}

function renderDashboard(payload) {
  state.payload = payload;
  const {options, filters, summary, records, series, sync} = payload;
  updateControls(options, filters);
  renderInterpretation();
  renderSync(sync);
  byId("count-accounts").textContent = summary.accounts;
  byId("count-evidence").textContent = summary.evidence;
  byId("count-undated").textContent = summary.missingDates;
  byId("undated-note").textContent = filters.days ? "Excluded from date filters" : "Shown without a date";
  byId("table-count").textContent = records.length + (records.length === 1 ? " record" : " records");
  const isEmpty = records.length === 0;
  byId("records-wrap").hidden = isEmpty;
  byId("empty-state").hidden = !isEmpty;
  byId("table-footer").hidden = isEmpty;
  if (isEmpty) {
    byId("empty-title").textContent = sync.status === "unavailable" ? "Source not available yet" : "No evidence matches these filters";
    byId("empty-copy").textContent = sync.status === "unavailable" ? "Results will appear after the first successful sync." : "No source records met these filters. Try a wider date range or remove one filter.";
  }
  renderEvidence(records, sync.mode);
  renderChart(series, summary.seriesScope);
}

async function readResponse(url, options = {}) {
  const resp = await fetch(url, {cache: "no-store", signal: AbortSignal.timeout(9000), ...options});
  let payload;
  try {
    payload = await resp.json();
  } catch {
    throw new Error("The service did not return usable data.");
  }
  if (!resp.ok) throw new Error(typeof payload.error === "string" ? payload.error : "The service could not complete that request.");
  return payload;
}

function showError(msg = "") {
  byId("request-alert").hidden = !msg;
  byId("request-alert").textContent = msg;
}

function schedulePoll() {
  window.clearTimeout(state.timer);
  const seconds = Number(state.payload?.sync?.pollSeconds) || 4;
  state.timer = window.setTimeout(() => {
    if (state.busy) schedulePoll();
    else fetchState("poll");
  }, Math.max(1, seconds) * 1000);
}

async function fetchState(kind) {
  const isPoll = kind === "poll";
  const version = isPoll ? state.version : ++state.version;
  if (!isPoll) {
    state.busy = true;
    byId("ask-submit").disabled = false;
    byId("ask-form").removeAttribute("aria-busy");
    byId("refresh-data").disabled = kind === "refresh";
    showError();
  }
  const params = new URLSearchParams(getControlFilters());
  if (kind === "refresh") params.set("refresh", "1");
  try {
    const payload = await readResponse("/api/state?" + params.toString());
    if (version !== state.version) return;
    if (kind === "filters") {
      state.view = "manual";
      state.clarification = null;
    }
    if (!state.payload && !state.clarification && kind !== "filters") state.view = "manual";
    renderDashboard(payload);
  } catch (error) {
    if (version !== state.version) return;
    renderSync(state.payload?.sync, true);
    if (!isPoll) {
      if (state.payload) updateControls(state.payload.options, state.payload.filters);
      showError("Could not load that view. Last successful results are still shown if available.");
    } else if (!state.payload && !state.clarification) {
      byId("interpretation").textContent = "Could not connect. Retrying automatically.";
    }
  } finally {
    if (version === state.version) {
      state.busy = false;
      byId("refresh-data").disabled = false;
      schedulePoll();
    }
  }
}

async function ask() {
  const question = byId("question").value.trim();
  byId("question").setCustomValidity(question ? "" : "Enter a question about India GCC hiring.");
  if (!question) {
    byId("question").reportValidity();
    schedulePoll();
    return;
  }
  const version = ++state.version;
  state.busy = true;
  byId("ask-submit").disabled = true;
  byId("refresh-data").disabled = false;
  byId("ask-form").setAttribute("aria-busy", "true");
  showError();
  byId("interpretation").dataset.status = "loading";
  byId("interpretation").textContent = "Interpreting your question…";
  try {
    const payload = await readResponse("/api/ask", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({question})
    });
    if (version !== state.version) return;
    const {interpretation} = payload;
    if (interpretation?.status === "clarify") {
      state.clarification = interpretation.message || "Include a specific city, sector, role or date range.";
      if (!state.payload) renderDashboard(payload);
      else renderInterpretation();
    } else {
      state.clarification = null;
      state.view = "agent";
      renderDashboard(payload);
    }
  } catch (error) {
    if (version !== state.version) return;
    if (state.payload) renderInterpretation();
    else byId("interpretation").textContent = "The example could not run. You can ask again or choose filters.";
    showError(error.message || "Could not answer the question.");
    if (!state.payload) renderSync(null, true);
  } finally {
    if (version === state.version) {
      state.busy = false;
      byId("ask-submit").disabled = false;
      byId("ask-form").removeAttribute("aria-busy");
      schedulePoll();
    }
  }
}

byId("ask-form").addEventListener("submit", (event) => {
  event.preventDefault();
  ask();
});
byId("question").addEventListener("input", () => byId("question").setCustomValidity(""));
byId("use-example").addEventListener("click", () => {
  byId("question").value = exampleQuestion;
  ask();
});
for (const key of controls) byId(key).addEventListener("change", () => fetchState("filters"));
byId("clear-filters").addEventListener("click", () => {
  for (const key of controls) byId(key).value = "";
  fetchState("filters");
});
byId("refresh-data").addEventListener("click", () => fetchState("refresh"));
byId("close-detail").addEventListener("click", () => byId("record-dialog").close());
byId("record-dialog").addEventListener("close", () => {
  if (state.lastFocus?.isConnected) state.lastFocus.focus();
});
byId("question").value = exampleQuestion;
ask();
