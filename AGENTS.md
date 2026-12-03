# AGENTS.md — Instructions & Quick Context for AI Agents (Feria-Sim)

This file is the main entry point for any AI agent working with **Feria-Sim**.
For detailed data schemas, balance formulas, and the complete list of APIs and CLI commands, see [docs/AI_CONTEXT.md](docs/AI_CONTEXT.md).

---

## 1. Project Overview & Constraints

- **What it is**: an economic-geopolitical world simulator (Feria or any Azgaar FMG `.map` / `.map.gz` / `.json` map) + D&D Game Master toolkit (retail prices, routes, quests, NPCs, shop) + web dashboard (`ui.html`) + Obsidian export.
- **Stack**: **Python 3.12+ standard library only (base mode)** + optional accelerators via `pyproject.toml` (`[fast]`: `orjson`, `numpy`; `[geo]`: `lxml`, `shapely`; `[web]`: `pydantic`; `[dev]`: `pytest`, `ruff`). Everything has a 100% stdlib fallback.
- **Language**: all UI, Obsidian reports, CLI output, journal events, and user responses — **in Ukrainian**.

---

## 2. Core Commands (Verification & Launch)

Run from the `Feria-Sim/` repository root:

```powershell
# Full automated test suite (mandatory after any edits; compatible with unittest and pytest)
python -m unittest discover -s tests -v
pytest -v

# Linting and context synchronization check
ruff check --select E9,F,B feria_sim tests
python .agents/skills/feria-context-sync/scripts/check_context.py

# Quick environment setup, Tesseract OCR (ukr+eng in save/tessdata), and starter world
python -m feria_sim setup

# World re-initialization (from .map or auto-procedural world if --map is omitted)
python -m feria_sim init

# Run simulation and update Obsidian notes
python -m feria_sim run --months 3 --report

# Web dashboard (locally 127.0.0.1:8765; auto-initializes world if needed; also start_feria.bat on Windows)
python -m feria_sim serve --no-browser
```

---

## 3. Project File Map

| File | Responsibility | Details |
|---|---|---|
| `feria_sim/_accel.py` | Optional acceleration and validation layer (`orjson`, `numpy`, `lxml`, `shapely`, `pydantic`) with strict stdlib fallback and `assert_finite()` | Single point of optional imports |
| `feria_sim/engine.py` | `Sim` class, tick (`tick()`), production, pairwise trade, caravans, consumption, prices, population, history, `_intkeys`, `save_world` / `load_world` | Economy core and legacy save migration |
| `feria_sim/importer.py` | Azgaar `.map`, `.map.gz`, FMG JSON parser, economy synthesis for vanilla maps, SVG/hull extractor into `map_geo.json` (including `prov_borders`) | Map ingestion |
| `feria_sim/map_builder.py` | Custom map builder (procedural or blank canvas), Voronoi/hull geometry generator (`rebuild_custom_geometry`, including `state_polys` from screenshots), CRUD for states/cities/provinces/roads/markers/goods/terrain, JSON import/export | Full-featured world creation and editing |
| `feria_sim/image_mapper.py` | "Screenshot -> World" pipeline: ocean/land/lakes/rivers and political territory segmentation (`PIL`/`numpy`/`cv2`), OCR recognition of state and city names via local **Tesseract OCR** (`ukr+eng` with `eng` fallback; Windows install: `winget install UB-Mannheim.TesseractOCR`), draft with verification and `finalize_image_world` | World import from map screenshot |
| `feria_sim/gm.py` | Non-destructive Game Master edit layer (`world["gm_edits"]` v1): map pins/notes, market demand surcharge, edge condition/capacity (`effective_edge`), custom highways (`id >= 1000`) | Compatible with Undo saves and exported to `GM-notes.md` |
| `feria_sim/geography.py` | Derived geography (`world["geography"]`): climate bands (`polar/cold/temperate/tropical`), market biome, coast/rivers, regional signatures | Works without storing the cell array |
| `feria_sim/routes.py` | Market route graph (`market_graph`, `shortest_path`), 4-tier road evolution (`prospective -> trail -> road -> highway`, `condition`), structures (`BUILDINGS_CATALOG`), auto-investment (`step_infrastructure`), highways (`generate_highways`) | Shared roads for caravans, AI construction, and D&D routes |
| `feria_sim/worldgen.py` | `build_world()`, applying `data/content_pack.json`, `data/special_goods.json` (101..112), `data/overrides.json`, initial structures/dynasties/chronicle, `calibrate()` | Generation and idempotent calibration |
| `feria_sim/politics.py` | Taxes, finance, pacts (`alliance`/`trade_pact`/`embargo`), dynasties/heirs, disloyal governor factions (`step_factions`, `resolve_faction`), AI wars, sieges/annexation, peace builder (`negotiate_peace`), mercenaries, Crusade | `step_finance`, `step_politics`, `end_war`, `annex_province` |
| `feria_sim/events.py` | Events (`step_events`, `fire`, including `noble_conspiracy` and `faction_ultimatum`), epidemics (`step_epidemics` + `market_immunity`), secession (`secede`), interactive GM choices (`apply_event_choice`) | Events and consequences |
| `feria_sim/lore_data.py` | Good names (`GOODS_UK`, `GOOD_IDS`), cultural name syllables, `BUILDINGS_CATALOG` (7 city structures), province forms/governor titles, `GOVERNOR_TRAITS`, `blazon_coa`, `EVENT_CHOICES` | Dictionaries, structures, and lore |
| `feria_sim/dnd_tools.py` | Retail prices (`1 gp = 100 cp` / `1 zm = 100 mm`) factoring reputation/Black Market/Mage Tower, shop, routes (`travel_route`), party tracker (`party`, `PARTY_ASSET_CATALOG` assets, `generate_scene` scene generator), quests, NPCs | Full-featured D&D layer for GM |
| `feria_sim/web.py` | Thread-safe `AppState`, Undo stack (`save/undo/`), slots/fork (`save/slots/`), local HTTP server, validation/CSP/Origin protection | All `GET /api/*` and `POST /api/*` (including diplomacy, party, chronicle, Obsidian/Foundry) |
| `feria_sim/ui.html` | Single-file frontend (Canvas map with historical chronicle, highways/smuggling/refugees/party, tables, charts, D&D table with party, province and peace modals, config and overrides editor) | No external JS/CSS libraries |
| `feria_sim/report.py` | Two-way Obsidian export/sync (`DnD1\D&D1\Simulation`, preserves `## GM Notes`), free-text and Obsidian vault parser/importer (`parse_obsidian_markdown`, `scan_obsidian_vault`, `apply_obsidian_import`), Foundry VTT JSON pack export (`export_foundry_vtt`) | Pulls states, cities, provinces, NPCs, and quests without deleting foreign `.md` files |
| `feria_sim/cli.py` | CLI interface `python -m feria_sim ...` (including `build`, `pact`, `party`, `sync-obsidian`, `foundry`, `province`, `config`, `choice`, `npc`, `shop`, `fork`, `undo`) | Mutating commands write to Undo via `AppState` |
| `data/content_pack.json` | Default config pack (`world.config`), good overrides, and event weights | Editable without modifying Python code |
| `data/special_goods.json` | Catalog of 12 regional special goods (`id` 101..112) bound to bands/biomes/ports/rivers | Applied during `worldgen` |
| `pyproject.toml` | `feria-sim` package metadata, optional dependency groups (`[fast]`, `[geo]`, `[web]`, `[dev]`, `[all]`), `pytest` and `ruff` settings | Works both with `pip install -e .[all]` and without it |
| `.agents/skills/` | Local skills for AI agents: `feria-context-sync`, `feria-perf-balance`, `feria-ui-canvas` (with verification and benchmark scripts) | Automatically discovered by agents |
| `docs/ROADMAP_FEATURES.md` | Specification of the 5-pillar feature expansion (infrastructure, cities/smuggling/migration, diplomacy/dynasties, D&D party, Obsidian/Foundry/Chronicle) | Feature architecture map |
| `tests/test_feria_sim.py` | Regression and integration tests (`TestFeriaSim`: **35 tests**) | Reference for all contracts (`unittest` / `pytest`) |

Uncommitted working directories (in `.gitignore`): `save/` (`world.json`, `map_geo.json`, `journal.jsonl`, `maps/`, `slots/`, `undo/`).

---

## 4. Hard Invariants (Do Not Break on Changes!)

1. **JSON Keys & Numbers**:
   - After `json.load()`, integer IDs become strings — always pass the world through `engine._intkeys(...)` (`load_world()` does this automatically).
   - Serialize only with `allow_nan=False` — do not allow `NaN`/`Inf` in the world state; use `_finite()`.
   - All writes to `save/`, `data/overrides.json`, Obsidian, and `save/slots/` must be atomic (`.tmp` + `os.replace()`).
2. **`Sim.tick()` Order** ([engine.py](feria_sim/engine.py)):
   `events -> produce -> trade (_step_caravans -> _dispatch_caravans -> pairwise trade/smuggling) -> consume -> update_prices -> finance -> update_population -> step_migration -> step_infrastructure -> politics (pacts, factions, wars, rulers) -> _step_party_income -> record_history(chronicle=True) -> date`.
   - `e["flow"]` is updated **once** after both directions (`a->b` and `b->a`) are processed to avoid ID-order asymmetry.
   - `trade_multiplier` and `capital_constraint` must never make `stock[g] < 0` or `capital < 0`; `imported_this_tick` prevents instant resale within the same month.
3. **Ownership & Provinces**:
   - When changing `p["state"]` or `b["state"]`, always call `sim.refresh_ownership()`, `_ensure_valid_capitals(sim)`, and `refresh_neighbors(sim)`.
   - No city may be left without a valid province (`b["province"] in sim.provinces`).
4. **D&D and Web/UI Contracts**:
   - `travel_route()` always returns **exactly 3** items in `encounters`.
   - D&D retail prices use the `1 gp = 100 cp` (`1 zm = 100 mm`) rate (`fmt_mm`).
   - `/api/map_geo` preserves the contract expected by the frontend and tests (`has_svg`, `land`, `states`, `borders`, `prov_borders`, `prov_bodies`, `rivers`, `lakes`).
   - In `ui.html`, all dynamic strings must be escaped before insertion into HTML/attributes (`escHtml()` / safe handlers), and the backend must preserve `Host`, `Origin`, `Sec-Fetch-Site`, `CSP` checks, and path containment (`_vault_target`, `SAFE_SLOT_ID`).
5. **Calibration Idempotency & Legacy Save Migration**:
   - `worldgen.calibrate(sim)` operates on a deep copy without mutating date/journal/history/capitals.
   - Legacy saves without `provinces`, `geography`, `trade_routes`, `caravans`, or new `config` keys must recover in `Sim.build_runtime()` without exceptions.

---

## 5. Context Update Protocol for AI Agents

Any agent modifying architecture, data, APIs, or mechanics **must update the context files before the final response/commit**:

| What changed in code | What to update in documentation |
|---|---|
| New file / module / `data/*.json` | "Project File Map" table in `AGENTS.md` and corresponding section in `docs/AI_CONTEXT.md` |
| Key in `world["config"]` or `CONFIG_FIELDS` | Configuration section in `docs/AI_CONTEXT.md` and (if public) [README.md](README.md) |
| New field in `world` / `state` / `province` / `burg` / `market` | `world.json` schema in `docs/AI_CONTEXT.md` |
| Change in `tick()` logic, balance, wars, events | "Monthly Tick Pipeline & Formulas" section in `docs/AI_CONTEXT.md` |
| New HTTP route in `web.py` or CLI command in `cli.py` | API / CLI tables in `docs/AI_CONTEXT.md` (and `README.md`) |
| Change in test count or scope in `tests/` | Verification section in `AGENTS.md` / `docs/AI_CONTEXT.md` |

### Quick Context Freshness Check (for the next agent)

Before starting work on a new feature, it is sufficient to:
1. Read `AGENTS.md` (this file) and the relevant section in `docs/AI_CONTEXT.md`.
2. Run `git log -n 5 --oneline` and `git status -s` to check if new commits appeared after the documentation update.
3. Run `python -m unittest discover -s tests -v`.
