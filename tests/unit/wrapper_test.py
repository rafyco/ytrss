"""
Tests of yt_dlp wrapper with cookie fallback.
"""

import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from ytrss.plugins.youtube_dl.wrapper import youtube_main_wrapper

WRAPPER = "ytrss.plugins.youtube_dl.wrapper.ytdlp_wrapper"


class TestCookieFallback(unittest.TestCase):
    """
    Tests of youtube_main_wrapper
    """

    def setUp(self) -> None:
        database = tempfile.TemporaryDirectory()  # pylint: disable=R1732
        self.addCleanup(database.cleanup)
        self.configuration = MagicMock()
        self.configuration.database_path = database.name
        self.configuration.args = []
        self.cookie_file = os.path.join(database.name, "cookies.txt")

    def create_cookies(self) -> None:
        """ Create cookie file in database path """
        with open(self.cookie_file, "w", encoding="utf-8") as file:
            file.write("# Netscape HTTP Cookie File\n")

    def assert_cookies(self, args: tuple[str, ...]) -> None:
        """ Arguments have --cookies with the cookie file """
        self.assertIn("--cookies", args)
        self.assertEqual(args[args.index("--cookies") + 1], self.cookie_file)

    def test_no_cookies_and_failure(self) -> None:
        """ Without cookie file there is one call without cookies """
        with patch(WRAPPER, return_value=(1, "", "ERROR")) as wrapper:
            result = youtube_main_wrapper(self.configuration, "url")

        self.assertEqual(result, (1, "", "ERROR"))
        wrapper.assert_called_once()
        self.assertNotIn("--cookies", wrapper.call_args.args)

    def test_cookies_and_success(self) -> None:
        """ A successful call with cookies is not repeated """
        self.create_cookies()
        with patch(WRAPPER, return_value=(0, "out", "")) as wrapper:
            result = youtube_main_wrapper(self.configuration, "url")

        self.assertEqual(result, (0, "out", ""))
        wrapper.assert_called_once()
        self.assert_cookies(wrapper.call_args.args)

    def test_cookies_and_failure(self) -> None:
        """ A failed call with cookies is repeated without cookies and returns the second result """
        self.create_cookies()
        with patch(WRAPPER, side_effect=[(1, "", "first"), (0, "second", "")]) as wrapper:
            result = youtube_main_wrapper(self.configuration, "url", show_output=True)

        self.assertEqual(result, (0, "second", ""))
        self.assertEqual(wrapper.call_count, 2)
        first, second = wrapper.call_args_list
        self.assert_cookies(first.args)
        self.assertNotIn("--cookies", second.args)
        self.assertEqual(first.args[-1], "url")
        self.assertEqual(second.args[-1], "url")
        self.assertEqual(second.kwargs, {"show_output": True})

    def test_download_args_in_both_calls(self) -> None:
        """ Download arguments from configuration are in both calls """
        self.create_cookies()
        self.configuration.args = ["--format", "bestaudio"]
        with patch(WRAPPER, side_effect=[(1, "", ""), (1, "", "")]) as wrapper:
            youtube_main_wrapper(self.configuration, "url", download=True)

        self.assertEqual(wrapper.call_count, 2)
        for call in wrapper.call_args_list:
            self.assertIn("--format", call.args)
            self.assertIn("bestaudio", call.args)


if __name__ == "__main__":
    unittest.main()
