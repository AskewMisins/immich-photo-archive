import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from photo_archive import Problem, immich, settings  # noqa: E402
from photo_archive.archive import ABOUT, GONE, Archive  # noqa: E402


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.top = Path(folder.name)
        (self.top / "immich").mkdir()
        self.settings = settings.Settings("http://localhost", {"Anna": "k"}, self.top / "immich", self.top / "archive",
                                          ZoneInfo("Europe/Oslo"), "Norway")

    def photo(self, id, name=None, minute=0, model="Camera", content=None, **about):
        file = self.top / "immich" / f"library/{id}.jpg"
        file.parent.mkdir(exist_ok=True)
        if not file.exists():
            file.write_text(content or id)
        return immich.Photo(id, f"library/{id}.jpg", name or f"{id}.jpg", about.pop("checksum", id),
                            datetime(2025, 10, 3, 14, minute), "Europe/Oslo", model, about.pop("city", ""), "Norway", "Anna")

    def archive(self):
        return Archive(self.settings, self.top / "state.json")

    def run_with(self, *photos, sure=False):
        a = self.archive()
        return a.make(a.plan(photos)[0], sure)

    def names(self):
        root = self.top / "archive"
        return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and p.name != ABOUT)


class Making(Case):
    def test_the_same_file_and_no_extra_space(self):
        count, bad = self.run_with(self.photo("a"), self.photo("b", minute=5))
        self.assertEqual((count["linked"], bad), (2, []))
        self.assertTrue(os.path.samefile(self.top / "immich/library/a.jpg", self.top / "archive/2025/10 October/2025-10-03 14.00 - Camera.jpg"))
        self.assertEqual(sum(self.run_with(self.photo("a"), self.photo("b", minute=5))[0].values()), 0)  # the second time: nothing to do

    def test_same_minute_gets_a_number_and_keeps_it(self):
        self.run_with(self.photo("b"), self.photo("c"))
        before = {n: (self.top / "archive" / n).read_text() for n in self.names()}
        self.run_with(self.photo("a"), self.photo("b"), self.photo("c"))
        for name, text in before.items():
            self.assertEqual((self.top / "archive" / name).read_text(), text)
        self.assertEqual(len(self.names()), 3)

    def test_raw_and_jpg_belong_together(self):
        self.run_with(self.photo("a", "DSC1.jpg"), self.photo("b", "DSC2.arw"), self.photo("c", "DSC2.jpg"), self.photo("d", "DSC1.arw"))
        folder = self.top / "archive/2025/10 October"
        pairs = {n.stem: {folder.joinpath(n.stem + e).read_text() for e in (".jpg", ".arw")} for n in folder.glob("*.jpg")}
        self.assertEqual(sorted(map(sorted, pairs.values())), [["a", "d"], ["b", "c"]])

    def test_twice_in_two_accounts_comes_once(self):
        self.run_with(self.photo("a", checksum="x"), self.photo("b", checksum="x"))
        self.assertEqual(len(self.names()), 1)

    def test_a_correction_in_immich_is_followed(self):
        self.run_with(self.photo("a"), self.photo("b", minute=5))
        count, _ = self.run_with(self.photo("a", minute=5), self.photo("b"))  # the two swap places
        self.assertEqual(count["renamed"], 2)
        self.assertEqual((self.top / "archive/2025/10 October/2025-10-03 14.05 - Camera.jpg").read_text(), "a")
        self.assertEqual(len(self.names()), 2)

    def test_deleted_in_immich_is_kept_apart(self):
        self.run_with(self.photo("a"), self.photo("b", minute=5))
        (self.top / "immich/library/a.jpg").unlink()
        count, _ = self.run_with(self.photo("b", minute=5))
        self.assertEqual(count["gone"], 1)
        self.assertEqual((self.top / "archive" / GONE / "2025-10-03 14.00 - Camera.jpg").read_text(), "a")

    def test_stopped_in_the_middle_of_renaming(self):
        self.run_with(self.photo("a"))
        root = self.top / "archive"
        (root / "2025/10 October/2025-10-03 14.00 - Camera.jpg").rename(root / ".moving-a")
        self.run_with(self.photo("a", minute=7))
        self.assertEqual(self.names(), ["2025/10 October/2025-10-03 14.07 - Camera.jpg"])

    def test_check(self):
        a = self.archive()
        wanted = a.plan([self.photo("a")])[0]
        a.make(wanted)
        self.assertEqual(a.check(wanted), [])
        file = self.top / "archive/2025/10 October/2025-10-03 14.00 - Camera.jpg"
        file.unlink()
        file.write_text("another")
        (self.top / "archive/mine.txt").write_text("x")
        self.assertEqual(len(a.check(wanted)), 2)
        self.run_with(self.photo("a"))  # and it repairs that
        self.assertEqual(file.read_text(), "a")

    def test_copy(self):
        self.settings.copy = True
        count, _ = self.run_with(self.photo("a"))
        self.assertEqual(count["copied"], 1)
        self.assertFalse(os.path.samefile(self.top / "immich/library/a.jpg", self.top / "archive" / self.names()[0]))


class Stopping(Case):
    """Something isn't right: nothing may be touched."""

    def stops(self, text, *photos):
        before = self.names() if (self.top / "archive").exists() else None
        with self.assertRaisesRegex(Problem, text):
            self.run_with(*photos)
        self.assertEqual(self.names() if (self.top / "archive").exists() else None, before)

    def test_no_photos(self):
        self.stops("no photos at all")

    def test_many_gone(self):
        many = [self.photo(f"p{i}", minute=i % 60) for i in range(120)]
        self.run_with(*many)
        self.stops("suddenly gone", *many[:60])
        self.run_with(*many[:60], sure=True)
        self.assertEqual(len([n for n in self.names() if n.startswith(GONE)]), 60)

    def test_wrong_photo_folder(self):
        p = self.photo("a")
        (self.top / "immich/library/a.jpg").unlink()
        self.stops("UPLOAD_LOCATION", p)

    def test_folder_with_something_else(self):
        (self.top / "archive").mkdir()
        (self.top / "archive/tax.pdf").write_text("x")
        self.stops("already has something in it", self.photo("a"))

    def test_drive_not_connected(self):
        self.run_with(self.photo("a"))
        (self.top / "archive").rename(self.top / "away")
        (self.top / "archive").mkdir()
        self.stops("isn't where it was", self.photo("a"))

    def test_files_of_another_user(self):
        for user, text in ((1000, "sudo"), (0, "copy = yes")):
            with mock.patch("os.link", side_effect=PermissionError), mock.patch("os.geteuid", return_value=user):
                with self.assertRaisesRegex(Problem, text):
                    self.run_with(self.photo("a"))
        self.assertEqual(self.run_with(self.photo("a"))[0]["linked"], 1)  # and then it just works

    @unittest.skipIf(os.geteuid() == 0, "root may read everything")
    def test_files_it_may_not_read(self):
        p = self.photo("a")
        (self.top / "immich/library/a.jpg").chmod(0)
        self.stops("sudo", p)

    def test_a_path_that_climbs_out(self):
        a = self.archive()
        p = self.photo("a")
        p.path = "library/../../secret"
        self.assertEqual(a.plan([p]), ({}, 1))


class Settings(Case):
    GOOD = ("[immich]\naddress = http://192.168.1.20:2283/\n[people]\nAnna = abc=1\n[folders]\nphotos = /a/b\narchive = /a/c\n"
            "[names]\ntime_zone = Europe/Oslo\n[cameras]\nSM-1 = My phone\n")

    def read(self, text):
        file = self.top / "settings.ini"
        file.write_text(text)
        return settings.read(file)

    def test_good(self):
        s = self.read(self.GOOD)
        self.assertEqual((s.address, s.keys, s.cameras, s.copy), ("http://192.168.1.20:2283", {"Anna": "abc=1"}, {"SM-1": "My phone"}, False))

    def test_not_good(self):
        for old, new in (("/a/c", "/a/b/c"), ("/a/b", "a/b"), ("abc=1", "PUT-THE-KEY-HERE"), ("Europe/Oslo", "Oslo time"),
                         ("http://", ""), ("/a/c", "/a/c\ncopy = maybe")):
            with self.assertRaises(Problem, msg=new):
                self.read(self.GOOD.replace(old, new))


class Talking(unittest.TestCase):
    def test_the_key_stays_at_home(self):
        with self.assertRaisesRegex(Problem, "Nothing was sent"):
            immich.Immich("http://1.1.1.1:2283", "k", "Anna")
        for fine in ("http://192.168.1.2:2283", "http://100.100.1.1:2283", "http://localhost:2283", "https://1.1.1.1"):
            immich.Immich(fine, "k", "Anna")

    def test_both_ways_to_get_the_next_page(self):
        def asset(n):
            return {"id": str(n), "originalPath": f"/data/library/{n}.jpg", "originalFileName": "a.jpg", "checksum": "AA==",
                    "localDateTime": "2025-10-03T14:22:00.000Z", "exifInfo": None}

        for follow in ({"nextCursor": "more"}, {"nextPage": "2"}):
            asked = []

            def ask(method, path, body, follow=follow):
                asked.append(json.loads(json.dumps(body)))
                more = "cursor" in body or "page" in body
                return {"assets": {"items": [asset(len(asked))], **({} if more else follow)}}

            i = immich.Immich("http://localhost", "k", "Anna")
            i.ask = ask
            self.assertEqual([p.path for p in i.photos()], [f"library/{n}.jpg" for n in (1, 2, 3, 4)])
            self.assertEqual([a["visibility"] for a in asked], ["timeline", "timeline", "archive", "archive"])


if __name__ == "__main__":
    unittest.main()
