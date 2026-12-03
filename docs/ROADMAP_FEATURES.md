# Feria-Sim Feature Roadmap (`/grill-me` Specification)

> Complete technical specification of the 5-pillar **Feria-Sim** expansion (Python 3.12+ stdlib + optional accelerators `_accel.py`, 100% Ukrainian localization).

---

## Pillar 1: Autonomous Infrastructure & 4-Tier Road Lifecycle

### 1.1. Route Tiers (`world["edges"][i]["kind"]`)
1. `prospective` — **Unpaved / planned tract** (conductance multiplier `0.45`, transport cost `1.40x`).
2. `trail` — **Caravan trail** (`1.00x`, cost `1.00x`).
3. `road` — **Paved road** (`1.35x`, cost `0.78x`).
4. `highway` — **Imperial highway** (`1.75x`, cost `0.62x`, speeds up highway caravans).
5. `sea` — **Sea route**.

### 1.2. Wear, War Destruction & Repair (`condition: 0..100`)
- Each edge stores `condition` (`0.0..100.0`, default `100.0`).
- **Degradation:** if an edge connects warring states or touches a province under siege/occupation, road condition drops by `6-14%` monthly.
- **Peacetime repair:** during peace, a road is repaired by `+4%/mo` up to `100%`.
- **Trade impact:** effective conductance is multiplied by `0.35 + 0.65 * (condition / 100)`.

### 1.3. Autonomous AI Investments (`auto_infra_enabled: True`)
- Quarterly (`month 1, 4, 7, 10`), wealthy peaceful states (`treasury > rev0 * 3.5`, `debt == 0`, `stability > 55`) or rich guilds (`wealth > 3500`) invest in the best prospective route from `RT.recommend_roads()` or build a structure in their capital/province, deducting the cost from the budget and adding a journal entry (`kind="infra"`).

---

## Pillar 2: City Structures, Refugees & Black Market

### 2.1. Modular City Structures (`burg["buildings"]`, `LD.BUILDINGS_CATALOG`)
| ID | Name | Cost | Economic & Gameplay Effect |
|---|---|---:|---|
| `granary` | Granary | 280 | `+15%` resilience to food famine, `-35%` starvation mortality |
| `shipyard` | Port Shipyard | 420 | Ports only: `+25%` maritime goods output (`Ships`, `Sails`, `Fish`) and sea trade |
| `manufactory` | Guild Manufactory | 460 | `+22%` city craft workshop capacity |
| `mage_tower` | Mage Tower / Academy | 550 | `+0.0025/mo` to state `tech`, `+20%` books/paper/ink, `-15%` magic prices in D&D shop |
| `hospital` | Hospital / Temple of Mercy | 320 | `-35%` epidemic mortality, `+0.8` to state stability |
| `citadel_fort` | Citadel & Bastions | 500 | `+45%` province defense during siege, activates `citadel=True` |
| `black_market` | Black Market | 240 | `-12%` sales tax collection, `+35%` smuggling throughput during embargo, adds contraband lots to D&D shop |

### 2.2. Refugee Flows (`migration_enabled: True`, `world["migration_flows"]`)
- In cities under siege, occupation, war, or severe famine (`food_sat < 0.72`), `0.4%..1.8%` of the population flees monthly along neighboring routes to peaceful well-fed cities (`food_sat >= 0.90`).
- A large influx of refugees (>3% of population) increases local demand and temporarily lowers stability by `1.0`.

### 2.3. Smuggling & Shadow Economy (`smuggling_enabled: True`)
- During war or embargo, official trade stops, but `25%..45%` of potential flow (boosted by the `black_market` structure and the `"smuggling"` ruler trait) moves as **smuggling** (`edge["smuggling_flow"]`), paying no tariffs to the state treasury and feeding shadow guilds and capital.
- Under high taxes (`tax_mult > 1.35`) or prolonged embargo, a `"black_market"` may spontaneously emerge in border/port cities.

---

## Pillar 3: Deep Diplomacy, Dynasties, Governor Conspiracies & Peace Treaties

### 3.1. Diplomatic Pacts (`world["pacts"]`)
- `alliance` — Defensive alliance (allies automatically join on the defender's side when war is declared).
- `trade_pact` — Trade pact (`-50%` tariffs, `+20%` trade throughput between participants).
- `embargo` — Mutual trade embargo (blocks official trade, leaving only smuggling).

### 3.2. Dynasties, Heirs & Royal Marriages (`ruler["dynasty"]`, `ruler["heir"]`, `ruler["consort_state"]`)
- Non-collective states have a noble dynasty and an heir.
- Smooth generational transition when an adult heir exists (`age >= 16`), regency for a minor, and succession crisis if childless (`heir is None`).
- Royal marriages strengthen relations and forge alliances.

### 3.3. Governor Factions & Ultimatums (`world["factions"]`)
- Disloyal governors (`loyalty < 40%`) band into factions (`autonomist`, `tax_revolt`, `pretender`), accumulating `ultimatum_readiness` up to `100`.
- Upon reaching `100`, they issue an ultimatum with 3 resolution options for the GM (`/api/resolve_faction` or event choice): concede taxes (`concede_tax`), bribe leaders (`bribe_leaders`), or crush the revolt (`crush_revolt`).

### 3.4. Interactive Peace Treaty Builder (`PO.negotiate_peace`)
- Supports selecting specific annexed provinces (`annex_provs`), reparations amount (`reparations` or `reparations_pct`), vassalization (`vassalize`), truce duration (`truce_months`), or white peace (`white_peace`).

---

## Pillar 4: D&D Player Party on the World Map (`world["party"]`)

- **Token on Canvas map:** displays party position (`burg_id`, `x`, `y`), interactive travel between cities with calculation of travel days, supply consumption, and gold (`DT.move_party`).
- **Reputation (`states`, `guilds`, range `-100..+100`):** directly affects D&D shop prices (`-10%` at `+50`, `+15%` at `-50`) and updates upon quest completion/failure.
- **Party Assets (`DT.PARTY_ASSET_CATALOG`):** owned `caravan`, `ship`, `tavern`, `manor`, `workshop`, generating monthly passive income into `party["gold_zm"]` and bonuses to travel/trade.
- **Contextual Scene Generator (`DT.generate_scene`):** instant generation of scenes (`tavern`, `road`, `court`, `market`) with skill check DCs, NPCs, and hooks for the current location.

---

## Pillar 5: Campaign Ecosystem — Obsidian, Foundry VTT & "Chronicle of Ages"

- **Two-way Obsidian Sync (`RP.sync_from_obsidian` / `cli sync-obsidian`):** scans `States/*.md`, parses frontmatter (`state_id`, name, ruler, currency, government) and the `## GM Notes` block (preserved across exports!) back into `data/overrides.json` and the current world state.
- **Foundry VTT Export (`RP.export_foundry_vtt` / `cli foundry` / `/api/foundry_export`):** generates `actors_npcs.json`, `shops_markets.json`, and `journals_world.json` in `DnD1/D&D1/Foundry_Imports` or a specified directory.
- **Interactive "Chronicle of Ages" (`world["chronicle"]` / `/api/chronicle`):** stores up to 240 key historical milestones (province borders `prov_owners`, wars, infrastructure, dynasties, economic indicators) with a time slider on the Canvas map and an event filter.
