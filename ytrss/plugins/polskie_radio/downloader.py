import os

import requests

from ytrss.configuration.entity.configuration_data import YtrssConfiguration
from ytrss.core.entity.downloaded_movie import DownloadedMovie
from ytrss.core.entity.movie import Movie
from ytrss.core.helpers.exceptions import DownloadMovieError
from ytrss.core.helpers.logging import logger
from ytrss.core.helpers.typing import Path
from ytrss.plugins.polskie_radio.movie import PolskieRadioMovie
from ytrss.plugins.polskie_radio.page import REQUEST_TIMEOUT, USER_AGENT

CHUNK_SIZE = 1024 * 1024


class PolskieRadioDownloader:
    """ Polskie Radio downloader

    It downloads the mp3 file of a Polskie Radio episode.
    """

    def __init__(self, movie: Movie, configuration: YtrssConfiguration) -> None:
        if not isinstance(movie, PolskieRadioMovie):
            raise DownloadMovieError("PolskieRadioMovie instance not exists")
        self.configuration = configuration
        self._movie = movie

    def download(self) -> DownloadedMovie:
        """ Download the episode's mp3 file to the cache directory """
        os.makedirs(self.configuration.cache_path, exist_ok=True)
        file_name = Path(f"{self._movie.identity}.mp3")
        file_path = os.path.join(self.configuration.cache_path, file_name)
        part_path = f"{file_path}.part"
        sound_url = self._movie.episode.sound_url

        logger.info("Downloading movie: [%s] %s", self._movie.url, self._movie.title)
        try:
            with requests.get(sound_url, stream=True, timeout=REQUEST_TIMEOUT,
                              headers={"User-Agent": USER_AGENT}) as response:
                response.raise_for_status()
                with open(part_path, "wb") as file_handler:
                    for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                        file_handler.write(chunk)
        except requests.exceptions.RequestException as exc:
            if os.path.exists(part_path):
                os.remove(part_path)
            raise DownloadMovieError(f"Cannot download {sound_url}: {exc}") from exc
        os.replace(part_path, file_path)

        return DownloadedMovie.create_movie_desc(self.configuration.cache_path, self._movie, [file_name])
