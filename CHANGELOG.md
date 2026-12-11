# Changelog

## 2.0.0 (2026)

- Rewritten as a standalone, parameterized block with the shared streaming
  interface (`s_valid`, `s_sof`, `s_data` in; `m_valid`, `m_sof`, `m_eof` out).
- The 2023 version used nine multipliers for fixed 8-bit pixels. This version uses three, takes the kernel as parameters, and adds rounding, frame signals, border modes and a regression against a Python model.
- Added the Python model, the self-checking regression (32 configurations),
  a Verilator lint, CI, and Vivado, Quartus and Design Compiler PPA scripts.

## 1.0.0 (2023)

- First version, written for my BEng final-year project at Universiti Teknologi
  Malaysia.
