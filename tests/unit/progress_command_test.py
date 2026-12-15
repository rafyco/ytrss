"""
Tests of progress command.
"""

import asyncio
import time
import unittest
from argparse import Namespace
from datetime import datetime
from typing import Optional
from unittest.mock import MagicMock, patch

from ytrss.commands.progress import ProgressCommand
from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.algoritms.progress import fetch_title
from ytrss.core.entity.movie import MovieError
from ytrss.database.database import DatabaseStatus, MovieTask


def create_task(identity: str, state: DatabaseStatus, title: Optional[str] = None) -> MovieTask:
    """ Create a movie task """
    return MovieTask(identity, f"https://example.com/{identity}", DestinationId("default"), title, state,
                     datetime(2026, 12, 1, 10, 0, 0))


def manager_with_movie(create_movie: MagicMock) -> MagicMock:
    """ A manager service which creates movies with given mock """
    manager_service = MagicMock()
    manager_service.plugin_manager.create_movie = create_movie
    return manager_service


def slow_movie(_: str) -> MagicMock:
    """ Create a movie after a long time """
    time.sleep(10)
    return MagicMock()


class TestFetchTitle(unittest.TestCase):
    """
    Tests of fetch_title
    """

    def test_title(self) -> None:
        """ The title of created movie is returned """
        movie = MagicMock()
        movie.title = "It's a title"
        self.assertEqual(fetch_title("https://example.com/a", 5, manager_with_movie(MagicMock(return_value=movie))),
                         "It's a title")

    def test_timeout(self) -> None:
        """ None is returned when the movie is not created in time """
        start = time.monotonic()
        manager_service = manager_with_movie(MagicMock(side_effect=slow_movie))
        self.assertIsNone(fetch_title("https://example.com/a", 0.5, manager_service))
        self.assertLess(time.monotonic() - start, 5)

    def test_movie_error(self) -> None:
        """ None is returned when the movie cannot be created """
        self.assertIsNone(
            fetch_title("https://example.com/a", 5, manager_with_movie(MagicMock(side_effect=MovieError("bad"))))
        )


class TestProgressCommand(unittest.TestCase):
    """
    Tests of ProgressCommand listing
    """

    def setUp(self) -> None:
        self.database = MagicMock()
        manager_service = MagicMock()
        manager_service.database = self.database
        self.command = ProgressCommand()
        self.command.manager_service = manager_service

    def _run(self, **options: object) -> tuple[int, list[str]]:
        with self.assertLogs("ytrss", level="INFO") as logs:
            code = asyncio.run(self.command.run(Namespace(timeout=1.0, **options)))
        return code, [record.getMessage() for record in logs.records]

    def test_nothing(self) -> None:
        """ Without tasks a message is printed """
        self.database.tasks.return_value = []
        self.assertEqual(self._run(), (0, ["Nothing in progress"]))
        self.database.tasks.assert_called_once_with(
            (DatabaseStatus.PROGRESS, DatabaseStatus.ERROR, DatabaseStatus.WAIT))

    @patch("ytrss.commands.progress.fetch_title")
    def test_stored_title(self, fetch: MagicMock) -> None:
        """ A stored title is printed without getting it again """
        self.database.tasks.return_value = [
            create_task("a", DatabaseStatus.PROGRESS, "title a"),
            create_task("bb", DatabaseStatus.ERROR, "title bb"),
        ]

        code, lines = self._run()

        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "No.  state     id  url                     title",
            "1    progress  a   https://example.com/a   title a",
            "2    error     bb  https://example.com/bb  title bb",
        ])
        fetch.assert_not_called()
        self.database.set_title.assert_not_called()

    @patch("ytrss.commands.progress.fetch_title")
    def test_missing_title(self, fetch: MagicMock) -> None:
        """ A missing title is get and saved, or printed as not possible to get """
        self.database.tasks.return_value = [
            create_task("a", DatabaseStatus.WAIT),
            create_task("b", DatabaseStatus.WAIT),
        ]
        fetch.side_effect = ["new title", None]

        code, lines = self._run()

        self.assertEqual(code, 0)
        self.assertTrue(lines[1].endswith("new title"))
        self.assertTrue(lines[2].endswith("(cannot get)"))
        self.database.set_title.assert_called_once_with("a", "new title")
        self.assertEqual(fetch.call_args_list[0].args[:2], ("https://example.com/a", 1.0))


if __name__ == "__main__":
    unittest.main()
