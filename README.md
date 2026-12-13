# 3x3 Gaussian filter

[![ci](https://github.com/omar1405/gaussian-filter-3x3/actions/workflows/ci.yml/badge.svg)](https://github.com/omar1405/gaussian-filter-3x3/actions/workflows/ci.yml) ![Verilog-2005](https://img.shields.io/badge/Verilog-2005-blue) ![License: MIT](https://img.shields.io/badge/license-MIT-green)

A streaming 3x3 Gaussian smoothing filter in Verilog with a configurable symmetric kernel, at one pixel per clock, for any image size.

![Noisy test card and the Gaussian filter output](docs/img/demo_gaussian3x3.png)

*Left: synthetic test card. Right: output of the RTL with the default kernel, which matches the Python model bit for bit. Edges and the thin lines are softened.*

## Features

- One pixel per clock, any image size from 4 x 2 up, set by parameters.
- Three border modes: zero, replicate, and reflect-101.
- Frame signals in and out (`sof`, `eof`), and input gaps of any length.
- Plain Verilog-2005 with no vendor primitives. Tested with Icarus Verilog and lint-clean under Verilator `-Wall`.
- Self-checking regression against a Python model: 32 configurations.
- Post-route results on AMD UltraScale+ and Altera Agilex 3, and ASAP7 synthesis results.

## How it works

![Block diagram](docs/img/architecture.png)

The kernel is symmetric, so it has only three distinct weights:

```
[ C E C ]
[ E M E ]  / 2^SHIFT
[ C E C ]
```

The core first adds the four corner pixels and the four edge pixels, then
multiplies each group by its weight. That takes 3 constant multipliers instead of 9.
The three products are added, rounded to nearest (or truncated, with `ROUND = 0`),
shifted, and saturated to `2^DW - 1`. There are three pipeline stages: group sums,
products, and total.

The default weights 19, 32 and 52 over 256 are the ones from my 2023 thesis
(about sigma = 0.85). For the binomial kernel use `C = 1, E = 2, M = 4, SHIFT = 4`.

## Interface

### Parameters

| Parameter | Default | Description |
|---|---|---|
| `DW` | 8 | Pixel width in bits. |
| `IMG_W` | 256 | Image width in pixels, 4 or more. |
| `IMG_H` | 256 | Image height in pixels, 2 or more. |
| `PAD` | 1 | Border mode: 0 zero, 1 replicate, 2 reflect-101 (see [image-line-buffer](https://github.com/omar1405/image-line-buffer)). |
| `C` | 19 | Corner weight. |
| `E` | 32 | Edge weight. |
| `M` | 52 | Centre weight. |
| `SHIFT` | 8 | Divide the weighted sum by `2^SHIFT`. |
| `ROUND` | 1 | 1 rounds to nearest, 0 truncates. |

### Ports

| Port | Direction | Width | Description |
|---|---|---|---|
| `clk` | in | 1 | Clock. |
| `rst_n` | in | 1 | Asynchronous reset, active low. |
| `s_valid` | in | 1 | Input pixel is valid. Gaps of any length are allowed. |
| `s_sof` | in | 1 | With `s_valid`: this is the first pixel of a frame. |
| `s_data` | in | `DW` | Pixel, in raster order (left to right, top to bottom). |
| `m_valid` | out | 1 | Output is valid. |
| `m_sof` | out | 1 | First output of the frame, pixel (0, 0). |
| `m_eof` | out | 1 | Last output of the frame. |
| `m_data` | out | `DW` | Smoothed pixel. |

### Timing

- **Throughput:** one pixel per clock cycle.
- **Latency:** with continuous input, the output for pixel (0, 0) appears
  `IMG_W + 2 + 3` cycles after pixel (0, 0) goes in. The kernel datapath adds 3 of
  those cycles; the rest is the line buffer waiting for the row below.
- **Frame gap:** after the last pixel of a frame, the block runs `IMG_W + 1` flush
  cycles by itself to produce the last row. Leave at least `IMG_W + 1` idle input
  cycles before the next `s_sof`. The testbench checks this rule.
- **No back-pressure:** there is no ready signal. The next block must take one
  output per cycle whenever `m_valid` is high.

### Example

```verilog
gaussian3x3 #(.DW(8), .IMG_W(640), .IMG_H(480), .PAD(1)) u_gaussian3x3 (
    .clk(clk), .rst_n(rst_n),
    .s_valid(pix_valid), .s_sof(pix_sof), .s_data(pix_in),
    .m_valid(out_valid), .m_sof(out_sof), .m_eof(out_eof), .m_data(pix_out)
);
```

## Results

Post-route FPGA and post-synthesis ASIC results for the configurations in
[`ppa/configs.txt`](ppa/configs.txt), produced by the scripts in [`ppa/`](ppa/)
on the CMC Microsystems VCAD cloud. The `core_dw8` row is the kernel datapath alone; the other rows include the line buffer for the given image width.

![PPA summary](docs/img/ppa.png)

<!-- PPA-TABLE:BEGIN -->
| Config | Parameters | Vivado LUT | Vivado FF | Vivado Fmax (MHz) | Agilex 3 ALM | Agilex 3 FF | Agilex 3 Fmax (MHz) | ASAP7 area (µm²) | ASAP7 Fmax (MHz) | ASAP7 power (µW) |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| `core_dw8` | DW=8 | 48 | 37 | 368 | 106 | 77 | 252 | 69.5 | 3,335 | 649.4 |
| `w256` | DW=8, IMG_W=256, IMG_H=256, PAD=1 | 239 (67 as RAM) | 223 | 366 | 182, 1 M20K | 323 | 252 | 2,371.7 | 2,934 | 17,725.2 |
| `w640` | DW=8, IMG_W=640, IMG_H=480, PAD=1 | 191 (3 as RAM), 1 BRAM | 214 | 377 | 195, 1 M20K | 329 | 252 | 5,731.2 | 2,941 | 43,069.1 |
| `w1920` | DW=8, IMG_W=1920, IMG_H=1080, PAD=1 | 205 (3 as RAM), 1 BRAM | 220 | 374 | 215, 2 M20K | 358 | 252 | 16,625.8 | 2,518 | 127,220.2 |

- **Vivado**: Vivado 2025.2, part `xczu7ev-ffvc1156-2-e`, out-of-context, placed and routed. Fmax is the lowest of three limits: the worst logic path, 1 / (clock period − WNS); the minimum clock period of the cells used, from the pulse-width checks of the timing report; and the 775 MHz limit of the clock buffer (DS925, speed grade -2), which an out-of-context run does not contain.
- **Agilex 3**: Quartus Pro 26.1.0 Build 110, part `A3CU135BB23CE6S`, all ports except the clock as virtual pins, restricted Fmax from the timing analyzer.
- **ASAP7**: Design Compiler `compile_ultra`, ASAP7 7.5T RVT TT 0.7V 25C predictive 7 nm library. Synthesis only (no placement or wires), so the Fmax is optimistic. Power uses the tool's default switching activity, so treat it as a relative figure.
- n/a means the run is missing or failed. Raw reports stay on the VM; the CSV files are in [`ppa/results/`](ppa/results/).
<!-- PPA-TABLE:END -->

## Verification

`scripts/run_tests.py` compiles each configuration with Icarus Verilog and
streams random frames through it. The input has random gaps (25 % of cycles by
default, plus one run with no gaps and one with 40 %). The testbench writes every
output, and the script compares each value and the `sof`/`eof` flags with the
Python model in [`scripts/img_model.py`](scripts/img_model.py).

The regression covers image sizes from 4 x 2 to 64 x 48, all three border modes,
and 8-bit and 10-bit pixels, with the thesis kernel and the binomial kernel (truncating): **32 configurations, all passing**. CI
runs it on every push, together with a Verilator `-Wall` lint that has no
warnings.

```bash
make test                                    # full regression
python scripts/run_tests.py gaussian3x3 --quick   # short subset
```

## Getting started

You need Python 3.10 or later with `numpy`, `pillow` and `matplotlib`,
[Icarus Verilog](https://github.com/steveicarus/iverilog) 12, and
[Verilator](https://www.veripool.org/verilator/) 5 for the lint. The
[OSS CAD Suite](https://github.com/YosysHQ/oss-cad-suite-build) has all three tools.

```bash
git clone https://github.com/omar1405/gaussian-filter-3x3.git
cd gaussian-filter-3x3
pip install numpy pillow matplotlib
make lint test
```

On Windows, run the scripts directly, for example
`python scripts/run_tests.py gaussian3x3`.

Run the RTL on the synthetic test card and save the picture in `docs/img/`:

```bash
python scripts/demo.py gaussian3x3
```

## Repository layout

```
rtl/        synthesizable Verilog-2005
tb/         self-checking testbench (reads and writes hex files)
scripts/    Python model, regression, demo, PPA report
ppa/        Vivado, Quartus and Design Compiler scripts, parsed results
docs/img/   diagrams and pictures used in this README
```

## Related repositories

| Repository | Role |
|---|---|
| [image-line-buffer](https://github.com/omar1405/image-line-buffer) | 3x3 window generator with border padding (the shared front end) |
| [median-filter-3x3](https://github.com/omar1405/median-filter-3x3) | salt-and-pepper noise removal |
| **gaussian-filter-3x3** (this repo) | smoothing with a configurable symmetric kernel |
| [sobel-filter-3x3](https://github.com/omar1405/sobel-filter-3x3) | gradient magnitude or binary edge map |
| [image-filter-pipeline](https://github.com/omar1405/image-filter-pipeline) | any chain of the three filters |
| [stochastic-sobel-edge-detection](https://github.com/omar1405/stochastic-sobel-edge-detection) | my BEng thesis: binary vs stochastic-computing edge detection |

## History

The first version was part of my BEng final-year project at Universiti Teknologi
Malaysia (UTM) in 2023, which compared binary and stochastic-computing image
filters. The thesis code is kept as it was in
[stochastic-sobel-edge-detection](https://github.com/omar1405/stochastic-sobel-edge-detection).

In 2026 I rewrote it as a standalone block with the same streaming interface as its
siblings, so the filters can be used alone or cascaded. The 2023 version used nine multipliers for fixed 8-bit pixels. This version uses three, takes the kernel as parameters, and adds rounding, frame signals, border modes and a regression against a Python model. See
[CHANGELOG.md](CHANGELOG.md).

## License

MIT. See [LICENSE](LICENSE).

---

Omar Elsayed · [omarelsayed1.com](https://omarelsayed1.com)
