#!/usr/bin/env python3
"""Link a single local checkout to personal agent skill roots. No downloads or model calls."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SKILL = ROOT / "skills" / "social-search"
CLI = SKILL / "scripts" / "social-search"
HOME = Path.home()
DEST = {
    "codex": HOME / ".agents/skills",
    "agy": HOME / ".gemini/config/skills",
    "claude": HOME / ".claude/skills",
}


def ours(link, target):
    return link.is_symlink() and link.resolve() == target.resolve()


def main():
    if sys.version_info < (3, 9):
        sys.exit("Use Python 3.9 or newer.")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "action",
        choices=["install", "doctor", "uninstall"],
        nargs="?",
        default="install",
    )
    ap.add_argument("--agents", nargs="+", choices=list(DEST), default=list(DEST))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    entries = {DEST[a] / "social-search": SKILL for a in args.agents}
    entries[HOME / ".local/bin/social-search"] = CLI
    if args.action == "doctor":
        bad = False
        for link, target in entries.items():
            ok = ours(link, target) and (
                link.is_file() if target == CLI else (link / "SKILL.md").is_file()
            )
            bad |= not ok
            print("OK" if ok else "CHECK", link)
        if shutil.which("social-search") != str(HOME / ".local/bin/social-search"):
            print(
                "PATH: use ~/.local/bin/social-search directly, or add ~/.local/bin to PATH."
            )
        status = subprocess.call([sys.executable, "-B", str(CLI), "doctor"])
        return int(bad or status != 0)
    if args.action == "uninstall":
        for link, target in entries.items():
            if ours(link, target):
                print("unlink", link)
                if not args.dry_run:
                    link.unlink()
        print("The checkout and personal database are preserved.")
        return 0
    if os.name == "nt":
        sys.exit(
            "Use WSL with agents installed inside WSL, or copy skills/social-search manually."
        )
    for f in [
        SKILL / "SKILL.md",
        CLI,
        SKILL / "scripts/memory.py",
        SKILL / "scripts/pool.py",
    ]:
        if not f.is_file():
            sys.exit("Incomplete checkout: " + str(f))
    for link, target in entries.items():
        if (link.exists() or link.is_symlink()) and not ours(link, target):
            sys.exit(
                f"Conflict at {link}. Existing file or other checkout preserved. No links changed."
            )
    created = []
    try:
        for link, target in entries.items():
            if ours(link, target):
                print("current", link)
                continue
            print("link", link, "->", target)
            if not args.dry_run:
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(target, target_is_directory=target.is_dir())
                created.append((link, target))
    except OSError:
        for link, target in reversed(created):
            if ours(link, target):
                link.unlink()
        raise
    if not args.dry_run and not os.access(CLI, os.X_OK):
        CLI.chmod(CLI.stat().st_mode | 0o100)
    if not args.dry_run:
        print("Start a new agent session. Verify with python3 install.py doctor")
    return 0


if __name__ == "__main__":
    sys.exit(main())
