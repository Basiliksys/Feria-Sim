---
name: feria-perf-balance
description: >-
  Use when optimizing Feria-Sim speed, I/O, caching, or economic/political balance
  to benchmark tick latency, save/load time, and long-horizon stability invariants.
---

# Feria Performance & Balance Profiler

Measures actual load, save, and simulation step times, and verifies long-term world balance.

## Steps

1. Run the benchmark (if `save/world.json` exists):
   ```powershell
   python .agents/skills/feria-perf-balance/scripts/bench_tick.py
   ```
2. Run balance and acceleration invariant tests:
   ```powershell
   python -m unittest discover -s tests -v
   ```
3. If `importer.py` or geometry was modified — run `python -m feria_sim init` and verify that all cities have valid provinces (`orphans == 0`), and prices and population remain finite (`allow_nan=False`).
