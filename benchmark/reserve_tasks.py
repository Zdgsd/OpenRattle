"""M4.1 mutations in three additional functions of the pinned M4 fixture."""
from benchmark.retrieval_tasks import Task


def report(marks, count, noun="tests"):
    return f"{marks}\n{'-' * 70}\nRan {count} {noun} in 0.001s\n\nOK\n"


RESERVE_TASKS = (
    Task("visible", "openrattle_cli/terminal.py", 39,
         "Keep newlines and printable characters unchanged. Escape other control characters, including tabs.",
         r'or ch == "\n"', r'or ch == "\t"',
         (("a\nb", "a\nb"), ("private-sentinel\t", "private-sentinel\\t"), ("abc", "abc"), ("", ""),
          ("\r\x1b", "\\r\\x1b"), ("é", "é"), (12, "12"))),
    Task("is_digest", "openrattle_cli/journal.py", 35,
         "Accept only strings of exactly 64 lowercase hexadecimal digits.",
         "[0-9a-f]{64}", "[0-9a-fA-F]{64}",
         (("A" * 64, False), ("0a" * 31 + "9F", False), ("a" * 64, True), ("0123456789abcdef" * 4, True),
          ("a" * 63, False), ("a" * 65, False), ("g" * 64, False), (None, False))),
    Task("clean_count", "openrattle_cli/runner.py", 47,
         "Reject zero-padded test counts in unittest reports. Keep the existing checks on the report and number of dots.",
         "match[2] == str(count)", "int(match[2]) == count",
         ((report("..", "02"), None), (report(".", "001", "test"), None), (report("..", "2"), 2),
          (report(".", "1", "test"), 1), (report("", "0"), 0), (report("..", "3"), None),
          (report(".", "1"), None), (report("..", "2") + "extra", None))),
)
