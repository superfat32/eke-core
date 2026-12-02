"""Bounded request-local reuse for a read-only retrieval snapshot."""
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from .tokens import _text_tokens


_current = ContextVar("eke_manual_query", default=None)


class SnapshotChanged(RuntimeError):
    pass


def _stamp(path):
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


@contextmanager
def request_scope(database):
    path = Path(database)
    initial = _stamp(path)
    # This release is a standalone snapshot. A database being edited must use
    # native reads rather than memoizing mutable search results.
    def standalone():
        return all(not Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal"))

    if not standalone():
        token = _current.set(None)
        try:
            yield
        finally:
            _current.reset(token)
        return

    @lru_cache(maxsize=8)
    def pages(search, root, models, terms, hashes):
        return search(root, list(models), list(terms), source_hashes=hashes)

    cost = lru_cache(maxsize=1024)(_text_tokens)
    token = _current.set((pages, cost))
    try:
        yield
        if _stamp(path) != initial or not standalone():
            raise SnapshotChanged("Manual database changed during retrieval")
    finally:
        _current.reset(token)
        pages.cache_clear()
        cost.cache_clear()


def source_pages(search, project, identifiers, queries, source_hashes):
    state = _current.get()
    if state is None:
        return search(project, identifiers, queries, source_hashes=source_hashes)
    hashes = None if source_hashes is None else tuple(source_hashes)
    return deepcopy(state[0](search, project, tuple(identifiers), tuple(queries), hashes))


def estimate(text):
    state = _current.get()
    if state is None:
        return _text_tokens(text)
    # A double quote always contributes exactly one in the frozen estimator.
    fields = text.split('"')
    return len(fields) - 1 + sum(map(state[1], fields))
