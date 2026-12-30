"""Asks Immich which photos there are. It only looks: nothing in here can change anything in Immich."""
import base64
import ipaddress
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime

from . import Problem

VPN = ipaddress.ip_network("100.64.0.0/10")  # what Tailscale hands out
INSIDE = ("/data/", "/usr/src/app/upload/", "upload/")  # Immich's folder, as Immich itself sees it


def key_would_be_readable(address):
    """True for http:// to an address on the internet: anybody on the way could read the key. At home or in a VPN it's fine."""
    url = urllib.parse.urlsplit(address)
    if url.scheme == "https":
        return False
    try:
        found = socket.getaddrinfo(url.hostname, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return False  # no such address: nothing is sent, and ask() says so
    for *_, place in found:
        ip = ipaddress.ip_address(place[0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if ip.is_global and not (ip.version == 4 and ip in VPN):
            return True
    return False


@dataclass
class Photo:
    id: str
    path: str  # below Immich's folder, or "" when it's somewhere else
    name: str  # as it was called on the phone
    checksum: str
    local: datetime  # Immich's idea of the local time
    zone: str
    model: str
    city: str
    country: str
    person: str


class Immich:
    def __init__(self, address, key, person):
        if key_would_be_readable(address):
            raise Problem(
                "This address is on the internet and starts with http://, so others could read your key on the way.\n"
                "Use your Immich's address at home or in your VPN, or an address with https://. Nothing was sent."
            )
        self.address, self.key, self.person = address, key, person

    def ask(self, method, path, body=None):
        request = urllib.request.Request(
            f"{self.address}/api{path}",
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"x-api-key": self.key, "Content-Type": "application/json", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as answer:
                return json.loads(answer.read())
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise Problem(f"Immich doesn't accept the key of {self.person}. Make a new one and try again.") from None
            if error.code == 403:
                raise Problem(f"The key of {self.person} may not do this. It needs the permission asset.read.") from None
            raise Problem(f"Immich refused something ({error.code} at {path}).") from None
        except OSError:
            raise Problem(f"Immich doesn't answer at {self.address}.") from None
        except ValueError:
            raise Problem(f"What answers at {self.address} isn't Immich.") from None

    def photos(self):
        """Every photo and video of this person, without the bin, the locked folder and the short films in Live Photos."""
        for shelf in ("timeline", "archive"):
            question = {"withExif": True, "size": 1000, "visibility": shelf, "order": "asc"}
            while True:
                try:
                    answer = self.ask("POST", "/search/metadata", question)["assets"]
                    found, cursor, page = answer["items"], answer.get("nextCursor"), answer.get("nextPage")
                except (KeyError, TypeError):
                    raise Problem("Immich answers differently than expected. This program may not know your version yet.") from None
                for asset in found:
                    if not asset.get("isTrashed"):
                        yield read(asset, self.person)
                if cursor:  # Immich 3.2 and newer
                    question["cursor"] = cursor
                elif page:
                    question["page"] = int(page)
                else:
                    break


def read(asset, person):
    exif = asset.get("exifInfo") or {}
    path = asset["originalPath"]
    start = next((s for s in INSIDE if path.startswith(s)), None)
    return Photo(
        id=asset["id"],
        path="" if start is None or asset.get("libraryId") else path[len(start):],
        name=asset["originalFileName"],
        checksum=base64.b64decode(asset["checksum"]).hex(),
        local=datetime.fromisoformat(asset["localDateTime"].replace("Z", "+00:00")).replace(tzinfo=None),
        zone=exif.get("timeZone") or "",
        model=exif.get("model") or "",
        city=exif.get("city") or "",
        country=exif.get("country") or "",
        person=person,
    )
