"""
Tests of Polskie Radio movies and source downloader.
"""

import unittest
from datetime import datetime
from typing import Any
from unittest.mock import MagicMock, patch

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.configuration.entity.source import Source
from ytrss.core.entity.movie import MovieError
from ytrss.core.entity.source_downloader import SourceDownloaderError
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie, split_movie_url
from ytrss.plugins.polskie_radio.page import is_show_url
from ytrss.plugins.polskie_radio.source_downloader import PolskieRadioSourceDownloader
from tests.unit.polskie_radio_page_test import SHOW_URL, IMAGE_URL, show_html

GET = "ytrss.plugins.polskie_radio.page.requests.get"


def mock_page() -> Any:
    """ Mock requests.get with the recorded show page """
    return patch(GET, return_value=MagicMock(text=show_html()))


def create_source(url: str) -> Source:
    """ Create a source with given url """
    source = Source()
    source.url = url
    source.destination = DestinationId("dest")
    return source


class TestShowUrl(unittest.TestCase):
    """
    Tests of url recognition
    """

    def test_show_url(self) -> None:
        """ The example show url is accepted """
        self.assertTrue(is_show_url(SHOW_URL))
        self.assertTrue(is_show_url("http://polskieradio.pl/trojka/audycje/lista-przebojow,1234"))

    def test_other_urls(self) -> None:
        """ Other urls are rejected """
        for url in [
            "https://www.youtube.com/watch?v=abc",
            "https://www.youtube.com/playlist?list=PL123",
            "https://www.polskieradio.pl/jedynka",
            "https://www.polskieradio.pl/artykul/3758161",
            "https://example.com/jedynka/audycje/show,4420",
        ]:
            with self.subTest(url=url):
                self.assertFalse(is_show_url(url))

    def test_movie_url(self) -> None:
        """ A movie url is the show url with the article id """
        self.assertEqual(split_movie_url(f"{SHOW_URL}#3758161"), (SHOW_URL, 3758161))
        self.assertIsNone(split_movie_url(SHOW_URL))
        self.assertIsNone(split_movie_url(f"{SHOW_URL}#abc"))
        self.assertIsNone(split_movie_url("https://www.youtube.com/watch?v=abc#123"))


class TestPolskieRadioMovie(unittest.TestCase):
    """
    Tests of PolskieRadioMovie
    """

    def test_movie_data(self) -> None:
        """ Movie data comes from the episode and the show """
        with mock_page():
            movie = PolskieRadioMovie.from_url(f"{SHOW_URL}#3758161")

        assert movie is not None
        self.assertEqual(movie.identity, "polskieradio:3758161")
        self.assertEqual(movie.url, f"{SHOW_URL}#3758161")
        self.assertEqual(movie.title, "Msza Św.")
        self.assertEqual(movie.author, "Transmisja Mszy Św. z Bazyliki Św. Krzyża w Warszawie")
        self.assertTrue(movie.description.startswith("Program 1 Polskiego Radia"))
        self.assertEqual(movie.date, datetime(2026, 11, 29, 8, 59, 20))
        self.assertEqual(movie.img_url, IMAGE_URL)
        self.assertTrue(movie.is_ready)

    def test_url_round_trip(self) -> None:
        """ A movie can be created again from its url """
        with mock_page():
            movies = [movie for movie, _ in PolskieRadioSourceDownloader(create_source(SHOW_URL)).movies]
            for movie in movies:
                again = PolskieRadioMovie.from_url(movie.url)
                assert again is not None
                self.assertEqual(again.identity, movie.identity)

    def test_other_url_without_network(self) -> None:
        """ Other urls give None, without connecting to the page """
        with patch(GET) as get:
            self.assertIsNone(PolskieRadioMovie.from_url("https://www.youtube.com/watch?v=abc"))
            self.assertIsNone(PolskieRadioMovie.from_url(SHOW_URL))
        get.assert_not_called()

    def test_missing_episode(self) -> None:
        """ An episode that is not on the page anymore raises MovieError with a message """
        with mock_page():
            with self.assertRaisesRegex(MovieError, f"Episode 1 not found on {SHOW_URL}"):
                PolskieRadioMovie.from_url(f"{SHOW_URL}#1")


class TestPolskieRadioSourceDownloader(unittest.TestCase):
    """
    Tests of PolskieRadioSourceDownloader
    """

    def test_movies(self) -> None:
        """ All episodes are given with the source destination """
        with mock_page():
            movies = list(PolskieRadioSourceDownloader(create_source(f"{SHOW_URL}?page=1")).movies)

        self.assertEqual(len(movies), 10)
        self.assertEqual(movies[0][0].url, f"{SHOW_URL}#3758161")
        self.assertEqual(movies[0][1], "dest")

    def test_other_url(self) -> None:
        """ Other urls raise an error, without connecting to the page """
        with patch(GET) as get:
            with self.assertRaises(SourceDownloaderError):
                PolskieRadioSourceDownloader(create_source("https://www.youtube.com/watch?v=abc"))
        get.assert_not_called()

    def test_page_without_episodes(self) -> None:
        """ A page without show data raises SourceDownloaderError """
        with patch(GET, return_value=MagicMock(text="<html></html>")):
            with self.assertRaisesRegex(SourceDownloaderError, "no showEpisodes"):
                PolskieRadioSourceDownloader(create_source(SHOW_URL))


if __name__ == "__main__":
    unittest.main()
