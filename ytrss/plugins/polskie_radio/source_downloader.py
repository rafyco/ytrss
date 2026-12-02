from typing import Iterable, Tuple

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.configuration.entity.source import Source
from ytrss.core.entity.movie import Movie
from ytrss.core.entity.source_downloader import SourceDownloader, SourceDownloaderError
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie
from ytrss.plugins.polskie_radio.page import SHOW_URL_PATTERN, ShowPageError, fetch_show


class PolskieRadioSourceDownloader(SourceDownloader):
    """ Polskie Radio Source Downloader

    It gives the latest episodes from a Polskie Radio show page
    (``https://www.polskieradio.pl/<station>/audycje/<slug>,<id>``).
    """

    def __init__(self, source: Source) -> None:
        match = SHOW_URL_PATTERN.match(source.url)
        if match is None:
            raise SourceDownloaderError(f"Not a Polskie Radio show url: {source.url}")
        self.url = match.group(0)
        self.destination = source.destination
        try:
            self._show = fetch_show(self.url)
        except ShowPageError as exc:
            raise SourceDownloaderError(str(exc)) from exc

    @property
    def movies(self) -> Iterable[Tuple[Movie, DestinationId]]:
        for episode in self._show.episodes:
            yield PolskieRadioMovie(self.url, self._show, episode), self.destination
