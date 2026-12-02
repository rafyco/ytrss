import os
import sys
from io import StringIO, TextIOBase
from typing import Union, List
import yt_dlp

from ytrss.configuration.entity.configuration_data import YtrssConfiguration
from ytrss.core.helpers.logging import logger


class _Tee(TextIOBase):
    """
    A TextIO that display elements on screen and save to String
    """
    def __init__(self, is_error: bool = False) -> None:
        self._string = StringIO()
        self._is_error = is_error

    def write(self, obj: str) -> int:
        """
        Write object to stream
        """
        if self._is_error:
            logger.error(obj)
        else:
            logger.info(obj)
        return self._string.write(obj)

    def flush(self) -> None:
        """
        Flush string io
        """
        self._string.flush()

    def getvalue(self) -> str:
        """
        Get string value.
        """
        return self._string.getvalue()


def youtube_main_wrapper(*args: str, show_output: bool = False) -> tuple[int, str, str]:
    """
    A wrapper to yt_dlp function with output values
    """
    old_stdout = sys.stdout
    old_stderr = sys.stderr

    tmp_stdout: TextIOBase
    tmp_stderr: TextIOBase

    if show_output:
        sys.stdout = tmp_stdout = _Tee()
        sys.stderr = tmp_stderr = _Tee(is_error=True)
    else:
        sys.stdout = tmp_stdout = StringIO()
        sys.stderr = tmp_stderr = StringIO()

    try:
        logger.debug("Invoke command: yt-dlp %s", " ".join(args))

        yt_dlp.main(list(args))
        status: Union[str, int] = 0
    except SystemExit as ex:
        if ex.code is None:
            status = 0
        else:
            status = ex.code  # pylint: disable=E0012,R0204

    sys.stdout.flush()
    sys.stderr.flush()

    if isinstance(status, str):
        status = 0
    sys.stdout = old_stdout
    sys.stderr = old_stderr

    return status, tmp_stdout.getvalue(), tmp_stderr.getvalue()


class YtDlsArguments:
    def __init__(self, configuration: YtrssConfiguration, use_cookies: bool = True) -> None:
        self._cookie_path = os.path.join(configuration.database_path, "cookies.txt")
        self._download_args = configuration.args
        self._use_cookies = use_cookies

    @property
    def cookie_file(self) -> str:
        return self._cookie_path

    @property
    def has_cookies(self) -> bool:
        return os.path.isfile(self._cookie_path)

    @property
    def cookies_args(self) -> List[str]:
        if self._use_cookies and self.has_cookies:
            return ["--cookies", self.cookie_file]
        return []

    @property
    def default_args(self) -> List[str]:
        return [
            *self.cookies_args,
            "--remote-components",
            "ejs:github",
        ]

    @property
    def download_args(self) -> List[str]:
        return [
            *self.default_args,
            *self._download_args,
        ]


def youtube_with_cookie_fallback(
        configuration: YtrssConfiguration,
        *args: str,
        download: bool = False,
        show_output: bool = False,
) -> tuple[int, str, str]:
    """
    Run yt_dlp without cookies, and run it again with cookies when it fails and a cookie file exists
    """
    def run(arguments: YtDlsArguments) -> tuple[int, str, str]:
        base = arguments.download_args if download else arguments.default_args
        return youtube_main_wrapper(*base, *args, show_output=show_output)

    result = run(YtDlsArguments(configuration, use_cookies=False))
    with_cookies = YtDlsArguments(configuration)
    if result[0] == 0 or not with_cookies.has_cookies:
        return result

    logger.info("yt-dlp failed without cookies, retrying with %s", with_cookies.cookie_file)
    return run(with_cookies)
