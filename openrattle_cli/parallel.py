"""Collect a small, independent group before publishing any response."""
import time
from concurrent.futures import ThreadPoolExecutor, wait

from .provider import arguments
from .workspace import Refused, parts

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


def independent_paths(policy, calls, verdicts):
    if not 2 <= len(calls) <= LIMIT or any(c["function"]["name"] != "read" for c in calls):
        return []
    if verdicts != ["run"] * len(calls):
        return []
    try:
        # The original read schema excludes pages. All other batches stay serial.
        paths = [arguments(c["function"])["path"] for c in calls]
        for path in paths:
            parts(path)
    except (ValueError, RecursionError, Refused):
        return []
    unique = len(set(paths)) == len(paths)
    return paths if policy.may_group(len(paths), unique, True) else []


def read_group(work, paths, attempts):
    jobs = []
    for path, attempt in zip(paths, attempts, strict=True):
        work.seen.pop(path, None)
        attempt["events"] = ["refused"]
        jobs.append((attempt["id"], path))

    def read(identity, path):
        return identity, (path, work.load(path))

    try:
        results = ordered(jobs, read)
        complete = len(results) == len(paths) and all(file is not None for _, file in results)
        matched = paths == [path for path, _ in results]
        current = complete and matched and all(work.load(path) == file for path, file in results)
    except (Refused, OSError):
        return None
    if work.policy.may_publish(complete, matched, current):
        return [work.remember(path, file) for path, file in results]
    return None
