# AI Context & Architecture Reference — Feria-Sim

Detailed technical reference for AI agents to quickly restore the full picture of the project without re-reading all source files.

> Last context update: after implementing the 5-pillar expansion ([docs/ROADMAP_FEATURES.md](ROADMAP_FEATURES.md) — road lifecycle, structures/migration/smuggling, pacts/dynasties/factions/peace treaty, D&D party tracker, two-way Obsidian sync, Foundry VTT export, and "Chronicle of Ages").

---

## 1. Architecture & Data Flow

```
Azgaar (.map / .map.gz / .json)
   │
   ▼  importer.py (import_map, extract_map_geometry)
Raw Import Dict  +  save/map_geo.json (SVG contours, prov_borders, hull fallback)
   │
   ├──► data/content_pack.json (config, event_weights, goods overrides)
   ├──► data/special_goods.json (12 regional special goods ID 101..112)
   ├──► data/overrides.json (manual renames/lore for states, cities, provinces)
   │
   ▼  worldgen.py (build_world, calibrate)
save/world.json (deterministic JSON world state)
   │
   ▼  engine.Sim(world) ── 1 tick = 1 month
   ├──► events.py (events incl. noble_conspiracy/faction_ultimatum, epidemics, secession, GM choices)
   ├──► routes.py + engine.py (4-tier roads, condition, highways, caravans, smuggling, city structures)
   ├──► politics.py (taxes, pacts/alliances/embargoes, dynasties/heirs, governor factions, sieges, diplomatic peace)
   ├──► geography.py (latitude bands, biomes, port/river, regional signatures)
   ├──► dnd_tools.py (retail prices + Black Market, shops, routes, player party, assets, reputation, scenes, quests, NPCs)
   ├──► web.py + ui.html (AppState, Undo/Slots/Fork, HTTP JSON API, Canvas UI, peace builder, Chronicle of Ages)
   ├──► report.py (two-way Obsidian sync DnD1\D&D1\Simulation + Foundry VTT JSON export)
   └──► cli.py (python -m feria_sim <subcommand>)
```

---

## 2. World State Schema (`save/world.json`)

After loading via `engine.load_world()`, all numeric string JSON keys are converted to `int` by `_intkeys()`. Non-serialized temporary keys `war_pairs` and `_new_journal` are cleared or discarded in `save_world()`.

### Root Keys of `world`

- `meta`: `{world_name, source_file, width, height, lat_n, lat_s, map_year, sim_seed, start_year, era, is_feria, has_native_economy, dist_unit, dist_scale}`
- `date`: `{year, month}` (`month` in range `1..12`)
- `config`: balance parameters and feature flags (synchronized across `engine.CONFIG_DEFAULTS`, `data/content_pack.json`, and `web.CONFIG_FIELDS` / `CONFIG_BOOL_FIELDS`)
- `goods`: `{gid: {id, name, value, tags, unit, cover, recipes, chance, biome_out, cult_mult, [base, specialty, value_mult, origin]}}`
  - `1..71` — base goods from `goods_default.json` (or from `.map`), `101..112` — regional special goods from `data/special_goods.json`.
- `markets`: `{mid: {id, center, name, uk, burgs, edges, stock, price, want, want_now, capital, shop_reserved, shadow_share}}`
- `burgs`: `{bid: {id, name, uk, state, core_state, occupied_by, province, market, x, y, pop, pop0, rural, capital, port, walls, citadel, buildings: [...], culture, feature, cell, sat, raw, craft}}`
- `states`: `{sid: {id, name, full_name, uk, form, gov_text, prefix_uk, continent, color, coins, lore, known, capital, culture, culture_name, religion, religion_name, landmass, neighbors, army, army0, army_cost, mercs, treasury, treasury_map, debt, rev0, tax_mult, poll_tax, sales_tax, prod_dev, readiness, stability, legitimacy, war_exhaustion, tech, food_sat, lux_sat, pop, pop_cache, gdp, truce, ruler: {name, age, traits, collective, dynasty, heir, consort_state}, diplo_labels}}`
- `provinces`: `{pid: {id, name, full_name, uk, form, form_uk, state, core_state, occupied_by, siege, assimilation, burg, burgs, color, pole, coa, blazon, specialty, lore, governor: {name, age, traits, loyalty}}}`
- `edges`: `[{a, b, dist, cap, sea, kind, condition, smuggling_flow, pts, flow}]` — planar geographic edges between markets (`kind`: `prospective | trail | road | highway | sea`; `condition`: `0..100%`; `pts` — simplified route polyline from `pack.routes` or straight line).
- `geography`: `{biomes, features, market_geo: {mid: {biome, feature, feature_name, lat, band, coast, river, province, region, specialties}}, regions: {pid: {name, state, center, markets, band, biome, coast, river, signature, specialties}}, derived}`
- `trade_routes`: `[{id, name, markets, edges, dist, cap, sea}]` — highways (`routes.ensure_highways`).
- `caravans`: `[{id, route_id, good, qty, unit_price, margin, origin, origin_market, origin_state, dest, at_market, leg_index, next_edge, eta_days, created_tick}]`
- `relations`: `{sid_a: {sid_b: score}}` (`a < b`, `score` in `-100..+100`), `vassals`: `[[vassal_sid, suzerain_sid]]`.
- `pacts`: `[{id, kind, a, b, since_year, since_month}]` (`kind`: `alliance | trade_pact | embargo`).
- `factions`: `[{id, state, state_uk, kind, name, provinces, power_share, ultimatum_readiness}]` — disloyal governor factions.
- `migration_flows`: `[{from_burg, to_burg, from_market, to_market, from_uk, to_uk, people, reason}]` — active refugee flows.
- `party`: `{name, level, burg_id, x, y, mode, gold_zm, supplies_days, reputation: {states, guilds}, assets: [...], log: [...]}` — D&D player party on the world map.
- `chronicle`: `[{tick, y, m, kind, text, events, prov_owners, war_count, pop, gdp}]` — historical atlas milestones with province border snapshots.
- `wars`: `[{id, name, attackers, defenders, score, exhaustion, start_year, start_month, captured, occupied_provs, casualties, log}]`; `war_history`: archive of concluded wars.
- `guilds`, `mercs`, `orders`, `crusade`: economic/military organizations and the Fourth Crusade on Kyros scenario (active only for Feria).
- `mods`, `active_events`, `epidemics`, `market_immunity` (`{ep_key: until_tick}`), `quests` (`{active, completed, expired, seq}`), `npcs`, `journal` (managed entry limit + full log in `save/journal.jsonl`), `history` (`states`: last 240 ticks; `world`: last 1200 ticks).

### Map Geometry (`save/map_geo.json`)

Frontend structure:
`{has_svg, width, height, land: [path...], lakes: [path...], rivers: [path...], borders: [path...], prov_borders: [path...], prov_bodies: {pid: path}, states: {sid: path}}`
SVG is extracted via `lxml.etree` (with fixed stdlib regex fallback), and province polygons `prov_bodies` are built via `shapely` (`polygonize` of province borders within `statesBody` + `voronoi_polygons` for unclosed seams). If SVG is absent (e.g. in FMG JSON), `importer.py` builds a fallback via convex hulls of cities (`_hull_path_from_burgs`).

---

## 3. Monthly Tick Pipeline (`Sim.tick`) & Key Mechanics

Each `Sim.tick(politics=True, events=True, advance=True, finance=True)` call executes strictly in the following order:

1. **Tick Initialization & RNG**: `rng = random.Random(f"{self.seed}-{self.tick_index()}")`, modifier indexing (`_index_mods()`), resetting accumulator `self.acc`.
2. **Events (`events.step_events`)**:
   - Monthly event budget scales with the number of states (`event_scale_by_size`, `max_events_per_month`), event selection uses `event_weights`.
   - **Epidemics (`step_epidemics`)**: track visited markets (`visited`) and set `market_immunity` so the disease burns out without endless re-infection; capped duration prevents population extinction.
   - **GM Choices (`EVENT_CHOICES` / `apply_event_choice`)**: selected events record a `uid` and allow one-time application of one of two politico-economic decisions.
3. **Production (`Sim.produce`)**:
   - For each city, a base multiplier is computed: `labor * stab_f * prod_dev * prov_f * mods` (where `prov_f` accounts for governor traits, `0.55` under occupation, and `0.75` under siege). Modular structures (`manufactory` `+22%` crafts, `shipyard` `+25%` shipyard) boost output.
   - Agricultural goods (`agri_goods`) are multiplied by latitude seasonality (`season(month, lat)`).
   - Crafting (`dynamic_recipes`) can dynamically pick a more profitable recipe at current prices; extracted/produced goods replenish `market["stock"]`.
4. **Trade, Caravans & Smuggling (`Sim.trade`)**:
   - Physical caravans advance (`_step_caravans`) along highways (`trade_routes`), pay tariffs, and risk losses (reduced by structures along the route).
   - Next, new caravans are dispatched (`_dispatch_caravans`, limit `caravan_max_active`) when there is a positive margin between highway hubs.
   - Then "last-mile" pairwise trade runs over `edges` factoring the 4-tier transport network (`prospective` -> `trail` -> `road` -> `highway`), road `condition`, trade pacts (`-50%` tariffs, `+20%` flow), and smuggling during wars or embargoes (`smuggling_enabled`, `smuggling_flow`, `shadow_share`). Market capital and `trade_budget_factor` limit imports (`capital_constraint`), resale protection (`imported_this_tick`) applies, and `e["flow"]` is updated symmetrically **once after both directions**.
5. **Consumption (`Sim.consume`)**:
   - Cities and army place demand (`want_now`) in categories `food`, `utilities`, `construction`, `luxury` (plus military demand price signal `mil_demand_units`). The `black_market` structure partially reduces effective retail sales tax markup.
   - When `demand_elasticity_enabled` is on, prices above base compress demand (`price_elasticity`).
   - `b["sat"]` and the exponential moving average of demand `m["want"]` are updated.
6. **Prices & Stock (`Sim.update_prices`)**:
   - Stock spoilage (`spoil`: `4%` for perishable food, `0.4%` for others).
   - **Storage ceiling**: `ceiling = max(target * 8.0, 50.0)` prevents unbounded accumulation of cheap raw materials and crowding out other goods.
   - Price shifts with factor `0.35` toward `base * clamp(ratio, PMIN=0.30, PMAX=6.0)`.
7. **Finance (`politics.step_finance`)**:
   - Poll and sales taxes, tariffs, army/mercenary upkeep, bankruptcy/guild loans (`guild_invest_rate`).
   - Governor tax traits modify collections; at loyalty `< 40%` — tax sabotage (`x0.70`); in occupied provinces `40%` of taxes go to the occupier.
8. **Population & Migration (`Sim.update_population`, `Sim.step_migration`)**:
   - Compensatory recovery after wars and epidemics when `ratio <= 1.0` and `food_sat` is healthy (`granary` boosts `food_sat` up to `1.15x`); above `ratio > 1.0`, growth slows toward `carry_cap * pop0` (`1.65`).
   - When `migration_enabled` is active, refugee waves (`migration_flows`) form from provinces under siege/occupation or famine along `edges` toward safer neighboring markets.
9. **Politics, Diplomacy, Infrastructure & Party (`politics.step_politics`, `routes.step_infrastructure`, `Sim._step_party_income`)**:
   - `step_alert`, `step_governors` (loyalty dynamics, `assimilation`, treason/revolt risk), `step_factions` (disloyal governor factions and ultimatums), `step_diplomacy` (relation drift, AI pacts `alliance`/`trade_pact`/`embargo`), `step_stability`, `step_army_recovery`, `step_declarations` (AI wars with revanchism and ally entry), `step_wars` -> `step_provincial_front` (`citadel_fort` defense), `end_war` / `negotiate_peace` (interactive peace terms: annexations, reparations, vassalage, truce), `step_mercs`, `step_rulers` (dynasties, heir aging, regencies, royal marriages, and succession crises), `step_crusade`, `hospital` (stability and epidemic protection bonus), and `mage_tower` (tech bonus).
   - Automatic road degradation in war/siege zones, peacetime repair, spontaneous black markets, and quarterly AI/guild infrastructure investments (`auto_infra_enabled`).
   - Monthly passive income from D&D party assets (`_step_party_income`) and tavern reputation bonus.
10. **History, Chronicle of Ages & Date**: `record_history(chronicle=True)` (updates `history` and adds milestones with `prov_owners` to `world["chronicle"]`) and advances `date.month / date.year`.

---

## 4. Configuration & Content Packs (`data/`)

- **`data/content_pack.json`**: loaded in `worldgen._apply_content_pack()`.
  - `config` keys: `price_elasticity`, `carry_cap`, `tech_cap`, `tech_decay`, `max_events_per_month`, `event_scale_by_size`, `neighbor_drift`, `army_recovery_rate`, `trade_budget_factor`, `guild_invest_rate`, `demand_elasticity_enabled`, `dynamic_recipes`, `capital_constraint`.
  - In `engine.CONFIG_DEFAULTS` and `web.CONFIG_FIELDS` / `web.CONFIG_BOOL_FIELDS`, the following are also available: `mil_k`, `mil_goods_per_head`, `event_rate`, `war_rate`, `caravan_enabled`, `caravan_share`, `caravan_max_active`, `caravan_hub_count`, `geography_enabled`, `special_goods_enabled`, `auto_infra_enabled`, `migration_enabled`, `smuggling_enabled`, `specialty_rate`, `craft_scale`, `transport_rate`, `birth`, `death`, `poll_k`, `admin_share`, `per_capita.*`.
- **`data/special_goods.json`**: 12 regional special goods (`id` `101..112`, bound to `origin`: `bands`, `biomes`, `coast`, `river`). During `worldgen._apply_special_goods()`, part of the base raw material (`divert`) is converted into a special good with `value = base_value * value_mult` and `cover = base_cover * value_mult`.
- **`data/overrides.json`** (created/edited from UI, API, or Obsidian sync): manual overrides for `states`, `burgs`, and `provinces` (`uk`, `coins`, `gov`, `ruler`, `governor`, `loyalty`, `specialty`, `lore`). Has world-level keys (`by_world`) and global/Feria keys.

---

## 5. Web API, Frontend & Security (`web.py`, `ui.html`)

### HTTP Endpoints (`127.0.0.1:8765` by default)

- **GET**:
  - `/` (`ui.html`), `/api/overview`, `/api/map_geo`, `/api/goods`, `/api/guilds`, `/api/journal?kind=&q=&limit=`
  - `/api/state?id=`, `/api/province?id=`, `/api/market?id=`, `/api/diplomacy`, `/api/chronicle?kind=&limit=`, `/api/foundry_export`, `/api/export_map?save=&name=`
  - `/api/config`, `/api/event_choices`, `/api/slots`, `/api/job?id=`, `/api/gm_edits`, `/api/map_bg`
  - `/api/retail?burg=` (and `/api/shop?burg=`), `/api/route?from=&to=&mode=`, `/api/quests?state=`, `/api/quest_board?state=`, `/api/npc`, `/api/party`
- **POST**:
  - Simulation & infrastructure: `/api/step`, `/api/step_async`, `/api/undo`, `/api/build_road`, `/api/build_structure`
  - Politics, diplomacy & events: `/api/fire`, `/api/declare`, `/api/peace`, `/api/set_state`, `/api/event_choice`, `/api/set_config`, `/api/pact`, `/api/resolve_faction`
  - D&D layer & party: `/api/quest_accept`, `/api/quest_complete`, `/api/shop_buy`, `/api/npc`, `/api/party_move`, `/api/party_update`, `/api/party_asset`, `/api/party_scene`
  - Editor / map builder / saves / integrations: `/api/override`, `/api/gm_edit`, `/api/fork`, `/api/save_slot`, `/api/load_slot`, `/api/delete_slot`, `/api/report`, `/api/sync_obsidian`, `/api/import_obsidian`, `/api/upload_map`, `/api/switch_map`, `/api/create_map`, `/api/analyze_map_image`, `/api/finalize_map_image`, `/api/setup_ocr`, `/api/world_entity`, `/api/import_data`

### Frontend (`ui.html`)

- **Map (Canvas + Path2D + offscreen cache)**: modes `political`, `provinces` (filled `GEO.provBodies` polygons by loyalty / occupation / territorial transition or historical borders from `chronicle`, sieges, clickability on any point of a province), `food`, `stability`, `wealth`, `war`, `trade` (geographic trade flows for `highway`/`road`/`trail`/`sea`, purple dashed smuggling, red damage indicator `condition < 65%`, dashed `prospective_roads` projects with 1-click build), plus satisfaction, loyalty, deficit, geography, routes/caravans, migration arcs (`migration_flows`), and gold D&D party token (`DATA.party`).
- **Performance**: HTTP responses `>= 1024 B` are compressed via `gzip` when `Accept-Encoding: gzip` is sent, zoom/pan rendering is batched via `requestAnimationFrame` (`scheduleDrawMap`), static vector layer is cached in `_geoLayerCache`, and long runs (`months >= 6`) use `/api/step_async` + `/api/job` polling.
- **Tabs / Modals**: Overview ("Chronicle of Ages" with border history slider), States (province table, city structure builder, `#prov-modal`), Markets & Goods, D&D Table (player party management, assets, reputation, scene generator, retail + Black Market, shop, routes, quest board, NPC generator), Wars/Crusade/Diplomacy/Guilds (pacts, governor factions, dynasties, interactive `#peace-modal`), Journal, and GM Controls (`config`, `event_choices`, `overrides`, `slots`/`fork`, map import, Obsidian Sync, Foundry VTT).

### Security Measures (`web.py`, `report.py`, `ui.html`)

- Server accepts requests only from allowed `Host` headers (including IPv6 `[::1]:port` and `::1:port`), verifies `Origin` and `Sec-Fetch-Site` for `POST`, sets `CSP` and `X-Content-Type-Options: nosniff`, rejects `NaN`/`Infinity` in JSON input (`parse_constant=reject_constant`), and limits body size (`24 MB`) and unpacked map size (`64 MB`).
- Validation of slot names (`SAFE_SLOT_ID`) and map names (`SAFE_MAP_NAME`), path containment in Obsidian (`_vault_target`), full escaping in JS (`escHtml()`, `jsArg()`).

---

## 6. CLI & Obsidian (`cli.py`, `report.py`)

### CLI Commands (`python -m feria_sim ...`)

- Initialization & stepping: `init`, `run`, `undo`, `fork <name>`
- Inspection: `status`, `state <name>`, `city <name>`, `province <name>`, `price <good>`, `events`, `wars`, `report`, `sync-obsidian [--vault PATH]`, `foundry [--out DIR] [--city NAME]`
- Control & diplomacy: `fire <key>`, `declare <a> <b>`, `peace <a> <b>`, `set <state> <field> <value>`, `choice <uid> <choice_id>`, `config get|set [key] [val]`, `build [<city> <structure> | --road IDX [--target-kind]]`, `pact <alliance|trade_pact|embargo> <a> <b> [--cancel]`
- D&D: `retail <city>`, `shop <city> <item> [--qty N]`, `route <src> <dst> [--mode foot|wagon|horse|ship]`, `quests [accept|complete] [id]`, `npc [--state] [--role]`, `party [status|move|asset|rep|scene] [--city] [--mode] [--kind] [--state] [--delta]`
- Web & builder: `serve [--host] [--port] [--vault] [--no-browser]`, `map-builder <create|from-image|add-state|add-city|add-province|add-route|add-marker|import|export>`, `setup`

### Obsidian (`DnD1\D&D1\Simulation`) & Foundry VTT

- `report.write_all()` generates/updates (managed `.md` files only, preserving `## GM Notes` in state cards): `Dashboard.md`, `Next Session.md`, `Simulation Rules.md`, `Wars.md`, `Guilds and Mercenaries.md`, `Crusade on Kyros.md`, `Quests.md`, `Routes and Danger.md`, `Characters and Factions.md`, `States/*.md` (with YAML metadata and archiving of eliminated states), `Markets/*.md`, `Goods/*.md`, `Journal/*.md`.
- `report.sync_from_obsidian()` reads manual YAML frontmatter changes from `States/*.md` and updates `sim.states` and `overrides.json`.
- `report.export_foundry_vtt()` exports Foundry VTT-compatible packs: `actors_npcs.json`, `shops_markets.json`, `journals_world.json`.

---

## 7. Test Suite (`tests/test_feria_sim.py`)

All **44** tests are run via `python -m unittest discover -s tests -v` or `pytest -v`:
- Import/formats & SVG (`test_import_formats`), calibration (`test_calibration_and_simulation_invariants`)
- D&D: retail/routes (`test_dnd_tools_retail_and_routes`), event choices/quests/shop (`test_event_choices_quest_lifecycle_and_shop_stock`)
- Config/pack (`test_config_contract_and_content_pack`), CLI+Undo (`test_cli_new_commands_and_undo`), Obsidian reports (`test_report_outputs_are_dynamic_and_keep_unknown_notes`)
- Web/Slots/Security (`test_overrides_undo_and_slots`, `test_web_http_endpoints`, `test_web_security_hardening`, `test_ui_templates_escape_dynamic_values`, `test_web_exposes_geography_and_specialties`)
- Balance & regressions (`test_epidemic_burnout_and_population_recovery`, `test_trade_flow_symmetry`, `test_trade_multiplier_cap_keeps_stock_non_negative`, `test_long_horizon_invariants`, `test_long_horizon_balance_no_spiral_or_stock_dominance`, `test_ai_war_declarations_are_reachable`)
- Security/integrity audits (`test_audit_core_safety`, `test_audit_politics_and_events_safety`, `test_audit_dnd_report_and_cli_safety`)
- Provinces & war (`test_provinces_governors_and_territorial_war`)
- Geography, special goods, caravans (`test_caravan_highways_and_delivery`, `test_caravan_config_and_legacy_save`, `test_geography_registry`, `test_geography_legacy_save`, `test_corrupted_geography_is_rebuilt`, `test_special_goods_catalog_and_conversion`, `test_special_goods_can_be_disabled`)
- Acceleration & geometry (`test_acceleration_geo_polygons_and_web_gzip` — `orjson`/`numpy`/`lxml`/`shapely` parity, self-closing `<g .../>` fix, `prov_bodies`, `gzip` API, `/api/step_async`)
- Geographic trade flows & road building (`test_geographic_edges_and_prospective_road_build` — planar Gabriel graph, `pack.routes` tracing, legacy chord upgrade, `recommend_roads`, `POST /api/build_road` + Undo)
- 5-pillar expansion: infrastructure/structures/migration/smuggling (`test_road_lifecycle_buildings_migration_and_smuggling`), diplomacy/dynasties/factions/peace (`test_diplomacy_pacts_dynasties_factions_and_custom_peace`), D&D party tracker (`test_dnd_party_tracker_assets_reputation_and_scenes`), two-way Obsidian/Foundry VTT/Chronicle of Ages (`test_obsidian_two_way_sync_foundry_export_and_chronicle`).

---

## 8. Cheat Sheet: How to Quickly Update Context

When finishing a task in the repository:
1. Check `git diff --stat`: if modules, `world.json` keys, `CONFIG_DEFAULTS`, HTTP routes, CLI commands, or test counts changed — update the corresponding section in this file and the "Last context update" line at the top.
2. If a new invariant was added (e.g., serialization rule or formula symmetry), add 1-2 lines to Section 4 of [AGENTS.md](../AGENTS.md).
3. If new settings in `data/` or user-facing CLI commands were added — also synchronize [README.md](../README.md).
4. After edits, run `python -m unittest discover -s tests -v` and include the documentation update in the commit along with the code.
