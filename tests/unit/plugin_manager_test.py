"""
Tests of downloading a movie by plugin manager.
"""

import unittest
from typing import List, Optional
from unittest.mock import MagicMock, patch

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.configuration.entity.source import Source

from ytrss.core.entity.downloaded_movie import DownloadedMovie
from ytrss.core.entity.movie import Movie, MovieError
from ytrss.core.entity.plugin import Plugin
from ytrss.core.helpers.exceptions import CookieError, DownloadMovieError
from ytrss.core.helpers.typing import Url
from ytrss.core.managers.plugin_manager import PluginManager
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie
from ytrss.plugins.polskie_radio.plugin import PolskieRadioPlugin
from ytrss.plugins.polskie_radio.source_downloader import PolskieRadioSourceDownloader
from ytrss.plugins.youtube_dl.plugin import YouTubeDlPlugin
from tests.unit.polskie_radio_page_test import SHOW_URL, show_html

POLSKIE_RADIO_GET = "ytrss.plugins.polskie_radio.page.requests.get"
YOUTUBE_URL = "https://www.youtube.com/watch?v=abc"


class StubPlugin(Plugin):
    """ A plugin that raises an error or returns a downloaded movie """

    def __init__(
            self,
            error: Optional[Exception] = None,
            result: Optional[DownloadedMovie] = None,
            movie: Optional[Movie] = None
    ) -> None:
        self.error = error
        self.result = result
        self.movie = movie
        self.called = False

    def download_movie(self, movie: Movie) -> Optional[DownloadedMovie]:
        self.called = True
        if self.error is not None:
            raise self.error
        return self.result

    def create_movie(self, url: Url) -> Optional[Movie]:
        self.called = True
        if self.error is not None:
            raise self.error
        return self.movie


def create_manager(plugins: List[StubPlugin]) -> PluginManager:
    """ Create a plugin manager that uses only given plugins """
    manager = PluginManager(MagicMock())
    manager._plugins = list(plugins)  # pylint: disable=W0212
    return manager


class TestPluginManagerDownloadMovie(unittest.TestCase):
    """
    Tests of PluginManager.download_movie
    """

    def test_cookie_error_is_passed_on(self) -> None:
        """ CookieError stops the loop and keeps its message """
        next_plugin = StubPlugin()
        manager = create_manager([StubPlugin(error=CookieError("ERROR: Sign in")), next_plugin])

        with self.assertRaisesRegex(CookieError, "ERROR: Sign in"):
            manager.download_movie(MagicMock())
        self.assertFalse(next_plugin.called)

    def test_download_movie_error_is_passed_on(self) -> None:
        """ DownloadMovieError stops the loop and keeps its message """
        next_plugin = StubPlugin()
        manager = create_manager([StubPlugin(error=DownloadMovieError("ERROR: Video unavailable")), next_plugin])

        with self.assertRaisesRegex(DownloadMovieError, "ERROR: Video unavailable"):
            manager.download_movie(MagicMock())
        self.assertFalse(next_plugin.called)

    def test_other_error_moves_to_next_plugin(self) -> None:
        """ An unexpected error of one plugin does not stop the others """
        downloaded_movie = MagicMock()
        manager = create_manager([StubPlugin(error=ValueError("broken")), StubPlugin(result=downloaded_movie)])

        self.assertIs(manager.download_movie(MagicMock()), downloaded_movie)

    def test_no_plugin_can_download(self) -> None:
        """ DownloadMovieError, and not CookieError, is raised when no plugin works """
        manager = create_manager([StubPlugin(), StubPlugin(error=ValueError("broken"))])

        with self.assertRaisesRegex(DownloadMovieError, "No plugin can download this movie") as context:
            manager.download_movie(MagicMock())
        self.assertNotIsInstance(context.exception, CookieError)


class TestPluginManagerCreateMovie(unittest.TestCase):
    """
    Tests of PluginManager.create_movie
    """

    def test_movie_error_keeps_its_message(self) -> None:
        """ The text of the last MovieError is passed on, when no plugin can create a movie """
        cause = MovieError("ERROR: Video unavailable")
        manager = create_manager([StubPlugin(error=MovieError("first")), StubPlugin(error=cause), StubPlugin()])

        with self.assertRaisesRegex(MovieError, "^ERROR: Video unavailable$") as context:
            manager.create_movie(Url("https://example.com"))
        self.assertIs(context.exception.__cause__, cause)

    def test_movie_error_moves_to_next_plugin(self) -> None:
        """ MovieError of one plugin does not stop the others """
        movie = MagicMock()
        manager = create_manager([StubPlugin(error=MovieError("broken")), StubPlugin(movie=movie)])

        self.assertIs(manager.create_movie(Url("https://example.com")), movie)

    def test_no_plugin_can_create(self) -> None:
        """ MovieError is raised when no plugin reports anything """
        manager = create_manager([StubPlugin(), StubPlugin(error=ValueError("broken"))])

        with self.assertRaisesRegex(MovieError, "^$"):
            manager.create_movie(Url("https://example.com"))


def create_source(url: str) -> Source:
    """ Create a source with given url """
    source = Source()
    source.url = url
    source.destination = DestinationId("dest")
    return source


class TestPluginManagerPolskieRadio(unittest.TestCase):
    """
    Tests of choosing the Polskie Radio plugin
    """

    def setUp(self) -> None:
        self.manager = PluginManager(MagicMock())

    def test_plugin_before_youtube_dl(self) -> None:
        """ Polskie Radio plugin is asked before yt-dlp, which accepts any url """
        plugin_types = [type(plugin) for plugin in self.manager.plugins]

        self.assertLess(plugin_types.index(PolskieRadioPlugin), plugin_types.index(YouTubeDlPlugin))

    def test_show_source(self) -> None:
        """ A Polskie Radio show url gives a Polskie Radio source downloader """
        with patch(POLSKIE_RADIO_GET, return_value=MagicMock(text=show_html())):
            source_downloader = self.manager.create_source_downloader(create_source(SHOW_URL))

        self.assertIsInstance(source_downloader, PolskieRadioSourceDownloader)

    def test_show_movie(self) -> None:
        """ A Polskie Radio movie url gives a Polskie Radio movie """
        with patch(POLSKIE_RADIO_GET, return_value=MagicMock(text=show_html())):
            movie = self.manager.create_movie(Url(f"{SHOW_URL}#3758161"))

        self.assertIsInstance(movie, PolskieRadioMovie)

    def test_youtube_source(self) -> None:
        """ A YouTube url still goes to the yt-dlp plugin """
        youtube_source_downloader = MagicMock()
        with patch(POLSKIE_RADIO_GET) as get, \
                patch("ytrss.plugins.youtube_dl.plugin.YouTubeDlSourceDownloader",
                      return_value=youtube_source_downloader):
            source_downloader = self.manager.create_source_downloader(create_source(YOUTUBE_URL))

        self.assertIs(source_downloader, youtube_source_downloader)
        get.assert_not_called()

    def test_youtube_movie(self) -> None:
        """ A YouTube movie url still goes to the yt-dlp plugin """
        youtube_movie = MagicMock()
        with patch(POLSKIE_RADIO_GET) as get, \
                patch("ytrss.plugins.youtube_dl.plugin.YouTubeMovie", return_value=youtube_movie):
            movie = self.manager.create_movie(Url(YOUTUBE_URL))

        self.assertIs(movie, youtube_movie)
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
