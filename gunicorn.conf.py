"""Server settings. gunicorn reads this file by itself, whatever the start command is.

Render adds --preload, so the app is imported before the worker process is forked. Threads and
database connections do not survive a fork: open them in the worker, never at import time.
"""

import gc
import logging
import os
import signal

# Read when numpy and pyarrow are imported, which is later. OpenBLAS would start a thread with memory of its own for every processor of
# the host, and Arrow would keep freed memory in a pool of its own.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")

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
    """Now and then, give freed memory back to the system: the C library keeps it otherwise. And replace the worker before it gets too large.
    It answers what it has begun, and the next one takes over within a second."""
    if worker.nr % 25 == 0 and libc:
        libc.malloc_trim(0)
    if worker.alive and used() > RENEW:
        worker.log.info("renewing the worker at %d MB, after %d requests", used(), worker.nr)
        os.kill(os.getpid(), signal.SIGTERM)


try:
    import ctypes
    libc = ctypes.CDLL(None)
    libc.malloc_trim, libc.mallopt      # only glibc has them  # noqa: B018
except (OSError, AttributeError, TypeError):
    libc = None


def on_starting(server):
    """Before the port opens. At a release the host keeps the old server until this one answers, so nobody waits for the build."""
    from tennisvis import live
    logging.basicConfig(level=logging.INFO)
    live.prepare()
    gc.collect()
    gc.freeze()     # the worker's garbage collector then leaves alone what was imported here, and those pages stay shared


def pre_fork(server, worker):
    """No worker is alive here, because there is only one. If the last one ended to make room for a build, this is the moment.
    The port stays open: the system accepts new visitors, and they wait until the next worker answers them."""
    from tennisvis import live
    live.between_workers()


def post_fork(server, worker):
    # glibc keeps a memory pool per thread, up to 8 per core, and rarely gives them back. Two are enough here.
    # Once a large block was freed, it also takes the next ones of that size from its pools. A fixed limit keeps them out.
    if libc:
        libc.mallopt(-8, 2)             # M_ARENA_MAX
        libc.mallopt(-3, 256 * 1024)    # M_MMAP_THRESHOLD


def post_worker_init(worker):
    from tennisvis import live
    live.start()
