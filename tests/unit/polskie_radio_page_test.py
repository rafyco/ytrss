"""
Tests of reading Polskie Radio show pages.
"""

import os
import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

import requests

from ytrss.plugins.polskie_radio.page import Episode, ShowPageError, fetch_show, parse_show

SHOW_URL = "https://www.polskieradio.pl/jedynka/audycje/transmisja-mszy-sw-z-bazyliki-sw-krzyza-w-warszawie,4420"
IMAGE_URL = "https://static.prsa.pl/images/bff1b018-bcdf-458f-9404-affa217a1bc9.file?format=700"
SHOW_FILE = os.path.join(os.path.dirname(__file__), "data", "polskieradio_show.html")


def show_html() -> str:
    """ Recorded html of the example show page """
    with open(SHOW_FILE, encoding="utf-8") as file_handler:
        return file_handler.read()


class TestParseShow(unittest.TestCase):
    """
    Tests of parse_show
    """

    def test_show_data(self) -> None:
        """ Show name, description and image are read """
        show = parse_show(show_html())

        self.assertEqual(show.name, "Transmisja Mszy Św. z Bazyliki Św. Krzyża w Warszawie")
        self.assertTrue(show.description.startswith("Program 1 Polskiego Radia prowadzi transmisje"))
        self.assertEqual(show.image, IMAGE_URL)

    def test_episodes(self) -> None:
        """ All episodes are read, not the empty placeholder """
        show = parse_show(show_html())

        self.assertEqual(len(show.episodes), 10)
        episode = show.episodes[0]
        self.assertEqual(episode.article_id, 3758161)
        self.assertEqual(episode.title, "Msza Św.")
        self.assertEqual(episode.station, "Jedynka")
        self.assertEqual(episode.sound_url, "https://static.prsa.pl/72bf5489-99d6-4b8d-8955-7d70b61f78fb.mp3")
        self.assertIs(show.episode(3758161), episode)
        self.assertIsNone(show.episode(1))

    def test_episode_date(self) -> None:
        """ The date of the page is used as it is """
        episode = parse_show(show_html()).episodes[0]

        self.assertEqual(episode.published, datetime(2026, 11, 29, 8, 59, 20))

    def test_invalid_episode_date(self) -> None:
        """ An invalid date is replaced with now """
        episode = Episode(article_id=1, title="", station="", date="yesterday", sound_url="")
        before = datetime.now()

        self.assertGreaterEqual(episode.published, before)

    def test_page_without_episodes(self) -> None:
        """ A page without show data raises an error with a message """
        with self.assertRaisesRegex(ShowPageError, "no showEpisodes"):
            parse_show("<html><body>Not found</body></html>")


class TestFetchShow(unittest.TestCase):
    """
    Tests of fetch_show
    """

    def test_fetch(self) -> None:
        """ The page is downloaded and read """
        response = MagicMock(text=show_html())
        with patch("ytrss.plugins.polskie_radio.page.requests.get", return_value=response) as get:
            show = fetch_show(SHOW_URL)

        self.assertEqual(len(show.episodes), 10)
        self.assertEqual(get.call_args.args, (SHOW_URL,))

    def test_http_error(self) -> None:
        """ A network error is raised as ShowPageError with the url """
        error = requests.exceptions.HTTPError("404 Client Error")
        with patch("ytrss.plugins.polskie_radio.page.requests.get", side_effect=error):
            with self.assertRaisesRegex(ShowPageError, "404 Client Error"):
                fetch_show(SHOW_URL)


if __name__ == "__main__":
    unittest.main()
