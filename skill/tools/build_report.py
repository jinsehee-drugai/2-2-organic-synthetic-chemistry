# -*- coding: utf-8 -*-
"""Builds the Word report from the checked draft. Nobody has to write this script: it only places what is given.
    python skill/tools/build_report.py [input.md] [output.docx]      default: output/draft_v2.md -> output/report.docx
The text comes from the draft (written by the agent); pictures, tables, captions, references and the look come from skill/assets."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from docx_blocks import (add_body, add_equation, add_figure, add_heading, add_references, add_table_from_csv,  # noqa: E402
                         add_title, iter_draft, new_document)
from draft_io import ROOT  # noqa: E402


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "output", "draft_v2.md")
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "output", "report.docx")
    doc = new_document()
    add_title(doc)
    for item in iter_draft(src):
        if item[0] == "heading":
            add_heading(doc, item[1], item[2])
        elif item[0] == "para":
            add_body(doc, item[1])
        elif item[1] == "FIGURE":
            add_figure(doc, item[2])
        elif item[1] == "EQUATION":
            add_equation(doc, item[2])
        else:
            add_table_from_csv(doc, item[2])
    add_references(doc)
    doc.save(dst)
    print("wrote " + dst)


if __name__ == "__main__":
    main()
