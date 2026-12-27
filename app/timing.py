"""How long each step took: in the logs, and in the answer for the browser. Only names and times, never what the user said."""
import logging
import time
from contextlib import contextmanager
from contextvars import ContextVar

log = logging.getLogger("cravegenie")
current = ContextVar("steps", default=None)  # the steps of the request that we answer now


def show_in_logs():
    """Print our own lines, also the normal ones. Other libraries stay as quiet as before."""
    logging.basicConfig(format="%(message)s")  # changes nothing if the MCP library has already set up the logs
    log.setLevel(logging.INFO)


class Steps:
    """The seconds of each kind of step in one request, and how many there were: database, tools, model, reading and voice."""

    def __init__(self):
        self.start, self.seconds, self.calls = time.monotonic(), {}, {}

    def add(self, kind, seconds):
        self.seconds[kind] = self.seconds.get(kind, 0) + seconds
        self.calls[kind] = self.calls.get(kind, 0) + 1

    def milliseconds(self):
        steps = {**self.seconds, "all": time.monotonic() - self.start}
        return {**{kind: round(seconds * 1000) for kind, seconds in steps.items()}, "database_calls": self.calls.get("database", 0)}

    def header(self):
        """https://www.w3.org/TR/server-timing"""
        return ", ".join(f"{kind};dur={value}" for kind, value in self.milliseconds().items())


@contextmanager
def counted(kind):
    """Adds the time to the steps of this request."""
    start = time.monotonic()
    try:
        yield
    finally:
        steps = current.get()
        if steps:
            steps.add(kind, time.monotonic() - start)


@contextmanager
def timed(step, kind):
    """`with timed("tool view_cart", "tools"):` logs "time tool view_cart 0.05 s ok", or the kind of error."""
    start, result = time.monotonic(), "ok"
    try:
        with counted(kind):
            yield
    except BaseException as error:  # also when we stop waiting
        result = type(error).__name__
        raise
    finally:
        log.info("time %s %.2f s %s", step, time.monotonic() - start, result)


class ServerTiming:
    """Adds the header Server-Timing to every answer. A streamed answer begins before the work, so the chat sends its times at the end."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        steps = Steps()
        current.set(steps)

        async def send_with_times(message):
            if message["type"] == "http.response.start":
                message = {**message, "headers": [*message.get("headers", []), (b"server-timing", steps.header().encode())]}
            await send(message)

        await self.app(scope, receive, send_with_times)
