"""
Tests of progress command.
"""

import asyncio
import os
import tempfile
import time
import unittest
from argparse import ArgumentParser, Namespace
from datetime import datetime
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch

from locks import Mutex

from ytrss.commands.progress import ProgressCommand
from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.algoritms.progress import MovieLockedError, clear_movie, fetch_title
from ytrss.core.entity.movie import MovieError
from ytrss.database.database import DatabaseStatus, MovieTask
from ytrss.plugins.youtube_dl.movie import YouTubeMovie
from ytrss.plugins.youtube_dl.plugin import YouTubeDlPlugin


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
        arguments: dict[str, object] = {"timeout": 1.0, "reload": None, "clear": None, "check": None, "now": False}
        arguments.update(options)
        with self.assertLogs("ytrss", level="INFO") as logs:
            code = asyncio.run(self.command.run(Namespace(**arguments)))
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


class TestProgressActions(unittest.TestCase):
    """
    Tests of ProgressCommand actions: reload, clear and check
    """

    def setUp(self) -> None:
        self.tasks = [
            create_task("ytdl:youtube:progress", DatabaseStatus.PROGRESS, "p"),
            create_task("ytdl:youtube:error", DatabaseStatus.ERROR, "e"),
            create_task("ytdl:youtube:wait", DatabaseStatus.WAIT, "w"),
        ]
        self.database = MagicMock()
        self.database.tasks.return_value = self.tasks
        self.database.get_task.side_effect = lambda identity: next(
            (task for task in [*self.tasks, create_task("ytdl:youtube:done", DatabaseStatus.DONE)]
             if task.identity == identity), None)
        self.plugin_manager = MagicMock()
        manager_service = MagicMock()
        manager_service.database = self.database
        manager_service.plugin_manager = self.plugin_manager
        self.command = ProgressCommand()
        self.command.manager_service = manager_service

    def _run(self, **options: object) -> int:
        arguments: dict[str, object] = {"timeout": 1.0, "reload": None, "clear": None, "check": None, "now": False}
        arguments.update(options)
        with self.assertLogs("ytrss", level="INFO"):
            return asyncio.run(self.command.run(Namespace(**arguments)))

    def test_bad_ref(self) -> None:
        """ A number out of the list, an unknown id and a done movie are bad references """
        for ref in ["0", "4", "ytdl:youtube:missing", "ytdl:youtube:done"]:
            with self.subTest(ref=ref):
                self.assertEqual(self._run(check=ref), 2)
        self.database.change_type.assert_not_called()

    def test_reload(self) -> None:
        """ A movie in error state, by number or id, is set to wait """
        self.assertEqual(self._run(reload="2"), 0)
        self.assertEqual(self._run(reload="ytdl:youtube:error"), 0)
        self.assertEqual(self.database.change_type.call_args_list,
                         [(("ytdl:youtube:error", DatabaseStatus.WAIT),)] * 2)

    def test_reload_wrong_state(self) -> None:
        """ A movie that is not in error state is not reloaded """
        self.assertEqual(self._run(reload="1"), 2)
        self.assertEqual(self._run(reload="ytdl:youtube:wait"), 2)
        self.database.change_type.assert_not_called()

    @patch("ytrss.commands.progress.download_task", new_callable=AsyncMock)
    def test_reload_now(self, download: AsyncMock) -> None:
        """ With now the movie is downloaded at once """
        movie = MagicMock()
        self.plugin_manager.create_movie.return_value = movie
        download.return_value = True
        self.assertEqual(self._run(reload="2", now=True), 0)
        download.assert_awaited_once_with(movie, DestinationId("default"), self.command.manager_service)

        download.return_value = False
        self.assertEqual(self._run(reload="2", now=True), 1)

    def test_now_without_reload(self) -> None:
        """ Now without reload is an error of arguments """
        with self.assertRaises(SystemExit) as context:
            parser = ArgumentParser()
            self.command.arg_parser(parser)
            asyncio.run(self.command.run(parser.parse_args(["--now"])))
        self.assertEqual(context.exception.code, 2)

    @patch("ytrss.commands.progress.clear_movie")
    def test_clear(self, clear: MagicMock) -> None:
        """ Clear works only for a movie in progress state, and not when it is downloaded now """
        clear.return_value = 2
        self.assertEqual(self._run(clear="1"), 0)
        clear.assert_called_once_with("ytdl:youtube:progress", self.command.manager_service)
        self.assertEqual(self._run(clear="2"), 2)

        clear.side_effect = MovieLockedError()
        self.assertEqual(self._run(clear="1"), 1)

    def test_check(self) -> None:
        """ Check prints the problem of a movie """
        self.plugin_manager.create_movie.side_effect = MovieError("Video unavailable")
        self.assertEqual(self._run(check="3"), 1)

        movie = MagicMock()
        self.plugin_manager.create_movie.side_effect = None
        self.plugin_manager.create_movie.return_value = movie
        movie.is_ready = False
        self.assertEqual(self._run(check="3"), 1)
        self.plugin_manager.check_movie.assert_not_called()

        movie.is_ready = True
        self.plugin_manager.check_movie.return_value = "ERROR: Private video"
        self.assertEqual(self._run(check="3"), 1)

        self.plugin_manager.check_movie.return_value = None
        self.assertEqual(self._run(check="1"), 0)


class TestClearMovie(unittest.TestCase):
    """
    Tests of clear_movie
    """

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(directory.cleanup)
        self.cache = directory.name
        self.lock_path = os.path.join(self.cache, "movie.lock")
        lock_patch = patch("ytrss.core.algoritms.progress.movie_lock_path", return_value=self.lock_path)
        lock_patch.start()
        self.addCleanup(lock_patch.stop)
        self.manager_service = MagicMock()
        self.manager_service.configuration.cache_path = self.cache
        for name in ["ytdl:yt:a.mp4.part", "ytdl:yt:a.mp4.ytdl", "ytdl:yt:a.webm", "ytdl:yt:ab.mp4", "other.mp4"]:
            with open(os.path.join(self.cache, name), "w", encoding="utf-8"):
                pass

    def _files(self) -> list[str]:
        return sorted(name for name in os.listdir(self.cache) if name != "movie.lock")

    def test_clear(self) -> None:
        """ Only files of the movie are removed, and the movie waits again """
        self.assertEqual(clear_movie("ytdl:yt:a", self.manager_service), 3)
        self.assertEqual(self._files(), ["other.mp4", "ytdl:yt:ab.mp4"])
        self.manager_service.database.change_type.assert_called_once_with("ytdl:yt:a", DatabaseStatus.WAIT)
        self.assertFalse(os.path.exists(self.lock_path))

    def test_locked(self) -> None:
        """ A movie that is downloaded now is not cleared """
        with Mutex(self.lock_path):
            with self.assertRaises(MovieLockedError):
                clear_movie("ytdl:yt:a", self.manager_service)
        self.assertEqual(len(self._files()), 5)
        self.manager_service.database.change_type.assert_not_called()


class TestYouTubeCheckMovie(unittest.TestCase):
    """
    Tests of YouTubeDlPlugin.check_movie
    """

    @patch("ytrss.plugins.youtube_dl.plugin.youtube_main_wrapper")
    def test_check_movie(self, wrapper: MagicMock) -> None:
        """ The ERROR line of yt_dlp is returned when it fails """
        plugin = YouTubeDlPlugin(MagicMock())
        movie = MagicMock(spec=YouTubeMovie)
        movie.url = "https://example.com/a"

        wrapper.return_value = (1, "", "WARNING: something\nERROR: [youtube] a: Private video\n")
        self.assertEqual(plugin.check_movie(movie), "ERROR: [youtube] a: Private video")
        self.assertEqual(wrapper.call_args.args[1:], ("--simulate", "https://example.com/a"))
        self.assertTrue(wrapper.call_args.kwargs["download"])

        wrapper.return_value = (0, "", "")
        self.assertIsNone(plugin.check_movie(movie))
        self.assertIsNone(plugin.check_movie(MagicMock()))


if __name__ == "__main__":
    unittest.main()
