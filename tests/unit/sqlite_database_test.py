"""
Tests of sqlite database.
"""

import tempfile
import unittest
from unittest.mock import MagicMock

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.entity.movie import Movie
from ytrss.database.sqlite.sqlite_database import SqliteDatabase

DESTINATION = DestinationId("dest")


def create_movie(identity: str) -> MagicMock:
    """ Create a movie with given identity """
    movie = MagicMock(spec=Movie)
    movie.identity = identity
    movie.url = f"https://example.com/{identity}"
    return movie


class TestSqliteDatabaseQueue(unittest.TestCase):
    """
    Tests of SqliteDatabase.queue_mp3
    """

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(directory.cleanup)
        configuration = MagicMock()
        configuration.database_path = directory.name
        self.database = SqliteDatabase(configuration, MagicMock())

    def test_queue_twice(self) -> None:
        """ A movie that is already queued is not queued again """
        self.assertTrue(self.database.queue_mp3(create_movie("a"), DESTINATION))
        self.assertFalse(self.database.queue_mp3(create_movie("a"), DESTINATION))

    def test_queue_after_duplicates(self) -> None:
        """ Duplicates don't lock the database for next movies, as in a second check of a source """
        movies = [create_movie(identity) for identity in ["a", "b", "c"]]
        for movie in movies:
            self.database.queue_mp3(movie, DESTINATION)

        self.assertEqual([self.database.queue_mp3(movie, DESTINATION) for movie in movies], [False, False, False])
        self.assertTrue(self.database.queue_mp3(create_movie("d"), DESTINATION))


if __name__ == "__main__":
    unittest.main()
