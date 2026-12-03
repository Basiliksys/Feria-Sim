---
name: feria-ui-canvas
description: >-
  Use when editing feria_sim/ui.html or /api/map_geo contracts to preserve XSS escaping,
  Canvas offscreen layer caching, province polygon hit-testing, and responsive map rendering.
---

# Feria UI & Canvas Workflow

Rules for safe and performant work with the `feria_sim/ui.html` frontend.

## Mandatory Rules

1. **XSS Safety**: pass any world strings (`uk`, `name`, `lore`, `governor`, `specialty`, event/good names) through `escHtml(...)` before inserting into template HTML (and avoid raw strings in `onclick="..."`).
2. **`/api/map_geo` Contract**: preserve the keys `has_svg`, `land`, `states`, `borders`, `prov_borders`, `prov_bodies`, `rivers`, `lakes`.
3. **Canvas Performance**:
   - Do not rebuild `Path2D` objects in `drawMap()` — compile them once in `loadGeo()`.
   - Cache the static layer (`land`, `states`, `prov_bodies`, `lakes`, `rivers`, `borders`, `provBorders`) in an offscreen canvas when mode/zoom/DATA are unchanged, redrawing only overlays during pan/hover.
4. **Verification**: run `python -m unittest tests.test_feria_sim.TestFeriaSim.test_ui_templates_escape_dynamic_values tests.test_feria_sim.TestFeriaSim.test_web_http_endpoints -v`.
