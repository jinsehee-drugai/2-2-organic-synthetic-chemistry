# -*- coding: utf-8 -*-
"""Lets Upstage Solar Pro 4 (reasoning max) write the report when the agent that runs the commands is some other model.

    python skill/tools/solar_run.py

It does what an agent does by hand: run skill/tools/step.py, hand what step.py printed to Solar,
write the files Solar answers with, run step.py again, until step.py prints ALL DONE.
The text of the report is written by Solar. This script only moves text between step.py and Solar.

It needs the Upstage key: environment variable UPSTAGE_API_KEY (also read from the Windows user or system variables, or from a line UPSTAGE_API_KEY=... in a .env file in the repository). It never stores or prints the key. Python 3.6+, no extra packages."""
import io
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
URL = "https://api.upstage.ai/v1/chat/completions"
MODEL = "solar-pro4"
EFFORT = "max"
MAX_ROUNDS = 400
TRIES = 6          # one Solar call is tried this many times when the service is busy

SYSTEM = (
    "You are the writing agent of a report task. You have no tools. "
    "The user message is what the task program printed: the next thing to do, with the model text to follow. "
    "Do exactly what it asks, but instead of calling a write tool, answer with each file in this exact form:\n"
    "@@@FILE <relative path of the file>\n<the whole content of the file>\n@@@END\n"
    "Write only these blocks, with no explanation, no summary and no code fence around the content. "
    "Write the Korean text as the instructions say. "
    "If the instructions say that no file has to change, answer with the single line @@@NONE."
)


def log(text):
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def run_step():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "skill", "tools", "step.py")], cwd=ROOT,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
    return r.stdout.decode("utf-8", "replace")


def ask_solar(key, prompt):
    body = json.dumps({"model": MODEL, "reasoning_effort": EFFORT,
                       "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]},
                      ensure_ascii=False).encode("utf-8")
    last = ""
    for attempt in range(TRIES):
        req = urllib.request.Request(URL, data=body, headers={"Authorization": "Bearer " + key,
                                                                "Content-Type": "application/json"})
        try:
            data = json.loads(urllib.request.urlopen(req, timeout=1500).read().decode("utf-8"))
            return data["choices"][0]["message"]["content"] or ""
        except urllib.error.HTTPError as e:
            last = "HTTP %d" % e.code
            if e.code in (400, 401, 403):
                sys.exit("Solar API 가 거절했다 (%s). UPSTAGE_API_KEY 와 모델 이름을 확인한다." % last)
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            last = type(e).__name__
        time.sleep(10 * (attempt + 1))
    sys.exit("Solar API 호출이 %d번 모두 실패했다 (%s). 잠시 뒤 다시 실행한다." % (TRIES, last))


def safe(path):
    path = path.strip().replace("\\", "/")
    if path.startswith("./"):
        path = path[2:]
    ok = path.startswith("output/") and ".." not in path.split("/") and not os.path.isabs(path)
    return path if ok and not path.endswith("_done.md") and not path.endswith(".state.json") else None


def apply(answer):
    """write the files of Solar's answer into output/; return the paths written"""
    written = []
    for m in re.finditer(r"@@@FILE[ \t]+(.+?)[ \t]*\n(.*?)\n?@@@END", answer, flags=re.S):
        path, content = safe(m.group(1)), m.group(2)
        if path is None:
            continue
        fenced = re.match(r"^```[^\n]*\n(.*)\n```\s*$", content, flags=re.S)
        content = fenced.group(1) if fenced else content
        full = os.path.join(ROOT, path)
        if not os.path.isdir(os.path.dirname(full)):
            os.makedirs(os.path.dirname(full))
        io.open(full, "w", encoding="utf-8", newline="\n").write(content.rstrip("\n") + "\n")
        written.append(path)
    return written


def find_key():
    """The key is looked for in these places, in this order. Nothing else is read (no other program's saved logins)."""
    for name in ("UPSTAGE_API_KEY", "UPSTAGE_KEY"):
        if os.environ.get(name, "").strip():
            return os.environ[name].strip()
    if os.name == "nt":     # a tool started from another program may not have been given the user's variables
        try:
            import winreg
            for hive, sub in ((winreg.HKEY_CURRENT_USER, "Environment"),
                              (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
                with winreg.OpenKey(hive, sub) as k:
                    try:
                        value = str(winreg.QueryValueEx(k, "UPSTAGE_API_KEY")[0]).strip()
                    except OSError:
                        continue
                    if value:
                        return value
        except (ImportError, OSError):
            pass
    for folder in (ROOT, os.getcwd()):
        path = os.path.join(folder, ".env")
        if os.path.exists(path):
            for line in io.open(path, encoding="utf-8-sig").read().splitlines():
                m = re.match(r"^\s*(?:export\s+)?UPSTAGE_API_KEY\s*=\s*[\"']?([^\"'\s#]+)", line)
                if m:
                    return m.group(1)
    return ""


def main():
    key = find_key()
    if not key:
        sys.exit("Upstage 키를 찾지 못했다. 찾은 곳: 환경 변수 UPSTAGE_API_KEY, Windows 사용자·시스템 환경 변수, 저장소의 .env 파일. "
                 "사용자에게 이 셋 중 하나로 키를 넣어 달라고 부탁하고, 글을 대신 쓰지 않는다. "
                 "(.env 파일 한 줄: UPSTAGE_API_KEY=키)")
    calls = 0
    for n in range(1, MAX_ROUNDS + 1):
        shown = run_step()
        if "ALL DONE" in shown:
            io.open(os.path.join(ROOT, "output", "solar_calls.md"), "w", encoding="utf-8", newline="\n").write(
                "# Solar 호출 기록\n\n- 모델 %s, 추론 %s, 호출 %d번. 보고서 글은 Solar 가 썼다.\n" % (MODEL, EFFORT, calls))
            log(shown.strip())
            log("Solar(%s, %s)를 %d번 불러 끝냈다." % (MODEL, EFFORT, calls))
            return
        head = shown.strip().splitlines()[0][:70] if shown.strip() else "(빈 출력)"
        log("[%d] Solar 호출: %s" % (n, head))
        answer = ask_solar(key, shown)
        calls += 1
        done = apply(answer)
        log("    쓴 파일: %s" % (", ".join(done) if done else "없음"))
    sys.exit("%d번을 돌아도 끝나지 않았다. step.py 의 마지막 출력을 확인한다." % MAX_ROUNDS)


if __name__ == "__main__":
    main()
