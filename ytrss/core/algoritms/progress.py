import multiprocessing
import queue
from multiprocessing.queues import Queue
from typing import Optional

from ytrss.core.helpers.typing import Url
from ytrss.core.managers.manager_service import ManagerService, default_manager_service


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
