"""
Reading of Polskie Radio show pages.

A show page (``https://www.polskieradio.pl/<station>/audycje/<slug>,<id>``) is a Next.js application.
Its data is sent in ``self.__next_f.push([1, "..."])`` scripts as JSON string literals. After joining
them, one line holds an object with ``showEpisodes`` (the latest episodes of the show), ``showName``
and ``description``.
"""
import html as html_lib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Iterator, List, Optional

import requests

from ytrss.core.entity.movie import MovieError

SHOW_URL_PATTERN = re.compile(r"^https?://(www\.)?polskieradio\.pl/[a-z0-9-]+/audycje/[^/?#]+,\d+")

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) ytrss"
REQUEST_TIMEOUT = 30

_NEXT_CHUNK_PATTERN = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', re.DOTALL)
_OG_IMAGE_PATTERN = re.compile(r'<meta\s+property="og:image"\s+content="([^"]*)"')


class ShowPageError(MovieError):
    """ The Polskie Radio show page cannot be read """


@dataclass
class Episode:
    """ One episode of a Polskie Radio show """

    article_id: int
    title: str
    station: str
    date: str
    sound_url: str

    @property
    def published(self) -> datetime:
        """ Publication date, or now when the page has an invalid date """
        try:
            return datetime.fromisoformat(self.date)
        except ValueError:
            return datetime.now()


@dataclass
class ShowPage:
    """ Data of a Polskie Radio show page """

    name: str
    description: str
    image: Optional[str]
    episodes: List[Episode] = field(default_factory=list)

    def episode(self, article_id: int) -> Optional[Episode]:
        """ Find an episode by its article id """
        for episode in self.episodes:
            if episode.article_id == article_id:
                return episode
        return None


def is_show_url(url: str) -> bool:
    """ Check if the url is a Polskie Radio show url """
    return SHOW_URL_PATTERN.match(url) is not None


def _flight_data(html: str) -> str:
    """ Join and decode all Next.js data chunks of the page """
    return "".join(json.loads(f'"{chunk}"') for chunk in _NEXT_CHUNK_PATTERN.findall(html))


def _flight_objects(data: str) -> Iterator[Any]:
    """ Decode every JSON line (``<id>:<json>``) of Next.js data """
    for line in data.splitlines():
        _, separator, payload = line.partition(":")
        if separator == "":
            continue
        try:
            yield json.loads(payload)
        except ValueError:
            continue


def _find_shows(element: Any) -> Iterator[dict]:
    """ Find all dictionaries with a list of show episodes """
    if isinstance(element, dict):
        if isinstance(element.get("showEpisodes"), list):
            yield element
        for value in element.values():
            yield from _find_shows(value)
    elif isinstance(element, list):
        for value in element:
            yield from _find_shows(value)


def _episode(data: Any) -> Optional[Episode]:
    if not isinstance(data, dict):
        return None
    sounds = data.get("sounds") or []
    if not isinstance(sounds, list) or len(sounds) == 0 or "articleId" not in data:
        return None
    return Episode(
        article_id=int(data["articleId"]),
        title=str(data.get("title", "")),
        station=str(data.get("station", "")),
        date=str(data.get("date", "")),
        sound_url=str(sounds[0])
    )


def parse_show(html: str) -> ShowPage:
    """ Read show data from the html of a Polskie Radio show page """
    shows = [show for obj in _flight_objects(_flight_data(html)) for show in _find_shows(obj)]
    if len(shows) == 0:
        raise ShowPageError("Polskie Radio page has no showEpisodes data")
    # The page has also an empty placeholder, which is shown while episodes are loading
    show = max(shows, key=lambda item: len(item["showEpisodes"]))

    episodes = [episode for episode in map(_episode, show["showEpisodes"]) if episode is not None]
    og_image = _OG_IMAGE_PATTERN.search(html)
    image = html_lib.unescape(og_image.group(1)) if og_image is not None else show.get("image")
    return ShowPage(
        name=str(show.get("showName", "")),
        description=str(show.get("description", "")),
        image=str(image) if image else None,
        episodes=episodes
    )


def fetch_show(url: str) -> ShowPage:
    """ Download and read a Polskie Radio show page """
    try:
        response = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except requests.exceptions.RequestException as exc:
        raise ShowPageError(f"Cannot get Polskie Radio page {url}: {exc}") from exc
    try:
        return parse_show(response.text)
    except ShowPageError as exc:
        raise ShowPageError(f"{exc}: {url}") from exc
