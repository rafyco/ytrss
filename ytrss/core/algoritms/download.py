import os
import sys
from locks import Mutex

from ytrss.configuration.entity.destination_info import DestinationId
from ytrss.core.entity.destination import Destination
from ytrss.core.entity.movie import Movie, MovieError
from ytrss.core.entity.webhooks import (
    FailedDownloadMovieWebhook,
    MovieErrorData,
    MovieErrorWebhook,
    SuccessDownloadMovieWebhook
)
from ytrss.core.helpers.exceptions import DownloadMovieError
from ytrss.core.helpers.logging import logger
from ytrss.core.helpers.string_utils import error_type
from ytrss.core.managers.manager_service import ManagerService, default_manager_service
from ytrss.database.database import DatabaseStatus

NOT_READY_CAUSES = ("Premieres in", "This live event will begin in")
LOCK_DIR = "/tmp/ytrss"


def movie_lock_path(identity: str) -> str:
    """ Path of the lock file that is held while a movie is downloaded """
    return os.path.join(LOCK_DIR, f"movie-{identity}.lock")


def report_movie_error(error: MovieErrorData, manager_service: ManagerService) -> None:
    """ Invoke the movie-error webhook, if this type of error is new for the destination

    A movie that is not ready yet is not an error, so it is skipped.
    """
    if any(text in error.cause for text in NOT_READY_CAUSES):
        return
    cause_type = error_type(error.cause)
    if manager_service.database.register_error(DestinationId(error.destination), cause_type):
        manager_service.webhook_manager.invoke_hook(MovieErrorWebhook(error, cause_type))


async def download_movie(
        movie: Movie,
        destination: Destination,
        manager_service: ManagerService = default_manager_service()
) -> None:
    """ Download movie

    This function download movie and save in destination, but it not check any conditions.
    """
    downloaded_movie = manager_service.plugin_manager.download_movie(movie)
    manager_service.plugin_manager.modify_res_files(downloaded_movie)
    os.makedirs('/tmp/ytrss', exist_ok=True)
    with Mutex(f'/tmp/ytrss/destination.{destination.identity}.lock', timeout=5.0):
        destination.save(downloaded_movie.data_paths, manager_service.templates_manager)


async def download_task(
        movie: Movie,
        destination_id: DestinationId,
        manager_service: ManagerService = default_manager_service()
) -> bool:
    """ Download movie

    The function make a lock on movie, download it and send to destination. It also checks if file
    can be downloaded and return with False value if not.
    """
    os.makedirs(LOCK_DIR, exist_ok=True)
    try:
        with Mutex(movie_lock_path(movie.identity)):
            if not manager_service.database.is_new(movie, destination_id):
                return False
            if not movie.is_ready:
                logger.warning("Movie is not ready to download [%s] %s",
                               movie.url,
                               movie.title)
                manager_service.database.change_type(movie, DatabaseStatus.WAIT)
                return False
            destination = manager_service.destination_manager[destination_id]
            try:
                manager_service.database.change_type(movie, DatabaseStatus.PROGRESS)
                await download_movie(movie, destination)
                logger.info("Movie downloaded: [%s] %s",
                            movie.url,
                            movie.title)
                manager_service.database.change_type(movie, DatabaseStatus.DONE)
                manager_service.database.clear_errors(destination_id)
                manager_service.webhook_manager.invoke_hook(SuccessDownloadMovieWebhook(movie))
                return True
            except DownloadMovieError as ex:
                logger.error("Cannot download movie (%s): [%s] %s",
                             str(ex),
                             movie.url,
                             movie.title)
                manager_service.database.change_type(movie, DatabaseStatus.ERROR)
                manager_service.webhook_manager.invoke_hook(FailedDownloadMovieWebhook(movie, ex))
                report_movie_error(
                    MovieErrorData(destination_id, str(ex), movie.url, movie.identity, movie.title, movie.description),
                    manager_service
                )
    except Exception as ex:  # pylint: disable=W0703
        logger.error("Cannot download movie (%s): [%s] %s",
                     str(ex),
                     movie.url,
                     movie.title)
    return False


async def download_all_movies(manager_service: ManagerService = default_manager_service()) -> int:
    """ Download all movies.

    This function download all files from database and send it to destination place. All the
    movies are download as a separate async task.
    """

    def on_movie_error(identity: str, url: str, destination_id: DestinationId, error: MovieError) -> None:
        report_movie_error(MovieErrorData(destination_id, str(error), url, identity), manager_service)

    logger.info("Starting download movies:")
    try:
        outputs = []
        for movie, destination in manager_service.database.movies(on_movie_error):
            output = await download_task(movie, destination)
            outputs.append(output)
        queue_len = len(outputs)
        downloaded = len(list(filter(lambda x: x, outputs)))

    except KeyboardInterrupt:
        logger.info("Keyboard Interrupt by user.")
        sys.exit(1)
    except Exception as ex:
        logger.error("Unexpected Error: [%s] - %s", type(ex), str(ex))
        raise ex
    if queue_len == 0:
        logger.warning("Cannot find url to download")
    elif queue_len >= 0 and downloaded < queue_len:
        logger.warning("Cannot download all movies %s/%s", downloaded, queue_len)
    else:
        logger.info("Download all %s movie", downloaded)
    return downloaded
