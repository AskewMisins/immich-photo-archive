"""Reads settings.ini."""
import configparser
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from . import Problem


@dataclass
class Settings:
    address: str
    keys: dict  # name of the person -> their key
    photos: Path  # Immich's own folder with the photos (UPLOAD_LOCATION)
    archive: Path
    zone: ZoneInfo
    home: str = ""  # country that is left out of the names
    copy: bool = False
    cameras: dict = field(default_factory=dict)  # model as the camera writes it -> what you want to read


def read(file):
    ini = configparser.ConfigParser(interpolation=None, delimiters=("=",))
    ini.optionxform = str  # names and cameras keep their capitals
    if not ini.read(file, encoding="utf-8"):
        raise Problem("There is no settings.ini yet. Copy settings.example.ini and fill it in.")

    def need(part, name):
        value = ini.get(part, name, fallback="").strip()
        if not value or value.startswith("PUT-"):
            raise Problem(f"settings.ini: fill in '{name}' under [{part}].")
        return value

    address = need("immich", "address").rstrip("/")
    if not address.startswith(("http://", "https://")):
        raise Problem("settings.ini: the address has to start with http:// or https://")
    keys = {n: k.strip() for n, k in ini["people"].items() if k.strip()} if "people" in ini else {}
    if not keys or any(k.startswith("PUT-") for k in keys.values()):
        raise Problem("settings.ini: under [people], write a name and the key of that person's Immich account.")
    photos, archive = Path(need("folders", "photos")), Path(need("folders", "archive"))
    for folder in (photos, archive):
        if not folder.is_absolute():
            raise Problem(f"settings.ini: write the whole path of a folder, starting with /. This isn't one: {folder}")
    if archive == photos or photos in archive.parents or archive in photos.parents:
        raise Problem("The archive can't be inside Immich's own folder, or the other way round. Choose a folder next to it.")
    zone = need("names", "time_zone")
    try:
        zone = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError):
        raise Problem(f"settings.ini: I don't know the time zone '{zone}'. It looks like Europe/Oslo or America/New_York.") from None
    try:
        copy = ini.getboolean("folders", "copy", fallback=False)
    except ValueError:
        raise Problem("settings.ini: 'copy' has to be yes or no.") from None
    return Settings(address, keys, photos, archive, zone, ini.get("names", "home_country", fallback="").strip(), copy,
                    dict(ini["cameras"]) if "cameras" in ini else {})
