"""Long-only minimum-variance weights (the best out-of-sample strategy in my optimizer project)."""

import numpy as np
from scipy.optimize import minimize


def min_variance_weights(cov: np.ndarray, max_weight: float = 1.0) -> np.ndarray:
    """Lowest-risk mix of stocks: no short selling, each stock capped at max_weight."""
    n = len(cov)
    max_weight = max(max_weight, 1 / n)  # make sure weights can still add up to 100%
    result = minimize(
        lambda w: w @ cov @ w,
        x0=np.full(n, 1 / n),
        method="SLSQP",
        bounds=[(0.0, max_weight)] * n,
        constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1}],
        options={"ftol": 1e-12},
    )
    w = np.clip(result.x, 0, None)
    return w / w.sum()