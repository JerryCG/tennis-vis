"""Server settings. gunicorn reads this file by itself, whatever the start command is.

Render adds --preload, so the app is imported before the worker process is forked. Threads and
database connections do not survive a fork: open them in the worker, never at import time.
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"
workers = 1                 # every worker is a full copy of the app, and Render gives 512 MB
worker_class = "gthread"
threads = 4
timeout = 120
graceful_timeout = 25       # Render kills the process 30 s after asking it to stop
accesslog = "-"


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
