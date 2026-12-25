"""Server settings. gunicorn reads this file by itself, whatever the start command is.

Render adds --preload, so the app is imported before the worker process is forked. Threads and
database connections do not survive a fork: open them in the worker, never at import time.
"""

import logging
import os
import signal

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = 1                 # every worker is a full copy of the app, and Render gives 512 MB
worker_class = "gthread"
threads = 4
timeout = 120
graceful_timeout = 25       # Render kills the process 30 s after asking it to stop
accesslog = "-"


RENEW = int(os.environ.get("TENNISVIS_RENEW", 400))     # MB. Caches and the pools of the memory manager grow slowly with varied use


def used():
    """Memory of this process in MB."""
    with open("/proc/self/statm") as f:
        return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") >> 20


def post_request(worker, req, environ, resp):
    """Replace the worker before it gets too large. It answers what it has begun, and the next one takes over within a second."""
    from tennisvis import live
    if worker.alive and worker.nr % 25 == 0 and used() > RENEW and not live.busy.is_set():
        worker.log.info("renewing the worker at %d MB, after %d requests", used(), worker.nr)
        os.kill(os.getpid(), signal.SIGTERM)


def on_starting(server):
    """Before the port opens. At a release the host keeps the old server until this one answers, so nobody waits for the build."""
    from tennisvis import live
    logging.basicConfig(level=logging.INFO)
    live.prepare()


def post_fork(server, worker):
    # glibc keeps a memory pool per thread, up to 8 per core, and rarely gives them back. Two are enough here.
    try:
        import ctypes
        ctypes.CDLL(None).mallopt(-8, 2)        # M_ARENA_MAX
    except (OSError, AttributeError):
        pass


def post_worker_init(worker):
    from tennisvis import live
    live.start(recycle=True)
