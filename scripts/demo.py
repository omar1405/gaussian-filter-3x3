#!/usr/bin/env python3
"""Run the RTL (Icarus Verilog) on the synthetic test card and save the result.

    python scripts/demo.py <block> [--stages 1,2,3] [--pad 1] [--size 256]

Writes docs/img/demo_<name>.png (input | hardware output) and checks that the
hardware output is bit-identical to the Python golden model.
"""
from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import img_model as M  # noqa: E402
from run_tests import BLOCKS, golden  # noqa: E402
from test_image import test_card  # noqa: E402

NAMES = {0: "wire", 1: "median", 2: "gaussian", 3: "sobel"}


def run_rtl(block, img, pad, p, build):
    h, w = img.shape
    tag = f"demo_{block}_" + "_".join(f"{k}{v}" for k, v in p.items())
    fin, fout = build / f"{tag}.in.hex", build / f"{tag}.out.hex"
    M.write_hex(fin, img, 8)
    top = f"tb_{block}"
    defs = {"DW": 8, "IMG_W": w, "IMG_H": h, "PAD": pad, "FRAMES": 1, "GAP_PCT": 0, "SEED": 1, **p}
    cmd = ["iverilog", "-g2005", "-o", str(build / f"{tag}.vvp")]
    cmd += [f"-P{top}.{k}={v}" for k, v in defs.items()]
    cmd += [f'-P{top}.IN_FILE="{fin.as_posix()}"', f'-P{top}.OUT_FILE="{fout.as_posix()}"']
    cmd += [str(ROOT / "rtl" / f) for f in BLOCKS[block]["files"]] + [str(ROOT / "tb" / f"{top}.v")]
    subprocess.run(cmd, check=True)
    log = subprocess.run(["vvp", "-n", str(build / f"{tag}.vvp")], capture_output=True, text=True).stdout
    if "PASS" not in log:
        raise SystemExit(log[-2000:])
    return M.read_hex(fout, img.shape)


def panel(images, labels, path):
    h, w = images[0].shape
    pad, top = 8, 22
    canvas = Image.new("L", (len(images) * (w + pad) + pad, h + top + pad), 255)
    d = ImageDraw.Draw(canvas)
    for i, (im, lab) in enumerate(zip(images, labels)):
        x = pad + i * (w + pad)
        canvas.paste(Image.fromarray(np.asarray(im, dtype=np.uint8)), (x, top))
        d.text((x, 5), lab, fill=0)
    canvas.save(path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("block", choices=[b for b in BLOCKS if b != "line_buffer_3x3"])
    ap.add_argument("--stages", default="1,2,3", help="filter_pipeline only: stage kinds, first stage first")
    ap.add_argument("--pad", type=int, default=1)
    ap.add_argument("--size", type=int, default=256)
    ap.add_argument("--thresh", type=int, default=0)
    a = ap.parse_args()

    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    out_dir = ROOT / "docs" / "img"
    out_dir.mkdir(parents=True, exist_ok=True)
    noisy = a.block in ("median3x3", "filter_pipeline")
    img = test_card(a.size, noise=noisy)

    p = {}
    if a.block == "sobel3x3" and a.thresh:
        p["THRESH"] = a.thresh
    if a.block == "filter_pipeline":
        kinds = [int(k) for k in a.stages.split(",")]
        p = {"NSTAGES": len(kinds), "STAGES": sum(k << (2 * i) for i, k in enumerate(kinds))}
        if a.thresh:
            p["THRESH"] = a.thresh

    hw = run_rtl(a.block, img, a.pad, p, build)
    ref = golden(a.block, img, a.pad, p, 8)
    same = np.array_equal(hw, ref)
    print(f"{a.block}: hardware output {'matches' if same else 'DIFFERS FROM'} the golden model "
          f"({img.shape[1]}x{img.shape[0]}, pad={M.PAD_NAMES[a.pad]})")

    if a.block == "filter_pipeline":
        images, labels, cur = [img], ["input (noisy)"], img
        for i, k in enumerate(kinds):
            cur = golden("filter_pipeline", cur, a.pad, {"NSTAGES": 1, "STAGES": k, **({"THRESH": a.thresh} if a.thresh else {})}, 8)
            images.append(cur)
            labels.append(f"after stage {i + 1}: {NAMES[k]}" + (" (RTL)" if i == len(kinds) - 1 else ""))
        images[-1] = hw
        name = "demo_pipeline_" + "_".join(NAMES[k] for k in kinds)
    else:
        images = [img, hw]
        labels = ["input" + (" (noisy)" if noisy else ""), f"{a.block} (RTL output)"]
        name = f"demo_{a.block}" + (f"_t{a.thresh}" if a.thresh else "")
    panel(images, labels, out_dir / f"{name}.png")
    print(f"wrote {out_dir / (name + '.png')}")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
