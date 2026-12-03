#!/usr/bin/env python3
"""Create the portable synthetic dashboard, without changing the Python app."""
from pathlib import Path
import json
import re
import runpy
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STATIC = ROOT / "static"
DIST = HERE / "dist"
CONFIG = runpy.run_path(str(ROOT / "server.py"))
FIXTURE = ROOT / "data" / "demo_records.json"

PAGE_CSS = """
.portable-actions {display:flex;align-items:center;gap:11px}
.portable-link {color:#3157af;font-size:12px;font-weight:720;text-underline-offset:3px;white-space:nowrap}
.portable-banner {display:flex;gap:9px;align-items:baseline;padding:8px 11px;margin:0 0 10px;border:1px solid #ebdfc8;border-radius:7px;background:#fcf5e7;color:#6b4e20;font-size:11.5px;line-height:1.45}
.portable-banner strong {white-space:nowrap}
.portable-card {width:min(100% - 32px,680px);margin:38px auto;padding:clamp(18px,5vw,38px);border:1px solid #dce4ef;border-radius:12px;background:white;box-shadow:0 3px 24px #13274f0e}
.portable-card-header {margin:0 0 12px;color:#42649a;font-weight:800;font-size:11px;letter-spacing:.11em}
.portable-card h1 {font-size:clamp(26px,4vw,38px);margin-bottom:10px}
.portable-card a {font-size:13px;font-weight:720;text-underline-offset:3px}
.portable-card dl {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;margin-top:15px}
.portable-card dl div {padding:8px 0;border-top:1px solid #dce4ef}
.portable-card dt {font-weight:700;font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:#526786}
.portable-card dd {margin:5px 0 0;font-size:14px}
.portable-card blockquote {margin:15px 0;padding:12px;border-left:4px solid #557de0;background:#eef4ff;color:#213b6b;font-size:15px;line-height:1.45}
.portable-evidence-note {padding:9px 10px;background:#fcf5e7;color:#6b4e20;border-radius:6px;font-size:13px;line-height:1.4}
@media(max-width:570px) {.portable-actions{gap:6px}.portable-link{font-size:10px}.portable-banner{display:block}.portable-banner strong{margin-right:4px}}
@media(max-width:370px) {.topbar-inner{gap:7px}.portable-actions{flex-direction:column;align-items:flex-end;gap:3px;padding:5px 0}.portable-actions .mode-badge{padding:3px 5px}}
"""

config_json = json.dumps({
    "fixture": json.loads(FIXTURE.read_text(encoding="utf-8")),
    "vocabulary": CONFIG["KNOWN"],
    "neutralWords": sorted(CONFIG["NEUTRAL_WORDS"]),
    "dateOptions": CONFIG["DATE_OPTIONS"],
    "asOf": CONFIG["DEMO_CLOCK"].isoformat(),
}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

page = (STATIC / "index.html").read_text(encoding="utf-8")
app = (STATIC / "app.js").read_text(encoding="utf-8")
css = (STATIC / "styles.css").read_text(encoding="utf-8")
adapter = (HERE / "browser_agent.js").read_text(encoding="utf-8")

page = page.replace('<link rel="stylesheet" href="/styles.css">', f"<style>\n{css}{PAGE_CSS}\n</style>")
page = page.replace('  <script defer src="/app.js"></script>\n', "")
page = page.replace('<div class="mode-badge" id="mode-badge">', '<div class="portable-actions"><a class="portable-link" href="./materials.html">Leadership materials</a><div class="mode-badge" id="mode-badge">')
page = page.replace('<span id="mode-label">Connecting</span></div>', '<span id="mode-label">Connecting</span></div></div>')
page = page.replace('    <section class="ask-panel"', '''    <p class="portable-banner"><strong>Browser-only demo</strong> Fictional companies and evidence. Date windows end on 3 Dec 2026. No live hiring feed is connected.</p>
    <section class="ask-panel"''')
replacement = """async function readResponse(url, options = {}) {
  return window.GCC_PORTABLE.readResponse(url, options);
}
"""
app = re.sub(r"async function readResponse\(url, options = \{\}\) \{.*?\n\}", lambda _: replacement.rstrip(), app, count=1, flags=re.DOTALL)
app = app.replace("new URL(value, window.location.origin)", "new URL(value, window.location.href)")
app = app.replace('if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;',
                  '''if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;
    if (url.protocol === "file:" && url.pathname === location.pathname && url.hash.startsWith("#evidence=")) return url.href;''')
app = app.replace('  const seconds = Number(state.payload?.sync?.pollSeconds) || 4;', '  if (state.payload?.sync?.pollSeconds === 0) return;\n  const seconds = Number(state.payload?.sync?.pollSeconds) || 4;')
app = app.replace('"Last successful sync"', '"Last successful read"')
app = app.replace('"Auto-sync every " + pollSeconds + " seconds" : "Retrying connection"', '"Snapshot check every " + pollSeconds + " seconds" : "No live feed · Bundled file"')
app = app.replace('" · Awaiting a successful source sync"', '" · Awaiting a successful source read"')
page = page.replace('<dt>Last successful sync</dt>', '<dt>Last successful read</dt>')
page = page.replace("</body>", f"""<script>
window.GCC_PORTABLE_CONFIG = {config_json};
{adapter}
if (window.GCC_PORTABLE.evidenceMode()) {{
  window.GCC_PORTABLE.showEvidence();
}} else {{
{app}
}}
</script>
</body>""")
DIST.mkdir(parents=True, exist_ok=True)
(DIST / "index.html").write_text(page, encoding="utf-8")
shutil.copyfile(FIXTURE, DIST / "demo_records.json")
