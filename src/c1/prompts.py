"""Interactive prompts. With `--yes`, every prompt returns its default."""

from collections.abc import Sequence
from typing import Any

import questionary
import typer

ASSUME_YES = False


def _ask(question: questionary.Question) -> Any:  # noqa: ANN401
    answer = question.ask()
    if answer is None:  # Ctrl-C
        raise typer.Abort()
    return answer


def select(
    message: str,
    choices: Sequence[tuple[str, Any]],
    default: Any = None,  # noqa: ANN401
) -> Any:  # noqa: ANN401
    """`choices` are (label, value) pairs; `default` a value (None: first choice)."""
    if default is None:
        default = choices[0][1]
    if ASSUME_YES:
        return default
    qchoices = [questionary.Choice(label, value) for label, value in choices]
    start = next(c for c in qchoices if c.value == default)
    return _ask(questionary.select(message, qchoices, default=start))


def checkbox(message: str, choices: Sequence[tuple[str, Any, bool]]) -> list:
    """`choices` are (label, value, checked) triples."""
    if ASSUME_YES:
        return [value for _, value, checked in choices if checked]
    qchoices = [
        questionary.Choice(label, value, checked=c) for label, value, c in choices
    ]
    return _ask(questionary.checkbox(message, qchoices))


def confirm(message: str, default: bool = True) -> bool:
    if ASSUME_YES:
        return default
    return _ask(questionary.confirm(message, default=default))


def text(message: str, default: str = "") -> str:
    if ASSUME_YES:
        return default
    return _ask(questionary.text(message, default=default))
