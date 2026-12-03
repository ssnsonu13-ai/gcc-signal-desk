"""Generate the editable leadership deck and diagrams.net mind map.

Usage: python presentation/build_deck.py
A verified dashboard screenshot (deliverables/dashboard-screenshot.png) and
presentation/demo_run.json are required for a final deck. --draft is for layout.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.xmlchemy import OxmlElement
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deliverables"
W, H = 13 + 1 / 3, 7.5
FONT = "Arial"

INK = "14282B"
DEEP = "102C2D"
DARK = "173939"
TEAL = "116C59"
MINT = "BFE9D7"
MINTBG = "E3F2EC"
PAPER = "F5F6F0"
WHITE = "FFFFFF"
MUTED = "476065"
SOFT = "D1DDDA"
DARK_SOFT = "9EBDB4"
AMBER_BG = "F7ECD3"
AMBER = "775213"

REFERENCE = {
    "headline": "The reference turns a hiring question into a shortlist",
    "subtitle": "Publisher-displayed Ask example  |  Pune, not our Bengaluru demo",
    "goal": "Decide which GCC\naccounts to pursue",
    "nodes": [
        ("01", "Ask in plain English", "“BFSI GCCs in Pune hiring\ndata engineers”"),
        ("02", "Check the interpretation", "BFSI · Pune · Data engineering\n3+ roles in 90 days"),
        ("03", "Review the matches", "12 GCCs shown with company\nresults and role counts."),
        ("04", "Refine or prioritise", "Refine in Ask. Choosing accounts\nto verify is our inference."),
    ],
    "gap": "Observed  •  Tour → Ask opens the chapter.     Gap  •  The signed-in overview and query were not verified.",
    "notes": """Observed access on 3 December 2026: the supplied https://gccexplorer.com/overviewRework redirected to a lowercase path and returned 404. The fallback https://gccexplorer.com/overview redirected to https://gccexplorer.com/auth. On the public Product Tour, clicking Ask opens the Ask chapter at https://gccexplorer.com/product-tour#ask. On the public sample page, clicking “Sample 01 · GCC Profile” navigates to https://gccexplorer.com/sample#profile and shows illustrative footprint and roles-open-now indicators, followed by an opportunity breakdown. This was chapter navigation, not market filtering.

Publisher-displayed interaction at https://gccexplorer.com/home/ask.webp: the example “BFSI GCCs in Pune hiring data engineers” is shown with Understood as chips for BFSI, Pune and Hiring Data engineering (3+ roles · 90d). The display shows 12 GCCs match, per-company role counts, a labeled AI summary and a refinement box. The Product Tour documents that the user can inspect interpretation, refine, save a search or turn it into a trigger. These outcomes were not reproduced in an authenticated session. The 12 results are the publisher example, not current Pune market data. Shortlisting accounts for sales follow-up is our inference.

https://gccexplorer.com/methodology describes the publisher’s approach to verifying and matching GCC, hiring and opportunity information. The software stack and underlying private implementation are unknown. We used the product as a reference and did not reuse its records. Terms: https://gccexplorer.com/terms""",
}

def inch(n: float):
    return Inches(n)

def rgb(value: str):
    return RGBColor.from_string(value)

def solid(shape, color: str, stroke: str | None = None):
    style = shape._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:
        shape._element.remove(style)
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(color)
    if stroke:
        shape.line.color.rgb = rgb(stroke)
        shape.line.width = Pt(0.9)
    else:
        shape.line.fill.background()

def box(slide, x, y, w, h, color, stroke=None, rounded=0):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(kind, inch(x), inch(y), inch(w), inch(h))
    solid(shape, color, stroke)
    if rounded:
        shape.adjustments[0] = rounded
    return shape

def txt(slide, content, x, y, w, h, size, color=INK, bold=False, align=None,
        v_align=MSO_ANCHOR.TOP, spacing=1.08, wrap=False):
    sh = slide.shapes.add_textbox(inch(x), inch(y), inch(w), inch(h))
    tf = sh.text_frame
    tf.clear()
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.word_wrap = wrap
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = v_align
    for i, line in enumerate(content.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_before = Pt(0)
        p.space_after = Pt(0)
        p.line_spacing = spacing
        if align is not None:
            p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.name = FONT
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = rgb(color)
    return sh

def line(slide, x1, y1, x2, y2, color=SOFT, width=1.1, arrow=False):
    sh = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, inch(x1), inch(y1), inch(x2), inch(y2))
    style = sh._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style")
    if style is not None:
        sh._element.remove(style)
    sh.line.color.rgb = rgb(color)
    sh.line.width = Pt(width)
    if arrow:
        marker = OxmlElement("a:tailEnd")
        marker.set("type", "triangle")
        marker.set("w", "sm")
        marker.set("len", "sm")
        sh.line._get_or_add_ln().append(marker)
    return sh

def circle(slide, x, y, diameter, fill):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, inch(x), inch(y), inch(diameter), inch(diameter))
    solid(shape, fill)
    return shape

def base(prs, index, section, dark=False, compact=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    f = slide.background.fill
    f.solid()
    f.fore_color.rgb = rgb(DEEP if dark else PAPER)
    badge = MINT if dark else TEAL
    circle(slide, .60, .36, .115, badge)
    txt(slide, "GCC EXPLORER  /  " + section, .82, .321, 10, .24, 11, badge, True)
    fy = 7.15 if compact else 7.03
    line(slide, .60, fy, 12.73, fy, "46716A" if dark else SOFT, .8)
    txt(slide, "LEADERSHIP DEMO", .60, fy + .105, 4, .20, 9,
        DARK_SOFT if dark else MUTED, True)
    txt(slide, f"0{index}  /  05", 11.5, fy + .105, 1.23, .20, 9,
        DARK_SOFT if dark else MUTED, True, PP_ALIGN.RIGHT)
    return slide

def heading(slide, text, subtitle, size=35):
    txt(slide, text, .60, .69, 12.1, .70, size, INK, True)
    if subtitle:
        txt(slide, subtitle, .62, 1.45, 12.0, .35, 15, MUTED)

def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text

def slide_one(prs):
    s = base(prs, 1, "THE DECISION", True)
    txt(s, "Use recent hiring evidence\nto decide which GCCs to pursue", .60, .93, 12, 1.56,
        44, WHITE, True, spacing=1.02)
    txt(s, "For India-focused sales and account research teams", .63, 2.76, 12, .40,
        20, MINT, True)
    txt(s, "A directory can tell a researcher which centres exist. The harder job is\nfinding a dated signal worth checking before an account goes on the list.",
        .63, 3.29, 12.0, .84, 18, "D4E9E1")
    box(s, .62, 4.50, 12.08, 1.96, DARK, "4A766E", .10)
    box(s, .86, 4.77, 1.88, .30, MINT, rounded=.19)
    txt(s, "THE SALES QUESTION", .88, 4.825, 1.84, .19, 9, DEEP, True, PP_ALIGN.CENTER)
    txt(s, "Which Bengaluru GCCs in banking, financial services and insurance\nshow evidence of hiring data engineers in the past 30 days?",
        .88, 5.23, 11.50, .88, 21, WHITE, True)
    notes(s, """GCC means Global Capability Centre. Here the user is an India-focused account researcher or salesperson. A hiring signal is a lead for further qualification, not proof of headcount, budget, buying intent, or hiring outcome. The question is the representative workflow specified in the project brief. The strength of a dated, attributable shortlist is a product hypothesis to test, not an observed benefit.

Reference context: https://gccexplorer.com/product-tour and https://gccexplorer.com/methodology. No GCC Explorer records were used in the independent demo.""")
    return s

def step_card(slide, item, x, y):
    no, title, copy = item
    box(slide, x, y, 3.75, 1.45, WHITE, SOFT, .10)
    circle(slide, x+.20, y+.22, .31, MINTBG)
    txt(slide, no, x+.20, y+.281, .31, .19, 9.4, TEAL, True, PP_ALIGN.CENTER)
    txt(slide, title, x+.65, y+.209, 2.94, .38, 15.8, INK, True)
    txt(slide, copy, x+.22, y+.71, 3.28, .55, 14.0, MUTED, spacing=1.06)

def slide_two(prs):
    s = base(prs, 2, "REFERENCE JOURNEY")
    heading(s, REFERENCE["headline"], REFERENCE["subtitle"], 30)
    locs = [(.62, 2.03), (8.96, 2.03), (8.96, 4.16), (.62, 4.16)]
    core_x, core_y, core_w, core_h = 4.99, 3.14, 3.36, 1.35
    center_x, center_y = core_x+core_w/2, core_y+core_h/2
    for x, y in locs:
        side_left = x < core_x
        line(s, x+3.75 if side_left else x, y+.68, center_x, center_y, "A6C3BA", 1.2)
    line(s, 4.55, 2.35, 8.77, 2.35, TEAL, 1.4, True)
    line(s, 12.48, 3.55, 12.48, 4.08, TEAL, 1.4, True)
    line(s, 8.79, 5.28, 4.56, 5.28, TEAL, 1.4, True)
    for loc, item in zip(locs, REFERENCE["nodes"]):
        step_card(s, item, *loc)
    box(s, core_x, core_y, core_w, core_h, DEEP, rounded=.11)
    txt(s, "USER GOAL", core_x+.20, core_y+.23, core_w-.40, .22, 10.2, MINT, True, PP_ALIGN.CENTER)
    txt(s, REFERENCE["goal"], core_x+.14, core_y+.55, core_w-.28, .60, 18.2, WHITE, True,
        PP_ALIGN.CENTER, spacing=1.02)
    box(s, .62, 5.97, 12.09, .54, AMBER_BG, rounded=.10)
    txt(s, REFERENCE["gap"], .80, 6.13, 11.72, .25, 14, AMBER, True)
    notes(s, REFERENCE["notes"])
    return s

def flow_card(slide, x, num, label, copy, badge=None):
    y, w, h = 2.00, 3.68, 2.04
    box(slide, x, y, w, h, WHITE, SOFT, .10)
    txt(slide, num, x+.23, y+.24, .4, .22, 10.7, TEAL, True)
    txt(slide, label, x+.23, y+.54, w-.46, .38, 21, INK, True)
    txt(slide, copy, x+.23, y+1.08, w-.43, .65, 15.1, MUTED)
    if badge:
        txt(slide, badge, x+.23, y+1.70, w-.43, .23, 9.5, TEAL, True)

def slide_three(prs):
    s = base(prs, 3, "DESIGN")
    heading(s, "One evidence set powers the answer and the dashboard",
            "An independent prototype built around the account-shortlisting decision", 31)
    flow_card(s, .62, "01  /  IN", "Evidence source", "Company, role, evidence date\nand source link per record.", "DEMO FEED  /  CONFIGURABLE CONNECTOR")
    flow_card(s, 4.83, "02  /  MATCH", "Question agent", "Turns plain English into\nvisible filters and matches.")
    flow_card(s, 9.04, "03  /  OUT", "Live dashboard", "Reuses those same matches in\ncounts, chart and source details.")
    line(s, 4.41, 2.96, 4.72, 2.96, TEAL, 1.65, True)
    line(s, 8.62, 2.96, 8.93, 2.96, TEAL, 1.65, True)
    txt(s, "TWO CHOICES THAT MAKE THE RESULT CHECKABLE", .63, 4.43, 12.0, .25, 11, TEAL, True)
    for x, title, copy in [
        (.62, "Reveal what the agent heard", "Users can correct the filters and inspect the\nsource behind each match."),
        (6.78, "Keep the last good data visible", "A failed refresh shows its age and keeps the\nprevious results usable."),
    ]:
        box(s, x, 4.90, 5.94, 1.55, MINTBG, rounded=.12)
        txt(s, title, x+.23, 5.13, 5.48, .36, 18.4, INK, True)
        txt(s, copy, x+.23, 5.62, 5.48, .57, 15, MUTED)
    notes(s, """The natural-language interface in this prototype is a constrained parser for geography, industry, role and time windows. It uses a common filtering path for the question and dashboard controls. It asks for clarification rather than guessing when the supported intent is ambiguous. Missing dates are excluded when applying a date window, no-match results are explicit, and the evidence detail links to the record's original source.

The demonstration uses fictional fixtures and local source cards, not publisher data. A configurable JSON connector can use a permitted local file or approved web feed. Frequent polling illustrates the working refresh path without forcing a streaming dependency. On refresh failure the last successful in-memory snapshot remains visible with a stale/error indicator and age. No paid or production feed was connected.

A plain-English interface is not presented as unique. GCC Explorer documents an Ask capability at https://gccexplorer.com/. This slide describes our implementation only. See local setup and evidence analysis for details.""")
    return s

def slide_four(prs, image, run):
    s = base(prs, 4, "RUNNING BUILD", compact=True)
    heading(s, "The dashboard makes a hiring match traceable", None, 33)
    # Crop the browser's branding and page introduction in PowerPoint, keeping
    # the question, totals, source rows, status and chart at a useful scale.
    l, t, r, b = 54 / 1440, 190 / 810, 54 / 1440, 38 / 810
    iw, ih = (1440, 810)
    if image.is_file():
        with Image.open(image) as im:
            iw, ih = im.size
    aspect = (iw * (1 - l - r)) / (ih * (1 - t - b))
    sw, sh = min(12.10, 5.27 * aspect), min(5.27, 12.10 / aspect)
    sx, sy = (W - sw) / 2, 1.805
    box(s, .62, 1.388, 1.16, .285, AMBER_BG, rounded=.13)
    txt(s, "DEMO DATA", .64, 1.448, 1.12, .18, 9.7, AMBER, True, PP_ALIGN.CENTER)
    evidence_count = run.get("evidence_count")
    count_label = f"  ·  {evidence_count} dated evidence records" if evidence_count is not None else ""
    status = run["polling_label"].replace("\n", " ")
    txt(s, f'{run["matching_accounts"]} matching GCCs{count_label}  ·  {status}',
        1.94, 1.41, 10.75, .26, 14, MUTED, True)
    box(s, sx-.015, sy-.015, sw+.03, sh+.03, SOFT)
    if image.is_file():
        pic = s.shapes.add_picture(str(image), inch(sx), inch(sy), width=inch(sw), height=inch(sh))
        pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = l, t, r, b
        pic.name = "Running dashboard screenshot, cropped to question, evidence and freshness"
    else:
        box(s, sx, sy, sw, sh, WHITE)
        txt(s, "Dashboard capture pending", sx + .5, sy + .5, sw - 1, .8, 23, MUTED, True)
    notes(s, """This is a screenshot of the running independent build, cropped to the question, shortlist and freshness panels. It is not a mockup or footage of the reference site. The complete capture is supplied separately. All company and hiring names in the picture are fictional demonstration fixtures. Supporting links point to local demo evidence, not evidence of actual hiring.

Question used: """ + run["question"].rstrip(".") + "\nRun result: " + run["result_detail"] +
        "\nControlled refresh verification: " + run["refresh_detail"] +
        "\nFreshness labels distinguish the latest source record from the last successful sync. " +
        "The related verification report records the no-match and failed-refresh checks.")
    return s

def slide_five(prs):
    s = base(prs, 5, "PILOT DECISION", True)
    txt(s, "Approve a two-week pilot on a permitted feed", .60, .82, 12.0, .78, 37, WHITE, True)
    txt(s, "Test whether researchers can build the same verified shortlist faster.",
        .61, 1.79, 12, .42, 19.3, MINT)
    for x, no, title, copy in [
        (.62, "01", "Run a fair comparison", "Give 3–5 researchers the\nsame 10 account questions\nacross both workflows."),
        (4.73, "02", "Check time and quality", "Compare median minutes to\na verified shortlist. Audit\nsource and date accuracy."),
        (8.84, "03", "Set a clear go/no-go bar", "Aim for at least 30% faster,\nwith no drop in verified\nmatch coverage."),
    ]:
        box(s, x, 2.65, 3.87, 2.54, DARK, "517B72", .10)
        txt(s, no, x+.23, 2.86, .78, .24, 11, MINT, True)
        txt(s, title, x+.23, 3.25, 3.42, .36, 16.3, WHITE, True)
        txt(s, copy, x+.23, 3.84, 3.41, .94, 16, "D7ECE5")
    box(s, .62, 5.63, 12.09, .75, MINT, rounded=.10)
    txt(s, "Decision today   Name a pilot owner and approve one data source with reuse rights.",
        .88, 5.88, 11.57, .33, 17, DEEP, True)
    notes(s, """Proposed pilot design, not a measured outcome: appoint a sales research lead, recruit 3–5 users and prepare 10 representative account questions with an independently reviewed evidence set. Use the same source and time window for both workflows. Counterbalance order or use equivalent task pairs to reduce learning effects. Include permission and source availability checks before the trial.

For each question, measure minutes to a shortlist that passes independent review. For quality, record source/date validity of returned accounts and coverage of the independently reviewed true matches. Count incomplete tasks and capture correction and clarification needs. The proposal is at least 30% lower median time with no decrease in match coverage and no loss of evidence validity. Agree the threshold and pilot size before launch. The prototype demonstrates mechanics on synthetic records; it does not establish a business return.

Requested leadership decision: authorise two weeks, name a pilot owner and approve access to a feed that permits this reuse. Defer rollout until paired benchmark results and feed quality support it.""")
    return s

def xml_node(container, **attrs):
    return ET.SubElement(container, "mxCell", {k: str(v) for k, v in attrs.items()})

def xml_geometry(cell, **attrs):
    return ET.SubElement(cell, "mxGeometry", {"as": "geometry", **{k: str(v) for k, v in attrs.items()}})

def build_mind_map(path):
    root = ET.Element("mxfile", {"host":"app.diagrams.net", "compressed":"false"})
    diagram = ET.SubElement(root, "diagram", {"id":"gcc-account-research", "name":"GCC reference journey"})
    graph = ET.SubElement(diagram, "mxGraphModel", {"dx":"1260","dy":"650","grid":"1","gridSize":"10",
        "guides":"1","tooltips":"1","connect":"1","arrows":"1","fold":"1",
        "page":"1","pageScale":"1","pageWidth":"1260","pageHeight":"650","math":"0","shadow":"0"})
    model = ET.SubElement(graph, "root")
    xml_node(model, id="0")
    xml_node(model, id="1", parent="0")
    def vertex(id_, value, style, x, y, width, height):
        return xml_geometry(xml_node(model, id=id_, value=value, style=style, vertex="1", parent="1"),
                            x=x, y=y, width=width, height=height)
    def edge(id_, source, target, style, label=""):
        return xml_geometry(xml_node(model, id=id_, value=label, edge="1", source=source,
                            target=target, parent="1", style=style), relative="1")
    text_style = "text;whiteSpace=wrap;html=1;align=left;verticalAlign=middle;fontFamily=Arial;"
    font_style = "rounded=1;html=1;whiteSpace=wrap;spacing=15;fontFamily=Arial;verticalAlign=middle;"
    vertex("heading", REFERENCE["headline"], text_style + "fontSize=30;fontStyle=1;fontColor=#14282B;",
            55, 35, 1150, 55)
    vertex("subtitle", REFERENCE["subtitle"], text_style + "fontSize=17;fontColor=#476065;",
            55, 87, 1150, 42)
    for i, (x, y) in enumerate([(55,175),(865,175),(865,395),(55,395)], 1):
        no, title, copy = REFERENCE["nodes"][i-1]
        label = f'<b><span style="color:#116C59">{no}</span> &nbsp; {title}</b><br><br>{copy.replace(chr(10), "<br>")}'
        vertex(f"step-{i}", label, font_style+"align=left;fillColor=#FFFFFF;strokeColor=#B9CFCA;"
              "fontSize=18;fontColor=#14282B;", x, y, 340, 130)
    vertex("goal", '<b><span style="color:#BFE9D7;font-size:14px">USER GOAL</span><br>' +
           REFERENCE["goal"].replace("\n", "<br>") + "</b>",
           font_style + "fillColor=#102C2D;strokeColor=#102C2D;fontSize=23;fontColor=#FFFFFF;",
           465, 280, 330, 126)
    for i in range(1, 5):
        edge(f"branch-{i}", "goal", f"step-{i}", "endArrow=none;html=1;strokeColor=#A6C3BA;strokeWidth=2;")
    for i in range(1, 4):
        style = "endArrow=block;endFill=1;html=1;strokeColor=#116C59;strokeWidth=2;"
        if i == 1:
            style += "exitX=1;exitY=0.3;entryX=0;entryY=0.3;"
        if i == 2:
            style += "exitX=0.93;exitY=1;entryX=0.93;entryY=0;"
        if i == 3:
            style += "exitX=0;exitY=0.77;entryX=1;entryY=0.77;"
        edge(f"action-{i}", f"step-{i}", f"step-{i+1}", style)
    vertex("gap", REFERENCE["gap"], font_style+"align=left;fillColor=#F7ECD3;strokeColor=none;"
           "fontSize=16;fontColor=#775213;fontStyle=1;", 55, 560, 1150, 53)
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--draft", action="store_true", help="allow temporary placeholders for layout previews")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    source = OUT / "dashboard-screenshot.png"
    run_path = ROOT / "presentation" / "demo_run.json"
    if not args.draft and (not source.is_file() or not run_path.is_file()):
        parser.error("final output requires the running dashboard screenshot and observed demo_run.json")
    run = json.loads(run_path.read_text()) if run_path.is_file() else {
        "matching_accounts":"—","polling_label":"Refresh\nverification\npending",
        "question":"Pending","result_detail":"Pending","refresh_detail":"Pending",
    }
    prs = Presentation()
    prs.slide_width, prs.slide_height = inch(W), inch(H)
    prs.core_properties.title = "GCC Explorer | Leadership Demonstration"
    prs.core_properties.subject = "Verified account research for Global Capability Centres in India"
    prs.core_properties.author = "GCC Explorer prototype team"
    prs.core_properties.keywords = "GCC, Global Capability Centres, account research, hiring evidence, pilot"
    slide_one(prs)
    slide_two(prs)
    slide_three(prs)
    slide_four(prs, source, run)
    slide_five(prs)
    destination = OUT / "GCC_Explorer_Leadership.pptx" if not args.draft else Path("/tmp/GCC_Explorer_Layout_Draft.pptx")
    prs.save(destination)
    if not args.draft:
        build_mind_map(OUT / "GCC_Explorer_User_Journey.drawio")
    print(destination)

if __name__ == "__main__":
    main()
