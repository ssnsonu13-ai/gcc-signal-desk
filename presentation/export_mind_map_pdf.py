"""Export the editable GCC Explorer .drawio graph to a standalone vector PDF.

Run from any folder with Python 3 and reportlab installed:
    python presentation/export_mind_map_pdf.py
"""
from argparse import ArgumentParser
from math import hypot
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parents[1]


def styles(cell):
    return dict(s.split("=", 1) for s in cell.attrib["style"].split(";") if "=" in s)


def rect(cell):
    geometry = cell.find("mxGeometry").attrib
    return tuple(float(geometry[k]) for k in ("x", "y", "width", "height"))


def centre(r):
    x, y, w, h = r
    return x + w/2, y + h/2


def toward(r, target):
    x, y = centre(r)
    dx, dy = target[0]-x, target[1]-y
    ratio = min(r[2]/(2*abs(dx)) if dx else float("inf"), r[3]/(2*abs(dy)) if dy else float("inf"))
    return x + dx*ratio, y + dy*ratio


def anchor(r, style, key):
    x, y, w, h = r
    return x + w*float(style[key+"X"]), y + h*float(style[key+"Y"])


def markup(text):
    def span(match):
        src = match.group(1)
        color = re.search(r"color:(#[0-9A-Fa-f]{6})", src)
        size = re.search(r"font-size:(\d+)px", src)
        return "<font" + (f' color="{color[1]}"' if color else "") + (f' size="{size[1]}"' if size else "") + ">"
    text = re.sub(r'<span style="([^"]*)">', span, text)
    return text.replace("</span>", "</font>").replace("<br>", "<br/>").replace("&nbsp;", "&#160;")


def register_fonts():
    for directory in (Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/truetype/liberation2")):
        normal, bold = (directory / f"LiberationSans-{style}.ttf" for style in ("Regular", "Bold"))
        if normal.exists() and bold.exists():
            pdfmetrics.registerFont(TTFont("MapSans", normal))
            pdfmetrics.registerFont(TTFont("MapSans-Bold", bold))
            pdfmetrics.registerFontFamily("MapSans", normal="MapSans", bold="MapSans-Bold")
            return "MapSans", "MapSans-Bold"
    return "Helvetica", "Helvetica-Bold"


def export(source, destination):
    graph = ET.parse(source).find("./diagram/mxGraphModel")
    if graph is None:
        raise ValueError("Expected an uncompressed diagrams.net graph")
    width, height = (float(graph.attrib[k]) for k in ("pageWidth", "pageHeight"))
    cells = graph.findall("./root/mxCell")
    vertices = {c.attrib["id"]: c for c in cells if c.get("vertex") == "1"}
    edges = [c for c in cells if c.get("edge") == "1"]
    c = canvas.Canvas(str(destination), pagesize=(width, height), pageCompression=1)
    c.setTitle("GCC Explorer | User journey mind map")
    c.setSubject("Editable diagrams.net journey graph exported as a one-page vector PDF")
    c.setFillColor(colors.HexColor("#F5F6F0"))
    c.rect(0, 0, width, height, fill=1, stroke=0)
    for edge in edges:
        s = styles(edge)
        src, dst = (rect(vertices[edge.attrib[k]]) for k in ("source", "target"))
        start = anchor(src, s, "exit") if "exitX" in s else toward(src, centre(dst))
        end = anchor(dst, s, "entry") if "entryX" in s else toward(dst, centre(src))
        start, end = [(x, height-y) for x, y in (start, end)]
        c.setStrokeColor(colors.HexColor(s["strokeColor"]))
        c.setLineWidth(float(s["strokeWidth"]))
        if s["endArrow"] == "block":
            dx, dy = end[0]-start[0], end[1]-start[1]
            length = hypot(dx, dy)
            ux, uy = dx/length, dy/length
            bx, by = end[0]-ux*11, end[1]-uy*11
            c.line(*start, bx, by)
            arrow = c.beginPath()
            arrow.moveTo(*end)
            arrow.lineTo(bx+uy*4.2, by-ux*4.2)
            arrow.lineTo(bx-uy*4.2, by+ux*4.2)
            arrow.close()
            c.setFillColor(colors.HexColor(s["strokeColor"]))
            c.drawPath(arrow, fill=1, stroke=0)
        else:
            c.line(*start, *end)
    normal, bold = register_fonts()
    for vertex in vertices.values():
        s = styles(vertex)
        x, y, w, h = rect(vertex)
        y = height-y-h
        if "fillColor" in s:
            c.setFillColor(colors.HexColor(s["fillColor"]))
            stroke = s.get("strokeColor", "none")
            if stroke != "none":
                c.setStrokeColor(colors.HexColor(stroke))
                c.setLineWidth(1.25)
            c.roundRect(x, y, w, h, 11, fill=1, stroke=int(stroke != "none"))
        padding = float(s.get("spacing", 0))
        size = float(s["fontSize"])
        style = ParagraphStyle("node", fontName=bold if s.get("fontStyle") == "1" else normal,
            fontSize=size, leading=size*1.23, alignment=TA_LEFT if s.get("align") == "left" else TA_CENTER,
            textColor=colors.HexColor(s["fontColor"]), allowWidows=0, allowOrphans=0)
        value = Paragraph(markup(vertex.attrib["value"]), style)
        _, label_h = value.wrap(w-padding*2, h)
        if label_h > h:
            raise ValueError(f"Clipped map label: {vertex.attrib['id']}")
        value.drawOn(c, x+padding, y+(h-label_h)/2)
    c.showPage()
    c.save()


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--input", type=Path, default=ROOT/"deliverables/GCC_Explorer_User_Journey.drawio")
    p.add_argument("--output", type=Path, default=ROOT/"deliverables/GCC_Explorer_User_Journey.pdf")
    args = p.parse_args()
    export(args.input, args.output)
    print(args.output)
