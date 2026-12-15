from argparse import ArgumentParser, Namespace
from typing import List, Optional, Sequence

from ytrss.commands import BaseCommand
from ytrss.core.algoritms.download import download_task
from ytrss.core.algoritms.progress import MovieLockedError, clear_movie, fetch_title
from ytrss.core.entity.movie import MovieError
from ytrss.core.helpers.logging import logger
from ytrss.core.helpers.string_utils import format_table
from ytrss.core.helpers.typing import Url
from ytrss.database.database import DatabaseStatus, MovieTask

CANNOT_GET_TITLE = "(cannot get)"
LISTED_STATES = (DatabaseStatus.PROGRESS, DatabaseStatus.ERROR, DatabaseStatus.WAIT)

EXIT_OK = 0
EXIT_FAILED = 1
EXIT_BAD_REF = 2


class ProgressCommand(BaseCommand):
    """
    Show movies that are in progress, waiting or in error state

    The title of a movie that is not stored yet is get from its url and saved. A movie can be pointed by
    its number from the list or by its id, to reload it, clear it or check why it cannot be downloaded.
    """

    def __init__(self) -> None:
        BaseCommand.__init__(self, "progress")
        self._parser: Optional[ArgumentParser] = None

    def arg_parser(self, parser: ArgumentParser) -> None:
        self._parser = parser
        parser.add_argument("--timeout", dest="timeout", type=float, default=10.0, metavar="SECONDS",
                            help="time limit to get a title of one movie [default: 10]")
        actions = parser.add_mutually_exclusive_group()
        actions.add_argument("--reload", dest="reload", metavar="REF", default=None,
                             help="set a movie in error state to wait for the next download")
        actions.add_argument("--clear", dest="clear", metavar="REF", default=None,
                             help="clear cache of a movie stuck in progress state and set it to wait")
        actions.add_argument("--check", dest="check", metavar="REF", default=None,
                             help="check why a movie cannot be downloaded")
        parser.add_argument("--now", dest="now", action="store_true", default=False,
                            help="with --reload, download the movie at once")

    def _title(self, identity: str, url: str, timeout: float) -> str:
        title = fetch_title(url, timeout, self.manager_service)
        if title is None:
            return CANNOT_GET_TITLE
        self.manager_service.database.set_title(identity, title)
        return title

    def _find(self, tasks: Sequence[MovieTask], ref: str) -> Optional[MovieTask]:
        if ref.isdigit():
            number = int(ref)
            return tasks[number - 1] if 1 <= number <= len(tasks) else None
        task = self.manager_service.database.get_task(ref)
        return task if task is not None and task.state in LISTED_STATES else None

    async def _reload(self, task: MovieTask, now: bool) -> int:
        if task.state != DatabaseStatus.ERROR:
            logger.error("Movie %s is not in error state (%s)", task.identity, task.state.value)
            return EXIT_BAD_REF
        self.manager_service.database.change_type(task.identity, DatabaseStatus.WAIT)
        if not now:
            logger.info("Movie %s will be downloaded again", task.identity)
            return EXIT_OK
        try:
            movie = self.manager_service.plugin_manager.create_movie(Url(task.url))
        except MovieError as ex:
            logger.error("Movie %s cannot be created: %s", task.identity, ex)
            return EXIT_FAILED
        if await download_task(movie, task.destination, self.manager_service):
            logger.info("Movie %s downloaded", task.identity)
            return EXIT_OK
        logger.error("Movie %s not downloaded", task.identity)
        return EXIT_FAILED

    def _clear(self, task: MovieTask) -> int:
        if task.state != DatabaseStatus.PROGRESS:
            logger.error("Movie %s is not in progress state (%s)", task.identity, task.state.value)
            return EXIT_BAD_REF
        try:
            removed = clear_movie(task.identity, self.manager_service)
        except MovieLockedError:
            logger.error("Movie %s cannot be cleared, download is running", task.identity)
            return EXIT_FAILED
        logger.info("Movie %s cleared, %d cache file(s) removed", task.identity, removed)
        return EXIT_OK

    def _check(self, task: MovieTask) -> int:
        try:
            movie = self.manager_service.plugin_manager.create_movie(Url(task.url))
        except MovieError as ex:
            logger.error("Movie %s cannot be created: %s", task.identity, ex)
            return EXIT_FAILED
        if not movie.is_ready:
            logger.error("Movie %s not ready (premiere/live)", task.identity)
            return EXIT_FAILED
        problem = self.manager_service.plugin_manager.check_movie(movie)
        if problem is not None:
            logger.error("Movie %s cannot be downloaded: %s", task.identity, problem)
            return EXIT_FAILED
        logger.info("Movie %s: OK, no error found", task.identity)
        return EXIT_OK

    async def _action(self, tasks: Sequence[MovieTask], options: Namespace) -> int:
        ref: str = options.reload or options.clear or options.check
        task = self._find(tasks, ref)
        if task is None:
            logger.error("Movie %s not found in the list", ref)
            return EXIT_BAD_REF
        if options.reload is not None:
            return await self._reload(task, options.now)
        if options.clear is not None:
            return self._clear(task)
        return self._check(task)

    def _print(self, tasks: Sequence[MovieTask], timeout: float) -> None:
        rows: List[List[str]] = [
            [
                str(number),
                task.state.value,
                task.identity,
                task.url,
                task.title if task.title is not None else self._title(task.identity, task.url, timeout)
            ]
            for number, task in enumerate(tasks, start=1)
        ]
        for line in format_table(["No.", "state", "id", "url", "title"], rows):
            logger.info("%s", line)

    async def run(self, options: Namespace) -> int:
        if options.now and options.reload is None:
            if self._parser is not None:
                self._parser.error("--now can be used only with --reload")
            return EXIT_BAD_REF

        tasks = self.manager_service.database.tasks(LISTED_STATES)
        if options.reload is not None or options.clear is not None or options.check is not None:
            return await self._action(tasks, options)
        if not tasks:
            logger.info("Nothing in progress")
            return EXIT_OK
        self._print(tasks, options.timeout)
        return EXIT_OK
