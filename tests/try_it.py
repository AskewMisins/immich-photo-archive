"""Tries everything with a real, EMPTY Immich. Never use your own: it makes accounts, puts in made-up photos and deletes some.

    python3 tests/try_it.py http://127.0.0.1:22283 /folder/that/this/Immich/uses /empty/folder/for/the/archive

Needs Pillow (python3 -m pip install pillow) and ffmpeg, or a film from ffmpeg with MAKE_FILM below: FILM=/path/clip.mp4
"""
import io
import json
import os
import random
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parents[1]
ADDRESS, PHOTOS, ARCHIVE = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3]
WORD = uuid.uuid4().hex  # password of the made-up accounts
MAKE_FILM = ("-f lavfi -i testsrc=size=320x240:rate=10:duration=1 -pix_fmt yuv420p -metadata creation_time=2025-07-31T22:30:00Z "
             "-movflags frag_keyframe+empty_moov -f mp4").split()
PLACES = {"Bergen": (60.3930, 5.3242), "Riga": (56.9496, 24.1052), "Tromsø": (69.6492, 18.9553), "Barcelona": (41.3851, 2.1734)}


def ask(method, path, body=None, token=None, kind="application/json"):
    data = body if isinstance(body, bytes) or body is None else json.dumps(body).encode()
    request = urllib.request.Request(ADDRESS + "/api" + path, data, {"Content-Type": kind}, method=method)
    if token:
        request.add_header("Authorization", "Bearer " + token)
    with urllib.request.urlopen(request, timeout=60) as answer:
        text = answer.read()
        return json.loads(text) if text else None


def degrees(number):
    whole, rest = divmod(abs(number) * 3600, 3600)
    return whole, rest // 60, rest % 60


def draw(seed):
    """A little painted landscape."""
    r = random.Random(seed)
    sky, sea = r.choice([((250, 200, 150), (90, 120, 160)), ((150, 205, 240), (40, 110, 150)), ((60, 60, 110), (25, 35, 70))])
    picture = Image.new("RGB", (1200, 900), sky)
    d = ImageDraw.Draw(picture)
    x, y = r.randint(200, 1000), r.randint(100, 280)
    d.ellipse((x, y, x + 120, y + 120), (255, 240, 190))
    for layer in range(3):
        shade = tuple(int(c * (0.75 - layer * 0.18)) for c in (120, 160, 140))
        points = [(0, 900)] + [(i * 100, 420 + layer * 110 - r.randint(0, 170)) for i in range(13)] + [(1200, 900)]
        d.polygon(points, shade)
    d.rectangle((0, 760, 1200, 900), sea)
    for _ in range(r.randint(1, 4)):
        x, y = r.randint(60, 1050), r.randint(700, 760)
        d.rectangle((x, y, x + 70, y + 55), r.choice([(200, 60, 50), (240, 235, 225), (225, 170, 60)]))
        d.polygon([(x - 8, y), (x + 35, y - 38), (x + 78, y)], (70, 50, 50))
    return picture


def photo(seed, taken=None, model=None, place=None, kind="JPEG"):
    exif = Image.Exif()
    if taken:
        exif[306], exif[0x8769] = taken, {36867: taken}
    if model:
        exif[271], exif[272] = model.split()[0], model
    if place:
        north, east = PLACES[place]
        exif[0x8825] = {1: "N", 2: degrees(north), 3: "E", 4: degrees(east)}
    out = io.BytesIO()
    draw(seed).save(out, kind, **({"exif": exif, "quality": 88} if kind == "JPEG" else {}))
    return out.getvalue()


def film():
    if "FILM" in os.environ:
        return Path(os.environ["FILM"]).read_bytes()
    return subprocess.run(["ffmpeg", "-v", "error", *MAKE_FILM, "-"], capture_output=True, check=True).stdout


def upload(token, name, content, made="2026-05-01T09:00:00.000Z"):
    line = uuid.uuid4().hex
    parts = "".join(f'--{line}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in {
        "deviceAssetId": name, "deviceId": "test", "fileCreatedAt": made, "fileModifiedAt": made}.items())
    head = f'--{line}\r\nContent-Disposition: form-data; name="assetData"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
    return ask("POST", "/assets", (parts + head).encode() + content + f"\r\n--{line}--\r\n".encode(), token, f"multipart/form-data; boundary={line}")["id"]


def key(token):
    return ask("POST", "/api-keys", {"name": "Photo archive", "permissions": ["asset.read"]}, token)["secret"]


def program(*options):
    done = subprocess.run([sys.executable, str(HERE / "archive_photos.py"), *options], capture_output=True, text=True)
    print("$ archive_photos.py", *options, "\n" + done.stdout + done.stderr)
    return done


def names():
    return sorted(p.relative_to(ARCHIVE).as_posix() for p in Path(ARCHIVE).rglob("*") if p.is_file() and not p.name.startswith("About"))


def settled(token, number, ready):
    """Immich reads the date and place of a photo a moment after the upload."""
    for _ in range(40):
        found = ask("POST", "/search/metadata", {"withExif": True, "size": 1000}, token)["assets"]["items"]
        if len(found) == number and sum(bool((a["exifInfo"] or {}).get("timeZone")) for a in found) == ready:
            return
        time.sleep(1.5)
    raise SystemExit("Immich didn't get ready with the photos")


def main():
    if ask("GET", "/server/config")["isInitialized"] or (HERE / "settings.ini").exists() or (HERE / "state.json").exists():
        raise SystemExit("This needs an EMPTY Immich, and no settings.ini or state.json here yet.")
    ask("POST", "/auth/admin-sign-up", {"name": "Anna", "email": "anna@example.com", "password": WORD})
    anna = ask("POST", "/auth/login", {"email": "anna@example.com", "password": WORD})["accessToken"]
    ask("POST", "/admin/users", {"name": "Tom", "email": "tom@example.com", "password": WORD}, anna)
    tom = ask("POST", "/auth/login", {"email": "tom@example.com", "password": WORD})["accessToken"]
    ids, seed = {}, 0
    for taken, model, place in (("2023:06:24 21.40", "iPhone 15", "Tromsø"), ("2023:06:24 21.40", "iPhone 15", "Tromsø"),
                                ("2024:03:02 10.15", "iPhone 15", "Riga"), ("2024:03:02 12.31", "Canon EOS R6", "Riga"),
                                ("2024:08:11 18.05", "Canon EOS R6", "Barcelona"), ("2025:05:17 11.00", "iPhone 15", "Bergen"),
                                ("2025:10:03 14.22", "iPhone 15", "Bergen"), ("2025:10:12 16.48", "iPhone 15", None)):
        seed += 1
        ids[seed] = upload(anna, f"IMG_{seed:04}.JPG", photo(seed, taken.replace(".", ":") + ":10", model, place))
    both = photo(50, "2025:12:24 17:05:00", "SM-S918B", "Bergen")
    upload(anna, "20251224_170500.jpg", both)
    upload(tom, "20251224_170500.jpg", both)
    upload(tom, "IMG-20251003-WA0007.jpg", photo(51))
    upload(tom, "Screenshot_20251003-090000.png", photo(52, kind="PNG"))
    upload(tom, "picture.jpg", photo(53))
    upload(tom, "no-date.jpg", photo(54, model="Old camera"))
    upload(tom, "clip.mp4", film())
    settled(anna, 9, 8)  # one has no place, so Immich doesn't know its time zone
    settled(tom, 6, 2)
    (HERE / "settings.ini").write_text(f"""[immich]\naddress = {ADDRESS}\n[people]\nAnna = {key(anna)}\nTom = {key(tom)}
[folders]\nphotos = {PHOTOS}\narchive = {ARCHIVE}\n[names]\ntime_zone = Europe/Oslo\nhome_country = Norway
[cameras]\niPhone 15 = Anna's iPhone\nSM-S918B = Samsung S23 Ultra\n""")
    assert program("--look").returncode == 0 and not names()
    assert program().returncode == 0
    first = names()
    print("\n".join(first), "\n")
    assert len(first) == 14, len(first)
    for expected in ("2023/06 June/2023-06-24 21.40 Tromsø - Anna's iPhone (2).jpg", "2024/03 March/2024-03-02 12.31 Vecrīga, Latvia - Canon EOS R6.jpg",
                     "2025/10 October/2025-10-03 14.22 Bergen - Anna's iPhone.jpg", "2025/12 December/2025-12-24 17.05 Bergen - Samsung S23 Ultra.jpg",
                     "2025/10 October/2025-10-03 - WhatsApp.jpg", "2025/10 October/Screenshots/2025-10-03 09.00.png",
                     "2025/08 August/2025-08-01 00.30.mp4"):
        assert expected in first, expected
    assert program("--check").returncode == 0
    ask("PUT", f"/assets/{ids[8]}", {"dateTimeOriginal": "2024-10-12T16:48:00+02:00"}, anna)  # the clock was a year wrong
    ask("DELETE", "/assets", {"ids": [ids[3]]}, anna)
    time.sleep(6)
    assert program().returncode == 0
    second = names()
    print("\n".join(set(second) ^ set(first)), "\n")
    assert "2024/10 October/2024-10-12 16.48 - Anna's iPhone.jpg" in second and "Deleted in Immich/2024-03-02 10.15 Vecrīga, Latvia - Anna's iPhone.jpg" in second
    assert program("--check").returncode == 0
    look_only = json.loads((HERE / "state.json").read_text())
    assert len(look_only["files"]) == 13
    # the key may only look
    k = (HERE / "settings.ini").read_text().split("Anna = ")[1].split("\n")[0]
    request = urllib.request.Request(ADDRESS + "/api/assets", json.dumps({"ids": [ids[1]]}).encode(),
                                     {"x-api-key": k, "Content-Type": "application/json"}, method="DELETE")
    try:
        urllib.request.urlopen(request, timeout=20)
        raise SystemExit("BAD: the key could delete a photo")
    except urllib.error.HTTPError as error:
        assert error.code == 403, error.code
    print("ALL GOOD")


if __name__ == "__main__":
    main()
