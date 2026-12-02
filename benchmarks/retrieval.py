"""Compare request-local reuse on identical SQLite searches over synthetic manuals."""
import json
import platform
import sqlite3
from contextlib import closing, nullcontext
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

from eke_core.request_reuse import request_scope, source_pages
from eke_core.retrieval import PageIndex


def run():
    repeats = 60
    with TemporaryDirectory() as directory:
        database = Path(directory) / "manuals.sqlite"
        with closing(PageIndex(database)) as index:
            sources = tuple(index.put_document(f"Training unit {unit}", [
                f"Channel{channel} nominal input for unit {unit} is {10 + channel} V."
                for channel in range(20)
            ]) for unit in range(60))
            calls = 0

            def search(root, models, terms, *, source_hashes):
                nonlocal calls
                calls += 1
                return index.search(" ".join(terms), sources=source_hashes, limit=8)

            def request(queries, reuse):
                scope = request_scope(database) if reuse else nullcontext()
                with scope:
                    return [source_pages(search, directory, (), [q], sources) for q in queries]

            results = []
            for label, offsets in [("distinct", (0, 1, 2, 3)), ("repeated", (0, 1, 0, 1))]:
                durations = {False: [], True: []}
                reads = {False: 0, True: 0}
                for i in range(repeats + 4):
                    queries = [f"channel{(i + offset) % 20}" for offset in offsets]
                    outputs = {}
                    for reuse in ((False, True) if i % 2 == 0 else (True, False)):
                        before = calls
                        start = perf_counter_ns()
                        outputs[reuse] = request(queries, reuse)
                        elapsed_ms = (perf_counter_ns() - start) / 1_000_000
                        if i >= 4:
                            reads[reuse] += calls - before
                            durations[reuse].append(elapsed_ms)
                    if outputs[False] != outputs[True] or any(len(rows) != 8 for rows in outputs[False]):
                        raise RuntimeError("Search results differ or are incomplete")
                for reuse, times in durations.items():
                    results.append(dict(workload=label, reuse=reuse, requests=len(times),
                                        backend_calls=reads[reuse], median_ms=round(median(times), 2),
                                        p95_ms=round(sorted(times)[ceil(.95 * len(times)) - 1], 2)))
    return dict(python=platform.python_version(), sqlite=sqlite3.sqlite_version, results=results)


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
