import threading
import time

import pytest

from c1 import ui
from c1.errors import C1Error


def tree() -> list[tuple[int, str]]:
    """(depth, text) of every running step, in display order."""

    def walk(steps: list, depth: int) -> list[tuple[int, str]]:
        out = []
        for step in steps:
            out.append((depth, str(step.spinner.text)))
            out += walk(step.children, depth + 1)
        return out

    return walk(ui._roots, 0)


def test_nested_status() -> None:
    with ui.status("Building notebook..."):
        with ui.status("Exporting nb.py to pdf..."):
            assert tree() == [
                (0, "Building notebook..."),
                (1, "Exporting nb.py to pdf..."),
            ]
        assert tree() == [(0, "Building notebook...")]
    assert ui._roots == [] and ui._live is None


def test_parallel_steps_nest_under_their_parent() -> None:
    barrier = threading.Barrier(2)
    seen = []

    def build(name: str) -> str:
        with ui.status(f"Building {name}..."):
            barrier.wait(timeout=5)  # both steps are running now
            seen.append(tree())
            barrier.wait(timeout=5)
        return name

    with ui.status("Submit..."):
        assert ui.parallel(build, ["report", "slides"]) == ["report", "slides"]
    assert sorted(seen[0]) == [
        (0, "Submit..."),
        (1, "Building report..."),
        (1, "Building slides..."),
    ]
    assert ui._roots == [] and ui._live is None


def test_parallel_runs_concurrently_and_raises_after_all_finish() -> None:
    done = []

    def task(i: int) -> int:
        time.sleep(0.2)
        done.append(i)
        if i == 1:
            raise C1Error("boom")
        return i

    start = time.monotonic()
    with pytest.raises(C1Error, match="boom"):
        ui.parallel(task, [0, 1, 2])
    assert time.monotonic() - start < 0.5
    assert sorted(done) == [0, 1, 2]
