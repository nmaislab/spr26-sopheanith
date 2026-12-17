"""Level 2 (medium): linear regression on 500,000 points with gradient descent, 20 epochs.

Same logic as last week's job-medium.yaml. Time complexity: O(n * e), n = 500,000, e = 20.
"""
import random

LEVEL = "L2"
NAME = "medium_gradient_descent"
COMPLEXITY = "O(n*e), n=500000, e=20"


def run():
    random.seed(42)
    n = 500000
    x = [random.uniform(0, 1) for _ in range(n)]
    y = [3.0 * xi + 1.0 + random.gauss(0, 0.1) for xi in x]
    w = 0.0
    b = 0.0
    lr = 0.5
    epochs = 20
    for _ in range(epochs):
        gw = 0.0
        gb = 0.0
        for i in range(n):
            err = w * x[i] + b - y[i]
            gw += err * x[i]
            gb += err
        w -= lr * 2.0 * gw / n
        b -= lr * 2.0 * gb / n
    mse = sum((w * x[i] + b - y[i]) ** 2 for i in range(n)) / n
    return {"points": n, "epochs": epochs, "weight": round(w, 4), "bias": round(b, 4), "mse": round(mse, 4)}
