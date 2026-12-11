#!/usr/bin/env python3
"""Run the stream testbench of a block over a set of configurations and compare
every output against the Python golden model (img_model.py).

    python scripts/run_tests.py <block> [--quick]

<block> is one of: line_buffer_3x3 median3x3 gaussian3x3 sobel3x3 filter_pipeline
Needs iverilog and vvp on PATH. Exits non-zero on any mismatch.
"""
from __future__ import annotations

import argparse
import itertools
import pathlib
import subprocess
import sys

import numpy as np

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import img_model as M  # noqa: E402

RTL = ROOT / "rtl"
TB = ROOT / "tb"

BLOCKS = {
    "line_buffer_3x3": dict(files=["line_buffer_3x3.v"], params=[{}, {"FLUSH_GAP": 3}]),
    "median3x3": dict(files=["line_buffer_3x3.v", "median3x3_core.v", "median3x3.v"],
                      params=[{}]),
    "gaussian3x3": dict(files=["line_buffer_3x3.v", "gaussian3x3_core.v", "gaussian3x3.v"],
                        params=[{}, {"C": 1, "E": 2, "M": 4, "SHIFT": 4, "ROUND": 0}]),
    "sobel3x3": dict(files=["line_buffer_3x3.v", "sobel3x3_core.v", "sobel3x3.v"],
                     params=[{}, {"THRESH": 96}]),
    "filter_pipeline": dict(
        files=["line_buffer_3x3.v", "median3x3_core.v", "median3x3.v",
               "gaussian3x3_core.v", "gaussian3x3.v", "sobel3x3_core.v", "sobel3x3.v",
               "filter_pipeline.v"],
        # STAGES: 2 bits per stage, stage 0 lowest. 1 median, 2 gaussian, 3 sobel, 0 wire
        params=[{"NSTAGES": 3, "STAGES": 0b11_10_01},             # median -> gauss -> sobel
                {"NSTAGES": 2, "STAGES": 0b01_10},                # gauss -> median
                {"NSTAGES": 4, "STAGES": 0b11_10_10_01},          # median -> gauss x2 -> sobel
                {"NSTAGES": 3, "STAGES": 0b11_00_01, "THRESH": 64}]),  # median -> wire -> sobel(bin)
}

STAGE_FN = {1: lambda im, pad, p, dw: M.median(im, pad),
            2: lambda im, pad, p, dw: M.gaussian(im, pad, M.GAUSS_DEFAULT, 1, dw),
            3: lambda im, pad, p, dw: M.sobel(im, pad, p.get("THRESH", 0), dw),
            0: lambda im, pad, p, dw: im}


def golden(block, img, pad, p, dw):
    if block == "line_buffer_3x3":
        w = M.windows(img, pad)
        packed = np.zeros(img.shape, dtype=object)
        for k in range(9):
            packed = packed + (w[:, :, k].astype(object) << (k * dw))
        return packed
    if block == "median3x3":
        return M.median(img, pad)
    if block == "gaussian3x3":
        co = (p.get("C", 19), p.get("E", 32), p.get("M", 52), p.get("SHIFT", 8))
        return M.gaussian(img, pad, co, p.get("ROUND", 1), dw)
    if block == "sobel3x3":
        return M.sobel(img, pad, p.get("THRESH", 0), dw)
    if block == "filter_pipeline":
        out = img
        for i in range(p.get("NSTAGES", 3)):
            out = STAGE_FN[(p.get("STAGES", 0b111001) >> (2 * i)) & 3](out, pad, p, dw)
        return out
    raise KeyError(block)


def run_one(block, dw, w, h, pad, p, gap, frames, build, seed):
    rng = np.random.default_rng(seed)
    imgs = []
    for f in range(frames):
        if f % 2 == 0:
            imgs.append(rng.integers(0, 1 << dw, size=(h, w)))
        else:   # smooth gradient + noise: exercises the arithmetic differently
            yy, xx = np.mgrid[0:h, 0:w]
            base = (xx * 7 + yy * 13) % (1 << dw)
            imgs.append(np.clip(base + rng.integers(-9, 10, size=(h, w)), 0, (1 << dw) - 1))
    tag = f"{block}_dw{dw}_{w}x{h}_pad{pad}_" + "_".join(f"{k}{v}" for k, v in p.items())
    fin, fout = build / f"{tag}.in.hex", build / f"{tag}.out.hex"
    M.write_hex(fin, np.concatenate([i.ravel() for i in imgs]), dw)
    top = f"tb_{block}"
    defs = {"DW": dw, "IMG_W": w, "IMG_H": h, "PAD": pad, "FRAMES": frames,
            "GAP_PCT": gap, "SEED": seed, **p}
    cmd = ["iverilog", "-g2005", "-o", str(build / f"{tag}.vvp")]
    cmd += [f"-P{top}.{k}={v}" for k, v in defs.items()]
    cmd += [f'-P{top}.IN_FILE="{fin.as_posix()}"', f'-P{top}.OUT_FILE="{fout.as_posix()}"']
    cmd += [str(RTL / f) for f in BLOCKS[block]["files"]] + [str(TB / f"{top}.v")]
    subprocess.run(cmd, check=True)
    out = subprocess.run(["vvp", "-n", str(build / f"{tag}.vvp")],
                         capture_output=True, text=True, cwd=ROOT).stdout
    ok = "PASS" in out
    got = [int(l, 16) for l in open(fout) if l.strip()]
    exp = []
    for im in imgs:
        exp += [int(v) for v in golden(block, im, pad, p, dw).ravel()]
    bad = [i for i, (a, b) in enumerate(zip(got, exp)) if a != b]
    if len(got) != len(exp) or bad:
        ok = False
        print(f"  {len(bad)} pixel mismatches (got {len(got)} values, expected {len(exp)})")
        for i in bad[:5]:
            fr, r = divmod(i, w * h)
            print(f"   frame {fr} (x={r % w}, y={r // w}): got {got[i]:x} expected {exp[i]:x}")
    print(f"[{'PASS' if ok else 'FAIL'}] {tag} gap={gap}%")
    if not ok:
        print(out[-1500:])
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("block", choices=BLOCKS)
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    sizes = [(16, 12), (5, 4)] if a.quick else [(16, 12), (5, 4), (4, 2), (33, 9), (64, 48)]
    pads = [0, 1, 2]
    results = []
    for (w, h), pad, p in itertools.product(sizes, pads, BLOCKS[a.block]["params"]):
        results.append(run_one(a.block, 8, w, h, pad, p, gap=25, frames=3,
                               build=build, seed=w * 1000 + h * 10 + pad))
    # one run with no gaps and one with a wider pixel
    results.append(run_one(a.block, 8, 32, 8, 1, {}, gap=0, frames=2, build=build, seed=7))
    results.append(run_one(a.block, 10, 12, 6, 2, {}, gap=40, frames=2, build=build, seed=9))
    print(f"{sum(results)}/{len(results)} configurations passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
