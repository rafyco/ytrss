from argparse import ArgumentParser, Namespace

from ytrss.commands import BaseCommand
from ytrss.core.algoritms.progress import fetch_title
from ytrss.core.helpers.logging import logger
from ytrss.core.helpers.string_utils import format_table
from ytrss.database.database import DatabaseStatus

CANNOT_GET_TITLE = "(cannot get)"
LISTED_STATES = (DatabaseStatus.PROGRESS, DatabaseStatus.ERROR, DatabaseStatus.WAIT)


class ProgressCommand(BaseCommand):
    """
    Show movies that are in progress, waiting or in error state

    The title of a movie that is not stored yet is get from its url and saved.
    """

    def __init__(self) -> None:
        BaseCommand.__init__(self, "progress")

    def arg_parser(self, parser: ArgumentParser) -> None:
        parser.add_argument("--timeout", dest="timeout", type=float, default=10.0, metavar="SECONDS",
                            help="time limit to get a title of one movie [default: 10]")

    def _title(self, identity: str, url: str, timeout: float) -> str:
        title = fetch_title(url, timeout, self.manager_service)
        if title is None:
            return CANNOT_GET_TITLE
        self.manager_service.database.set_title(identity, title)
        return title

    async def run(self, options: Namespace) -> int:
        tasks = self.manager_service.database.tasks(LISTED_STATES)
        if not tasks:
            logger.info("Nothing in progress")
            return 0
        rows = [
            [
                str(number),
                task.state.value,
                task.identity,
                task.url,
                task.title if task.title is not None else self._title(task.identity, task.url, options.timeout)
            ]
            for number, task in enumerate(tasks, start=1)
        ]
        for line in format_table(["No.", "state", "id", "url", "title"], rows):
            logger.info("%s", line)
        return 0
