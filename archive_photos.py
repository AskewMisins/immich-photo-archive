#!/usr/bin/env python3
"""Puts all photos of your own Immich in folders by year and month, with names you can read.

    python3 archive_photos.py --look      shows what it would do, changes nothing
    python3 archive_photos.py             does it
    python3 archive_photos.py --check     is every photo in its place? Changes nothing

The settings are in settings.ini (see settings.example.ini).
"""
import argparse
import collections
import sys
from pathlib import Path

from photo_archive import Problem, settings
from photo_archive.archive import Archive
from photo_archive.immich import Immich

HERE = Path(__file__).resolve().parent


def look(archive, wanted):
    archive.look_first(wanted)
    years = collections.Counter(item["folder"].split("/")[0] for item in wanted.values())
    print(f"{len(wanted)} photos and videos")
    for year, number in sorted(years.items()):
        print(f"  {year:<14}{number:>7}")
    new = [item["to"] for key, item in wanted.items() if key not in archive.files]
    print(f"\n{len(new)} are new." + (" For example:" if new else ""))
    for name in new[:: max(1, len(new) // 8)][:8]:
        print("  " + name)
    print("\nNothing was changed. Run it again without --look to do it.")
    return 0


def make(archive, wanted, sure):
    count, bad = archive.make(wanted, sure)
    print(f"{len(archive.files)} photos and videos in {archive.root}")
    for word, text in (("linked", "new"), ("copied", "new, copied"), ("renamed", "got a better name"),
                       ("gone", "deleted in Immich, moved to the folder 'Deleted in Immich'")):
        if count[word]:
            print(f"  {count[word]:>6} {text}")
    if bad:
        print(f"  {len(bad):>6} didn't work:")
        for line in bad[:10]:
            print("         " + line)
    return 1 if bad else 0


def check(archive, wanted):
    wrong = archive.check(wanted)
    print(f"{len(wanted)} photos and videos checked, {len(wrong)} not right")
    for line in wrong[:20]:
        print("  " + line)
    return 1 if wrong else 0


def main():
    parser = argparse.ArgumentParser(description="Puts all photos of your Immich in folders by year and month.")
    what = parser.add_mutually_exclusive_group()
    what.add_argument("--look", action="store_true", help="only show what would happen")
    what.add_argument("--check", action="store_true", help="check the archive")
    what.add_argument("--yes-they-are-gone", action="store_true", help="go on, although many photos disappeared from Immich")
    options = parser.parse_args()
    try:
        chosen = settings.read(HERE / "settings.ini")
        archive = Archive(chosen, HERE / "state.json")
        photos = [photo for person, key in chosen.keys.items() for photo in Immich(chosen.address, key, person).photos()]
        wanted, elsewhere = archive.plan(photos)
        if elsewhere:
            print(f"{elsewhere} photos are left out, because they're in an external library and not in Immich's own folder.")
        if options.look:
            return look(archive, wanted)
        return check(archive, wanted) if options.check else make(archive, wanted, options.yes_they_are_gone)
    except Problem as problem:
        return str(problem)
    except PermissionError as error:
        return f"This user may not use {error.filename}.\nRun the same command with sudo in front of it."


if __name__ == "__main__":
    sys.exit(main())
