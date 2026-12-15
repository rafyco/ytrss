from argparse import Namespace

from ytrss.commands import BaseCommand
from ytrss.core.helpers.logging import logger
from ytrss.core.helpers.string_utils import format_table


class ErrorsCommand(BaseCommand):
    """
    Show errors that are remembered now for destinations

    An error is forgotten after a successful download to its destination, so only present errors are shown.
    """

    def __init__(self) -> None:
        BaseCommand.__init__(self, "errors")

    async def run(self, options: Namespace) -> int:
        errors = self.manager_service.database.errors()
        if not errors:
            logger.info("No errors")
            return 0
        rows = [
            [error.destination, error.error_type, error.created.strftime("%Y-%m-%d %H:%M:%S")]
            for error in errors
        ]
        for line in format_table(["destination", "error type", "since"], rows):
            logger.info("%s", line)
        return 0
