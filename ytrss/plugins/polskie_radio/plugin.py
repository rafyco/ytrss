from typing import Optional

from ytrss.configuration.entity.configuration_data import YtrssConfiguration
from ytrss.configuration.entity.source import Source
from ytrss.core.entity.downloaded_movie import DownloadedMovie
from ytrss.core.entity.movie import Movie
from ytrss.core.entity.plugin import Plugin
from ytrss.core.entity.source_downloader import SourceDownloader
from ytrss.core.helpers.typing import Url
from ytrss.plugins.polskie_radio.downloader import PolskieRadioDownloader
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie
from ytrss.plugins.polskie_radio.page import is_show_url
from ytrss.plugins.polskie_radio.source_downloader import PolskieRadioSourceDownloader


class PolskieRadioPlugin(Plugin):
    """ Plugin for Polskie Radio shows """

    def __init__(self, configuration: YtrssConfiguration):
        self._configuration = configuration

    def create_movie(self, url: Url) -> Optional[Movie]:
        return PolskieRadioMovie.from_url(url)

    def download_movie(self, movie: Movie) -> Optional[DownloadedMovie]:
        if not isinstance(movie, PolskieRadioMovie):
            return None
        return PolskieRadioDownloader(movie, self._configuration).download()

    def create_source_downloader(self, source: Source) -> Optional[SourceDownloader]:
        if not is_show_url(source.url):
            return None
        return PolskieRadioSourceDownloader(source)
