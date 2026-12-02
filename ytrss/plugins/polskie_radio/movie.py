from datetime import datetime
from typing import Optional, Tuple

from ytrss.core.entity.movie import Movie, MovieError
from ytrss.core.helpers.typing import Url
from ytrss.plugins.polskie_radio.page import SHOW_URL_PATTERN, Episode, ShowPage, fetch_show


def split_movie_url(url: str) -> Optional[Tuple[str, int]]:
    """ Split a movie url (``<show url>#<article id>``) to the show url and the article id

    Returns None, when the url is not a Polskie Radio episode url.
    """
    show_url, separator, fragment = url.partition("#")
    if separator == "" or not fragment.isdigit():
        return None
    match = SHOW_URL_PATTERN.match(show_url)
    if match is None or match.group(0) != show_url:
        return None
    return show_url, int(fragment)


class PolskieRadioMovie(Movie):
    """ An episode of a Polskie Radio show """

    def __init__(self, show_url: str, show: ShowPage, episode: Episode) -> None:
        self._show_url = show_url
        self._show = show
        self._episode = episode

    @staticmethod
    def from_url(url: str) -> Optional['PolskieRadioMovie']:
        """ Create a movie from its url (``<show url>#<article id>``)

        Returns None for other urls, without connecting to the page.
        """
        parts = split_movie_url(url)
        if parts is None:
            return None
        show_url, article_id = parts
        show = fetch_show(show_url)
        episode = show.episode(article_id)
        if episode is None:
            raise MovieError(f"Episode {article_id} not found on {show_url}")
        return PolskieRadioMovie(show_url, show, episode)

    @property
    def episode(self) -> Episode:
        """ The episode data from the show page """
        return self._episode

    @property
    def identity(self) -> str:
        return f"polskieradio:{self._episode.article_id}"

    @property
    def url(self) -> Url:
        return Url(f"{self._show_url}#{self._episode.article_id}")

    @property
    def title(self) -> str:
        return self._episode.title

    @property
    def author(self) -> str:
        return self._show.name

    @property
    def description(self) -> str:
        return self._show.description

    @property
    def date(self) -> datetime:
        return self._episode.published

    @property
    def img_url(self) -> Optional[Url]:
        return Url(self._show.image) if self._show.image else None

    @property
    def is_ready(self) -> bool:
        return True

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Movie):
            return self.identity == other.identity
        return False

    def __hash__(self) -> int:
        return hash(self.identity)

    def __str__(self) -> str:
        return str(self.url)
