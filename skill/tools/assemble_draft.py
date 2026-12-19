# -*- coding: utf-8 -*-
"""Join the 22 section files of a draft. Usage: python skill/tools/assemble_draft.py output/draft_v1  ->  output/draft_v1.md"""
import io
import os
import sys

from draft_io import SECTIONS, console, read, strip_marks

console()
folder = sys.argv[1].rstrip("/\\")
have = [n for n in SECTIONS if os.path.exists(os.path.join(folder, n))]
io.open(folder + ".md", "w", encoding="utf-8", newline="\n").write(
    "\n\n".join(strip_marks(read(os.path.join(folder, n))).strip() for n in have) + "\n")
print("wrote %s.md from %d files" % (folder, len(have)))
missing = [n for n in SECTIONS if n not in have]
if missing:
    print("MISSING: " + ", ".join(missing))
