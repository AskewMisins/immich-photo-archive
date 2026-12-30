"""python3 -m unittest discover tests"""
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from photo_archive import names  # noqa: E402
from photo_archive.immich import Photo  # noqa: E402

OSLO = ZoneInfo("Europe/Oslo")
NOW = datetime(2026, 12, 30)
SETTINGS = SimpleNamespace(photos=Path("/nowhere"), zone=OSLO, home="Norway", cameras={"SM-S918B": "Samsung S23 Ultra"})


def photo(name="IMG_1.jpg", local=datetime(2025, 10, 3, 14, 22), zone="Europe/Oslo", model="", city="", country=""):
    return Photo("1", "library/x.jpg", name, "00", local, zone, model, city, country, "Anna")


def made(**about):
    return "/".join(names.make(photo(**about), SETTINGS, NOW))


class Names(unittest.TestCase):
    def test_a_photo_with_everything(self):
        self.assertEqual(made(model="Canon EOS R6", city="Bergen", country="Norway"),
                         "2025/10 October/2025-10-03 14.22 Bergen - Canon EOS R6")

    def test_abroad_gets_the_country(self):
        self.assertEqual(made(model="SM-S918B", city="Riga", country="Latvia"),
                         "2025/10 October/2025-10-03 14.22 Riga, Latvia - Samsung S23 Ultra")

    def test_date_from_the_file_name(self):
        upload = datetime(2026, 5, 1, 9, 0)
        self.assertEqual(made(name="20240229_081500.jpg", local=upload, zone=""), "2024/02 February/2024-02-29 08.15")
        self.assertEqual(made(name="IMG-20240229-WA0003.jpg", local=upload, zone=""), "2024/02 February/2024-02-29 - WhatsApp")
        self.assertEqual(made(name="1709190900000.jpg", local=upload, zone=""), "2024/02 February/2024-02-29 08.15")

    def test_no_such_day_is_no_date(self):
        self.assertEqual(names.from_name("20250231_101010.jpg", OSLO), (None, False))
        self.assertEqual(names.from_name("DSC00123.jpg", OSLO), (None, False))

    def test_unsure(self):
        self.assertEqual(made(name="picture.jpg", zone=""), "2025/10 October/2025-10-03 date unsure")

    def test_a_camera_without_a_date(self):  # Immich then gives the date of the file, and no time zone
        self.assertEqual(made(name="picture.jpg", zone="", model="Old camera"), "2025/10 October/2025-10-03 date unsure - Old camera")
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "library").mkdir()
            file = Path(folder, "library/x.jpg")
            here = SimpleNamespace(**{**vars(SETTINGS), "photos": Path(folder)})
            for text, expected in ((b"..2025:10:03 14:22:00..", "2025-10-03 14.22 - Old camera"), (b"..2025:10:03 14:22:01..", "2025-10-03 date unsure - Old camera")):
                file.write_bytes(text)
                self.assertEqual(names.make(photo(name="picture.jpg", zone="", model="Old camera"), here, NOW)[1], expected)

    def test_corrected_in_immich_beats_the_file_name(self):
        self.assertEqual(made(name="IMG-20240229-WA0003.jpg", zone="UTC+2"), "2025/10 October/2025-10-03 14.22 - WhatsApp")

    def test_a_film_runs_on_utc(self):
        self.assertEqual(made(name="film.mp4", local=datetime(2025, 7, 31, 23, 30), zone="UTC"), "2025/08 August/2025-08-01 01.30")

    def test_impossible_dates(self):
        self.assertEqual(made(name="a.jpg", local=datetime(1970, 1, 1), zone=""), "Date unknown/Date unknown")
        self.assertEqual(made(name="a.jpg", local=datetime(2031, 1, 1), model="X", zone="UTC+1"), "Date unknown/Date unknown - X")

    def test_screenshots_have_their_own_folder(self):
        self.assertEqual(made(name="Screenshot_20251003-142200.png", model="Phone"), "2025/10 October/Screenshots/2025-10-03 14.22")

    def test_nothing_a_computer_refuses(self):
        name = made(model='A/B:C*"?<>|\\..', city="../../etc")
        self.assertEqual(name, "2025/10 October/2025-10-03 14.22 .. .. etc - A B C")
        self.assertLess(len(made(model="ø" * 400).split("/")[-1].encode()), 200)


if __name__ == "__main__":
    unittest.main()
