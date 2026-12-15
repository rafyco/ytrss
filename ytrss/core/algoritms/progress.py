import glob
import multiprocessing
import os
import queue
from multiprocessing.queues import Queue
from typing import Optional

from locks import Mutex

from ytrss.core.algoritms.download import LOCK_DIR, movie_lock_path
from ytrss.core.helpers.typing import Url
from ytrss.core.managers.manager_service import ManagerService, default_manager_service
from ytrss.database.database import DatabaseStatus


class MovieLockedError(Exception):
    """ The movie is downloaded now by another process """


def _title_worker(url: str, output: "Queue[Optional[str]]", manager_service: ManagerService) -> None:
    try:
        title: Optional[str] = manager_service.plugin_manager.create_movie(Url(url)).title
    except Exception:  # pylint: disable=W0703
        title = None
    output.put(title or None)


def fetch_title(
        url: str,
        timeout: float,
        manager_service: ManagerService = default_manager_service()
) -> Optional[str]:
    """ Get title of a movie from its url

    The movie is created in a child process, because yt_dlp changes global sys.stdout and sys.stderr,
    and it cannot be stopped in a thread. The process is stopped after timeout seconds. It returns None
    when the title cannot be get in that time, or the movie cannot be created.
    """
    context = multiprocessing.get_context("fork")
    output: "Queue[Optional[str]]" = context.Queue()
    process = context.Process(target=_title_worker, args=(url, output, manager_service), daemon=True)
    process.start()
    try:
        return output.get(timeout=timeout)
    except queue.Empty:
        return None
    finally:
        if process.is_alive():
            process.terminate()
        process.join()
        output.close()


def clear_movie(identity: str, manager_service: ManagerService = default_manager_service()) -> int:
    """ Clear a movie that is stuck in progress state

    It removes files of the movie from the download cache and sets its state to wait. It returns the number
    of removed files. It raises MovieLockedError when the movie is downloaded now.
    """
    os.makedirs(LOCK_DIR, exist_ok=True)
    mutex = Mutex(movie_lock_path(identity), timeout=0)
    try:
        mutex.lock()
    except OSError as ex:
        raise MovieLockedError(f"Movie {identity} is downloaded now") from ex
    try:
        cache_path = str(manager_service.configuration.cache_path)
        files = [
            path for path in glob.glob(os.path.join(glob.escape(cache_path), glob.escape(identity)) + ".*")
            if os.path.isfile(path)
        ]
        for path in files:
            os.remove(path)
        manager_service.database.change_type(identity, DatabaseStatus.WAIT)
    finally:
        # It removes the lock file too
        mutex.release()
    return len(files)
