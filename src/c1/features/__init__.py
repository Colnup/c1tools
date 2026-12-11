"""Composable project features. Order matters: it is the build and open order."""

from .base import Context, Feature
from .code import Code
from .java import Java
from .js import JavaScript
from .notebook import Notebook
from .python import Python
from .report import Report
from .slides import Slides

# Code stacks first: the first feature that opens something wins.
FEATURES: dict[str, Feature] = {
    f.name: f
    for f in [
        Notebook(),
        Python(),
        JavaScript(),
        Java(),
        Code(),
        Report(),
        Slides(),
    ]
}

__all__ = ["FEATURES", "Context", "Feature"]
