# Arar — Geliştiren: ZORKAS A.Ş.
"""Analysis of several pages at once in helper processes.

Threads do not help here: most of the work holds Python's interpreter lock.
Only the reading of a page runs elsewhere. Every rule that depends on earlier
pages (first page, duplicates, stops) stays with the caller, in page order.
"""
from concurrent.futures import CancelledError, ProcessPoolExecutor, wait
from concurrent.futures.process import BrokenProcessPool
import multiprocessing
import os
import sys
import threading

from .detection import analyze_page
from .models import PageResult, opens_pdf
from .offline import install_network_guard

MAX_WORKERS = 4     # more adds little speed and keeps the computer busy
MIN_PAGES = 4       # starting the helpers takes longer than reading fewer pages

_pool = None
_lock = threading.Lock()


def worker_count():
    """Helper processes on this computer; half of the logical processors stay free."""
    return max(1, min(MAX_WORKERS, (os.cpu_count() or 1)//2))


def _start_worker():
    """Set up a helper: offline, in the background, and never outliving Arar."""
    install_network_guard()
    import cv2
    cv2.setNumThreads(1)    # the pages themselves already run side by side
    try:
        if sys.platform == 'win32':
            import ctypes
            kernel = ctypes.windll.kernel32
            kernel.GetCurrentProcess.restype = ctypes.c_void_p
            kernel.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)     # below normal
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass

    def follow_parent():
        multiprocessing.parent_process().join()
        os._exit(0)
    threading.Thread(target=follow_parent, daemon=True).start()


def _read_page(page, first_page, options):
    return analyze_page(page, first_page=first_page, **options)


def _submit(*args):
    global _pool
    with _lock:
        if _pool is None:
            # Read when a helper loads NumPy; its unused threads would reserve 600 MB each.
            os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
            _pool = ProcessPoolExecutor(worker_count(), mp_context=multiprocessing.get_context('spawn'),
                                        initializer=_start_worker)
        return _pool.submit(_read_page, *args)


def shutdown():
    """End the helpers after the pages they are reading now; a later analysis starts new ones."""
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.shutdown(wait=False, cancel_futures=True)


class PageReader:
    """Analyzes ``pages`` in place, one ``read(i)`` after the other, while later pages are read ahead.

    analyze: the function used in this process. Helpers can only run the real
    ``analyze_page``, so with any other function nothing is read ahead.
    If helpers cannot be started or crash, the rest is read in this process.
    """
    def __init__(self, pages, analyze, cancel, start=0, **options):
        self.pages, self.analyze, self.cancel, self.options = pages, analyze, cancel, options
        self.start = start
        self.ahead = {}     # page number -> (future, first_page it was submitted with)
        self.parallel = analyze is analyze_page and worker_count() > 1 and len(pages)-start >= MIN_PAGES

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for future, _ in self.ahead.values():
            future.cancel()
        self.ahead.clear()

    def read(self, i):
        """Analyze pages[i]; raises what the analysis raised. Unfinished when cancelled."""
        future = None
        if self.parallel:
            if self.cancel.is_set():
                return
            try:
                self._read_ahead(i)
                if i != self.start:     # the first page is read here while the helpers start
                    future = self._future(i)
            except (RuntimeError, OSError):
                self._stop_helpers()
        if future is not None:
            while not wait([future], timeout=.1).done:
                if self.cancel.is_set():
                    return
            try:
                self.pages[i].apply_analysis(future.result())
                return
            except (BrokenProcessPool, CancelledError):
                self._stop_helpers()
        self.analyze(self.pages[i], self.cancel, first_page=opens_pdf(self.pages, i), **self.options)

    def _stop_helpers(self):
        self.parallel = False
        shutdown()

    def _request(self, i, first_page):
        page = self.pages[i]
        blank = PageResult(page.source, page.index, source_signature=page.source_signature)
        self.ahead[i] = _submit(blank, first_page, self.options), first_page

    def _read_ahead(self, i):
        for number in range(max(i, self.start+1), min(i+worker_count()+2, len(self.pages))):
            if number not in self.ahead:
                # Separators in front of it are not known yet; _future corrects a wrong guess.
                self._request(number, self.pages[number].index == 0)

    def _future(self, i):
        first_page = opens_pdf(self.pages, i)
        if self.ahead[i][1] != first_page:
            self.ahead[i][0].cancel()
            self._request(i, first_page)
        return self.ahead.pop(i)[0]
