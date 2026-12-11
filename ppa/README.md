# PPA flow

The PPA numbers in the main README come from three tools on a CMC Microsystems
VCAD Linux VM. The same RTL goes through each tool, with no edits.

| Flow | Tool | Target | Script |
|---|---|---|---|
| FPGA, AMD | Vivado, out-of-context synthesis, place and route | `xczu7ev-ffvc1156-2-e` (ZCU104) | [`vcad/vivado.tcl`](vcad/vivado.tcl) |
| FPGA, Altera | Quartus Prime Pro, synthesis, fit, timing | Agilex 3, largest installed part, fastest grade | [`vcad/quartus.tcl`](vcad/quartus.tcl) |
| ASIC | Design Compiler `compile_ultra` | ASAP7 7.5-track RVT, TT, 0.7 V, 25 °C | [`vcad/dc.tcl`](vcad/dc.tcl) |

## Inputs

- [`files.txt`](files.txt): the RTL files, one per line.
- [`configs.txt`](configs.txt): one run per line,
  `NAME TOP FPGA_CLK_NS ASIC_CLK_NS PARAMS`. The clocks are deliberately tight, so
  the tools report the real critical path (Fmax = 1 / (period − worst slack)).

## Run

On a VM with the CMC tool launchers in `/CMC/scripts`:

```bash
export ASAP7_DB_DIR=/path/to/asap7/synopsys-db/tt-rvt   # compiled ASAP7 .db files
bash ppa/vcad/run_ppa.sh                 # all tools, all configs
bash ppa/vcad/run_ppa.sh vivado          # one tool
```

Results land in `ppa/runs/<config>/<tool>/` (logs and reports, not committed) and
`ppa/results/ppa_<tool>.csv` (committed). Then, on any machine:

```bash
python scripts/ppa_report.py     # refresh the README table and docs/img/ppa.png
```

## Caveats

- Vivado and Quartus numbers are post-route. Design Compiler numbers are
  post-synthesis only, with no placement or wires, so the ASAP7 Fmax is optimistic.
- Power uses each tool's default switching activity (no simulation activity file),
  so compare power between configurations, not against other publications.
- ASAP7 is a predictive academic 7 nm library, not a foundry process.
