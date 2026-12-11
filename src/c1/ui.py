"""The single terminal console of c1, a tree of status spinners, parallel tasks.

rich allows one live display per console (two `console.status` at once raise),
so a single Live draws every running step: one spinner per line, a sub-step
indented under its parent. Steps can run in parallel threads (`parallel`); each
thread nests its spinners under the step that started it.
"""

import contextvars
import threading
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import TypeVar

from rich.console import Console, Group
from rich.live import Live
from rich.padding import Padding
from rich.spinner import Spinner

console = Console()

T = TypeVar("T")
R = TypeVar("R")


@dataclass(eq=False)
class _Step:
    spinner: Spinner
    children: list["_Step"] = field(default_factory=list)


_roots: list[_Step] = []
_lock = threading.RLock()
_current: contextvars.ContextVar[_Step | None] = contextvars.ContextVar(
    "c1_status", default=None
)
_live: Live | None = None


def _lines(steps: list[_Step], depth: int = 0) -> Iterator[Padding]:
    for step in steps:
        yield Padding(step.spinner, (0, 0, 0, 2 * depth))
        yield from _lines(step.children, depth + 1)


def _render() -> Group:
    with _lock:
        return Group(*_lines(_roots))


@contextmanager
def status(message: str) -> Iterator[None]:
    """Show a spinner while the block runs, under the step that started it."""
    global _live
    step = _Step(Spinner("dots", text=message, style="status.spinner"))
    parent = _current.get()
    with _lock:
        (parent.children if parent else _roots).append(step)
        if _live is None:
            _live = Live(
                console=console,
                get_renderable=_render,
                refresh_per_second=12.5,
                transient=True,
            )
            _live.start()
    token = _current.set(step)
    try:
        yield
    finally:
        _current.reset(token)
        with _lock:
            (parent.children if parent else _roots).remove(step)
            if not _roots and _live is not None:
                _live.stop()
                _live = None


def parallel(fn: Callable[[T], R], items: Iterable[T]) -> list[R]:
    """`[fn(i) for i in items]`, run concurrently, results in order.

    Every call finishes before the first exception (if any) is raised.
    """
    items = list(items)
    if len(items) <= 1:
        return [fn(i) for i in items]
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        # Each task gets a copy of the caller's context: its current step.
        futures = [pool.submit(contextvars.copy_context().run, fn, i) for i in items]
    for future in futures:
        if future.exception() is not None:
            raise future.exception()
    return [f.result() for f in futures]
