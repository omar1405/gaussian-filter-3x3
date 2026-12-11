#!/usr/bin/env python3
"""Synthetic grayscale test card (no third-party image licences involved).

    python scripts/test_image.py out.png [--size 256] [--noise]

Gradients, filled shapes, thin lines, a checkerboard and text give the filters
edges, flat areas and fine detail to work on. --noise adds Gaussian noise and
5 % salt-and-pepper impulses, which is what the median filter is for.
"""
from __future__ import annotations

import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def test_card(size: int = 256, noise: bool = False, seed: int = 2026) -> np.ndarray:
    s = size
    yy, xx = np.mgrid[0:s, 0:s]
    img = (40 + 120 * xx / s + 40 * yy / s).astype(np.float64)       # diagonal ramp
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    u = s / 256.0
    d.ellipse([20 * u, 20 * u, 110 * u, 110 * u], fill=230)
    d.ellipse([45 * u, 45 * u, 85 * u, 85 * u], fill=30)
    d.rectangle([140 * u, 24 * u, 236 * u, 96 * u], fill=20)
    d.rectangle([156 * u, 40 * u, 220 * u, 80 * u], fill=200)
    star = []
    for k in range(10):
        r = (46 if k % 2 == 0 else 18) * u
        a = np.pi / 2 + k * np.pi / 5
        star.append((70 * u + r * np.cos(a), 186 * u - r * np.sin(a)))
    d.polygon(star, fill=245)
    for k in range(6):                                                # thin lines
        d.line([140 * u, (130 + 8 * k) * u, 236 * u, (122 + 14 * k) * u], fill=255 - 30 * k, width=1)
    cb = 8 * u                                                         # checkerboard
    for i in range(6):
        for j in range(6):
            if (i + j) % 2 == 0:
                d.rectangle([140 * u + i * cb, 200 * u + j * cb * 0.75,
                             140 * u + (i + 1) * cb - 1, 200 * u + (j + 1) * cb * 0.75 - 1], fill=250)
    try:
        font = ImageFont.load_default(size=int(18 * u))
    except TypeError:
        font = ImageFont.load_default()
    d.text((196 * u, 200 * u), "3x3", fill=10, font=font)
    out = np.asarray(im, dtype=np.int64)
    if noise:
        rng = np.random.default_rng(seed)
        out = out + rng.normal(0, 8, out.shape)
        m = rng.random(out.shape)
        out[m < 0.025] = 0
        out[m > 0.975] = 255
    return np.clip(np.rint(out), 0, 255).astype(np.int64)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--noise", action="store_true")
    a = ap.parse_args()
    Image.fromarray(test_card(a.size, a.noise).astype(np.uint8)).save(a.out)
