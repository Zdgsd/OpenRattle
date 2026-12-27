#!/usr/bin/env python3
"""B1 power simulation for the pre-registered analysis plan.

Reproduces the power table in benchmark/b1-preregistration.md:
  seed 42, 20 000 sims per cell, exact two-sided McNemar at alpha 0.05.
Effect parameters come from the 2026-12-23 pilot (b=8, c=3, 30 tasks):
  pi_b = 8/11, pi_d = 11/30.
"""
import random
from math import comb

NSIM = 20000


def mcnemar_exact_p(b: int, c: int) -> float:
    """Exact two-sided McNemar: 2 * P(X <= min(b,c)) under Binom(b+c, 1/2)."""
    n = b + c
    if n == 0:
        return 1.0
    lo = min(b, c)
    p_lo = sum(comb(n, k) for k in range(lo + 1)) / 2 ** n
    return min(1.0, 2 * p_lo)


def power_at(n_tasks: int, pi_b: float, pi_d: float, alpha: float = 0.05) -> float:
    """Fraction of simulated runs that reject H0: no controlled-arm advantage."""
    random.seed(42)
    hits = 0
    for _ in range(NSIM):
        n_disc = sum(1 for _ in range(n_tasks) if random.random() < pi_d)
        b = sum(1 for _ in range(n_disc) if random.random() < pi_b)
        if mcnemar_exact_p(b, n_disc - b) < alpha:
            hits += 1
    return hits / NSIM


if __name__ == "__main__":
    print(f"pilot check: b=8 c=3 -> exact p = {mcnemar_exact_p(8, 3):.4f}")
    for pi_b in (8 / 11, 0.65):
        print(f"\npower at pi_b = {pi_b:.3f}:")
        for n in (30, 50, 80, 100, 110, 150):
            print(f"  N={n:4d} -> {power_at(n, pi_b, 11 / 30):.3f}")
