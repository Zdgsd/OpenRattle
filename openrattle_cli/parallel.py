"""Collect a small, independent group before publishing any response."""
import time
from concurrent.futures import ThreadPoolExecutor, wait

LIMIT = 4


def ordered(jobs, worker, *, timeout=5):
    keys = [key for key, _ in jobs]
    if not 2 <= len(keys) <= LIMIT or len(set(keys)) != len(keys):
        raise ValueError("Expected two to four distinct executions.")
    deadline = time.monotonic() + timeout
    results = {}
    # A timeout rejects the entire group. Drain workers before allowing any subsequent write.
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        pending = {pool.submit(worker, key, item): key for key, item in jobs}
        _, unfinished = wait(pending, timeout=timeout)
        if unfinished or time.monotonic() >= deadline:
            raise TimeoutError("Group deadline expired.")
        for future in pending:
            key, result = future.result()
            if key != pending[future] or key in results:
                raise RuntimeError("Unexpected result identity. Stopped before publishing the group.")
            results[key] = result
    return [results[key] for key in keys]
