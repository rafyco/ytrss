import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from sqlite3 import Connection
from typing import Iterable, Iterator, Tuple, Optional

from ytrss.configuration.entity.configuration_data import YtrssConfiguration

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.entity.movie import Movie, MovieError
from ytrss.core.helpers.logging import logger
from ytrss.core.managers.plugin_manager import PluginManager

from ytrss.database.database import Database, DatabaseStatus, MovieErrorCallback, MovieSelect, get_movie_id


class SqliteDatabase(Database):
    """
    Database implementation in sqlite3
    """

    @contextmanager
    def _database_handler(self) -> Iterator[Connection]:
        conn = sqlite3.connect(self._db_file)
        try:
            yield conn
        finally:
            # Closing also rolls back a transaction left by a failed statement, which would lock the database
            conn.close()

    def __init__(self, configuration: YtrssConfiguration, plugin_manager: PluginManager):
        self._plugin_manager = plugin_manager
        self._db_file = os.path.join(configuration.database_path, "ytrss.db")
        with self._database_handler() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS movies_tasks (
                    identity TEXT NOT NULL UNIQUE,
                    url TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    try INT DEFAULT 0,
                    state CHAR(10) DEFAULT "wait",
                    comment TEXT,
                    title TEXT
                )
            ''')
            columns = [row[1] for row in conn.execute('PRAGMA table_info(movies_tasks)').fetchall()]
            if "title" not in columns:
                conn.execute('ALTER TABLE movies_tasks ADD COLUMN title TEXT')
            conn.execute('''
                CREATE TABLE IF NOT EXISTS movie_errors (
                    destination TEXT NOT NULL,
                    error_type TEXT NOT NULL,
                    created TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(destination, error_type)
                )
            ''')
            conn.commit()

    def change_type(self, movie: MovieSelect, db_type: DatabaseStatus) -> None:
        with self._database_handler() as conn:
            conn.execute(f'''
                UPDATE movies_tasks
                set state = "{db_type.value}"
                where identity = "{get_movie_id(movie)}"
            ''')
            conn.commit()

    def is_new(self, movie: MovieSelect, destination: DestinationId) -> bool:
        with self._database_handler() as conn:
            cursor = conn.execute(f'''
                SELECT identity
                FROM movies_tasks
                WHERE identity = "{get_movie_id(movie)}" and state IN ("wait", "error", "progress")
            ''')
            rows = cursor.fetchall()
        return len(rows) > 0

    def movies(self, on_error: Optional[MovieErrorCallback] = None) -> Iterable[Tuple[Movie, DestinationId]]:
        with self._database_handler() as conn:
            cursor = conn.execute('''
                SELECT identity, url, destination
                FROM movies_tasks
                WHERE state IN ("wait", "error", "progress")
            ''')
            rows = cursor.fetchall()

        for row in rows:
            try:
                movie = self._plugin_manager.create_movie(row[1])
            except MovieError as ex:
                logger.error("Not valid url or movie not exists: %s", row[1])
                if on_error is not None:
                    on_error(row[0], row[1], DestinationId(row[2]), ex)
                continue
            destination = DestinationId(row[2])
            if self.is_new(movie, destination):
                yield movie, destination

    def queue_mp3(self, movie: Movie, destination: DestinationId) -> bool:
        """
        Add address to download.
        """
        try:
            with self._database_handler() as conn:
                conn.execute(
                    'INSERT INTO movies_tasks (identity, url, destination, title) VALUES (?, ?, ?, ?)',
                    (movie.identity, movie.url, destination, movie.title)
                )
                conn.commit()
        except sqlite3.IntegrityError:
            return False
        return True

    def get_created_data(self, movie: MovieSelect) -> Optional[datetime]:
        with self._database_handler() as conn:
            cursor = conn.execute(f'''
                SELECT created
                FROM movies_tasks
                WHERE identity = "{get_movie_id(movie)}"
            ''')
            rows = cursor.fetchall()
            if len(rows) < 1:
                return None
            return datetime.fromisoformat(rows[0][0])

    def register_error(self, destination: DestinationId, error_type: str) -> bool:
        with self._database_handler() as conn:
            cursor = conn.execute(
                'INSERT OR IGNORE INTO movie_errors (destination, error_type) VALUES (?, ?)',
                (destination, error_type)
            )
            conn.commit()
            return cursor.rowcount > 0

    def clear_errors(self, destination: DestinationId) -> None:
        with self._database_handler() as conn:
            conn.execute('DELETE FROM movie_errors WHERE destination = ?', (destination,))
            conn.commit()
