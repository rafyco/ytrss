"""
Tests of Polskie Radio downloader.
"""

import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import requests

from ytrss.core.helpers.exceptions import DownloadMovieError
from ytrss.plugins.polskie_radio.downloader import PolskieRadioDownloader
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie
from ytrss.plugins.polskie_radio.page import parse_show
from tests.unit.polskie_radio_page_test import SHOW_URL, IMAGE_URL, show_html

GET = "ytrss.plugins.polskie_radio.downloader.requests.get"


def sound_response(status: int = 200) -> MagicMock:
    """ A streamed response of the mp3 file """
    response = MagicMock()
    response.__enter__.return_value = response
    response.iter_content.return_value = [b"ID3", b"data"]
    if status != 200:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(f"{status} Client Error: Not Found")
    return response


class TestPolskieRadioDownloader(unittest.TestCase):
    """
    Tests of PolskieRadioDownloader.download
    """

    def setUp(self) -> None:
        cache = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(cache.cleanup)
        self.cache_path = os.path.join(cache.name, "cache")
        self.configuration = MagicMock()
        self.configuration.cache_path = self.cache_path
        show = parse_show(show_html())
        self.movie = PolskieRadioMovie(SHOW_URL, show, show.episodes[0])

    def test_download(self) -> None:
        """ The mp3 file and its metadata are written to the cache """
        with patch(GET, return_value=sound_response()) as get:
            downloaded = PolskieRadioDownloader(self.movie, self.configuration).download()

        self.assertEqual(get.call_args.args, ("https://static.prsa.pl/72bf5489-99d6-4b8d-8955-7d70b61f78fb.mp3",))
        mp3_path = os.path.join(self.cache_path, "polskieradio:3758161.mp3")
        with open(mp3_path, "rb") as file_handler:
            self.assertEqual(file_handler.read(), b"ID3data")
        self.assertFalse(os.path.exists(f"{mp3_path}.part"))
        with open(os.path.join(self.cache_path, "polskieradio:3758161.json"), encoding="utf-8") as file_handler:
            metadata = json.load(file_handler)
        self.assertEqual(metadata["title"], "Msza Św.")
        self.assertEqual(metadata["url"], f"{SHOW_URL}#3758161")
        self.assertEqual(metadata["image"], IMAGE_URL)
        self.assertEqual(metadata["resources"], ["polskieradio:3758161.mp3"])
        self.assertEqual(downloaded.identity, "polskieradio:3758161")

    def test_http_error(self) -> None:
        """ An HTTP error is raised as DownloadMovieError with a message """
        with patch(GET, return_value=sound_response(404)):
            with self.assertRaisesRegex(DownloadMovieError, "404 Client Error"):
                PolskieRadioDownloader(self.movie, self.configuration).download()

        self.assertEqual(os.listdir(self.cache_path), [])

    def test_other_movie(self) -> None:
        """ Other movies are not downloaded """
        with self.assertRaises(DownloadMovieError):
            PolskieRadioDownloader(MagicMock(), self.configuration)


if __name__ == "__main__":
    unittest.main()
