"""Analytic Hierarchy Process: weights from pairwise judgements (Saaty, 1980)."""

import numpy as np

# Saaty's random consistency index, by matrix size.
RANDOM_INDEX = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32,
                8: 1.41, 9: 1.45, 10: 1.49, 11: 1.51, 12: 1.48, 13: 1.56, 14: 1.57, 15: 1.59}


def matrix_from_upper(upper):
    """Full reciprocal matrix from the upper triangle (row i holds columns i+1..n)."""
    n = len(upper) + 1
    a = np.ones((n, n))
    for i, row in enumerate(upper):
        if len(row) != n - 1 - i:
            raise ValueError(f'row {i} has {len(row)} judgements, expected {n - 1 - i}')
        for k, v in enumerate(row):
            j = i + 1 + k
            if v <= 0:
                raise ValueError('judgements must be positive')
            a[i, j], a[j, i] = v, 1.0 / v
    return a


def weights(a):
    """Principal-eigenvector weights, lambda_max, consistency index and ratio."""
    a = np.asarray(a, dtype=float)
    n = a.shape[0]
    vals, vecs = np.linalg.eig(a)
    k = int(np.argmax(vals.real))
    w = np.abs(vecs[:, k].real)
    w = w / w.sum()
    lam = float(vals[k].real)
    ci = (lam - n) / (n - 1) if n > 2 else 0.0
    ri = RANDOM_INDEX.get(n, 1.59)
    cr = ci / ri if ri else 0.0
    return w, lam, ci, cr
