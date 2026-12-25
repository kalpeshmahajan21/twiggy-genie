"""Writes how long each step took to the logs. Only names and seconds, never what the user said."""
import logging
import time
from contextlib import contextmanager

log = logging.getLogger("cravegenie")


def show_in_logs():
    """Print our own lines, also the normal ones. Other libraries stay as quiet as before."""
    logging.basicConfig(format="%(message)s")  # changes nothing if the MCP library has already set up the logs
    log.setLevel(logging.INFO)


@contextmanager
def timed(step):
    """`with timed("tool view_cart"):` logs "time tool view_cart 0.05 s ok", or the kind of error."""
    start, result = time.monotonic(), "ok"
    try:
        yield
    except BaseException as error:  # also when we stop waiting
        result = type(error).__name__
        raise
    finally:
        log.info("time %s %.2f s %s", step, time.monotonic() - start, result)
