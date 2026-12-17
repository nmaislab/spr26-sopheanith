"""Level 3 (large): CNN inference on 120 random 32x32 images, pure Python.

Same logic as last week's job-large.yaml.
Time complexity: O(N * F * C * H * W * 9) per conv layer,
N = 120 images, two conv layers (1 to 8 channels, 8 to 16 channels).
"""
import random

LEVEL = "L3"
NAME = "large_cnn_inference"
COMPLEXITY = "O(N*F*C*H*W*k^2), N=120, 32x32, k=3, conv 1->8->16"


def make_filters(out_ch, in_ch):
    return [[[[random.gauss(0, 0.1) for _ in range(3)] for _ in range(3)]
             for _ in range(in_ch)] for _ in range(out_ch)]


def conv_relu(inp, filters, size):
    out_size = size - 2
    out = []
    for f in filters:
        fmap = []
        for i in range(out_size):
            row = []
            for j in range(out_size):
                s = 0.0
                for c in range(len(f)):
                    ch = inp[c]
                    k = f[c]
                    for a in range(3):
                        r = ch[i + a]
                        kr = k[a]
                        s += r[j] * kr[0] + r[j + 1] * kr[1] + r[j + 2] * kr[2]
                row.append(s if s > 0 else 0.0)
            fmap.append(row)
        out.append(fmap)
    return out


def run():
    random.seed(42)
    conv1 = make_filters(8, 1)
    conv2 = make_filters(16, 8)
    fc = [[random.gauss(0, 0.05) for _ in range(16 * 28 * 28)] for _ in range(10)]
    images = [[[[random.random() for _ in range(32)] for _ in range(32)]] for _ in range(120)]
    preds = []
    for img in images:
        a1 = conv_relu(img, conv1, 32)
        a2 = conv_relu(a1, conv2, 30)
        flat = [v for fm in a2 for row in fm for v in row]
        scores = [sum(x * w for x, w in zip(flat, fc[k])) for k in range(10)]
        preds.append(scores.index(max(scores)))
    return {"images": len(images), "predictions": len(preds)}
