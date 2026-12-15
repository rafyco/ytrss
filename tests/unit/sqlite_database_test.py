"""
Tests of sqlite database.
"""

import os
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.entity.movie import Movie
from ytrss.database.database import DatabaseStatus
from ytrss.database.sqlite.sqlite_database import SqliteDatabase

DESTINATION = DestinationId("dest")


def create_movie(identity: str, title: str = "") -> MagicMock:
    """ Create a movie with given identity """
    movie = MagicMock(spec=Movie)
    movie.identity = identity
    movie.url = f"https://example.com/{identity}"
    movie.title = title or f"title {identity}"
    return movie


def create_database(directory: str) -> SqliteDatabase:
    """ Create a database in directory """
    configuration = MagicMock()
    configuration.database_path = directory
    return SqliteDatabase(configuration, MagicMock())


def table_columns(directory: str) -> list[str]:
    """ Names of movies_tasks columns """
    conn = sqlite3.connect(os.path.join(directory, "ytrss.db"))
    try:
        return [row[1] for row in conn.execute('PRAGMA table_info(movies_tasks)').fetchall()]
    finally:
        conn.close()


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


class TestSqliteDatabaseTitle(unittest.TestCase):
    """
    Tests of the title column of movies_tasks
    """

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(directory.cleanup)
        self.directory = directory.name

    def _titles(self) -> list[tuple[str, str | None]]:
        conn = sqlite3.connect(os.path.join(self.directory, "ytrss.db"))
        try:
            return conn.execute('SELECT identity, title FROM movies_tasks ORDER BY rowid').fetchall()
        finally:
            conn.close()

    def test_new_database_has_title(self) -> None:
        """ A new database has the title column """
        create_database(self.directory)
        self.assertIn("title", table_columns(self.directory))

    def test_old_database_is_migrated(self) -> None:
        """ A database without the title column gets it, and old rows keep NULL """
        conn = sqlite3.connect(os.path.join(self.directory, "ytrss.db"))
        conn.execute('''
            CREATE TABLE movies_tasks (
                identity TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL,
                destination TEXT NOT NULL,
                created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                try INT DEFAULT 0,
                state CHAR(10) DEFAULT "wait",
                comment TEXT
            )
        ''')
        conn.execute("INSERT INTO movies_tasks (identity, url, destination) VALUES ('old', 'u', 'dest')")
        conn.commit()
        conn.close()

        database = create_database(self.directory)
        self.assertIn("title", table_columns(self.directory))
        self.assertTrue(database.queue_mp3(create_movie("new"), DESTINATION))
        self.assertEqual(self._titles(), [("old", None), ("new", "title new")])

        create_database(self.directory)
        self.assertEqual(table_columns(self.directory).count("title"), 1)

    def test_title_with_quotes(self) -> None:
        """ A title with quotes is saved as it is """
        database = create_database(self.directory)
        title = 'It\'s a "quoted" title'
        self.assertTrue(database.queue_mp3(create_movie("a", title), DESTINATION))
        self.assertEqual(self._titles(), [("a", title)])


class TestSqliteDatabaseQueries(unittest.TestCase):
    """
    Tests of SqliteDatabase read queries: errors, tasks, get_task, set_title
    """

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(directory.cleanup)
        self.directory = directory.name
        self.database = create_database(self.directory)

    def _execute(self, query: str, params: tuple[str, ...]) -> None:
        conn = sqlite3.connect(os.path.join(self.directory, "ytrss.db"))
        conn.execute(query, params)
        conn.commit()
        conn.close()

    def _add(self, identity: str, state: DatabaseStatus, created: str) -> None:
        self.database.queue_mp3(create_movie(identity), DESTINATION)
        self.database.change_type(identity, state)
        self._execute('UPDATE movies_tasks SET created = ? WHERE identity = ?', (created, identity))

    def test_tasks_order(self) -> None:
        """ Tasks are ordered by state (progress, error, wait), then by date """
        self._add("wait-old", DatabaseStatus.WAIT, "2026-01-01 10:00:00")
        self._add("error-new", DatabaseStatus.ERROR, "2026-01-03 10:00:00")
        self._add("progress", DatabaseStatus.PROGRESS, "2026-01-05 10:00:00")
        self._add("error-old", DatabaseStatus.ERROR, "2026-01-02 10:00:00")
        self._add("wait-new", DatabaseStatus.WAIT, "2026-01-04 10:00:00")
        self._add("wait-same", DatabaseStatus.WAIT, "2026-01-04 10:00:00")

        tasks = self.database.tasks([DatabaseStatus.WAIT, DatabaseStatus.ERROR, DatabaseStatus.PROGRESS])

        self.assertEqual([task.identity for task in tasks],
                         ["progress", "error-old", "error-new", "wait-old", "wait-new", "wait-same"])
        self.assertEqual(tasks[0].state, DatabaseStatus.PROGRESS)
        self.assertEqual(tasks[0].title, "title progress")
        self.assertEqual(tasks[0].destination, DESTINATION)
        self.assertEqual(tasks[0].url, "https://example.com/progress")
        self.assertEqual(tasks[0].created.day, 5)

    def test_tasks_state_filter(self) -> None:
        """ Only tasks in given states are returned, done and deleted ones are skipped """
        self._add("wait", DatabaseStatus.WAIT, "2026-01-01 10:00:00")
        self._add("error", DatabaseStatus.ERROR, "2026-01-01 10:00:00")
        self._add("done", DatabaseStatus.DONE, "2026-01-01 10:00:00")
        self._add("deleted", DatabaseStatus.DELETED, "2026-01-01 10:00:00")

        self.assertEqual([task.identity for task in self.database.tasks([DatabaseStatus.ERROR])], ["error"])
        self.assertEqual(
            [task.identity for task in self.database.tasks(
                [DatabaseStatus.WAIT, DatabaseStatus.ERROR, DatabaseStatus.PROGRESS])],
            ["error", "wait"]
        )
        self.assertEqual(self.database.tasks([]), [])

    def test_get_task_and_set_title(self) -> None:
        """ A task is found by identity and its title can be changed """
        self._add("a", DatabaseStatus.ERROR, "2026-01-01 10:00:00")
        self._execute('UPDATE movies_tasks SET title = NULL WHERE identity = ?', ("a",))

        task = self.database.get_task("a")
        assert task is not None
        self.assertIsNone(task.title)
        self.assertEqual(task.state, DatabaseStatus.ERROR)

        self.database.set_title("a", "It's new")
        task = self.database.get_task("a")
        assert task is not None
        self.assertEqual(task.title, "It's new")
        self.assertIsNone(self.database.get_task("missing"))

    def test_errors(self) -> None:
        """ Errors are ordered by destination and date """
        self.database.register_error(DestinationId("b"), "first")
        self.database.register_error(DestinationId("a"), "second")
        self.database.register_error(DestinationId("a"), "third")
        self._execute('UPDATE movie_errors SET created = ? WHERE error_type = ?', ("2026-01-02 10:00:00", "second"))
        self._execute('UPDATE movie_errors SET created = ? WHERE error_type = ?', ("2026-01-01 10:00:00", "third"))

        errors = self.database.errors()

        self.assertEqual([(error.destination, error.error_type) for error in errors],
                         [("a", "third"), ("a", "second"), ("b", "first")])
        self.assertEqual(errors[0].created.day, 1)

    def test_no_errors(self) -> None:
        """ Without errors an empty list is returned """
        self.assertEqual(self.database.errors(), [])


if __name__ == "__main__":
    unittest.main()
