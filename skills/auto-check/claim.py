"""Coordinate cooperating AI sessions in one Git repository, including linked worktrees."""
import argparse
import hashlib
from pathlib import Path
import sqlite3
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("take", "release", "status"))
    parser.add_argument("session", nargs="?")
    args = parser.parse_args()
    if args.action != "status" and not (args.session or "").strip():
        parser.error("Give a unique session ID")
    try:
        git = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                             capture_output=True, text=True)
    except FileNotFoundError:
        print("Git is not installed. Install Git, then run claim.py from the repository you want to edit.")
        return 1
    if git.returncode != 0:
        print("This folder is not in a Git repository. Run claim.py from the repository you want to edit.")
        return 1
    db = Path(git.stdout.strip()) / "auto-check-owner.sqlite"
    if args.action == "status" and not db.exists():
        print("Free")
        return 0
    key = hashlib.sha256((args.session or "").encode()).hexdigest()
    with sqlite3.connect(db) as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS owner (id TEXT PRIMARY KEY)")
        owner = conn.execute("SELECT id FROM owner").fetchone()
        if args.action == "status":
            print("Held" if owner else "Free")
            return int(bool(owner))
        if owner and owner[0] != key:
            print("Another session holds this repository. Stop before editing.")
            return 1
        if args.action == "take":
            conn.execute("INSERT OR IGNORE INTO owner VALUES (?)", (key,))
            print("Claimed")
        elif owner:
            conn.execute("DELETE FROM owner WHERE id = ?", (key,))
            print("Released")
        else:
            print("No claim to release")
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
