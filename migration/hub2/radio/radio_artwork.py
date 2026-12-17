"""Station logos and exact-match covers shared by ALSA and the browser."""
import base64
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import re
from threading import Lock
from time import monotonic
from unicodedata import normalize
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request

from PIL import Image

LOGOS = {
    "helax": "https://radia.cz/media/images/0001/01/thumb_577_images_w200.png",
    "radio1": "https://radia.cz/media/images/0001/01/thumb_180_images_w200.png",
    "zun": "https://zunradio.cz/media/templates/site/website/images/android-chrome-512x512.png",
}
HELAX = "https://radia.cz/api/v1/radio/fajn-helax/songs/now.json"
ZUN = "https://zunradio.cz/onair/track_for_web.json"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, limit):
    # Only constants and provider-specific HTTPS image paths reach this function.
    request = Request(url, headers={"User-Agent": "HanzHub Radio/2"})
    with build_opener(NoRedirect()).open(request, timeout=4) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("Oversized artwork response")
    return payload


def thumbnail(url, size):
    with Image.open(BytesIO(fetch(url, 1_500_000)), formats=("JPEG", "PNG", "WEBP")) as img:
        if min(img.size) < 32 or max(img.size) > 1600:
            raise ValueError("Unsupported artwork dimensions")
        img.thumbnail((size, size), Image.Resampling.LANCZOS)
        img = img.convert("RGBA")
        square = Image.new("RGB", (max(img.size),) * 2, "white")
        square.paste(img, ((square.width-img.width)//2, (square.height-img.height)//2), img)
        buf = BytesIO()
        square.save(buf, "JPEG", quality=86)
        return base64.b64encode(buf.getvalue()).decode("ascii")


def canonical(value):
    # Ignore casing, accent and punctuation differences, but retain remix/version words.
    if not isinstance(value, str):
        return ""
    text = re.sub(r"\b(?:ft|featuring)\b", "feat", value.casefold())
    return "".join(c for c in normalize("NFKD", text) if c.isalnum())


def split_title(title):
    if title:
        parts = re.split(r"\s+[-–—]\s+", title.strip(), maxsplit=1)
        if len(parts) == 2 and all(canonical(p) for p in parts):
            return tuple(parts)
    return None, None


def lookup(station, artist, song):
    expected = canonical(artist), canonical(song)

    def matches(who, what):
        return (canonical(who), canonical(what)) == expected

    if station == "zun":
        row = json.loads(fetch(ZUN, 32768))["track"]
        file = row.get("cover") or ""
        if matches(row["artist"], row["title"]) and re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:webp|jpe?g|png)", file):
            return thumbnail("https://zunradio.cz/onair/" + file, 256), None
    elif station == "helax":
        row = json.loads(fetch(HELAX, 32768))
        url = row.get("image") or ""
        if (row.get("active") is True and matches(row["interpret"], row["song"])
                and re.fullmatch(r"https://cdb\.radia\.cz/content/covers/[a-zA-Z0-9_()/.-]+\.(?:webp|jpe?g|png)", url)
                and ".." not in url):
            return thumbnail(url, 256), None
    elif station == "radio1":
        # Radio 1 broadcasts text only. Search solely by the public artist and track.
        query = urlencode(dict(term=artist + " " + song, country="CZ", media="music", entity="song", limit=5))
        data = json.loads(fetch("https://itunes.apple.com/search?" + query, 128000))
        for row in data["results"]:
            if not matches(row.get("artistName"), row.get("trackName")):
                continue
            url = row.get("artworkUrl100") or ""
            page = row.get("trackViewUrl", "")
            if (re.fullmatch(r"https://is[0-9]+-ssl\.mzstatic\.com/image/thumb/[a-zA-Z0-9_./%-]+/100x100bb\.jpg", url)
                    and ".." not in url and urlsplit(page).netloc == "music.apple.com" and page.startswith("https://")):
                return thumbnail(url.replace("/100x100bb.jpg", "/200x200bb.jpg"), 256), page
    return None, None


class Artwork:
    """No waiting on external requests on the HTTP, ALSA or ICY threads."""

    def __init__(self):
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="radio-art")
        self.pending = {}
        self.cache = OrderedDict()

    def cached(self, key, job, *args):
        now = monotonic()
        with self.lock:
            # Reap abandoned tracks as well, even after rapid channel changes.
            for old, future in list(self.pending.items()):
                if not future.done():
                    continue
                del self.pending[old]
                try:
                    value = future.result()
                except Exception:
                    # Bad remote data must not prevent playback or title updates.
                    value = None
                ttl = (86400 if old[0] == "logo" else 600) if value and value != (None, None) else 60
                self.cache[old] = (now + ttl, value)
                if len(self.cache) > 32:
                    self.cache.popitem(last=False)
            if key in self.cache:
                expires, value = self.cache[key]
                if now < expires:
                    return value
                del self.cache[key]
            if key not in self.pending and len(self.pending) < 8:
                self.pending[key] = self.pool.submit(job, *args)
        return None

    def logo(self, station):
        if station in LOGOS:
            return self.cached(("logo", station), thumbnail, LOGOS[station], 160)

    def get(self, station, title):
        artist, song = split_title(title)
        art = None
        if artist and station in LOGOS:
            art = self.cached(("cover", station, artist, song), lookup, station, artist, song)
        cover, link = art or (None, None)
        return dict(artist=artist, song=song, cover=cover, logo=self.logo(station), artwork_link=link)
