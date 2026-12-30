"""When was it, where was it, which camera: turns that into a folder and a name you can read.

    2025/10 October/2025-10-03 14.22 Bergen - Canon EOS R6.jpg
"""
import re
from datetime import datetime, timedelta, timezone

MONTHS = "January February March April May June July August September October November December".split()

# 20251003_142231, IMG-20251003-WA0012, 2025-10-03 14.22.31, Screenshot_20251003-142231
STAMP = re.compile(
    r"(?<!\d)((?:19|20)\d\d)[-_.]?(0[1-9]|1[0-2])[-_.]?([0-3]\d)"
    r"(?:[-_ T]?([01]\d|2[0-3])[-_.]?([0-5]\d)[-_.]?([0-5]\d)(?!\d{4}))?"
)
SCREENSHOT = ("screenshot", "screen shot", "screenrecording", "screen_recording", "screen recording")


def from_name(name, zone):
    """The date in a file name, and whether it has a time: (date, True), or (None, False)"""
    found = STAMP.search(name)
    if found:
        try:
            year, month, day, hour, minute, second = (int(x) if x else 0 for x in found.groups())
            return datetime(year, month, day, hour, minute, second), found.group(4) is not None
        except ValueError:
            pass  # the 31st of February
    found = re.match(r"(1[0-9]\d{11})(?!\d)", name)  # a phone's clock: milliseconds since 1970
    if found:
        return datetime.fromtimestamp(int(found.group(1)) / 1000, zone).replace(tzinfo=None), True
    return None, False


def written_in(file, local):
    """Is this date really in the file? Immich fills in the date of the file when the camera didn't write one."""
    try:
        with open(file, "rb") as f:
            start = f.read(512 * 1024)
    except OSError:
        return False
    return any(f"{local:{style}}".encode() in start for style in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"))


def when(local, model, photo_zone, name, zone, written=False, now=None):
    """(date and time, is the time known, is the date sure)"""
    latest = (now or datetime.now()) + timedelta(days=2)

    def sane(date):
        return date is not None and datetime(1990, 1, 1) < date < latest

    named, has_time = from_name(name, zone)
    # The camera wrote it down, or somebody corrected it in Immich
    if sane(local) and (written or (photo_zone and (model or photo_zone != "UTC"))):
        return local, True, True
    if sane(named):  # the phone's own clock is better than an upload date
        if not has_time and sane(local) and local.date() == named.date():
            return local, True, True
        return named, has_time, True
    if not sane(local):
        return None, False, False
    if photo_zone == "UTC":  # a film without a camera name: its clock always runs on UTC
        return local.replace(tzinfo=timezone.utc).astimezone(zone).replace(tzinfo=None), True, True
    return local, False, False


def camera(model, name, cameras):
    if model:
        model = " ".join(model.split())
        return cameras.get(model, model)
    name = name.lower()
    if re.search(r"-wa\d", name):
        return "WhatsApp"
    return "Snapchat" if name.startswith("snapchat") else ""


def clean(text):
    """Only what Windows, Mac and Linux all allow in a file name."""
    return re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", text)).strip(" .")


def shorten(text, room=180):  # a file name may be 255 bytes, and the number and ending still have to fit
    return text.encode()[:room].decode("utf-8", "ignore").strip(" .")


def make(photo, settings, now=None):
    """(folder, name without number and ending)"""
    written = not photo.zone and written_in(settings.photos / photo.path, photo.local)
    at, has_time, sure = when(photo.local, photo.model, photo.zone, photo.name, settings.zone, written, now)
    by = camera(photo.model, photo.name, settings.cameras)
    if at is None:
        return "Date unknown", shorten(clean("Date unknown" + (f" - {by}" if by else "")))
    folder = f"{at:%Y}/{at:%m} {MONTHS[at.month - 1]}"
    if photo.name.lower().startswith(SCREENSHOT):
        folder, by = folder + "/Screenshots", ""
    name = f"{at:%Y-%m-%d}" + (f" {at:%H.%M}" if has_time and sure else "") + ("" if sure else " date unsure")
    if photo.city:
        name += f" {photo.city}" + ("" if photo.country in ("", settings.home) else f", {photo.country}")
    return folder, shorten(clean(name + (f" - {by}" if by else "")))
