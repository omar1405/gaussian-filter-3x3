#!/usr/bin/env python3
"""Turn ppa/results/ppa_*.csv into the README PPA table and docs/img/ppa.png.

    python scripts/ppa_report.py            # update README.md and the plot
    python scripts/ppa_report.py --check    # exit 1 if README.md is out of date

The table goes between the markers <!-- PPA-TABLE:BEGIN --> and
<!-- PPA-TABLE:END --> in README.md. The CSV files come from
ppa/vcad/parse_reports.py, run on the CMC VCAD VM (see ppa/README.md).
"""
import argparse
import csv
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "ppa" / "results"
BEGIN, END = "<!-- PPA-TABLE:BEGIN -->", "<!-- PPA-TABLE:END -->"

# Categorical slots 1-3 of the default data-viz palette (validated all-pairs).
COLORS = {"vivado": "#257de0", "quartus": "#f47230", "dc": "#00b894"}
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def load(tool):
    p = RES / f"ppa_{tool}.csv"
    if not p.exists():
        return {}
    with open(p, newline="") as f:
        return {r["config"]: r for r in csv.DictReader(f)}


def configs():
    """Config names and parameter strings, in the order of ppa/configs.txt."""
    out = []
    for line in (ROOT / "ppa" / "configs.txt").read_text().splitlines():
        parts = line.split()
        if not parts or parts[0].startswith("#"):
            continue
        params = parts[4] if len(parts) > 4 and parts[4] != "-" else ""
        out.append((parts[0], parts[1], float(parts[2]), float(parts[3]), params))
    return out


def f(x, nd=0):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "n/a"
    return f"{v:,.{nd}f}"


def table():
    viv, qua, dc = load("vivado"), load("quartus"), load("dc")
    rows = [
        "| Config | Parameters | Vivado LUT | Vivado FF | Vivado Fmax (MHz) "
        "| Agilex 3 ALM | Agilex 3 FF | Agilex 3 Fmax (MHz) "
        "| ASAP7 area (µm²) | ASAP7 Fmax (MHz) | ASAP7 power (µW) |",
        "|---|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    for name, _top, _fc, _ac, params in configs():
        v, q, d = viv.get(name, {}), qua.get(name, {}), dc.get(name, {})
        pw = ""
        if d:
            try:
                pw = f(float(d["dyn_power_uw"]) + float(d["leak_power_uw"]), 1)
            except (TypeError, ValueError, KeyError):
                pw = "n/a"
        lut = v.get("lut")
        if v and int(float(v.get("lutram") or 0)):
            lut = f"{f(lut)} ({f(v['lutram'])} as RAM)"
        else:
            lut = f(lut) if v else "n/a"
        if v and int(float(v.get("bram") or 0)):
            lut += f", {v['bram']} BRAM"
        alm = f(q.get("alm")) if q else "n/a"
        if q and int(float(q.get("ram_blocks") or 0)):
            alm += f", {q['ram_blocks']} M20K"
        rows.append(
            f"| `{name}` | {params.replace(',', ', ') or '(defaults)'} "
            f"| {lut} | {f(v.get('ff')) if v else 'n/a'} | {f(v.get('fmax_mhz')) if v else 'n/a'} "
            f"| {alm} | {f(q.get('ff')) if q else 'n/a'} "
            f"| {f(q.get('restricted_fmax_mhz') or q.get('fmax_mhz')) if q else 'n/a'} "
            f"| {f(d.get('area_um2'), 1) if d else 'n/a'} | {f(d.get('fmax_mhz')) if d else 'n/a'} | {pw or 'n/a'} |")
    any_v = next(iter(viv.values()), {})
    any_q = next(iter(qua.values()), {})
    any_d = next(iter(dc.values()), {})
    notes = [
        "",
        f"- **Vivado**: {any_v.get('tool', 'Vivado')}, part `{any_v.get('part', 'xczu7ev-ffvc1156-2-e')}`, "
        "out-of-context, placed and routed. Fmax is the lowest of three limits: the worst logic path, "
        "1 / (clock period − WNS); the minimum clock period of the cells used, from the pulse-width checks "
        "of the timing report; and the 775 MHz limit of the clock buffer (DS925, speed grade -2), which an "
        "out-of-context run does not contain.",
        f"- **Agilex 3**: {any_q.get('tool', 'Quartus Prime Pro')}, part `{any_q.get('part', 'Agilex 3')}`, "
        "all ports except the clock as virtual pins, restricted Fmax from the timing analyzer.",
        f"- **ASAP7**: Design Compiler `compile_ultra`, {any_d.get('library', 'ASAP7 7.5T RVT TT 0.7V 25C')} "
        "predictive 7 nm library. Synthesis only (no placement or wires), so the Fmax is optimistic. "
        "Power uses the tool's default switching activity, so treat it as a relative figure.",
        "- n/a means the run is missing or failed. Raw reports stay on the VM; the CSV files are in "
        "[`ppa/results/`](ppa/results/).",
    ]
    return "\n".join(rows + notes)


def plot(path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    viv, qua, dc = load("vivado"), load("quartus"), load("dc")
    names = [c[0] for c in configs() if c[0] in viv or c[0] in qua or c[0] in dc]
    if not names:
        return False
    y = list(range(len(names)))[::-1]
    fig, axes = plt.subplots(1, 3, figsize=(12, 0.45 * len(names) + 1.6), sharey=True)
    panels = [
        ("FPGA logic (Vivado LUTs)", [("vivado", "lut")], None),
        ("ASAP7 cell area (µm²)", [("dc", "area_um2")], None),
        ("Fmax (MHz)", [("vivado", "fmax_mhz"), ("quartus", "restricted_fmax_mhz"), ("dc", "fmax_mhz")],
         ["Vivado (UltraScale+)", "Quartus (Agilex 3)", "DC (ASAP7)"]),
    ]
    src = {"vivado": viv, "quartus": qua, "dc": dc}
    for ax, (title, series, labels) in zip(axes, panels):
        h = 0.7 / len(series)
        for i, (tool, col) in enumerate(series):
            vals = []
            for n in names:
                try:
                    vals.append(float(src[tool].get(n, {}).get(col) or "nan"))
                except ValueError:
                    vals.append(float("nan"))
            off = (len(series) - 1) / 2 - i
            ax.barh([yy + off * h for yy in y], vals, height=h * 0.85, color=COLORS[tool],
                    label=labels[i] if labels else None)
        ax.set_title(title, loc="left", fontsize=11, color=INK)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(colors=INK2, labelsize=9, length=0)
        if labels:
            ax.legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK2)
    axes[0].set_yticks(y)
    axes[0].set_yticklabels(names, fontsize=9, color=INK)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only check that README.md is up to date")
    a = ap.parse_args()
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if BEGIN not in text or END not in text:
        sys.exit("README.md has no PPA-TABLE markers")
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    new = f"{head}{BEGIN}\n{table()}\n{END}{tail}"
    if a.check:
        if new != text:
            sys.exit("README.md PPA table is out of date: run python scripts/ppa_report.py")
        return
    readme.write_text(new, encoding="utf-8", newline="\n")
    drew = plot(ROOT / "docs" / "img" / "ppa.png")
    print("README.md table updated" + (", docs/img/ppa.png written" if drew else ", no results to plot"))


if __name__ == "__main__":
    main()
