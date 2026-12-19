# -*- coding: utf-8 -*-
"""Tested helpers that build the Word file (python-docx, Python 3.6+). They hold the ONE look of the report, recorded from
the author's finished report: US Letter, margins, body 9 pt, table text 8 to 8.5 pt, line spacing 1.15, figure sizes,
captions, table widths and shading, references. skill/tools/build_report.py uses them; nobody has to write that script.

    from docx_blocks import *
    doc = new_document()          # page setup and styles (skill/assets/template.docx)
    add_title(doc)
    for item in iter_draft("output/draft_v2.md"):      # the draft IN ORDER:
        #   ("heading", level, text)   level 1 '## ' .. 4 '##### '
        #   ("para", text)             one paragraph; '- ', '> ', '^ ' lines come one by one with their prefix
        #   ("marker", "FIGURE"|"EQUATION"|"TABLE", n)
        ...
    add_references(doc)           # heading, intro line and the references
    doc.save("output/report.docx")
"""
import csv
import io
import json
import os
import re
from xml.sax.saxutils import escape

from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu
from docx.text.paragraph import Paragraph

from draft_io import ASSETS, parse_blocks, read

__all__ = ["new_document", "iter_draft", "add_title", "add_heading", "add_body", "add_figure", "add_equation",
           "add_table_from_csv", "add_references", "Document"]

_LAYOUT = json.loads(read(os.path.join(ASSETS, "layout.json")))
_ITEMS = _LAYOUT["items"]
_HEADS = ("h1", "h2", "h3", "h4")
_STATE = {"cursor": 0}  # position in the recorded layout


def iter_draft(path):
    for kind, text in parse_blocks(read(path)):
        if kind in _HEADS:
            yield ("heading", _HEADS.index(kind) + 1, re.sub(r"^#+ ", "", text))
        elif kind in ("fig", "eq", "table"):
            yield ("marker", {"fig": "FIGURE", "eq": "EQUATION", "table": "TABLE"}[kind], int(re.search(r"\d+", text).group(0)))
        else:
            yield ("para", text)


def new_document():
    doc = Document(os.path.join(ASSETS, "template.docx"))
    _STATE["cursor"] = 0
    return doc


def _put(doc, el):
    doc.element.body[-1].addprevious(el)  # the last child is the section properties
    return el


def _take(doc, kind, match=None):
    """the recorded look of the next slot of this kind. Headings, figures and tables are found anywhere; paragraphs only
    up to the next heading, so one missing or extra paragraph never shifts the look of the following sections.
    Empty spacer paragraphs that stood right before the slot are written first."""
    anywhere = kind in _HEADS or kind in ("fig", "eq", "table")
    order = list(range(_STATE["cursor"], len(_ITEMS))) + (list(range(0, _STATE["cursor"])) if anywhere else [])
    for j in order:
        s = _ITEMS[j]
        if s["kind"] == kind and (match is None or match(s)):
            k = j
            while k > 0 and _ITEMS[k - 1]["kind"] == "empty":
                k -= 1
            for e in _ITEMS[k:j]:
                _put(doc, parse_xml(e["xml"]))
            _STATE["cursor"] = j + 1
            return s
        if not anywhere and s["kind"] in _HEADS:
            break
    same = [s for s in _ITEMS if s["kind"] == kind]
    if kind == "p":  # default body paragraph: the most common recorded one
        pprs = [s["ppr"] for s in same]
        best = max(set(pprs), key=pprs.count)
        return [s for s in same if s["ppr"] == best][0]
    return same[0]


def _run(text, rpr, bold=False, italic=False):
    r = parse_xml("<w:r %s/>" % nsdecls("w"))
    props = parse_xml(rpr) if rpr else parse_xml("<w:rPr %s/>" % nsdecls("w"))
    for flag, tag in ((bold, "b"), (italic, "i")):
        if flag and props.find(qn("w:" + tag)) is None:
            props.insert(1 if len(props) and props[0].tag == qn("w:rFonts") else 0,
                         parse_xml("<w:%s %s/>" % (tag, nsdecls("w"))))
    r.append(props)
    r.append(parse_xml('<w:t %s xml:space="preserve">%s</w:t>' % (nsdecls("w"), escape(text))))
    return r


def _paragraph(text, ppr, rpr, bold_all=False, brpr=""):
    p = parse_xml("<w:p %s/>" % nsdecls("w"))
    if ppr:
        p.append(parse_xml(ppr))
    for k, part in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not part:
            continue
        if k % 2:
            p.append(_run(part, brpr or rpr, bold=True))
        else:
            for m, piece in enumerate(re.split(r"(?<!\*)\*([^*]+)\*(?!\*)", part)):
                if piece:
                    p.append(_run(piece, rpr, bold=bold_all, italic=bool(m % 2)))
    return p


def add_title(doc):
    return _put(doc, parse_xml(_LAYOUT["title"]))


def add_heading(doc, level, text):
    kind = _HEADS[level - 1]
    want = " ".join(text.split())
    s = _take(doc, kind, lambda x: " ".join(x["text"].split()) == want)
    return _put(doc, _paragraph(text, s["ppr"], s["rpr"]))


def add_body(doc, text):
    """one paragraph. '- ' dash item, '> ' indented item, '^ ' centred formula line, '**bold**' becomes bold."""
    kind = "p"
    for prefix, k in (("- ", "dash"), ("> ", "indent"), ("^ ", "formula")):
        if text.startswith(prefix):
            kind = k
    s = _take(doc, kind)
    if kind in ("indent", "formula"):
        text = text[2:]
    return _put(doc, _paragraph(text, s["ppr"], s["rpr"]))


def _picture(doc, kind, n, stem):
    s = _take(doc, kind, lambda x: x["n"] == n)
    p = _put(doc, _paragraph("", s["ppr"], ""))
    run = Paragraph(p, doc._body).add_run()
    run.add_picture(os.path.join(ASSETS, "figures", "%s%02d.png" % (stem, n)), width=Emu(s["cx"]), height=Emu(s["cy"]))
    for x in s["between"]:
        _put(doc, parse_xml(x))
    return _put(doc, parse_xml(s["caption"]))


def add_figure(doc, n):
    """picture + its caption (the caption is recorded text, not written by the agent)"""
    return _picture(doc, "fig", n, "fig")


def add_equation(doc, n):
    """an equation that the author keeps as a picture, + its caption"""
    return _picture(doc, "eq", n, "eq")


def add_table_from_csv(doc, n):
    slot = _take(doc, "table", lambda x: x["n"] == n)
    rows = list(csv.reader(io.open(os.path.join(ASSETS, "tables", "table%d.csv" % n), encoding="utf-8-sig", newline="")))
    tbl = parse_xml("<w:tbl %s/>" % nsdecls("w"))
    tbl.append(parse_xml(slot["tblPr"]))
    tbl.append(parse_xml(slot["tblGrid"]))
    for fmt, row in zip(slot["rows"], rows):
        tr = parse_xml("<w:tr %s/>" % nsdecls("w"))
        if fmt["trPr"]:
            tr.append(parse_xml(fmt["trPr"]))
        for cell, value in zip(fmt["cells"], row):
            tc = parse_xml("<w:tc %s/>" % nsdecls("w"))
            if cell["tcPr"]:
                tc.append(parse_xml(cell["tcPr"]))
            for x in cell["lead"]:
                tc.append(parse_xml(x))
            lines = value.split("\n")
            for k, line in enumerate(lines):
                pf = cell["paras"][min(k, len(cell["paras"]) - 1)]
                tc.append(_paragraph(line, pf["ppr"], pf["rpr"], bold_all=pf["bold"], brpr=pf.get("brpr", "")))
            for x in cell["tail"]:
                tc.append(parse_xml(x))
            tr.append(tc)
        tbl.append(tr)
    _put(doc, tbl)
    for x in slot["after"]:
        _put(doc, parse_xml(x))
    return tbl


def add_references(doc):
    k = len(_ITEMS)
    while k > 0 and _ITEMS[k - 1]["kind"] == "empty":
        k -= 1
    for e in _ITEMS[k:]:
        _put(doc, parse_xml(e["xml"]))
    _put(doc, parse_xml(_LAYOUT["ref_head"]))
    _put(doc, parse_xml(_LAYOUT["ref_intro"]))
    for line in read(os.path.join(ASSETS, "references.md")).strip().split("\n"):
        _put(doc, _paragraph(line, _LAYOUT["ref_ppr"], _LAYOUT["ref_rpr"]))
