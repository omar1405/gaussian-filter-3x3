#!/usr/bin/env python3
"""Bit-accurate golden models for the 3x3 streaming image blocks.

  line_buffer_3x3  -> windows(img, pad)
  median3x3        -> median(img, pad)
  gaussian3x3      -> gaussian(img, pad, k=(corner, edge, centre), shift, rnd)
  sobel3x3         -> sobel(img, pad, threshold)

Images are numpy uint arrays of shape (H, W). PAD: 0 zero, 1 replicate,
2 reflect-101 (OpenCV BORDER_REFLECT_101).
"""
from __future__ import annotations

import numpy as np

PAD_NAMES = {0: "zero", 1: "replicate", 2: "reflect"}
_NP_PAD = {0: dict(mode="constant", constant_values=0),
           1: dict(mode="edge"),
           2: dict(mode="reflect")}           # numpy 'reflect' == reflect-101


def windows(img: np.ndarray, pad: int) -> np.ndarray:
    """Return (H, W, 9) windows, row-major w0..w8, centred on every pixel."""
    p = np.pad(img.astype(np.int64), 1, **_NP_PAD[pad])
    h, w = img.shape
    out = np.empty((h, w, 9), dtype=np.int64)
    k = 0
    for dy in range(3):
        for dx in range(3):
            out[:, :, k] = p[dy:dy + h, dx:dx + w]
            k += 1
    return out


def median(img, pad=1):
    return np.median(windows(img, pad), axis=2).astype(np.int64)


GAUSS_DEFAULT = (19, 32, 52, 8)   # corner, edge, centre, shift (sum = 256)
GAUSS_BINOMIAL = (1, 2, 4, 4)     # [1 2 1; 2 4 2; 1 2 1] / 16


def gaussian(img, pad=1, coeffs=GAUSS_DEFAULT, rnd=1, dw=8):
    c, e, m, sh = coeffs
    k = np.array([c, e, c, e, m, e, c, e, c], dtype=np.int64)
    acc = (windows(img, pad) * k).sum(axis=2)
    if rnd:
        acc = acc + (1 << (sh - 1))
    return np.minimum(acc >> sh, (1 << dw) - 1)


SOBEL_GX = np.array([-1, 0, 1, -2, 0, 2, -1, 0, 1], dtype=np.int64)
SOBEL_GY = np.array([-1, -2, -1, 0, 0, 0, 1, 2, 1], dtype=np.int64)


def sobel(img, pad=1, threshold=0, dw=8):
    w = windows(img, pad)
    gx = (w * SOBEL_GX).sum(axis=2)
    gy = (w * SOBEL_GY).sum(axis=2)
    mag = np.minimum(np.abs(gx) + np.abs(gy), (1 << dw) - 1)
    if threshold:
        return np.where(mag >= threshold, (1 << dw) - 1, 0)
    return mag


# ----------------------------------------------------------------- file I/O
def write_hex(path, img, dw=8):
    digits = (dw + 3) // 4
    with open(path, "w") as f:
        for v in np.asarray(img).ravel():
            f.write(f"{int(v):0{digits}x}\n")


def read_hex(path, shape):
    vals = [int(l, 16) for l in open(path) if l.strip() and not l.startswith("//")]
    return np.array(vals, dtype=np.int64).reshape(shape)


def load_gray(path, size=None):
    from PIL import Image
    im = Image.open(path).convert("L")
    if size:
        im = im.resize(size)
    return np.asarray(im, dtype=np.int64)


def save_gray(path, img):
    from PIL import Image
    Image.fromarray(np.asarray(img, dtype=np.uint8)).save(path)
