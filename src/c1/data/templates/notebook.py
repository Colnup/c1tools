import marimo

app = marimo.App(width="medium")

with app.setup:
    # c1: essentials. Unused ones are removed from the submitted copy.
    import marimo as mo
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import seaborn as sns
    import sklearn
    from wigglystuff import LiveEdit, TangleLatex


@app.cell
def _():
    mo.md(r"""
    # $title
    """)
    return


if __name__ == "__main__":
    app.run()
