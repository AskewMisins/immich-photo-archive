"""Makes the folders. A photo in the archive is a second name for the same file (a hard link), so it takes no extra space."""
import collections
import json
import os
import shutil
import time
from pathlib import Path, PurePosixPath

from . import Problem, names

ABOUT = "About this archive.txt"
GONE = "Deleted in Immich"
TEXT = """All photos and videos of your Immich, by year and month.

These are the SAME files as in Immich, with a name you can read. Copy them wherever you like,
but don't edit them here: a change to a photo here changes it in Immich too.

"date unsure" means that the file itself doesn't say when it was taken. Mostly pictures somebody sent.
"Deleted in Immich" holds photos that aren't in Immich any more. Delete them there when you're sure.
"""


class Archive:
    def __init__(self, settings, state_file):
        self.settings, self.root, self.state_file = settings, settings.archive, Path(state_file)
        self.state = {"archive": str(self.root), "files": {}}
        if self.state_file.exists():
            self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
            if self.state["archive"] != str(self.root):
                raise Problem(f"The archive used to be {self.state['archive']}.\n"
                              f"Move that folder yourself, or delete {self.state_file.name} to start a new one.")
        self.files = self.state["files"]

    # ---- what it should look like ----

    def plan(self, photos):
        """Gives every photo its place. The same photo in two accounts comes once, and a name once given stays."""
        wanted, seen, elsewhere = {}, set(), 0
        for photo in sorted(photos, key=lambda p: (p.local, p.name, p.id)):
            if not photo.path or ".." in PurePosixPath(photo.path).parts:
                elsewhere += 1
            elif photo.checksum not in seen:
                seen.add(photo.checksum)
                folder, name = names.make(photo, self.settings)
                ending = PurePosixPath(photo.name).suffix.lower() or PurePosixPath(photo.path).suffix.lower()
                wanted[photo.id] = {"from": photo.path, "folder": folder, "name": name, "stem": PurePosixPath(photo.name).stem.lower(),
                                    "ending": ending}
        used, numbers = set(), collections.defaultdict(dict)
        for known in (True, False):  # those that have a name first
            for key, item in wanted.items():
                old = self.files.get(key)
                stays = bool(old and (old["folder"], old["name"]) == (item["folder"], item["name"]))
                if stays != known:
                    continue
                place = (item["folder"].lower(), item["name"].lower())
                same = numbers[place]  # a RAW and its JPG get the same number
                n = old["n"] if stays else same.get(item["stem"], 0)
                if not n or (*place, n, item["ending"]) in used:
                    n = 1
                    while n in same.values() or (*place, n, item["ending"]) in used:
                        n += 1
                same.setdefault(item["stem"], n)
                used.add((*place, n, item["ending"]))
                item["n"] = n
                item["to"] = f"{item['folder']}/{item['name']}" + (f" ({n})" if n > 1 else "") + item["ending"]
        return wanted, elsewhere

    # ---- making it so ----

    def look_first(self, wanted):
        """Stops before anything is touched when something can't be right."""
        s = self.settings
        if not s.photos.is_dir():
            raise Problem(f"The folder with Immich's photos isn't there: {s.photos}")
        if not wanted:
            raise Problem("Immich says it has no photos at all. Nothing was changed.")
        first, found = next(iter(wanted.values()))["from"], 0
        for item in list(wanted.values())[:50]:
            try:
                with open(s.photos / item["from"], "rb"):
                    found += 1
            except PermissionError:
                raise Problem("This user may not read Immich's photos, because the files belong to somebody else.\n"
                              "Run the same command with sudo in front of it.") from None
            except OSError:
                pass
        if not found:
            raise Problem(f"I can't find the photos in {s.photos}.\nThis one should be there, for example: {first}\n"
                          "'photos' has to be the folder that Immich calls UPLOAD_LOCATION.")
        above = self.root
        while not above.exists():
            above = above.parent
        if above == Path("/") or str(self.root).startswith(("/etc/", "/usr/", "/boot/")):
            raise Problem(f"I don't want to make an archive there: {self.root}")
        ours = (self.root / ABOUT).exists()  # also when the first run was stopped before it could note anything
        if self.root.exists() and not self.files and not ours and any(self.root.iterdir()):
            raise Problem(f"{self.root} already has something in it. Choose an empty folder for the archive.")
        if self.files and not ours:
            raise Problem(f"The archive isn't where it was: {self.root}\nIs the drive connected? Nothing was changed.")
        if above.stat().st_dev != s.photos.stat().st_dev and not s.copy:
            raise Problem("The archive is on another drive than Immich's photos. Then every photo has to be copied, and that takes as much\n"
                          "space again. Choose a folder on the same drive, or write 'copy = yes' in settings.ini if that's what you want.")

    def too_many_gone(self, gone):
        return len(gone) > max(50, len(self.files) // 100)

    def make(self, wanted, sure=False):
        self.look_first(wanted)
        gone = [key for key in self.files if key not in wanted]
        if self.too_many_gone(gone) and not sure:
            raise Problem(f"{len(gone)} photos are suddenly gone from Immich. Nothing was changed.\n"
                          "Is that right? Then run it again with --yes-they-are-gone.")
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / ABOUT).write_text(TEXT, encoding="utf-8")
        count, bad, saved = collections.Counter(), [], time.time()
        for left in self.root.glob(".moving-*"):  # from a run that was stopped in the middle
            item = wanted.get(left.name.removeprefix(".moving-"))
            if item and self.is_same(self.settings.photos / item["from"], left):
                left.unlink()  # the real one gets its new name below
        for key in gone:
            old = self.root / self.files[key]["to"]
            if old.exists():
                self.move(old, self.free(self.root / GONE / old.name))
                count["gone"] += 1
            del self.files[key]
        aside = {}  # names that change: first all out of the way, because two photos can swap
        for key, item in wanted.items():
            old = self.files.get(key)
            if old and old["to"] != item["to"] and (self.root / old["to"]).exists():
                aside[key] = self.root / f".moving-{key}"
                self.move(self.root / old["to"], aside[key])
        for key, item in wanted.items():
            source, place = self.settings.photos / item["from"], self.root / item["to"]
            try:
                if key in aside:
                    self.move(aside.pop(key), place)
                    count["renamed"] += 1
                elif key in self.files and self.is_same(source, place):
                    continue
                else:
                    if key in self.files and place.exists():  # Immich's file was replaced, after a restore for example
                        place.unlink()
                    count[self.put(source, place)] += 1
                self.files[key] = {k: item[k] for k in ("folder", "name", "n", "to")}
            except OSError as error:
                bad.append(f"{item['from']}: {error.strerror or error}")
            if time.time() - saved > 20:  # stopped halfway? Next time it goes on from here
                self.save()
                saved = time.time()
        self.save()
        return count, bad

    def put(self, source, place):
        if place.exists():
            if self.is_same(source, place):  # from a run that was stopped
                return "linked"
            raise OSError(f"{place} is already there, and it's another file")
        if not source.exists():
            raise OSError("Immich knows this photo, but the file isn't there")
        place.parent.mkdir(parents=True, exist_ok=True)
        if not self.settings.copy:
            try:
                os.link(source, place)
                return "linked"
            except PermissionError:
                if getattr(os, "geteuid", lambda: 1)() == 0:
                    raise Problem("This drive can't give a file a second name. Drives made for Windows, like exFAT, often can't.\n"
                                  "Write 'copy = yes' in settings.ini to copy the photos. That takes as much space again.") from None
                raise Problem("This user may not give Immich's photos a second name, because the files belong to somebody else.\n"
                              "Run the same command with sudo in front of it.") from None
        half = place.with_name(".half-" + place.name)
        shutil.copy2(source, half)
        if half.stat().st_size != source.stat().st_size:
            half.unlink()
            raise OSError("wasn't copied completely")
        os.replace(half, place)
        return "copied"

    def is_same(self, source, place):
        try:
            if os.path.samefile(source, place):
                return True
            return self.settings.copy and source.stat().st_size == place.stat().st_size
        except FileNotFoundError:
            return False

    def move(self, old, new):
        new.parent.mkdir(parents=True, exist_ok=True)
        if new.exists():
            raise OSError(f"{new} is already there")
        old.rename(new)
        folder = old.parent
        while folder != self.root and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent

    @staticmethod
    def free(place):
        n, new = 1, place
        while new.exists():
            n += 1
            new = place.with_name(f"{place.stem} ({n}){place.suffix}")
        return new

    def save(self):
        new = self.state_file.with_suffix(".tmp")
        new.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
        os.replace(new, self.state_file)

    # ---- is it right? ----

    def check(self, wanted):
        """Everything that isn't the way it should be, as lines of text. Changes nothing."""
        wrong = []
        for key, item in wanted.items():
            if key not in self.files:
                wrong.append(f"not in the archive yet: {item['to']}")
            elif not self.is_same(self.settings.photos / item["from"], self.root / self.files[key]["to"]):
                wrong.append(f"missing, or not the same photo: {self.files[key]['to']}")
        ours = {old["to"] for old in self.files.values()} | {ABOUT}
        for file in self.root.rglob("*"):
            name = file.relative_to(self.root).as_posix()
            if file.is_file() and name not in ours and not name.startswith(GONE + "/"):
                wrong.append(f"not from Immich: {name}")
        return wrong
