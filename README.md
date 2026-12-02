<p align="center">
  <img src="assets/banner.svg" alt="Feria-Sim Banner" width="100%" />
</p>

<p align="center">
  <strong><a href="https://basiliksys.github.io/Feria-Sim/">Live Interactive Showcase</a> · <a href="README.md">🇬🇧 English</a> · <a href="README.uk.md">🇺🇦 Українська</a></strong>
</p>

<p align="center">
  <a href="https://github.com/Basiliksys/Feria-Sim/actions/workflows/tests.yml"><img src="https://img.shields.io/github/actions/workflow/status/Basiliksys/Feria-Sim/tests.yml?branch=main&style=for-the-badge&logo=githubactions&logoColor=white&label=CI" alt="CI Status" /></a>
  <img src="https://img.shields.io/badge/Python-3.12%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-4fb3a2?style=for-the-badge" alt="Platform" />
  <img src="https://img.shields.io/badge/Core-Stdlib--first%20%C2%B7%20Optional%20CV%2FGeo-c59b57?style=for-the-badge" alt="Stdlib-first" />
  <img src="https://img.shields.io/badge/Tests-44%20passing-68a37b?style=for-the-badge" alt="44 passing" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue?style=for-the-badge" alt="GPL-3.0 License" /></a>
</p>

**Feria-Sim** is a living geopolitical, economic, and tabletop RPG (**D&D 5e**) world simulator. Import maps from **[Azgaar Fantasy Map Generator](https://azgaar.github.io/Fantasy-Map-Generator/)** (`.map`, `.map.gz`, `.json`), generate custom worlds from scratch, or convert a **screenshot of any political map** into a calibrated interactive world — complete with a single-file Web Atlas, CLI, non-destructive GM edits, two-way **Obsidian** vault sync/NLP import, and **Foundry VTT** export.

Runs on **Python 3.12+** using only the standard library for the core engine, with optional accelerators and vision/geo packages (`pip install -e ".[all]"`).

---

## Key Features

1. **Dynamic 71-Good Economic Engine** ([`feria_sim/engine.py`](feria_sim/engine.py), [`feria_sim/worldgen.py`](feria_sim/worldgen.py), [`feria_sim/geography.py`](feria_sim/geography.py), [`feria_sim/routes.py`](feria_sim/routes.py))
   - **71 standard goods + 12 regional specialties** (`data/special_goods.json`), dynamic price-driven recipe selection, biome/latitude production, seasonal modifiers, elastic demand, and capital-constrained inter-market trade.
   - **4-tier road evolution** (`prospective → trail → road → highway`) with degradation/repair, caravans, smuggling, migration flows, and 7 city building types (`BUILDINGS_CATALOG`).

2. **Geopolitics, Diplomacy & 36 Event Types** ([`feria_sim/politics.py`](feria_sim/politics.py), [`feria_sim/events.py`](feria_sim/events.py))
   - State budgets, poll/sales taxes, armies, mercenaries, dynasties & heirs, diplomatic pacts (`alliance`, `trade_pact`, `embargo`), disloyal governor factions, sieges, province-by-province annexation, custom peace treaty builder, epidemics, and 36 interactive GM event types.

3. **Map Builder Studio & «Screenshot → World»** ([`feria_sim/map_builder.py`](feria_sim/map_builder.py), [`feria_sim/image_mapper.py`](feria_sim/image_mapper.py))
   - Create procedural worlds or blank canvases, draw continents, lakes, and rivers directly on the Canvas, and manage states, cities, provinces, routes, markers, and custom goods via CRUD/JSON.
   - **100% local Screenshot-to-World pipeline**: paste (`Ctrl+V`) or upload a political map screenshot (Azgaar, Inkarnate, Wonderdraft, Fantasy Map Simulator) — OpenCV/PIL segments ocean, land, lakes, rivers, and colored countries while local **Tesseract OCR** (`ukr+eng` auto-configured into `save/tessdata/` without admin rights) reads state/city labels into a reviewable draft, preserving the original screenshot as a toggleable underlay.

4. **D&D 5e Game Master Table & Non-Destructive GM Edits** ([`feria_sim/dnd_tools.py`](feria_sim/dnd_tools.py), [`feria_sim/gm.py`](feria_sim/gm.py))
   - Live retail prices (`pp / gp / sp / cp` in Ukrainian coin notation) driven by market scarcity, war, taxes, and Black Rust, with finite stock purchases.
   - Travel route & hazard calculator (`foot`, `wagon`, `horse`, `ship`), dynamic quest board, NPC generator, party tracker with assets & scene generator, plus reversible **GM Edits** (`world["gm_edits"]`) for map pins, demand boosts, price overrides, and road conditions.

5. **Obsidian NLP Import/Sync & Foundry VTT Export** ([`feria_sim/report.py`](feria_sim/report.py))
   - Two-way sync with an Obsidian vault preserving `## Нотатки Майстра` sections without touching unrelated `.md` notes.
   - **Local NLP parser** for both structured and unstructured Obsidian notes/vaults (dash key-values, folder-hierarchy inference, multi-state subsections, aristocrat tables, prose triggers, scratchpad-noise filtering) with an interactive per-item verification table that feeds imported NPCs and quest hooks straight into the D&D table.
   - One-click export of Actors, Item Piles shops, and Journals for **Foundry VTT**.

6. **Interactive Web Atlas, 10-Step World Guide & 1-Click Setup** ([`feria_sim/web.py`](feria_sim/web.py), [`feria_sim/ui.html`](feria_sim/ui.html), [`setup_feria.bat`](setup_feria.bat), [`start_feria.bat`](start_feria.bat))
   - Zero-framework single-file Canvas UI with 10+ heatmap layers, historical chronicle replay, save slots, campaign `Fork`, multi-step `Undo`, and a built-in pauseable **10-step World Creation Guide**.

---

## Architecture

```mermaid
flowchart LR
  subgraph Inputs["World Inputs"]
    AZ["Azgaar FMG (.map / .gz / .json)"]
    IMG["Map Screenshot (OpenCV + Tesseract OCR)"]
    OBS_IN["Obsidian Vault (.md NLP Parser)"]
    BLD["Map Builder Studio (Procedural / Blank)"]
  end

  subgraph Core["Simulation Core (Python 3.12+)"]
    ENG["engine.py & worldgen.py (71 Goods)"]
    POL["politics.py & events.py (Diplomacy & Wars)"]
    RTE["routes.py & geography.py (Caravans & Biomes)"]
    DND["dnd_tools.py & gm.py (Retail, Quests, Party, GM)"]
  end

  subgraph Outputs["Interfaces & Exports"]
    WEB["web.py + ui.html (Canvas Atlas & REST API)"]
    CLI["cli.py (31 CLI Subcommands)"]
    OBS_OUT["Obsidian Vault Sync (report.py)"]
    FVTT["Foundry VTT JSON Packs"]
  end

  AZ --> ENG
  IMG --> ENG
  OBS_IN --> ENG
  BLD --> ENG

  ENG <--> POL
  ENG <--> RTE
  ENG <--> DND
  POL <--> DND

  ENG --> WEB
  DND --> WEB
  ENG --> CLI
  DND --> CLI
  ENG --> OBS_OUT
  DND --> FVTT
```

---

## Quick Start

### Windows (1-Click Setup & Launch)

1. Double-click **`setup_feria.bat`** once to install optional accelerators (`orjson`, `numpy`, `lxml`, `shapely`, `Pillow`, `opencv-python`, `pydantic`), configure Tesseract OCR (`ukr+eng` in `save/tessdata/` without admin rights), and initialize a starter world.
2. Double-click **`start_feria.bat`** anytime to launch the Web Atlas at `http://127.0.0.1:8765/`.

### Command Line (Windows / Linux / macOS)

```bash
git clone https://github.com/Basiliksys/Feria-Sim.git
cd Feria-Sim

# Optional: install accelerators, vision (OpenCV/Pillow), geo (lxml/shapely), and dev tools
pip install -e ".[all]"

# Auto-diagnose environment, set up OCR (ukr+eng), initialize starter world, and launch Web UI
python -m feria_sim setup --serve
```

Or run with an existing Azgaar `.map` / `.json` file:

```bash
python -m feria_sim init --map "path/to/world.map" --year 1250 --era Н.Е.
python -m feria_sim serve
```

> **Note:** Running `python -m feria_sim serve` or `python -m feria_sim init` without `--map` automatically generates a calibrated procedural starter world (`save/world.json`) if none exists yet.

---

## CLI & API Reference

| Command | Description |
|---|---|
| `python -m feria_sim setup [--serve] [--no-ocr]` | Diagnose packages, install/configure OCR (`ukr+eng`), ensure starter world |
| `python -m feria_sim serve [--host] [--port 8765]` | Start the local HTTP server and Web Atlas (`26 GET`, `60 POST` routes) |
| `python -m feria_sim init [--map PATH] [--seed N]` | Initialize & calibrate world from Azgaar map or procedural fallback |
| `python -m feria_sim run --months 3 --report` | Advance simulation by N months and update Obsidian vault notes |
| `python -m feria_sim status \| state NAME \| city NAME` | Inspect world summary, state passport, or city market prices |
| `python -m feria_sim retail CITY` | View live D&D 5e retail prices in coins (`пм/зм/см/мм`) |
| `python -m feria_sim shop CITY ITEM --qty 1` | Purchase item from finite city market stock |
| `python -m feria_sim route SRC DST [--mode horse]` | Compute travel time, cost, hazards, and encounter table |
| `python -m feria_sim quests [accept\|complete ID]` | List, accept, or complete dynamic & Obsidian quests |
| `python -m feria_sim npc [--state S] [--role R]` | Generate or draw an imported Obsidian NPC |
| `python -m feria_sim party [move\|asset\|rep\|scene]` | Manage D&D party location, assets, reputation, and scene hooks |
| `python -m feria_sim map-builder <action>` | Create/edit custom maps, states, cities, routes, or `from-image` |
| `python -m feria_sim sync-obsidian [--file MD] [--scan-all]` | Two-way passport sync or full unstructured Obsidian `.md` import |
| `python -m feria_sim foundry [--out DIR] [--city C]` | Export Foundry VTT Actors, Shops, and Journals JSON |
| `python -m feria_sim fork NAME \| undo` | Branch world snapshot or revert last mutation |

Full Web API and internal architecture documentation is maintained in [`docs/AI_CONTEXT.md`](docs/AI_CONTEXT.md) and [`AGENTS.md`](AGENTS.md).

---

## Project Structure

```text
Feria-Sim/
├── assets/
│   └── banner.svg              # Custom dark-mode SVG project banner
├── data/
│   ├── content_pack.json       # Default world.config, event weights, and good overrides
│   ├── overrides.json          # Persistent user/Obsidian state & burg overrides
│   └── special_goods.json      # 12 regional specialty goods (IDs 101–112)
├── docs/
│   ├── AI_CONTEXT.md           # Synchronized technical reference & API/CLI inventory
│   └── ROADMAP_FEATURES.md     # 5-pillar architecture specification
├── feria_sim/
│   ├── _accel.py               # Optional accelerators (orjson, numpy, lxml, shapely, pydantic)
│   ├── cli.py                  # 31-command CLI entrypoint
│   ├── dnd_tools.py            # Retail shop, routes, quests, NPCs, party & scene generator
│   ├── engine.py               # Core Sim class, production, trade, caravans, saves
│   ├── events.py               # 36 event types, epidemics, secession, GM choices
│   ├── geography.py            # Climate bands, biomes, regional signatures
│   ├── gm.py                   # Non-destructive GM pins, demand/price/road modifiers
│   ├── image_mapper.py         # Screenshot→World segmentation (OpenCV/PIL + Tesseract OCR)
│   ├── importer.py             # Azgaar .map/.map.gz/JSON parser & SVG/hull extractor
│   ├── lore_data.py            # Goods catalog, culture syllables, buildings, titles
│   ├── map_builder.py          # Custom world creator, Voronoi/hull geometry, CRUD, JSON I/O
│   ├── politics.py             # Budgets, diplomacy, pacts, dynasties, wars, peace builder
│   ├── report.py               # Obsidian two-way sync, NLP markdown importer, Foundry VTT
│   ├── routes.py               # Market graph, road evolution, buildings, highways
│   ├── ui.html                 # Single-file Canvas Web Atlas, Map Studio & 10-step Guide
│   ├── web.py                  # Thread-safe AppState, HTTP server, security hardening
│   └── worldgen.py             # World builder & idempotent economic calibration
├── tests/
│   └── test_feria_sim.py       # 44 integration & regression tests
├── .github/
│   ├── workflows/tests.yml     # Automated pytest, ruff & context-sync CI
│   ├── ISSUE_TEMPLATE/         # Bug report & feature request templates
│   └── PULL_REQUEST_TEMPLATE.md
├── setup_feria.bat             # Windows 1-click dependency & OCR installer
├── start_feria.bat             # Windows 1-click launcher
├── pyproject.toml
└── LICENSE                     # GNU General Public License v3.0
```

---

## Testing & Verification

```bash
# Run all 44 tests (compatible with pytest and unittest)
python -m pytest -v

# Lint core modules
ruff check --select E9,F,B feria_sim/image_mapper.py feria_sim/map_builder.py feria_sim/report.py

# Verify docs/AI_CONTEXT.md synchronization
python .agents/skills/feria-context-sync/scripts/check_context.py
```

---

## License

Distributed under the **GNU General Public License v3.0**. See [`LICENSE`](LICENSE) for full terms.
