# -*- coding: utf-8 -*-
"""Check a draft folder against the model draft. Wording may differ; structure, numbers and names may not.
Usage: python skill/tools/check_draft.py output/draft_v1 [NN.md]
Exit 0 and "고칠 것이 없다" when there is no error, else exit 1 and "고칠 것이 n건 있다"."""
import difflib
import io
import json
import os
import re
import sys

from draft_io import KEY, MODEL, PROSE, citations, console, draft_sections, model_sections, names, norm, numbers, read, sentences

PAIRS = [("높", "낮"), ("많", "적"), ("늘", "줄"), ("있", "없"), ("같", "다르")]
NEGATION = re.compile(r"않|없|못|아니|아닌|아님")
MIN_OVERLAP = 0.35
LONG = 30      # sentences shorter than this are not judged for copying
SAME = 0.97    # this alike to a model sentence counts as copied (a few words changed is already enough)
OVERCLAIM = ["입증", "증명", "안전하", "확실", "보장", "단정"]   # this work only checks a model against one paper


def copied(want, have):
    """(copied, judged) long sentences of one paragraph"""
    plain = lambda s: norm(s.replace("**", ""))
    model = [plain(s) for s in sentences(want)]
    long = [plain(s) for s in sentences(have) if len(plain(s)) >= LONG]
    return [s for s in long if any(difflib.SequenceMatcher(None, m, s, autojunk=False).ratio() >= SAME for m in model)], long


def bigrams(s):
    s = re.sub(r"[^가-힣A-Za-z0-9]", "", s)
    return set(s[i:i + 2] for i in range(len(s) - 1))


def required_words():
    """{(section file, paragraph number): [[word, other word], ...]} from required_words.md"""
    out = {}
    for line in read(os.path.join(KEY, "required_words.md")).split("\n"):
        m = re.match(r"(\d\d)-(\d+):\s*(.+)$", line)
        if m:
            out[(m.group(1) + ".md", int(m.group(2)))] = [[w.strip() for w in g.split("|")] for g in m.group(3).split(",")]
    return out


def word_problems(groups, want, have):
    """what is wrong with the key words of one paragraph; each paragraph is judged on its own text"""
    want, have = norm(want.replace("**", "")), norm(have.replace("**", ""))
    out = ["이 문단 안에 '%s' 낱말이 있어야 한다" % "' 또는 '".join(g) for g in groups if not any(w in have for w in g)]
    return out + ["'%s' 은(는) 모범 문단에 없는 센 말이다. 빼라" % w for w in OVERCLAIM if w in have and w not in want]


def check_paragraph(where, want, have, section_want, section_have, err):
    if norm(want) == norm(have):
        return
    wn, hn = numbers(want), numbers(have)
    for n in wn:
        if n not in hn:
            err(where, "숫자 %s 가 빠졌다 (모범 문단: \"%s…\"). 고치는 법: 그 숫자를 모범 그대로 이 문단에 넣는다" % (n, want[:45]))
    for n in hn:
        if n not in numbers(section_want):
            err(where, "숫자 %s 는 모범의 이 절에 없다. 지우거나 모범의 숫자로 고쳐라" % n)
    known = io.open(MODEL, encoding="utf-8").read().lower()  # units such as kcal/mol may be added
    for n in re.findall(r"[A-Za-z]{3,}", have):
        if n.lower() not in known:
            err(where, "영어 낱말 %s 는 모범 본문에 없다. 우리말(모범의 말)로 써라" % n)
    for ch in re.findall(u"[\u3040-\u30ff\u4e00-\u9fff]+", have):
        if ch not in section_want:
            err(where, "한자·일본 글자 \"%s\" 는 모범에 없다. 우리말로 써라" % ch)
    low = have.lower()
    for n in names(want):
        if n.lower() not in low:
            err(where, "이름 %s 이(가) 빠졌다. 고치는 법: 모범 문단의 이름을 글자 그대로 넣는다" % n)
    if citations(want) != citations(have):
        err(where, "인용 번호가 다르다: 모범 %s / 초안 %s. 고치는 법: 모범과 같은 번호를 같은 자리에 쓴다" % (citations(want), citations(have)))
    for a, b in PAIRS:
        for x, y in ((a, b), (b, a)):
            if have.count(x) < want.count(x) and have.count(y) > want.count(y):
                err(where, "방향이 뒤집힌 것 같다: '%s' 이(가) 줄고 '%s' 이(가) 늘었다 (모범: \"%s…\"). 고치는 법: 모범의 방향(높다/낮다 등)대로 되돌린다" % (x, y, want[:45]))
    if len(NEGATION.findall(want)) != len(NEGATION.findall(have)):
        err(where, "부정(않·없·못·아니) 말의 수가 다르다 (모범: \"%s…\"). 고치는 법: 모범처럼 부정 말을 같은 수로 맞춘다" % want[:45])
    wb = bigrams(want)
    if wb and len(wb & bigrams(have)) / float(len(wb)) < MIN_OVERLAP:
        err(where, "모범 문단과 내용이 다르다 (모범: \"%s…\"). 고치는 법: 모범 문단의 요점과 낱말을 빠짐없이 살려 다시 쓴다" % want[:60])
    if want.count("**") != have.count("**"):
        err(where, "굵은 글씨 표시(**) 수가 다르다: 모범 %d / 초안 %d. 고치는 법: 모범에서 ** 로 감싼 곳을 그대로 감싼다" % (want.count("**") // 2, have.count("**") // 2))
    ws, hs = len(sentences(want)), len(sentences(have))
    if hs < ws - 1:
        err(where, "문장이 빠진 것 같다: 모범 %d문장 / 초안 %d문장. 고치는 법: 모범의 문장을 빠짐없이 옮긴다" % (ws, hs))


def check(folder, only=None, copying=False, waive=()):
    """copying=True would also refuse sentences that are (nearly) the model's. Off by default: the writer may
    use the model's sentences or its own words, as long as meaning, numbers and names are kept."""
    model, draft, errors = model_sections(), draft_sections(folder), []
    words = required_words()

    def err(where, msg):
        errors.append({"where": where, "detail": msg})

    for name in sorted(model):
        if only and name != only:
            continue
        want = model[name]
        if name not in draft:
            err(name, "파일이 없다. 모범의 '파일 %s' 부분을 읽고 써라" % name)
            continue
        have = draft[name]
        wk, hk = [k for k, _ in want], [k for k, _ in have]
        if wk != hk:
            i = 0
            while i < min(len(wk), len(hk)) and wk[i] == hk[i]:
                i += 1

            def snip(blocks, j):
                return ("%d번째 블록 %s \"%s…\"" % (j + 1, blocks[j][0], blocks[j][1][:28])) if j < len(blocks) else "%d번째 블록 없음" % (j + 1)
            if len(wk) != len(hk):
                head = "블록 수가 다르다: 모범 %d개 / 초안 %d개. %d번째 블록부터 어긋났다." % (len(wk), len(hk), i + 1)
            else:
                head = "블록 종류가 다르다. %d번째 블록부터 어긋났다." % (i + 1)
            if len(hk) < len(wk):
                head += " 블록 사이에 빈 줄이 없으면 한 문단으로 합쳐진다. 문단·제목·[[ ]] 줄·**굵은 줄** 하나하나 사이에 빈 줄을 한 줄씩 넣는다."
            err(name, "%s\n      모범 %s\n      초안 %s\n      고치는 법: 모범과 같은 순서·같은 수로 쓴다." % (head, snip(want, i), snip(have, i)))
            continue
        sw = "\n".join(t for k, t in want if k in PROSE)
        sh = "\n".join(t for k, t in have if k in PROSE)
        n = 0
        for (kind, w), (_, h) in zip(want, have):
            if kind in PROSE:
                n += 1
                check_paragraph("%s 문단 %d" % (name, n), w, h, sw, sh, err)
                if "%s 문단 %d" % (name, n) not in waive:
                    for msg in word_problems(words.get((name, n), []), w, h):
                        err("%s 문단 %d" % (name, n), msg)
                same, long = copied(w, h) if copying and kind == "p" and "%s 문단 %d" % (name, n) not in waive else ([], [])
                if len(same) * 2 > len(long):
                    err("%s 문단 %d" % (name, n), "모범과 같은 문장이 많다. 예: \"%s…\"" % same[0][:40])
                for s in sentences(h):
                    if re.search(r"(습니다|세요|해요|이에요)[.!?]?$", s):
                        err("%s 문단 %d" % (name, n), "말투는 '~다'로 쓴다: \"%s\"" % s[-25:])
                    if re.search(r"정답지|모범 본문|SKILL", s):
                        err("%s 문단 %d" % (name, n), "안내말이 본문에 들어갔다: \"%s\". 고치는 법: 그 문장을 지운다" % s[:40])
            elif norm(w) != norm(h):
                err(name, "제목과 표시는 글자 그대로 쓴다: \"%s\" (초안: \"%s\")" % (w, h))
    return errors


def main():
    console()
    folder = sys.argv[1].rstrip("/\\")
    only = sys.argv[2] if len(sys.argv) > 2 else None
    errors = check(folder, only)
    out = os.path.join(os.path.dirname(folder) or ".", "check_%s.json" % os.path.basename(folder).replace("draft_", ""))
    if not only:
        json.dump({"errors": errors}, io.open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for e in errors[:30]:
        print(" - %s: %s" % (e["where"], e["detail"]))
    print("고칠 것이 없다. 다음 명령은 `python skill/tools/step.py` 이다." if not errors else "고칠 것이 %d건 있다. 위의 '고치는 법'대로 고친 뒤 다시 검사한다." % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
