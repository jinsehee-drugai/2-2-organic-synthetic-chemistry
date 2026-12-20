# -*- coding: utf-8 -*-
"""Check output/report.docx. Usage: python skill/tools/check_docx.py output/report.docx
Every line must be PASS before Stage 3 is finished. What is expected (pictures, tables, references, page setup)
is read from skill/assets, so the counts follow the assets."""
import glob
import json
import os
import re
import sys

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from draft_io import ASSETS, ROOT, SECTIONS, console, model_sections, norm, parse_blocks, read


def main():
    console()
    path = sys.argv[1]
    doc = Document(path)
    tpl = Document(os.path.join(ASSETS, "template.docx"))
    body = doc.element.body
    res = []

    def ok(name, cond, detail=""):
        res.append((name, bool(cond), detail))

    s, t0 = doc.sections[0], tpl.sections[0]
    ok("US Letter portrait", abs(s.page_width.pt - 612) < 3 and abs(s.page_height.pt - 792) < 3)
    ok("margins are those of the author's report (top/bottom %.0f mm, left/right %.1f mm)" % (t0.top_margin.mm, t0.left_margin.mm),
       all(abs(a.mm - b.mm) < 0.5 for a, b in ((s.top_margin, t0.top_margin), (s.bottom_margin, t0.bottom_margin),
                                               (s.left_margin, t0.left_margin), (s.right_margin, t0.right_margin))),
       "%.1f/%.1f/%.1f/%.1f mm" % (s.top_margin.mm, s.bottom_margin.mm, s.left_margin.mm, s.right_margin.mm))
    paras = [Paragraph(e, doc) for e in body.iter(qn("w:p"))]
    layout = json.loads(read(os.path.join(ASSETS, "layout.json")))
    n_fig = len([i for i in layout["items"] if i["kind"] == "fig"])
    n_eq = len([i for i in layout["items"] if i["kind"] == "eq"])
    n_tab = len(glob.glob(os.path.join(ASSETS, "tables", "table*.csv")))
    n_ref = len([x for x in read(os.path.join(ASSETS, "references.md")).split("\n") if x.strip()])
    ok("%d pictures (%d figures + %d equations)" % (n_fig + n_eq, n_fig, n_eq), len(list(body.iter(qn("w:drawing")))) == n_fig + n_eq)
    ok("%d tables" % n_tab, len(doc.tables) == n_tab, str(len(doc.tables)))
    sizes = set(r.font.size.pt for t in doc.tables for row in t.rows for c in row.cells
                for p in c.paragraphs for r in p.runs if r.font.size)
    ok("table text 8 to 8.5 pt", sizes and sizes <= {8.0, 8.5}, str(sorted(sizes)))
    text = [norm(p.text) for p in paras]
    joined = " ".join(text)
    ok("no markup left", not re.search(r"\[\[|\*\*|<!--|^#", joined))
    caps = [int(m.group(1)) for t in text for m in [re.match(r"그림 (\d+) ", t)] if m]
    ok("figure captions 1..%d in order" % n_fig, caps == list(range(1, n_fig + 1)), str(caps))
    eqs = [int(m.group(1)) for t in text for m in [re.match(r"식 (\d+) ", t)] if m]
    ok("equation captions 1..%d in order" % n_eq, eqs == list(range(1, n_eq + 1)), str(eqs))
    heading_idx = [i for i, p in enumerate(doc.paragraphs) if p.style.name.startswith("Heading 1")]
    after = [norm(p.text) for p in doc.paragraphs[heading_idx[-1] + 1:]] if heading_idx else []
    refs = [t for t in after if re.match(r"\d{1,2}\. [A-Za-z]", t)]
    ok("%d references after the last chapter heading" % n_ref, len(refs) == n_ref, str(len(refs)))
    want_heads = [t.lstrip("# ") for n, b in sorted(model_sections().items()) for k, t in b if k in ("h1", "h2", "h3", "h4")]
    heads = [norm(p.text) for p in doc.paragraphs if p.style.name.startswith("Heading")]
    missing = [h for h in want_heads if norm(h) not in heads]
    ok("all headings are Word headings", not missing, "; ".join(missing[:3]))
    folder = os.path.join(os.path.dirname(path) or ".", "draft_v2")
    have = [os.path.join(folder, n) for n in SECTIONS if os.path.exists(os.path.join(folder, n))]
    ok("all %d section files of draft_v2 are there" % len(SECTIONS), len(have) == len(SECTIONS), str(len(have)))
    lost = []
    for f in have:     # the section files are what was checked; the joined draft_v2.md is not trusted
        for k, t in parse_blocks(read(f)):
            if k in ("p", "dash", "indent", "formula"):
                plain = norm(re.sub(r"\*\*|^[>^] ", "", t))
                if plain not in text:
                    lost.append(plain[:30])
    ok("every paragraph of the last draft is in the document", not lost, "; ".join(lost[:3]))
    for n, c, d in res:
        print("%s %s  %s" % ("PASS" if c else "FAIL", n, "" if c else d))
    print("layout: %d/%d pass" % (sum(c for _, c, _ in res), len(res)))
    print("고칠 것이 없다. 다음 명령은 `python skill/tools/step.py` 이다." if all(c for _, c, _ in res) else "고칠 것이 있다: FAIL 줄의 설명대로 output/draft_v2 의 해당 절 파일을 고친다.")


if __name__ == "__main__":
    main()
