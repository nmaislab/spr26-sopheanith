"""Level 1 (small): linear regression on 10,000 points, solved in one pass.

Same logic as last week's job-small.yaml. Time complexity: O(n), n = 10,000.
"""
import random

LEVEL = "L1"
NAME = "small_linear_regression"
COMPLEXITY = "O(n), n=10000"


def run():
    random.seed(42)
    n = 10000
    x = [random.uniform(0, 100) for _ in range(n)]
    y = [2.5 * xi + random.gauss(0, 1) for xi in x]
    x_mean = sum(x) / n
    y_mean = sum(y) / n
    num = sum((x[i] - x_mean) * (y[i] - y_mean) for i in range(n))
    den = sum((x[i] - x_mean) ** 2 for i in range(n))
    slope = num / den
    intercept = y_mean - slope * x_mean
    return {"points": n, "slope": round(slope, 4), "intercept": round(intercept, 4)}
