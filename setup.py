# -*- coding: utf-8 -*-
"""Universal installer for the 'screenshot' AI skill.

Detects a skills directory from common AI tools, copies the skill there,
and optionally installs Python dependencies. No vendor lock-in.

Usage:
    python setup.py
    python setup.py --target /path/to/skills/screenshot
    python setup.py --no-deps

Output is ASCII-only so it stays readable in cmd.exe (code page 936).
"""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "screenshot")
HOME = os.path.expanduser("~")
PY = sys.executable

CANDIDATES = [
    ("WorkBuddy / CodeBuddy", os.path.join(HOME, ".workbuddy", "skills")),
    ("Claude Code", os.path.join(HOME, ".claude", "skills")),
    ("OpenAI Codex", os.path.join(HOME, ".codex", "skills")),
    ("Cursor", os.path.join(HOME, ".cursor", "skills")),
    ("Gemini CLI", os.path.join(HOME, ".gemini", "skills")),
]


def run(cmd):
    """Return subprocess exit code; never raise on missing binaries."""
    try:
        return subprocess.call(cmd)
    except OSError as exc:
        print("WARNING: cannot run %s : %s" % (cmd[0], exc))
        return -1


def detect():
    """Return (tool_name, destination) for every known skills dir that exists."""
    found = []
    for name, base in CANDIDATES:
        if os.path.isdir(base):
            found.append((name, os.path.join(base, "screenshot")))
    return found


def main():
    ap = argparse.ArgumentParser(
        description="Install the screenshot skill for any AI agent")
    ap.add_argument("--target", help="absolute path of the destination skill directory")
    ap.add_argument("--no-deps", action="store_true", help="skip pip / chromium install")
    args = ap.parse_args()

    if not os.path.isdir(SRC):
        print("ERROR: source folder not found: %s" % SRC)
        return 1

    found = detect()
    if found:
        print("Detected AI skill directories:")
        for name, path in found:
            print("  %-22s %s" % (name, path))

    if args.target:
        target = os.path.abspath(os.path.expanduser(args.target))
    elif found:
        target = found[0][1]
    else:
        target = os.path.join(os.getcwd(), "screenshot")
        print("No known AI skills dir detected; falling back to current directory.")

    os.makedirs(os.path.dirname(target), exist_ok=True)

    if os.path.exists(target):
        backup = "%s.bak-%s" % (target, time.strftime("%Y%m%d_%H%M%S"))
        shutil.move(target, backup)
        print("Existing skill backed up to: %s" % backup)

    shutil.copytree(SRC, target,
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    print("Skill copied to: %s" % target)
    print("INSTALL_DIR=%s" % target)

    if not args.no_deps:
        deps = ["playwright", "pillow", "paramiko", "numpy"]
        print("Installing dependencies: %s" % ", ".join(deps))
        rc = run([PY, "-m", "pip", "install", "-q"] + deps)
        if rc != 0:
            print("WARNING: pip install failed (rc=%s). Install manually:" % rc)
            print("  %s -m pip install %s" % (PY, " ".join(deps)))

        print("Installing Chromium for Playwright ...")
        rc = run([PY, "-m", "playwright", "install", "chromium"])
        if rc != 0:
            print("WARNING: chromium install failed (rc=%s). Run manually:" % rc)
            print("  %s -m playwright install chromium" % PY)
    else:
        print("Dependency install skipped (--no-deps).")

    print("")
    print("Quick check:")
    print("  %s \"%s\" https://example.com -o shot_test.png" %
          (PY, os.path.join(target, "scripts", "shot.py")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
