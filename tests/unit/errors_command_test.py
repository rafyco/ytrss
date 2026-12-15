"""
Tests of errors command.
"""

import asyncio
import unittest
from argparse import Namespace
from datetime import datetime
from unittest.mock import MagicMock

from ytrss.commands.errors import ErrorsCommand
from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.database.database import StoredError


def run_command(errors: list[StoredError]) -> tuple[int, list[str]]:
    """ Run errors command with given errors in database and return its code and output """
    command = ErrorsCommand()
    command.manager_service = MagicMock()
    command.manager_service.database.errors.return_value = errors
    with unittest.TestCase().assertLogs("ytrss", level="INFO") as logs:
        code = asyncio.run(command.run(Namespace()))
    return code, [record.getMessage() for record in logs.records]


class TestErrorsCommand(unittest.TestCase):
    """
    Tests of ErrorsCommand
    """

    def test_no_errors(self) -> None:
        """ Without errors a message is printed """
        self.assertEqual(run_command([]), (0, ["No errors"]))

    def test_errors(self) -> None:
        """ Errors are printed in columns """
        code, lines = run_command([
            StoredError(DestinationId("default"), "Video unavailable", datetime(2026, 12, 1, 10, 0, 0)),
            StoredError(DestinationId("podcast"), "Private video", datetime(2026, 12, 2, 11, 30, 0)),
        ])

        self.assertEqual(code, 0)
        self.assertEqual(lines, [
            "destination  error type         since",
            "default      Video unavailable  2026-12-01 10:00:00",
            "podcast      Private video      2026-12-02 11:30:00",
        ])


if __name__ == "__main__":
    unittest.main()
