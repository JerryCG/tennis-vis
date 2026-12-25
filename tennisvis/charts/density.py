"""Smooth density curves with NumPy alone (replaces plotly.figure_factory, removed in Plotly 7)."""

import numpy as np


def kde(values, points=160, low=None, high=None):
    """Gaussian density with Scott's bandwidth, over the data or from `low` to `high`. Returns (x, density), or None if there is no spread."""
    v = np.asarray(values, float)
    v = v[np.isfinite(v)]
    if v.size < 2 or np.ptp(v) == 0:
        return None
    x = np.linspace(v.min() if low is None else low, v.max() if high is None else high, points)
    h = v.std(ddof=1) * v.size ** (-1 / 5)
    return x, np.exp(-0.5 * ((x[:, None] - v[None, :]) / h) ** 2).sum(1) / (v.size * h * np.sqrt(2 * np.pi))


def above(values, x):
    """For each point of x, the percentage of values that are higher."""
    v = np.sort(np.asarray(values, float))
    return 100 * (1 - np.searchsorted(v, x, side="right") / max(1, v.size))
