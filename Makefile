# gaussian-filter-3x3: simulation, lint, demo image and PPA report.
# Needs python3 (numpy, pillow, matplotlib), iverilog/vvp and verilator.
# On Windows use: make PY=python

PY    ?= python3
BLOCK := gaussian3x3

.PHONY: all test quick lint demo ppa-report clean
all: lint test

test:            ## full self-checking regression (all sizes, paddings, stalls)
	$(PY) scripts/run_tests.py $(BLOCK)

quick:           ## a short subset of the regression
	$(PY) scripts/run_tests.py $(BLOCK) --quick

lint:
	verilator --lint-only -Wall --top-module $(BLOCK) rtl/line_buffer_3x3.v rtl/gaussian3x3_core.v rtl/gaussian3x3.v

demo:            ## run the RTL on the synthetic test card, write docs/img/demo_*.png
	$(PY) scripts/demo.py $(BLOCK)

ppa-report:      ## README table and docs/img/ppa.png from ppa/results/*.csv
	$(PY) scripts/ppa_report.py

clean:
	rm -rf build
