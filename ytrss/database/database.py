from dataclasses import dataclass
from datetime import datetime
import abc

from enum import Enum

from typing import Callable, Iterable, List, Sequence, Tuple, Optional, Union

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.entity.downloaded_movie import DownloadedMovie
from ytrss.core.entity.movie import Movie, MovieError

MovieSelect = Union[Movie, DownloadedMovie, str]
MovieErrorCallback = Callable[[str, str, DestinationId, MovieError], None]


def get_movie_id(movie: MovieSelect) -> str:
    """ Get movie id. """
    if isinstance(movie, DownloadedMovie):
        return movie.identity
    if isinstance(movie, Movie):
        return movie.identity
    return movie


class DatabaseStatus(Enum):
    """
    Database status types
    """
    WAIT = "wait"
    PROGRESS = "progress"
    DONE = "done"
    ERROR = "error"
    DELETED = "deleted"


@dataclass(frozen=True)
class StoredError:
    """ An error type remembered for a destination """
    destination: DestinationId
    error_type: str
    created: datetime


@dataclass(frozen=True)
class MovieTask:
    """ A movie task stored in database """
    identity: str
    url: str
    destination: DestinationId
    title: Optional[str]
    state: DatabaseStatus
    created: datetime


class Database(metaclass=abc.ABCMeta):
    """
    Abstract database class
    """

    @abc.abstractmethod
    def is_new(self, movie: MovieSelect, destination: DestinationId) -> bool:
        """ Check if movie is ready to download. """

    @abc.abstractmethod
    def change_type(self, movie: MovieSelect, db_type: DatabaseStatus) -> None:
        """ Change type of movie task. """

    @abc.abstractmethod
    def movies(self, on_error: Optional[MovieErrorCallback] = None) -> Iterable[Tuple[Movie, DestinationId]]:
        """ Get list of movies to download.

        A row with a movie that cannot be created is skipped. The on_error callback gets its identity,
        url, destination and the error.
        """

    @abc.abstractmethod
    def queue_mp3(self, movie: Movie, destination: DestinationId) -> bool:
        """ Add movie task to queue. """

    @abc.abstractmethod
    def get_created_data(self, movie: MovieSelect) -> Optional[datetime]:
        """ Get date of movie create. """

    @abc.abstractmethod
    def register_error(self, destination: DestinationId, error_type: str) -> bool:
        """ Remember an error of destination. Return True only if it was not known yet. """

    @abc.abstractmethod
    def clear_errors(self, destination: DestinationId) -> None:
        """ Forget all errors of destination. """

    @abc.abstractmethod
    def errors(self) -> List[StoredError]:
        """ Get errors remembered now, ordered by destination and date. """

    @abc.abstractmethod
    def tasks(self, states: Sequence[DatabaseStatus]) -> List[MovieTask]:
        """ Get movie tasks in given states.

        The order is stable: progress, error, wait (other states after them), then by date of create.
        """

    @abc.abstractmethod
    def get_task(self, identity: str) -> Optional[MovieTask]:
        """ Get a movie task by its identity. """

    @abc.abstractmethod
    def set_title(self, identity: str, title: str) -> None:
        """ Save title of a movie task. """
