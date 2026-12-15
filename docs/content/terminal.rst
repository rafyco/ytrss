Terminal client
===============

`ytrss` is a command-line program that allows managing the process of downloading movies and generating podcasts
based on a configuration file. It also handles the removal of files that are older than the specified item limit.

The `ytrss` utility is a powerful tool designed to manage the `ytrss` package, allowing users to track, generate,
and download content based on specified sources.

Usage
-----

The basic syntax for the command is:

.. code-block:: shell

    ytrss [OPTIONS] COMMAND [ARGS]...

More information about available commands you can search using `--help` argument.

.. runblock:: console

    $ ytrss --help

Global Options
--------------

.. list-table::
    :widths: 25 75
    :header-rows: 1

    * - Option
      - Description

    * - -h, --help
      - Show the help message and exit.

    * - -c FILE, --conf FILE
      - Path to the configuration file to be used.

    * - -d, --debug-log
      - Enable verbose debug logging for troubleshooting.

Commands
--------

You must use one of the following commands to interact with the package:

help
~~~~

Print the help message and exit.

version
~~~~~~~

Show the current version of the ytrss program.

run
~~~

Scans defined sources for new movies based on the configuration file. It attempts to download new content as well as any items that failed in previous attempts.

Upon a successful download, it:
 * Generates updated podcast files (feeds) for the corresponding source.
 * Rotates files by deleting the oldest movies if the predefined limit of elements is exceeded.

daemon
~~~~~~

Executes the run command periodically at one-hour intervals.

This command blocks the output until interrupted (e.g., via Ctrl+C).

Designed for automation and is the primary entry point when running within a Docker container.

clean
~~~~~

Manually triggers the cleanup process to remove movies that are older than the specified limit.

generate
~~~~~~~~

Refreshes podcast files in the destination directories if changes have occurred, or generates them from scratch if they do not yet exist.

configuration
~~~~~~~~~~~~~

Prints the current active configuration to the console for verification.

download
~~~~~~~~

Immediately attempts to download a specific movie provided as a parameter using built-in mechanisms. The file is saved directly into the directory from which the program was invoked.

url
~~~

Adds a specific movie URL to the download queue.

The movie will be automatically processed and downloaded during the next run or daemon cycle.

By default, it is assigned to the "default" destination, which can be overridden via command arguments.

errors
~~~~~~

Shows the types of errors that are remembered now for each destination, with the date when they were seen first.
It prints ``No errors`` when there are none.

An error type is remembered when a movie of a destination fails, so a webhook is sent only once for it. All errors
of a destination are cleared after a successful download to it. Cleared errors are not archived, so the command
shows only present errors.

.. code-block:: console

    $ ytrss errors
    destination  error type                           since
    default      Video unavailable                    2026-12-01 10:00:00
    podcast      Sign in to confirm you're not a bot  2026-12-02 11:30:00

progress
~~~~~~~~

Shows the movies that are in progress, in error state, or waiting to be downloaded, in that order. Each row has
a number, the state, the id, the url and the title of the movie. A title that is not stored yet (movies added by
older versions) is got from the url and saved. It takes at most ``--timeout`` seconds (10 by default) for one
movie, and ``(cannot get)`` is shown when it is not possible. It prints ``Nothing in progress`` when the list is
empty.

.. code-block:: console

    $ ytrss progress
    No.  state     id                        url                                          title
    1    progress  ytdl:youtube:dQw4w9WgXcQ  https://www.youtube.com/watch?v=dQw4w9WgXcQ  First movie
    2    error     ytdl:youtube:abcdefghijk  https://www.youtube.com/watch?v=abcdefghijk  (cannot get)
    3    wait      ytdl:youtube:lmnopqrstuv  https://www.youtube.com/watch?v=lmnopqrstuv  Third movie

One of the following options runs an action on one movie. ``REF`` is the number of the movie from the list, or its id.

.. list-table::
    :widths: 25 75
    :header-rows: 1

    * - Option
      - Description

    * - --reload REF
      - Sets a movie in error state to wait, so it is downloaded again in the next run.

    * - --reload REF --now
      - Sets a movie in error state to wait and downloads it at once.

    * - --clear REF
      - Removes cache files of a movie that is stuck in progress state and sets it to wait. It refuses to do it
        while the movie is downloaded.

    * - --check REF
      - Checks why a movie cannot be downloaded: the movie cannot be created, it is not ready yet (premiere or
        live), or the error of the downloader.

The command exits with code ``0`` when the action is done, ``1`` when it fails (for ``--check``: a problem is
found), and ``2`` when ``REF`` is not on the list or the movie is in a wrong state for the action.

.. code-block:: console

    $ ytrss progress --check 2
    Movie ytdl:youtube:abcdefghijk cannot be downloaded: ERROR: [youtube] abcdefghijk: Video unavailable
    $ ytrss progress --reload ytdl:youtube:abcdefghijk
    Movie ytdl:youtube:abcdefghijk will be downloaded again

Examples
--------

Display Configuration:

.. code-block:: bash

    ytrss configuration


Run in Debug Mode:

.. code-block:: bash

    ytrss -d run

Using a Specific Config File:

.. code-block:: bash

    ytrss --conf ./my_config.yaml generate

Add new url to download queue

.. code-block:: bash

    ytrss url "https://yoututbe.com?watch=fdasdfas"

Show movies that are not downloaded yet, and download again the second one:

.. code-block:: bash

    ytrss progress
    ytrss progress --reload 2 --now


.. warning::
    Before using the client, ensure that the configuration is set appropriately to customize the client's behavior
    according to your preferences.
