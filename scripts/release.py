#!/usr/bin/env python3
# template-managed: solo/scripts/release.py — edit in _Claude-Template, not here
"""Release helper — a deliberate, deployable version. It never pushes.

Pushing a release tag is what reaches production, so this is slow on purpose and split in two, so
the tag always points at the commit that carries the finished CHANGELOG:

  prepare   checks main + clean tree, bumps the version, opens a CHANGELOG entry. No commit.
            → the /release skill now writes the entry properly.
  finalize  commits `chore(release): vX.Y.Z`, tags it, adds the gate evidence to the push + release
            approvals (the owner's word "release" is the consent — no second go).
            → the skill pushes main and the tag.

(The single-step version tagged first and amended the CHANGELOG afterwards — leaving the tag on a
commit that is not on main.)

One version, one file — `.claude/project.json` → release.version_file. One version for the whole
product → `VERSION` (the default). Parts released on their own (workspace repos with their own tags)
→ each keeps it in its manifest, `pyproject.toml` or `package.json`, bumped there in place. Anything
else that needs the version reads that file.

Usage
  python scripts/release.py prepare --bump patch|minor|major [--dry-run]
  python scripts/release.py prepare --version 1.4.0
  python scripts/release.py finalize
Stdlib only.
"""
import os
import sys

# No __pycache__ from importing _lib / approve: it would make the clean-tree check fail on its own run.
sys.dont_write_bytecode = True

# The script's own folder is first on sys.path: a stray `scripts/json.py` would shadow the stdlib in a
# process that mints approvals. Drop it before importing anything else (os and sys are already loaded).
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:] = [p for p in sys.path if os.path.abspath(p or os.curdir) != _HERE]

import argparse  # noqa: E402
import importlib.util  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from datetime import date  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def harness_root(start):
    """The nearest folder at or above `start` with the harness: this repo, or a workspace above it."""
    d = start
    while True:
        if os.path.exists(os.path.join(d, ".claude", "hooks", "_lib.py")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return start
        d = parent


HARNESS = harness_root(ROOT)
sys.path.insert(0, os.path.join(HARNESS, ".claude", "hooks"))  # not editable by a tool (settings deny)
import _lib  # noqa: E402

# approve.py by its exact path, not via sys.path: putting scripts/ on the path would re-open the shadowing.
_spec = importlib.util.spec_from_file_location("approve", os.path.join(HARNESS, "scripts", "approve.py"))
approve = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_spec.loader.exec_module(approve)  # type: ignore[union-attr]

CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
ENTRY = re.compile(r"^## v(\d+\.\d+\.\d+)", re.M)
PLACEHOLDER = "- <what actually changed for the people who use it>"
# The CHANGELOG is English, like the code and the docs: it becomes the GitHub Release. A UI string it
# quotes (`code`, «…», "…", a fenced block) may stay in the product's language.
CYRILLIC = re.compile(r"[А-Яа-яЁёІіЇїЄєҐґ]")
QUOTED = re.compile(r"^(```|~~~).*?^\1[^\n]*$|`(?:[^`\n]|\n(?![ \t]*\n))+`|«[^»]*?»|\"[^\"\n]*\"", re.S | re.M)


def git(*args):
    p = subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def version_file(cfg):
    """`release.version_file`: VERSION for one version per product, the manifest for a part released on its own."""
    return _lib.version_file(cfg)


def read_version(cfg):
    try:
        return tuple(int(x) for x in (_lib.read_version(os.path.join(ROOT, version_file(cfg))) or "").split("."))
    except ValueError:
        return (0, 0, 0)


def preflight(cfg):
    _, branch = git("rev-parse", "--abbrev-ref", "HEAD")
    main = cfg["git"]["main_branch"]
    if branch.strip() != main:
        return f"a release is cut from {main}, you are on {branch.strip()}"
    return None


def prepare(args, cfg):
    problem = preflight(cfg)
    _, dirty = git("status", "--porcelain")
    if problem or dirty.strip():
        print(f"✗ {problem or 'the tree is not clean — commit or stash first'}")
        return 2
    cur = read_version(cfg)
    if args.version:
        new = tuple(int(x) for x in args.version.lstrip("v").split("."))
    else:
        major, minor, patch = (cur + (0, 0, 0))[:3]
        new = {"patch": (major, minor, patch + 1), "minor": (major, minor + 1, 0), "major": (major + 1, 0, 0)}[args.bump]
    if new <= cur:
        print(f"✗ {'.'.join(map(str, new))} is not above {'.'.join(map(str, cur))}")
        return 2
    ver = ".".join(map(str, new))
    print(f"  {'.'.join(map(str, cur))} → {ver}")
    if args.dry_run:
        print(f"  (dry-run) would bump {version_file(cfg)} and open a CHANGELOG entry")
        return 0
    if not _lib.write_version(os.path.join(ROOT, version_file(cfg)), ver):
        print(f"✗ no version to bump in {version_file(cfg)}")
        return 2
    entry = f"## v{ver} — {date.today().isoformat()}\n\n{PLACEHOLDER}\n\n"
    old = open(CHANGELOG, encoding="utf-8").read() if os.path.isfile(CHANGELOG) else "# Changelog\n\n"
    first = ENTRY.search(old)
    # The new entry goes before the previous one but after the intro — inserting right under the
    # heading would push the intro further down with every release.
    new_text = old[:first.start()] + entry + old[first.start():] if first else old.rstrip() + "\n\n" + entry
    open(CHANGELOG, "w", encoding="utf-8").write(new_text)
    print(f"  ✓ {version_file(cfg)} and a CHANGELOG stub. Write the entry, then: python scripts/release.py finalize")
    return 0


def finalize(cfg):
    problem = preflight(cfg)
    if problem:
        print(f"✗ {problem}")
        return 2
    ver = ".".join(map(str, read_version(cfg)))
    text = open(CHANGELOG, encoding="utf-8").read() if os.path.isfile(CHANGELOG) else ""
    top = ENTRY.search(text)
    if not top or top.group(1) != ver:
        print(f"✗ CHANGELOG.md has no entry for v{ver} on top — run prepare first")
        return 2
    if PLACEHOLDER in text[top.start():top.start() + 2000]:
        print("✗ the CHANGELOG entry is still the placeholder — write what changed")
        return 2
    following = ENTRY.search(text, top.end())
    entry = text[top.start():following.start() if following else len(text)]
    if CYRILLIC.search(QUOTED.sub(" ", entry)):
        print("✗ the CHANGELOG entry is not in English — the CHANGELOG is English like the code and the docs"
              " (a quoted UI string may stay as it is); rewrite it, then finalize again")
        return 2
    tag = f"v{ver}"
    for step in (("add", "--", version_file(cfg), "CHANGELOG.md"), ("commit", "-m", f"chore(release): {tag}"),
                 ("tag", "-a", tag, "-m", tag)):
        code, out = git(*step)
        if code != 0:
            print(f"✗ git {' '.join(step)} failed:\n{out}")
            return 1
    try:
        approve.mint("push")
        approve.mint("release")
    except approve.NoConsent:
        print(f"  ✓ committed and tagged {tag}\n  ✗ no owner consent to release: the owner types \"release\" "
              "themselves; then `python scripts/approve.py release`.")
        return 1
    print(f"  ✓ committed and tagged {tag}; push + release evidence valid {cfg['approval']['ttl_minutes']} min")
    print(f"  ship:\n    git -C {ROOT} push origin {cfg['git']['main_branch']}\n    git -C {ROOT} push origin {tag}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["prepare", "finalize"])
    ap.add_argument("--bump", choices=["patch", "minor", "major"])
    ap.add_argument("--version")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = _lib.config_for(HARNESS, ROOT)
    if args.phase == "prepare":
        if not (args.bump or args.version):
            print("prepare needs --bump patch|minor|major or --version X.Y.Z")
            return 2
        return prepare(args, cfg)
    return finalize(cfg)


if __name__ == "__main__":
    sys.exit(main())
