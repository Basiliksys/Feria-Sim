# -*- coding: utf-8 -*-
"""Конструктор карт та редактор власних даних світу Ферії.

Дозволяє створювати нові карти з нуля (процедурні або чисте полотно),
редагувати держави, міста, ринки, провінції, торгові шляхи, маркери,
товари й рельєф (суходіл, озера, річки), а також імпортувати й експортувати
портативні JSON-пакети власних світів.
"""
import collections
import copy
import datetime
import json
import math
import os
import random
import re

from . import _accel as AC
from . import engine as E
from . import geography as GT
from . import importer as IM
from . import lore_data as LD
from . import politics as PO
from . import routes as RT
from . import worldgen as WG


MARKER_TYPES = {
    "volcano": "🌋",
    "ruins": "🏛",
    "dungeon": "⚔",
    "portal": "🌀",
    "mine": "⛏",
    "shrine": "⛩",
    "tower": "🗼",
    "camp": "⛺",
}

STATE_COLORS = [
    "#6b8fd4", "#d4736b", "#6bbd8f", "#d4b36b", "#9b72cf", "#5fb7c9",
    "#cf8359", "#87b85e", "#c96ea6", "#7a95ad", "#b89c4d", "#5b9e8e",
]

GOV_FORMS = [
    ("Kingdom", "Королівство"),
    ("Republic", "Республіка"),
    ("Empire", "Імперія"),
    ("Principality", "Князівство"),
    ("Duchy", "Герцогство"),
    ("Grand Duchy", "Велике герцогство"),
    ("Theocracy", "Теократія"),
    ("Free City", "Вільне місто"),
]


def _slugify(name):
    s = re.sub(r"[^\w\-]+", "_", str(name or "custom_world").strip(), flags=re.UNICODE)
    s = re.sub(r"_+", "_", s).strip("_")
    return (s or "custom_world")[:64]


def _safe_float(val, default=0.0, lo=None, hi=None):
    try:
        v = float(val)
    except (TypeError, ValueError, OverflowError):
        return default
    if not math.isfinite(v):
        return default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _safe_int(val, default=0, lo=None, hi=None):
    try:
        v = int(float(val))
    except (TypeError, ValueError, OverflowError):
        return default
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _pts_to_svg(pts, closed=True):
    """Конвертує список точок [[x, y], ...] або готовий SVG-рядок у шлях SVG."""
    if isinstance(pts, str):
        return pts.strip()
    if not isinstance(pts, (list, tuple)) or len(pts) < (3 if closed else 2):
        return ""
    coords = []
    for p in pts:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            coords.append((round(_safe_float(p[0], 0.0), 1), round(_safe_float(p[1], 0.0), 1)))
    if len(coords) < (3 if closed else 2):
        return ""
    head = f"M{coords[0][0]},{coords[0][1]}"
    body = "".join(f"L{x},{y}" for x, y in coords[1:])
    return f"{head}{body}{'Z' if closed else ''}"


def _svg_to_pts(d_str):
    """Витягує координати вершин із простого SVG-шляху для shapely-обробки."""
    if not isinstance(d_str, str):
        return []
    nums = [float(m.group(0)) for m in re.finditer(r"[-+]?\d+(?:\.\d+)?", d_str)]
    return [(nums[i], nums[i + 1]) for i in range(0, len(nums) - 1, 2)]


def _normalize_poly_item(item, closed=True):
    if isinstance(item, str):
        pts = _svg_to_pts(item)
        return [[round(x, 1), round(y, 1)] for x, y in pts] if len(pts) >= (3 if closed else 2) else []
    if isinstance(item, dict) and isinstance(item.get("pts"), (list, tuple)):
        item = item["pts"]
    if not isinstance(item, (list, tuple)):
        return []
    out = []
    for p in item:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            out.append([round(_safe_float(p[0], 0.0), 1), round(_safe_float(p[1], 0.0), 1)])
    return out if len(out) >= (3 if closed else 2) else []


def _point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def _dist_to_poly_edge(x, y, poly):
    best = 1e9
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i][0], poly[i][1]
        bx, by = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 <= 1e-9 else max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / l2))
        px, py = ax + t * dx, ay + t * dy
        d = math.hypot(x - px, y - py)
        if d < best:
            best = d
    return best


def _geom_to_svg_path(geom):
    """Перетворює shapely Polygon / MultiPolygon у SVG path."""
    if geom is None or geom.is_empty:
        return ""
    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    parts = []
    for p in polys:
        if p.geom_type != "Polygon" or p.is_empty:
            continue
        ext = list(p.exterior.coords)
        if len(ext) < 4:
            continue
        s = "M" + "L".join(f"{round(x, 1)},{round(y, 1)}" for x, y in ext[:-1]) + "Z"
        parts.append(s)
    return "".join(parts)


# ---------------------------------------------------------------------------
# Перебудова векторної геометрії
# ---------------------------------------------------------------------------
def rebuild_custom_geometry(sim, geo_path=None):
    """Перебудовує векторні контури суходолу, держав і провінцій з поточного світу."""
    w = sim.w
    meta = w.setdefault("meta", {})
    width = _safe_float(meta.get("width"), 1652.0, 200.0, 8000.0)
    height = _safe_float(meta.get("height"), 924.0, 200.0, 8000.0)
    cgeo = w.setdefault("custom_geo", {"land": [], "lakes": [], "rivers": []})

    land_polys = [p for p in (_normalize_poly_item(x, True) for x in (cgeo.get("land") or [])) if p]
    lake_polys = [p for p in (_normalize_poly_item(x, True) for x in (cgeo.get("lakes") or [])) if p]
    river_lines = [p for p in (_normalize_poly_item(x, False) for x in (cgeo.get("rivers") or [])) if p]

    # Якщо це існуюча Azgaar SVG-карта без кастомного рельєфу — зберігаємо її контури
    # і швидко добудовуємо лише нові держави, щоб не руйнувати узбережжя й не гальмувати на 900+ містах.
    if not meta.get("is_custom_world") and not (land_polys or lake_polys or river_lines) and geo_path and os.path.exists(geo_path):
        try:
            with open(geo_path, encoding="utf-8") as f:
                existing_geo = json.load(f)
            if isinstance(existing_geo, dict) and existing_geo.get("land"):
                ex_states = existing_geo.setdefault("states", {})
                by_state = collections.defaultdict(list)
                for b in sim.burgs.values():
                    by_state[str(b.get("state"))].append((_safe_float(b.get("x"), 0.0), _safe_float(b.get("y"), 0.0)))
                for sid_str in list(ex_states.keys()):
                    if int(sid_str) not in sim.states:
                        ex_states.pop(sid_str, None)
                for sid_str, pts in by_state.items():
                    if sid_str not in ex_states and pts:
                        hp = IM._hull_path_from_burgs(pts, pad=26.0)
                        if hp:
                            ex_states[sid_str] = hp
                IM.save_map_geo(existing_geo, geo_path)
                meta["map_rev"] = _safe_int(meta.get("map_rev"), 1, 1) + 1
                return existing_geo
        except Exception:
            pass

    land_paths = [_pts_to_svg(p, True) for p in land_polys if _pts_to_svg(p, True)]
    lake_paths = [_pts_to_svg(p, True) for p in lake_polys if _pts_to_svg(p, True)]
    river_paths = [_pts_to_svg(p, False) for p in river_lines if _pts_to_svg(p, False)]

    states_paths = {}
    borders = []
    state_polys_map = cgeo.get("state_polys") if isinstance(cgeo.get("state_polys"), dict) else {}
    for sid_k, polys_list in state_polys_map.items():
        if str(sid_k).isdigit() and int(sid_k) not in sim.states:
            continue
        items = polys_list if (isinstance(polys_list, list) and polys_list and isinstance(polys_list[0], list)
                               and polys_list[0] and isinstance(polys_list[0][0], list)) else [polys_list]
        parts = []
        for item in items:
            norm = _normalize_poly_item(item, True)
            if norm:
                svg_p = _pts_to_svg(norm, True)
                if svg_p:
                    parts.append(svg_p)
        if parts:
            joined = " ".join(parts)
            states_paths[str(sid_k)] = joined
            borders.append(joined)

    by_state = collections.defaultdict(list)
    all_pts = []
    for b in sim.burgs.values():
        pt = (_safe_float(b.get("x"), width * 0.5), _safe_float(b.get("y"), height * 0.5))
        by_state[b.get("state")].append(pt)
        all_pts.append((pt[0], pt[1], b.get("state")))

    used_shapely = bool(states_paths) and all(str(sid) in states_paths for sid in by_state)
    if not used_shapely and AC.HAS_SHAPELY and 1 <= len(all_pts) <= 250:
        try:
            from shapely.geometry import MultiPoint, Point, Polygon, box
            from shapely.ops import unary_union, voronoi_diagram

            frame = box(0, 0, width, height)
            land_geoms = []
            for poly in land_polys:
                pg = Polygon(poly)
                if not pg.is_valid:
                    pg = pg.buffer(0)
                if not pg.is_empty:
                    land_geoms.append(pg.intersection(frame))
            if land_geoms:
                land_union = unary_union(land_geoms)
            else:
                pts_union = unary_union([MultiPoint([(x, y) for x, y, _ in all_pts]).buffer(46.0)])
                land_union = pts_union.intersection(frame)
                if not land_paths:
                    lp = _geom_to_svg_path(land_union)
                    if lp:
                        land_paths = [lp]

            # Унікальні точки міст для діаграми Вороного
            unique_pts = {}
            for x, y, sid in all_pts:
                key = (round(x, 2), round(y, 2))
                if key not in unique_pts:
                    unique_pts[key] = sid
            if len(unique_pts) >= 2:
                pts_list = [(Point(xy), sid) for xy, sid in unique_pts.items()]
                mp = MultiPoint([pt for pt, _ in pts_list])
                vor = voronoi_diagram(mp, envelope=frame, edges=False)
                state_cells = collections.defaultdict(list)
                for cell in vor.geoms:
                    for idx, (pt_obj, sid) in enumerate(pts_list):
                        if cell.contains(pt_obj):
                            clipped = cell.intersection(land_union)
                            if not clipped.is_empty:
                                state_cells[sid].append(clipped)
                            pts_list.pop(idx)
                            break
                for sid, geoms in state_cells.items():
                    if str(sid) in states_paths or not geoms:
                        continue
                    merged = unary_union(geoms)
                    svg_p = _geom_to_svg_path(merged)
                    if svg_p:
                        states_paths[str(sid)] = svg_p
                        borders.append(svg_p)
                used_shapely = bool(states_paths)
            elif len(by_state) == 1:
                only_sid = next(iter(by_state))
                if str(only_sid) not in states_paths:
                    svg_p = _geom_to_svg_path(land_union)
                    if svg_p:
                        states_paths[str(only_sid)] = svg_p
                        borders.append(svg_p)
                used_shapely = True
        except Exception:
            used_shapely = bool(states_paths) and all(str(sid) in states_paths for sid in by_state)

    if not used_shapely:
        for sid, pts in by_state.items():
            if str(sid) in states_paths:
                continue
            p = IM._hull_path_from_burgs(pts, pad=26.0)
            if p:
                states_paths[str(sid)] = p
                borders.append(p)
        if not land_paths and all_pts:
            p_land = IM._hull_path_from_burgs([(x, y) for x, y, _ in all_pts], pad=40.0)
            if p_land:
                land_paths.append(p_land)

    prov_borders = []
    prov_bodies = IM._build_province_bodies(w, states_paths, prov_borders)
    geo = dict(
        width=width,
        height=height,
        land=land_paths,
        lakes=lake_paths,
        rivers=river_paths,
        states=states_paths,
        borders=borders,
        prov_borders=prov_borders,
        prov_bodies=prov_bodies,
    )
    if geo_path:
        IM.save_map_geo(geo, geo_path)
    meta["map_rev"] = _safe_int(meta.get("map_rev"), 1, 1) + 1
    return geo


# ---------------------------------------------------------------------------
# Генератор нової карти (Procedural або Blank)
# ---------------------------------------------------------------------------
def _make_continent_poly(rng, cx, cy, rx, ry, points=20):
    pts = []
    phase = rng.uniform(0, math.tau)
    harm2 = rng.uniform(0.08, 0.22)
    harm3 = rng.uniform(0.05, 0.16)
    for i in range(points):
        ang = math.tau * i / points
        wobble = 1.0 + harm2 * math.sin(2 * ang + phase) + harm3 * math.cos(3 * ang - phase * 0.7) + rng.uniform(-0.1, 0.1)
        x = round(cx + math.cos(ang) * rx * wobble, 1)
        y = round(cy + math.sin(ang) * ry * wobble, 1)
        pts.append([x, y])
    return pts


def _random_city_name(rng, culture_name="Wildlands"):
    syllables = LD.CULTURE_SYLLABLES.get(culture_name) or LD.CULTURE_SYLLABLES["Wildlands"]
    a, b = syllables
    return (rng.choice(a) + rng.choice(b)).capitalize()


def create_custom_world(params, maps_dir=None):
    """Створює новий кастомний світ (процедурний або чисте полотно) і повертає (Sim, map_path)."""
    p = params if isinstance(params, dict) else {}
    world_name = str(p.get("name") or "Новий Світ").strip() or "Новий Світ"
    template = str(p.get("template") or "procedural").strip().lower()
    if template not in ("procedural", "blank"):
        template = "procedural"

    width = _safe_int(p.get("width"), 1652, 600, 4000)
    height = _safe_int(p.get("height"), 924, 400, 2500)
    seed = _safe_int(p.get("seed"), 42, -999999, 999999)
    year = _safe_int(p.get("year"), 1000, -50000, 50000)
    era = str(p.get("era") or LD.ERA_SHORT).strip() or LD.ERA_SHORT
    lat_n = _safe_float(p.get("lat_n"), 55.0, -85.0, 85.0)
    lat_s = _safe_float(p.get("lat_s"), -25.0, -85.0, 85.0)
    if lat_s >= lat_n:
        lat_s = lat_n - 20.0

    is_blank = template == "blank"
    n_continents = _safe_int(p.get("continents"), 1 if is_blank else 2, 1, 6)
    n_states = _safe_int(p.get("states_count"), 1 if is_blank else 6, 1, 30)
    n_burgs = _safe_int(p.get("burgs_count"), 1 if is_blank else max(n_states * 4, 18), n_states, 160)
    save_to_library = bool(p.get("save_to_library", True))

    rng = random.Random(seed)
    land_polys = []
    for ci in range(n_continents):
        if is_blank:
            cx, cy = width * 0.5, height * 0.5
            rx, ry = width * 0.36, height * 0.34
        else:
            cols = max(1, math.ceil(math.sqrt(n_continents)))
            rows = max(1, math.ceil(n_continents / cols))
            col = ci % cols
            row = ci // cols
            cell_w = width / cols
            cell_h = height / rows
            cx = (col + 0.5) * cell_w + rng.uniform(-0.08, 0.08) * cell_w
            cy = (row + 0.5) * cell_h + rng.uniform(-0.08, 0.08) * cell_h
            rx = min(cell_w * 0.38, width * 0.35)
            ry = min(cell_h * 0.36, height * 0.35)
        pts = _make_continent_poly(rng, cx, cy, rx, ry, points=18 if is_blank else 22)
        for pt in pts:
            pt[0] = round(_safe_float(pt[0], cx, 40.0, width - 40.0), 1)
            pt[1] = round(_safe_float(pt[1], cy, 40.0, height - 40.0), 1)
        land_polys.append(pts)

    lakes_polys = []
    river_lines = []
    if not is_blank:
        for lp in land_polys:
            xs = [pt[0] for pt in lp]
            ys = [pt[1] for pt in lp]
            mx = sum(xs) / len(xs)
            my = sum(ys) / len(ys)
            if rng.random() < 0.7:
                lk = _make_continent_poly(rng, mx + rng.uniform(-35, 35), my + rng.uniform(-25, 25),
                                          rng.uniform(18, 36), rng.uniform(14, 28), points=10)
                if all(_point_in_poly(pt[0], pt[1], lp) for pt in lk):
                    lakes_polys.append(lk)
            # Річка від центру материка до узбережжя
            edge_pt = rng.choice(lp)
            mid_x = (mx + edge_pt[0]) * 0.5 + rng.uniform(-35, 35)
            mid_y = (my + edge_pt[1]) * 0.5 + rng.uniform(-25, 25)
            river_lines.append([
                [round(mx, 1), round(my, 1)],
                [round(mid_x, 1), round(mid_y, 1)],
                [round(edge_pt[0], 1), round(edge_pt[1], 1)],
            ])

    # Культури
    cult_names = list(LD.CULTURE_SYLLABLES.keys())
    cultures = [{"i": 0, "name": "Wildlands", "type": "Generic"}]
    for idx in range(1, min(6, n_states + 1)):
        cname = cult_names[(idx - 1) % len(cult_names)]
        cultures.append({"i": idx, "name": cname, "type": "Generic"})

    # Держави
    states_raw = [{"i": 0, "name": "Neutrals", "fullName": "Neutrals", "form": "Lands", "color": "#808080"}]
    used_names = set()
    for sid in range(1, n_states + 1):
        cult = cultures[1 + ((sid - 1) % (len(cultures) - 1))]
        base = "Аурелія" if is_blank and sid == 1 else LD.translit(_random_city_name(rng, cult["name"]))
        while base in used_names:
            base = LD.translit(_random_city_name(rng, cult["name"]))
        used_names.add(base)
        en_form, uk_form = GOV_FORMS[(sid - 1) % len(GOV_FORMS)]
        states_raw.append({
            "i": sid,
            "name": base,
            "fullName": f"{en_form} of {base}",
            "form": en_form,
            "uk_form": uk_form,
            "color": STATE_COLORS[(sid - 1) % len(STATE_COLORS)],
            "culture": cult["i"],
            "capital": sid,
            "neighbors": [],
            "diplomacy": ["x"] * (n_states + 1),
            "rural": round(rng.uniform(40, 140), 1),
            "urban": round(rng.uniform(15, 65), 1),
            "burgs": 0,
            "treasury": round(rng.uniform(250, 900), 1),
        })

    # Міста (спочатку по 1 столиці для кожної держави, потім решта міст)
    burgs_raw = [{}]
    provinces_raw = [0]
    city_coords = []

    def pick_point_in_land(fi, prefer_coast=False):
        poly = land_polys[fi]
        xs = [pt[0] for pt in poly]
        ys = [pt[1] for pt in poly]
        x0, x1 = min(xs) + 12, max(xs) - 12
        y0, y1 = min(ys) + 12, max(ys) - 12
        for _ in range(120):
            if prefer_coast:
                anchor = rng.choice(poly)
                cx = sum(xs) / len(xs)
                cy = sum(ys) / len(ys)
                tx = anchor[0] + (cx - anchor[0]) * rng.uniform(0.06, 0.16)
                ty = anchor[1] + (cy - anchor[1]) * rng.uniform(0.06, 0.16)
            else:
                tx = rng.uniform(x0, max(x0 + 1, x1))
                ty = rng.uniform(y0, max(y0 + 1, y1))
            if not _point_in_poly(tx, ty, poly):
                continue
            if any(math.hypot(tx - ox, ty - oy) < (24 if is_blank else 34) for ox, oy in city_coords):
                continue
            return round(tx, 1), round(ty, 1), _dist_to_poly_edge(tx, ty, poly)
        cx = round(sum(xs) / len(xs), 1)
        cy = round(sum(ys) / len(ys), 1)
        return cx, cy, _dist_to_poly_edge(cx, cy, poly)

    features = [{"i": 0}] + [{"i": idx + 1, "land": True, "type": "continent", "name": f"Материк {idx + 1}"}
                              for idx in range(len(land_polys))]

    # Столиці
    for sid in range(1, n_states + 1):
        fi = (sid - 1) % len(land_polys)
        x, y, edge_d = pick_point_in_land(fi, prefer_coast=(not is_blank and rng.random() < 0.45))
        city_coords.append((x, y))
        cname = "Першоград" if (is_blank and sid == 1) else LD.translit(_random_city_name(rng))
        pop_k = round(rng.uniform(18.0, 48.0), 2) if not is_blank else 20.0
        is_port = 1 if edge_d <= 28.0 else 0
        burgs_raw.append({
            "i": sid, "name": cname, "state": sid, "province": sid, "culture": states_raw[sid]["culture"],
            "feature": fi + 1, "x": x, "y": y, "capital": 1, "port": is_port, "population": pop_k,
            "walls": 1, "citadel": 1, "temple": 1, "plaza": 1, "market": sid,
        })
        provinces_raw.append({
            "i": sid, "name": f"Столична земля {cname}", "fullName": f"Провінція {cname}",
            "form": "Столичний округ", "state": sid, "center": sid, "burg": sid,
            "color": states_raw[sid]["color"], "burgs": [sid],
        })

    # Звичайні міста
    for bid in range(n_states + 1, n_burgs + 1):
        sid = 1 + ((bid - 1) % n_states)
        cap = burgs_raw[sid]
        fi = cap["feature"] - 1
        prefer_coast = rng.random() < 0.35
        # Намагаємось ставити неподалік від столиці тієї ж держави
        poly = land_polys[fi]
        bx = by = edge_d = None
        for _ in range(50):
            ang = rng.uniform(0, math.tau)
            dist = rng.uniform(45, 220)
            tx = cap["x"] + math.cos(ang) * dist
            ty = cap["y"] + math.sin(ang) * dist
            if _point_in_poly(tx, ty, poly) and all(math.hypot(tx - ox, ty - oy) >= 28 for ox, oy in city_coords):
                bx, by = round(tx, 1), round(ty, 1)
                edge_d = _dist_to_poly_edge(bx, by, poly)
                break
        if bx is None:
            bx, by, edge_d = pick_point_in_land(fi, prefer_coast=prefer_coast)
        city_coords.append((bx, by))
        cname = LD.translit(_random_city_name(rng))
        pop_k = round(rng.uniform(3.0, 22.0), 2)
        is_port = 1 if edge_d <= 28.0 else 0
        pid = sid
        if len(provinces_raw) <= n_states + n_states and rng.random() < 0.35:
            pid = len(provinces_raw)
            provinces_raw.append({
                "i": pid, "name": f"Край {cname}", "fullName": f"Провінція {cname}",
                "form": rng.choice(["Графство", "Марка", "Баронство", "Земля"]),
                "state": sid, "center": bid, "burg": bid, "color": states_raw[sid]["color"], "burgs": [bid],
            })
        else:
            provinces_raw[pid]["burgs"].append(bid)
        burgs_raw.append({
            "i": bid, "name": cname, "state": sid, "province": pid, "culture": states_raw[sid]["culture"],
            "feature": fi + 1, "x": bx, "y": by, "capital": 0, "port": is_port, "population": pop_k,
            "walls": 1 if pop_k > 10 else 0, "citadel": 0, "temple": 1 if pop_k > 8 else 0, "plaza": 1,
        })

    # Синтетичні клітинки для біомів і сільського населення
    c_biome, c_state, c_culture, c_burg, c_prov = [], [], [], [], []
    for b in burgs_raw[1:]:
        # Кожному місту додаємо по 4 навколишніх клітинки, щоб економіка мала реалістичну сировину
        norm_y = b["y"] / max(height, 1)
        abs_lat = abs(lat_n - (lat_n - lat_s) * norm_y)
        if abs_lat > 52:
            bi_base = 8
        elif abs_lat < 18:
            bi_base = 7
        else:
            bi_base = rng.choice([4, 5, 6, 4])
        for _ in range(4):
            c_biome.append(bi_base)
            c_state.append(b["state"])
            c_culture.append(b["culture"])
            c_burg.append(b["i"])
            c_prov.append(b["province"])

    markers_raw = []
    if not is_blank:
        marker_kinds = ["ruins", "dungeon", "mine", "shrine", "tower", "volcano"]
        for mi in range(min(8, max(2, n_states))):
            fi = mi % len(land_polys)
            mx, my, _ = pick_point_in_land(fi, prefer_coast=False)
            mtype = marker_kinds[mi % len(marker_kinds)]
            markers_raw.append({
                "i": mi + 1,
                "type": mtype,
                "icon": MARKER_TYPES.get(mtype, "📍"),
                "name": f"{_random_city_name(rng)} ({mtype})",
                "x": mx,
                "y": my,
                "notes": "Згенерована локація пригод",
            })

    fmg_doc = {
        "info": {
            "version": "feria-custom-1.0",
            "mapName": world_name,
            "width": width,
            "height": height,
            "seed": str(seed),
            "exportedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
        "settings": {
            "mapName": world_name,
            "width": width,
            "height": height,
            "distanceUnit": "km",
            "distanceScale": 3.0,
            "mapCoordinates": {"latN": lat_n, "latS": lat_s},
        },
        "mapCoordinates": {"latN": lat_n, "latS": lat_s},
        "pack": {
            "features": features,
            "cultures": cultures,
            "states": states_raw,
            "burgs": burgs_raw,
            "religions": [{"i": 0, "name": "No religion"}],
            "provinces": provinces_raw,
            "markers": markers_raw,
            "routes": [],
            "cells": {
                "biome": c_biome,
                "state": c_state,
                "culture": c_culture,
                "burg": c_burg,
                "province": c_prov,
            },
        },
        "feria_custom_geo": {
            "land": land_polys,
            "lakes": lakes_polys,
            "rivers": river_lines,
        },
    }

    slug = _slugify(world_name)
    saved_path = None
    tmp_path = None
    if maps_dir:
        os.makedirs(maps_dir, exist_ok=True)
        fname = f"{slug}.json"
        target_path = os.path.join(maps_dir, fname)
        if save_to_library:
            with open(target_path, "w", encoding="utf-8") as f:
                json.dump(fmg_doc, f, ensure_ascii=False, indent=2)
            saved_path = target_path
            imp_path = target_path
        else:
            tmp_path = os.path.join(maps_dir, f".tmp_{slug}_{seed}.json")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(fmg_doc, f, ensure_ascii=False)
            imp_path = tmp_path
    else:
        import tempfile
        fd, tmp_path = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(fmg_doc, f, ensure_ascii=False)
        imp_path = tmp_path

    try:
        imp = IM.import_map(imp_path)
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

    world = WG.build_world(imp, seed=seed, start_year=year, era=era)
    world["custom_geo"] = copy.deepcopy(fmg_doc["feria_custom_geo"])
    world.setdefault("meta", {})["source_file"] = os.path.basename(saved_path) if saved_path else f"{slug}.json"
    world["meta"]["world_name"] = world_name
    world["meta"]["is_custom_world"] = True
    world["meta"]["template"] = template
    world["meta"]["map_rev"] = 1
    # Відновлюємо українські назви форм правління, якщо задано
    for sid, st in world["states"].items():
        raw_st = next((x for x in states_raw if x.get("i") == sid), None)
        if raw_st and raw_st.get("uk_form"):
            st["gov_text"] = raw_st["uk_form"]
            st["uk"] = f"{raw_st['uk_form']} {st['name']}"
    # Збагачуємо маркери для конструктора
    for idx, mk in enumerate(world.get("markers", [])):
        mk.setdefault("id", idx + 1)
        mtype = str(mk.get("type", "ruins")).lower()
        mk.setdefault("icon", MARKER_TYPES.get(mtype, "📍"))
        mk.setdefault("notes", "")

    sim = E.Sim(world, seed=seed)
    WG.calibrate(sim, log=lambda *a, **k: None, warm_iters=8 if is_blank else 14, months_per=2)
    sim.build_runtime()
    sim.refresh_ownership()
    PO._ensure_valid_capitals(sim)
    PO.refresh_neighbors(sim)
    return sim, saved_path


# ---------------------------------------------------------------------------
# Повний CRUD сутностей світу
# ---------------------------------------------------------------------------
def _sync_after_mutation(sim, geo_path=None, rebuild_geo=True):
    sim.build_runtime()
    sim.refresh_ownership()
    PO._ensure_valid_capitals(sim)
    PO.refresh_neighbors(sim)
    if rebuild_geo:
        sim.w["geography"] = GT.build_geography(sim.w)
        sim.geography = sim.w["geography"]
        rebuild_custom_geometry(sim, geo_path=geo_path)


def _rebuild_edges_preserving_custom(sim):
    """Перебудовує планарні ребра з урахуванням усіх існуючих ринків і збережених кастомних доріг."""
    old_by_pair = {}
    for e in sim.edges:
        pair = (min(e["a"], e["b"]), max(e["a"], e["b"]))
        old_by_pair[pair] = e
    mk_center = {mid: sim.burgs[m["center"]] for mid, m in sim.markets.items() if m.get("center") in sim.burgs}
    valid_markets = {mid: m for mid, m in sim.markets.items() if mid in mk_center}
    new_edges = RT.build_geographic_edges(valid_markets, mk_center, {}) if len(valid_markets) > 1 else []
    seen = set()
    merged = []
    for e in new_edges:
        pair = (min(e["a"], e["b"]), max(e["a"], e["b"]))
        seen.add(pair)
        prev = old_by_pair.get(pair)
        if prev and prev.get("custom"):
            merged.append(prev)
        else:
            if prev:
                e["kind"] = prev.get("kind", e.get("kind"))
                e["condition"] = prev.get("condition", 100.0)
            merged.append(e)
    for pair, prev in old_by_pair.items():
        if pair not in seen and prev.get("custom") and prev["a"] in valid_markets and prev["b"] in valid_markets:
            merged.append(prev)
    sim.w["edges"] = merged
    sim.edges = merged
    for m in sim.markets.values():
        m["edges"] = []
    for i, e in enumerate(merged):
        sim.markets[e["a"]]["edges"].append(i)
        sim.markets[e["b"]]["edges"].append(i)
    RT.ensure_highways(sim, rebuild=True)


def _resolve_good_ids(sim, items):
    """Перетворює список ID або назв товарів на валідні ID товарів симуляції."""
    if isinstance(items, str):
        items = [x.strip() for x in items.split(",") if x.strip()]
    if not isinstance(items, (list, tuple)):
        return []
    name_map = {}
    for gid, g in sim.goods.items():
        name_map[str(gid).lower()] = gid
        name_map[str(g.get("name", "")).lower()] = gid
        uk_g = LD.GOODS_UK.get(gid)
        if uk_g:
            name_map[uk_g.lower()] = gid
    out = []
    for x in items:
        key = str(x).strip().lower()
        if key in name_map and name_map[key] not in out:
            out.append(name_map[key])
        elif str(x).isdigit() and int(x) in sim.goods and int(x) not in out:
            out.append(int(x))
    return out


def _crud_state(sim, action, data):
    states = sim.states
    if action == "create":
        sid = max(states.keys(), default=0) + 1
        uk_name = str(data.get("uk") or data.get("name") or f"Держава #{sid}").strip()
        raw_name = str(data.get("name") or uk_name).strip()
        gov = str(data.get("gov_text") or data.get("form") or "Королівство").strip()
        color = str(data.get("color") or STATE_COLORS[(sid - 1) % len(STATE_COLORS)]).strip()
        if not re.fullmatch(r"#[0-9a-fA-F]{3,8}", color):
            color = STATE_COLORS[(sid - 1) % len(STATE_COLORS)]
        ruler_name = str(data.get("ruler_name") or f"Правитель {raw_name}").strip()
        dynasty = str(data.get("dynasty") or f"Дім {raw_name.split()[-1]}").strip()
        treasury = _safe_float(data.get("treasury"), 450.0, 0.0, 1e9)
        poll_tax = _safe_float(data.get("poll_tax"), 0.8, 0.05, 10.0)
        sales_tax = _safe_float(data.get("sales_tax"), 0.06, 0.0, 0.5)
        continent = str(data.get("continent") or "Кірос").strip()
        coins = str(data.get("coins") or "Золота корона").strip()
        lore = str(data.get("lore") or "").strip()

        army_init = {"infantry": 800, "archers": 250, "cavalry": 120}
        states[sid] = dict(
            id=sid, name=raw_name, full_name=f"{gov} {raw_name}", form=gov, gov_text=gov,
            uk=uk_name, prefix_uk=gov, color=color, continent=continent, known=False,
            coins=coins, lore=lore, landmass=continent, culture=1, culture_name="Wildlands",
            religion=0, religion_name="—", diplo_labels={},
            capital=None, neighbors=[], relations={oid: 0 for oid in states},
            rural_k=30.0, urban_k=10.0, treasury_map=treasury, treasury=treasury,
            rev0=50.0, rev=50.0, exp=25.0, gdp=120.0, pop=15000.0, debt=0.0,
            stability=70.0, legitimacy=78.0, readiness=1.0, tech=1.0, prod_dev=1.0,
            food_sat=1.0, lux_sat=1.0, war_exhaustion=0.0, truce={},
            poll_tax=poll_tax, sales_tax=sales_tax, tax_mult=1.0,
            alert=1.0, war_power=1.0, army=dict(army_init), army0=dict(army_init),
            mercs=[], army_cost=0.02, pop_cache=15000.0, extinct=False,
            ruler=dict(name=ruler_name, age=34, traits=["Прагматик"], collective=False,
                       dynasty=dynasty, heir=None, consort_state=None),
        )
        for oid in states:
            if oid != sid:
                sim.w.setdefault("relations", {}).setdefault(min(oid, sid), {})[max(oid, sid)] = 0.0

        # Якщо передали координати або назву столиці — одразу створюємо місто-столицю
        cap_name = str(data.get("capital_name") or "").strip()
        if data.get("create_capital", bool(cap_name or ("x" in data and "y" in data))):
            cap_x = _safe_float(data.get("x"), _safe_float(sim.w["meta"].get("width"), 1652.0) * 0.5, 10.0, 8000.0)
            cap_y = _safe_float(data.get("y"), _safe_float(sim.w["meta"].get("height"), 924.0) * 0.5, 10.0, 8000.0)
            _crud_burg(sim, "create", dict(
                uk=cap_name or f"Столиця {uk_name}",
                state=sid, x=cap_x, y=cap_y,
                pop=_safe_float(data.get("capital_pop"), 15.0, 0.2, 5000.0),
                capital=True, port=bool(data.get("capital_port", False)),
                walls=True, create_market=True,
            ))
        sim.log("politics", f"На карті світу постала нова держава: {uk_name}.", state=sid, sev=2)
        return dict(ok=True, id=sid, message=f"Державу «{uk_name}» створено (#{sid}).")

    sid = _safe_int(data.get("id"), -1)
    if sid not in states:
        return dict(error=f"Державу #{sid} не знайдено")
    st = states[sid]
    if action == "update":
        if data.get("uk"):
            st["uk"] = str(data["uk"]).strip()
        if data.get("name"):
            st["name"] = str(data["name"]).strip()
        if data.get("gov_text"):
            st["gov_text"] = str(data["gov_text"]).strip()
            st["form"] = st["gov_text"]
        if data.get("color") and re.fullmatch(r"#[0-9a-fA-F]{3,8}", str(data["color"]).strip()):
            st["color"] = str(data["color"]).strip()
        if "continent" in data and data["continent"] is not None:
            st["continent"] = str(data["continent"]).strip() or st["continent"]
        if "coins" in data and data["coins"] is not None:
            st["coins"] = str(data["coins"]).strip() or st["coins"]
        if "lore" in data and data["lore"] is not None:
            st["lore"] = str(data["lore"])
        for nf, lo, hi in (("treasury", 0.0, 1e9), ("debt", 0.0, 1e9), ("stability", 0.0, 100.0),
                           ("legitimacy", 0.0, 100.0), ("poll_tax", 0.01, 20.0), ("sales_tax", 0.0, 0.8)):
            if nf in data and data[nf] is not None and data[nf] != "":
                st[nf] = _safe_float(data[nf], st.get(nf, 0.0), lo, hi)
        if data.get("ruler_name"):
            st.setdefault("ruler", {})["name"] = str(data["ruler_name"]).strip()
        if data.get("dynasty"):
            st.setdefault("ruler", {})["dynasty"] = str(data["dynasty"]).strip()
        if data.get("capital") is not None and str(data["capital"]).strip():
            cap_id = _safe_int(data["capital"], -1)
            if cap_id in sim.burgs:
                old_cap = sim.burgs.get(st.get("capital"))
                if old_cap:
                    old_cap["capital"] = False
                sim.burgs[cap_id]["capital"] = True
                sim.burgs[cap_id]["state"] = sid
                st["capital"] = cap_id
        return dict(ok=True, id=sid, message=f"Дані держави «{st['uk']}» оновлено.")

    if action == "delete":
        if len(states) <= 1:
            return dict(error="Не можна видалити єдину державу світу")
        target_sid = _safe_int(data.get("target_state_id"), -1)
        if target_sid not in states or target_sid == sid:
            target_sid = next(k for k in sorted(states) if k != sid)
        removed_name = st["uk"]
        for b in sim.burgs.values():
            if b.get("state") == sid:
                b["state"] = target_sid
                b["capital"] = False
        for pr in sim.provinces.values():
            if pr.get("state") == sid:
                pr["state"] = target_sid
        del states[sid]
        for ost in states.values():
            if isinstance(ost.get("relations"), dict):
                ost["relations"].pop(sid, None)
        sim.w["wars"] = [
            wr for wr in sim.w.get("wars", [])
            if sid not in wr.get("attackers", []) and sid not in wr.get("defenders", [])
        ]
        sim.w["pacts"] = [pt for pt in sim.w.get("pacts", []) if sid not in (pt.get("a"), pt.get("b"))]
        return dict(ok=True, id=sid, message=f"Державу «{removed_name}» видалено; її володіння передано {states[target_sid]['uk']}.")
    return dict(error=f"Невідома дія: {action}")


def _crud_burg(sim, action, data):
    burgs = sim.burgs
    if action == "create":
        if not sim.states:
            return dict(error="Спочатку створіть хоча б одну державу")
        bid = max(burgs.keys(), default=0) + 1
        sid = _safe_int(data.get("state"), next(iter(sim.states)))
        if sid not in sim.states:
            sid = next(iter(sim.states))
        meta_w = _safe_float(sim.w["meta"].get("width"), 1652.0)
        meta_h = _safe_float(sim.w["meta"].get("height"), 924.0)
        x = round(_safe_float(data.get("x"), meta_w * 0.5, 5.0, meta_w - 5.0), 1)
        y = round(_safe_float(data.get("y"), meta_h * 0.5, 5.0, meta_h - 5.0), 1)
        uk_name = str(data.get("uk") or data.get("name") or f"Місто #{bid}").strip()
        raw_name = str(data.get("name") or uk_name).strip()
        pop_in = _safe_float(data.get("pop"), 8.0, 0.1, 1e7)
        pop_val = pop_in if pop_in >= 200.0 else pop_in * 1000.0
        rural_in = _safe_float(data.get("rural"), pop_val * 0.85, 0.0, 1e7)
        is_cap = bool(data.get("capital", False))
        is_port = bool(data.get("port", False))
        has_walls = bool(data.get("walls", pop_val >= 8000))
        has_citadel = bool(data.get("citadel", is_cap))

        if is_cap:
            old_cap = sim.burgs.get(sim.states[sid].get("capital"))
            if old_cap:
                old_cap["capital"] = False
            sim.states[sid]["capital"] = bid

        # Провінція
        pid = _safe_int(data.get("province"), -1)
        if pid not in sim.provinces or sim.provinces[pid].get("state") != sid:
            state_provs = [pr for pr in sim.provinces.values() if pr.get("state") == sid]
            if state_provs:
                pid = min(
                    state_provs,
                    key=lambda pr: math.hypot(
                        x - sim.burgs.get(pr.get("burg"), {}).get("x", x),
                        y - sim.burgs.get(pr.get("burg"), {}).get("y", y),
                    ),
                )["id"]
            else:
                pid = max(sim.provinces.keys(), default=0) + 1
                sim.provinces[pid] = dict(
                    id=pid, name=uk_name, full_name=f"Провінція {uk_name}", uk=f"Провінція {uk_name}",
                    form="Провінція", form_uk="Провінція", state=sid, core_state=sid,
                    occupied_by=None, siege=0.0, assimilation=0, center=bid, burg=bid,
                    color=sim.states[sid]["color"], burgs=[bid], specialty=None, lore="",
                    blazon="",
                    governor=dict(name=f"Намісник {uk_name}", title="Намісник", age=38,
                                  traits=["Ощадливий", "Спокійний"], loyalty=72, ambition=35),
                )

        # Виробництво сировини
        raw_dict = {}
        for gid in _resolve_good_ids(sim, data.get("raw")):
            raw_dict[gid] = round(max(6.0, (pop_val / 1000.0) * 2.4), 1)
        if not raw_dict:
            default_gid = LD.GOOD_IDS.get("grain", next(iter(sim.goods), 1))
            if default_gid in sim.goods:
                raw_dict[default_gid] = round(max(8.0, (pop_val / 1000.0) * 2.0), 1)

        craft_list = []
        for gid in _resolve_good_ids(sim, data.get("crafts")):
            gd = sim.goods.get(gid)
            if not gd:
                continue
            rec = gd["recipes"][0] if gd.get("recipes") else {}
            craft_list.append(dict(good=gid, units=round(max(3.0, pop_val / 1200.0), 1), recipe=dict(rec)))

        blds = []
        if isinstance(data.get("buildings"), list):
            valid_blds = set(getattr(LD, "BUILDINGS_CATALOG", {}))
            blds = [str(x) for x in data["buildings"] if str(x) in valid_blds]
        if has_citadel and "citadel_fort" not in blds:
            blds.append("citadel_fort")

        # Ринок
        state_markets = [m for m in sim.markets.values() if sim.burgs.get(m.get("center"), {}).get("state") == sid]
        make_market = bool(data.get("create_market", not bool(state_markets)))
        mk_id = _safe_int(data.get("market"), -1)
        if make_market or mk_id not in sim.markets:
            if make_market or not sim.markets:
                mk_id = max(sim.markets.keys(), default=0) + 1
                sim.markets[mk_id] = dict(
                    id=mk_id, center=bid, name=raw_name, uk=uk_name,
                    capital=E.seed_market_capital(pop_val),
                    stock={g: 10.0 for g in sim.goods},
                    price={g: sim.goods[g]["value"] for g in sim.goods},
                    burgs=[bid], edges=[], shop_reserved={}, want={},
                )
            else:
                best_m = min(
                    sim.markets.values(),
                    key=lambda m: math.hypot(
                        x - sim.burgs.get(m["center"], {}).get("x", x),
                        y - sim.burgs.get(m["center"], {}).get("y", y),
                    ),
                )
                mk_id = best_m["id"]
                best_m.setdefault("burgs", []).append(bid)
        else:
            sim.markets[mk_id].setdefault("burgs", []).append(bid)

        burgs[bid] = dict(
            id=bid, name=raw_name, uk=uk_name, state=sid, core_state=sid, occupied_by=None,
            province=pid, culture=sim.states[sid].get("culture", 1), feature=1,
            x=x, y=y, capital=is_cap, port=is_port, walls=has_walls, citadel=has_citadel,
            temple=True, plaza=True, pop=pop_val, rural=rural_in, pop0=pop_val + rural_in,
            market=mk_id, raw=raw_dict, craft=craft_list, sat={}, buildings=blds,
        )
        if bid not in sim.provinces[pid].setdefault("burgs", []):
            sim.provinces[pid]["burgs"].append(bid)
        _rebuild_edges_preserving_custom(sim)
        sim.log("economy", f"Засновано місто {uk_name} ({sim.states[sid]['uk']}).", state=sid, sev=1)
        return dict(ok=True, id=bid, market_id=mk_id, message=f"Місто «{uk_name}» створено (#{bid}).")

    bid = _safe_int(data.get("id"), -1)
    if bid not in burgs:
        return dict(error=f"Місто #{bid} не знайдено")
    b = burgs[bid]
    if action == "update":
        meta_w = _safe_float(sim.w["meta"].get("width"), 1652.0)
        meta_h = _safe_float(sim.w["meta"].get("height"), 924.0)
        if data.get("uk"):
            b["uk"] = str(data["uk"]).strip()
            if b.get("market") in sim.markets and sim.markets[b["market"]].get("center") == bid:
                sim.markets[b["market"]]["uk"] = b["uk"]
        if data.get("name"):
            b["name"] = str(data["name"]).strip()
        coords_changed = False
        if "x" in data and data["x"] is not None and data["x"] != "":
            b["x"] = round(_safe_float(data["x"], b["x"], 5.0, meta_w - 5.0), 1)
            coords_changed = True
        if "y" in data and data["y"] is not None and data["y"] != "":
            b["y"] = round(_safe_float(data["y"], b["y"], 5.0, meta_h - 5.0), 1)
            coords_changed = True
        if "state" in data and data["state"] is not None and data["state"] != "":
            new_sid = _safe_int(data["state"], b["state"])
            if new_sid in sim.states and new_sid != b["state"]:
                if b.get("capital") and sim.states[b["state"]].get("capital") == bid:
                    sim.states[b["state"]]["capital"] = None
                    b["capital"] = False
                b["state"] = new_sid
                b["core_state"] = new_sid
        if "pop" in data and data["pop"] is not None and data["pop"] != "":
            p_in = _safe_float(data["pop"], b["pop"], 0.1, 1e7)
            b["pop"] = p_in if p_in >= 200.0 else p_in * 1000.0
        if "rural" in data and data["rural"] is not None and data["rural"] != "":
            r_in = _safe_float(data["rural"], b["rural"], 0.0, 1e7)
            b["rural"] = r_in if (r_in >= 200.0 or r_in == 0.0) else r_in * 1000.0
        for bf in ("port", "walls", "citadel"):
            if bf in data and data[bf] is not None:
                b[bf] = bool(data[bf])
        if data.get("capital"):
            st = sim.states[b["state"]]
            old_cap = sim.burgs.get(st.get("capital"))
            if old_cap:
                old_cap["capital"] = False
            b["capital"] = True
            st["capital"] = bid
        if "raw" in data:
            gids = _resolve_good_ids(sim, data.get("raw"))
            if gids:
                b["raw"] = {gid: round(max(6.0, (b["pop"] / 1000.0) * 2.4), 1) for gid in gids}
        if "crafts" in data:
            gids = _resolve_good_ids(sim, data.get("crafts"))
            if gids:
                b["craft"] = [
                    dict(good=gid, units=round(max(3.0, b["pop"] / 1200.0), 1),
                         recipe=dict(sim.goods[gid]["recipes"][0] if sim.goods[gid].get("recipes") else {}))
                    for gid in gids if gid in sim.goods
                ]
        if coords_changed:
            _rebuild_edges_preserving_custom(sim)
        return dict(ok=True, id=bid, message=f"Місто «{b['uk']}» оновлено.")

    if action == "delete":
        if len(burgs) <= 1:
            return dict(error="У світі має залишатися хоча б одне місто")
        removed_name = b["uk"]
        mk_id = b.get("market")
        del burgs[bid]
        for pr in sim.provinces.values():
            if bid in pr.get("burgs", []):
                pr["burgs"] = [x for x in pr["burgs"] if x != bid]
            if pr.get("burg") == bid:
                pr["burg"] = pr["burgs"][0] if pr["burgs"] else next(iter(burgs))
                pr["center"] = pr["burg"]
        if mk_id in sim.markets:
            mk = sim.markets[mk_id]
            mk["burgs"] = [x for x in mk.get("burgs", []) if x != bid and x in burgs]
            if mk.get("center") == bid:
                if mk["burgs"]:
                    mk["center"] = mk["burgs"][0]
                    mk["uk"] = burgs[mk["center"]]["uk"]
                else:
                    del sim.markets[mk_id]
                    sim.w["edges"] = [e for e in sim.edges if e["a"] != mk_id and e["b"] != mk_id]
                    sim.edges = sim.w["edges"]
        _rebuild_edges_preserving_custom(sim)
        return dict(ok=True, id=bid, message=f"Місто «{removed_name}» видалено.")
    return dict(error=f"Невідома дія: {action}")


def _crud_province(sim, action, data):
    provs = sim.provinces
    if action == "create":
        sid = _safe_int(data.get("state"), next(iter(sim.states), 1))
        if sid not in sim.states:
            return dict(error=f"Державу #{sid} не знайдено")
        pid = max(provs.keys(), default=0) + 1
        uk_name = str(data.get("uk") or data.get("name") or f"Провінція #{pid}").strip()
        center_id = _safe_int(data.get("burg"), sim.states[sid].get("capital") or next(iter(sim.burgs)))
        if center_id not in sim.burgs:
            center_id = next(iter(sim.burgs))
        gov_name = str(data.get("governor_name") or f"Намісник {uk_name}").strip()
        gov_trait = str(data.get("governor_trait") or "Ощадливий").strip()
        gov_loy = _safe_float(data.get("governor_loyalty"), 75.0, 0.0, 100.0)
        color = str(data.get("color") or sim.states[sid]["color"]).strip()
        form_txt = str(data.get("form") or "Провінція").strip()
        provs[pid] = dict(
            id=pid, name=uk_name, full_name=uk_name, uk=uk_name,
            form=form_txt, form_uk=form_txt, state=sid, core_state=sid,
            occupied_by=None, siege=0.0, assimilation=0, center=center_id, burg=center_id,
            color=color, burgs=[center_id], blazon="",
            specialty=str(data.get("specialty") or "").strip() or None,
            lore=str(data.get("lore") or "").strip(),
            governor=dict(name=gov_name, title="Намісник", age=40,
                          traits=[gov_trait, "Спокійний"], loyalty=gov_loy, ambition=35),
        )
        sim.burgs[center_id]["province"] = pid
        return dict(ok=True, id=pid, message=f"Провінцію «{uk_name}» створено (#{pid}).")

    pid = _safe_int(data.get("id"), -1)
    if pid not in provs:
        return dict(error=f"Провінцію #{pid} не знайдено")
    pr = provs[pid]
    if action == "update":
        if data.get("uk"):
            pr["uk"] = str(data["uk"]).strip()
            pr["full_name"] = pr["uk"]
        if data.get("state") is not None and str(data["state"]).strip():
            ns = _safe_int(data["state"], pr["state"])
            if ns in sim.states:
                pr["state"] = ns
        if data.get("burg") is not None and str(data["burg"]).strip():
            nb = _safe_int(data["burg"], pr["burg"])
            if nb in sim.burgs:
                pr["burg"] = nb
                pr["center"] = nb
                if nb not in pr.setdefault("burgs", []):
                    pr["burgs"].append(nb)
        if "specialty" in data:
            pr["specialty"] = str(data["specialty"]).strip() or None
        if "lore" in data and data["lore"] is not None:
            pr["lore"] = str(data["lore"])
        if data.get("color") and re.fullmatch(r"#[0-9a-fA-F]{3,8}", str(data["color"]).strip()):
            pr["color"] = str(data["color"]).strip()
        gov = pr.setdefault("governor", {})
        if data.get("governor_name"):
            gov["name"] = str(data["governor_name"]).strip()
        if data.get("governor_trait"):
            gov["trait"] = str(data["governor_trait"]).strip()
        if "governor_loyalty" in data and data["governor_loyalty"] is not None and data["governor_loyalty"] != "":
            gov["loyalty"] = _safe_float(data["governor_loyalty"], gov.get("loyalty", 70), 0.0, 100.0)
        return dict(ok=True, id=pid, message=f"Провінцію «{pr['uk']}» оновлено.")

    if action == "delete":
        removed = pr["uk"]
        del provs[pid]
        return dict(ok=True, id=pid, message=f"Провінцію «{removed}» видалено.")
    return dict(error=f"Невідома дія: {action}")


def _crud_edge(sim, action, data):
    if action == "create":
        a = _safe_int(data.get("a"), -1)
        b = _safe_int(data.get("b"), -1)
        if a not in sim.markets and data.get("burg_a") is not None:
            ba = _safe_int(data.get("burg_a"), -1)
            if ba in sim.burgs:
                a = sim.burgs[ba]["market"]
        if b not in sim.markets and data.get("burg_b") is not None:
            bb = _safe_int(data.get("burg_b"), -1)
            if bb in sim.burgs:
                b = sim.burgs[bb]["market"]
        if a not in sim.markets or b not in sim.markets or a == b:
            return dict(error="Вкажіть два різні дійсні ринки або міста")
        kind = str(data.get("kind") or "road").strip().lower()
        if kind not in ("prospective", "trail", "road", "highway", "sea"):
            kind = "road"
        is_sea = kind == "sea" or bool(data.get("sea", False))
        if is_sea:
            kind = "sea"
        cb_a = sim.burgs[sim.markets[a]["center"]]
        cb_b = sim.burgs[sim.markets[b]["center"]]
        dist_km = round(math.hypot(cb_a["x"] - cb_b["x"], cb_a["y"] - cb_b["y"]) * 3.0, 2)
        pair = (min(a, b), max(a, b))
        existing = next((e for e in sim.edges if (min(e["a"], e["b"]), max(e["a"], e["b"])) == pair), None)
        if existing:
            existing["kind"] = kind
            existing["sea"] = is_sea
            existing["condition"] = 100.0
            existing["custom"] = True
            return dict(ok=True, message=f"Шлях {cb_a['uk']} ↔ {cb_b['uk']} оновлено ({kind}).")
        edge = dict(
            a=pair[0], b=pair[1], dist=max(1.0, dist_km), sea=is_sea, kind=kind,
            flow=0.0, condition=100.0, smuggling_flow=0.0, custom=True,
            pts=[[cb_a["x"], cb_a["y"]], [cb_b["x"], cb_b["y"]]],
        )
        idx = len(sim.edges)
        sim.edges.append(edge)
        sim.markets[pair[0]].setdefault("edges", []).append(idx)
        sim.markets[pair[1]].setdefault("edges", []).append(idx)
        RT.ensure_highways(sim, rebuild=True)
        return dict(ok=True, id=idx, message=f"Прокладено шлях {cb_a['uk']} ↔ {cb_b['uk']} ({kind}).")

    if action == "delete":
        idx = _safe_int(data.get("edge_index"), -1)
        if 0 <= idx < len(sim.edges):
            sim.edges.pop(idx)
            _rebuild_edges_preserving_custom(sim)
            return dict(ok=True, message="Торговий шлях видалено.")
        a, b = _safe_int(data.get("a"), -1), _safe_int(data.get("b"), -1)
        pair = (min(a, b), max(a, b))
        before = len(sim.edges)
        sim.w["edges"] = [e for e in sim.edges if (min(e["a"], e["b"]), max(e["a"], e["b"])) != pair]
        sim.edges = sim.w["edges"]
        if len(sim.edges) == before:
            return dict(error="Шлях не знайдено")
        return dict(ok=True, message="Торговий шлях видалено.")
    return dict(error=f"Невідома дія: {action}")


def _crud_marker(sim, action, data):
    markers = sim.w.setdefault("markers", [])
    for idx, mk in enumerate(markers):
        mk.setdefault("id", idx + 1)
    if action == "create":
        mid = max((_safe_int(m.get("id"), 0) for m in markers), default=0) + 1
        mtype = str(data.get("type") or "ruins").strip().lower()
        name = str(data.get("name") or f"Локація #{mid}").strip()
        meta_w = _safe_float(sim.w["meta"].get("width"), 1652.0)
        meta_h = _safe_float(sim.w["meta"].get("height"), 924.0)
        x = round(_safe_float(data.get("x"), meta_w * 0.5, 0.0, meta_w), 1)
        y = round(_safe_float(data.get("y"), meta_h * 0.5, 0.0, meta_h), 1)
        mk = dict(
            id=mid, type=mtype, icon=str(data.get("icon") or MARKER_TYPES.get(mtype, "📍")),
            name=name, x=x, y=y, state=_safe_int(data.get("state"), 0),
            notes=str(data.get("notes") or "").strip(), custom=True,
        )
        markers.append(mk)
        return dict(ok=True, id=mid, message=f"Маркер «{name}» додано на карту.")

    mid = _safe_int(data.get("id"), -1)
    target = next((m for m in markers if _safe_int(m.get("id"), -1) == mid), None)
    if target is None and 0 <= mid < len(markers):
        target = markers[mid]
    if target is None:
        return dict(error=f"Маркер #{mid} не знайдено")
    if action == "update":
        if data.get("name"):
            target["name"] = str(data["name"]).strip()
        if data.get("type"):
            target["type"] = str(data["type"]).strip().lower()
            target["icon"] = MARKER_TYPES.get(target["type"], target.get("icon", "📍"))
        if "x" in data and data["x"] is not None:
            target["x"] = round(_safe_float(data["x"], target["x"]), 1)
        if "y" in data and data["y"] is not None:
            target["y"] = round(_safe_float(data["y"], target["y"]), 1)
        if "notes" in data and data["notes"] is not None:
            target["notes"] = str(data["notes"])
        return dict(ok=True, id=target["id"], message=f"Маркер «{target['name']}» оновлено.")
    if action == "delete":
        markers.remove(target)
        return dict(ok=True, id=mid, message=f"Маркер «{target.get('name', mid)}» видалено.")
    return dict(error=f"Невідома дія: {action}")


def _crud_good(sim, action, data):
    goods = sim.goods
    if action in ("create", "update"):
        gid_in = data.get("id")
        if action == "create" and not gid_in:
            gid = max((x for x in goods if isinstance(x, int)), default=120) + 1
        else:
            gid = _safe_int(gid_in, -1) if str(gid_in).lstrip("-").isdigit() else str(gid_in).strip()
            if gid == -1 or not gid:
                return dict(error="Невірний ID товару")
        name = str(data.get("name") or f"Товар #{gid}").strip()
        kind = str(data.get("kind") or "raw").strip().lower()
        val = _safe_float(data.get("value"), 1.5, 0.05, 1e6)
        cov = {c: 0.0 for c in LD.CATEGORIES}
        if kind in cov:
            cov[kind] = 1.0
        elif isinstance(data.get("cover"), dict):
            for c, q in data["cover"].items():
                if c in cov:
                    cov[c] = _safe_float(q, 0.0, 0.0, 100.0)
        goods[gid] = dict(
            id=gid, name=name, value=val,
            tags=[t for t in (data.get("tags") or ([kind] if kind else [])) if isinstance(t, str)],
            unit=str(data.get("unit") or "од.").strip(),
            cover=cov, recipes=list(data.get("recipes") or []),
            chance=_safe_float(data.get("chance"), 0.1, 0.0, 100.0),
            biome_out={}, cult_mult={},
        )
        if isinstance(gid, int):
            LD.GOODS_UK[gid] = name
        for m in sim.markets.values():
            m.setdefault("stock", {}).setdefault(gid, 0.0)
            m.setdefault("price", {}).setdefault(gid, val)
        return dict(ok=True, id=gid, message=f"Товар «{name}» збережено (#{gid}).")

    if action == "delete":
        gid = _safe_int(data.get("id"), -1) if str(data.get("id", "")).isdigit() else data.get("id")
        if gid not in goods:
            return dict(error="Товар не знайдено")
        del goods[gid]
        for m in sim.markets.values():
            m.get("stock", {}).pop(gid, None)
            m.get("price", {}).pop(gid, None)
        return dict(ok=True, id=gid, message="Товар видалено.")
    return dict(error=f"Невідома дія: {action}")


def _crud_terrain(sim, action, data):
    cgeo = sim.w.setdefault("custom_geo", {"land": [], "lakes": [], "rivers": []})
    if action in ("add_land", "add_lake", "add_river"):
        closed = action != "add_river"
        pts = _normalize_poly_item(data.get("pts"), closed=closed)
        if not pts:
            return dict(error=f"Недостатньо точок для {'полігона' if closed else 'лінії'}")
        bucket = "land" if action == "add_land" else ("lakes" if action == "add_lake" else "rivers")
        cgeo.setdefault(bucket, []).append(pts)
        label = {"land": "Суходіл / острів", "lakes": "Озеро", "rivers": "Річку"}[bucket]
        return dict(ok=True, message=f"{label} додано на карту ({len(pts)} вершин).")
    if action == "clear":
        layer = str(data.get("layer") or "all").strip().lower()
        for k in ("land", "lakes", "rivers"):
            if layer in (k, "all"):
                cgeo[k] = []
        return dict(ok=True, message=f"Очищено шар рельєфу: {layer}.")
    return dict(error=f"Невідома дія рельєфу: {action}")


def world_entity_crud(sim, kind, action, data, geo_path=None):
    """Універсальна точка входу для створення, оновлення та видалення об'єктів світу."""
    kind = str(kind or "").strip().lower()
    action = str(action or "").strip().lower()
    data = data if isinstance(data, dict) else {}
    handlers = {
        "state": _crud_state,
        "burg": _crud_burg,
        "province": _crud_province,
        "edge": _crud_edge,
        "marker": _crud_marker,
        "good": _crud_good,
        "terrain": _crud_terrain,
    }
    fn = handlers.get(kind)
    if fn is None:
        return dict(error=f"Невідомий тип об'єкта: {kind}")
    res = fn(sim, action, data)
    if res.get("error"):
        return res
    _sync_after_mutation(sim, geo_path=geo_path, rebuild_geo=(kind in ("state", "burg", "province", "terrain")))
    return res


# ---------------------------------------------------------------------------
# Пакетний імпорт (підтягування) та експорт власних даних / карт
# ---------------------------------------------------------------------------
def import_custom_data(sim, payload, geo_path=None):
    """Підтягує власні дані (держави, міста, провінції, товари, маркери, дороги, гео) у живий світ."""
    if not isinstance(payload, dict):
        return dict(error="Очікується JSON-об'єкт із даними")
    counts = collections.Counter()

    # 1) Конфіг та мета
    if isinstance(payload.get("config"), dict):
        for k, v in payload["config"].items():
            if k in sim.w.setdefault("config", {}):
                sim.w["config"][k] = v
                counts["config"] += 1
    if isinstance(payload.get("meta"), dict):
        for k in ("world_name", "era"):
            if payload["meta"].get(k):
                sim.w.setdefault("meta", {})[k] = str(payload["meta"][k])
                counts["meta"] += 1

    # 2) Кастомна векторна геометрія
    if isinstance(payload.get("custom_geo"), dict):
        cg = payload["custom_geo"]
        target = sim.w.setdefault("custom_geo", {"land": [], "lakes": [], "rivers": []})
        mode = str(payload.get("mode") or "merge").lower()
        for bucket, closed in (("land", True), ("lakes", True), ("rivers", False)):
            if isinstance(cg.get(bucket), list):
                cleaned = [p for p in (_normalize_poly_item(x, closed) for x in cg[bucket]) if p]
                if mode == "replace":
                    target[bucket] = cleaned
                else:
                    target.setdefault(bucket, []).extend(cleaned)
                counts["terrain"] += len(cleaned)

    # 3) Товари
    for g in payload.get("goods") or []:
        if isinstance(g, dict):
            res = _crud_good(sim, "create" if "id" not in g or g["id"] not in sim.goods else "update", g)
            if not res.get("error"):
                counts["goods"] += 1

    # 4) Держави (створюємо або оновлюємо, запам'ятовуючи відповідність зовнішніх імен/ID)
    state_name_to_id = {st["uk"].lower(): sid for sid, st in sim.states.items()}
    state_name_to_id.update({st["name"].lower(): sid for sid, st in sim.states.items()})
    for s in payload.get("states") or []:
        if not isinstance(s, dict):
            continue
        ref_id = _safe_int(s.get("id"), -1)
        by_name = state_name_to_id.get(str(s.get("uk") or s.get("name") or "").strip().lower())
        if ref_id in sim.states:
            res = _crud_state(sim, "update", s)
        elif by_name is not None:
            res = _crud_state(sim, "update", {**s, "id": by_name})
        else:
            res = _crud_state(sim, "create", s)
        if not res.get("error"):
            counts["states"] += 1
            sid = res["id"]
            st = sim.states[sid]
            state_name_to_id[st["uk"].lower()] = sid
            state_name_to_id[st["name"].lower()] = sid

    # 5) Міста
    burg_name_to_id = {b["uk"].lower(): bid for bid, b in sim.burgs.items()}
    for b in payload.get("burgs") or []:
        if not isinstance(b, dict):
            continue
        b_copy = dict(b)
        if isinstance(b_copy.get("state"), str) and not b_copy["state"].isdigit():
            mapped = state_name_to_id.get(b_copy["state"].strip().lower())
            if mapped:
                b_copy["state"] = mapped
        ref_id = _safe_int(b_copy.get("id"), -1)
        by_name = burg_name_to_id.get(str(b_copy.get("uk") or b_copy.get("name") or "").strip().lower())
        if ref_id in sim.burgs:
            res = _crud_burg(sim, "update", b_copy)
        elif by_name is not None:
            res = _crud_burg(sim, "update", {**b_copy, "id": by_name})
        else:
            res = _crud_burg(sim, "create", b_copy)
        if not res.get("error"):
            counts["burgs"] += 1
            bid = res["id"]
            burg_name_to_id[sim.burgs[bid]["uk"].lower()] = bid

    # 6) Провінції
    for pr in payload.get("provinces") or []:
        if not isinstance(pr, dict):
            continue
        pr_copy = dict(pr)
        if isinstance(pr_copy.get("state"), str) and not pr_copy["state"].isdigit():
            mapped = state_name_to_id.get(pr_copy["state"].strip().lower())
            if mapped:
                pr_copy["state"] = mapped
        ref_id = _safe_int(pr_copy.get("id"), -1)
        res = _crud_province(sim, "update" if ref_id in sim.provinces else "create", pr_copy)
        if not res.get("error"):
            counts["provinces"] += 1

    # 7) Шляхи й маркери
    for ed in payload.get("edges") or []:
        if isinstance(ed, dict):
            ed_copy = dict(ed)
            for src_k, dst_k in (("a_name", "burg_a"), ("b_name", "burg_b")):
                if isinstance(ed_copy.get(src_k), str):
                    bid = burg_name_to_id.get(ed_copy[src_k].strip().lower())
                    if bid:
                        ed_copy[dst_k] = bid
            res = _crud_edge(sim, "create", ed_copy)
            if not res.get("error"):
                counts["edges"] += 1

    for mk in payload.get("markers") or []:
        if isinstance(mk, dict):
            res = _crud_marker(sim, "create", mk)
            if not res.get("error"):
                counts["markers"] += 1

    need_geo = bool(counts["states"] or counts["burgs"] or counts["provinces"] or counts["terrain"])
    _sync_after_mutation(sim, geo_path=geo_path, rebuild_geo=need_geo)
    total = sum(counts.values())
    return dict(ok=True, counts=dict(counts), message=f"Імпортовано елементів: {total}.")


def export_custom_map(sim, out_path=None):
    """Експортує поточний світ у портативний FMG+Feria JSON-формат карти."""
    w = sim.w
    meta = w.get("meta", {})
    width = _safe_float(meta.get("width"), 1652.0)
    height = _safe_float(meta.get("height"), 924.0)
    world_name = str(meta.get("world_name") or "Custom World")

    states_raw = [{"i": 0, "name": "Neutrals", "fullName": "Neutrals", "form": "Lands", "color": "#808080"}]
    for sid in sorted(sim.states):
        st = sim.states[sid]
        states_raw.append({
            "i": sid, "name": st.get("name", st["uk"]), "fullName": st.get("full_name", st["uk"]),
            "form": st.get("form", "Kingdom"), "color": st.get("color", "#888888"),
            "culture": st.get("culture", 1), "capital": st.get("capital") or 0,
            "neighbors": list(st.get("neighbors", [])),
            "rural": round(st.get("rural_k", 20.0), 1), "urban": round(st.get("urban_k", 10.0), 1),
            "treasury": round(st.get("treasury", 300.0), 1),
        })

    burgs_raw = [{}]
    for bid in sorted(sim.burgs):
        b = sim.burgs[bid]
        burgs_raw.append({
            "i": bid, "name": b.get("name", b["uk"]), "state": b["state"], "province": b.get("province", 0),
            "culture": b.get("culture", 1), "feature": b.get("feature", 1),
            "x": b["x"], "y": b["y"], "capital": 1 if b.get("capital") else 0,
            "port": 1 if b.get("port") else 0, "population": round(b.get("pop", 1000.0) / 1000.0, 2),
            "walls": 1 if b.get("walls") else 0, "citadel": 1 if b.get("citadel") else 0,
            "market": b.get("market", 1),
        })

    provs_raw = [0]
    for pid in sorted(sim.provinces):
        pr = sim.provinces[pid]
        provs_raw.append({
            "i": pid, "name": pr.get("name", pr["uk"]), "fullName": pr.get("uk", pr.get("name", "")),
            "form": pr.get("form", "Провінція"), "state": pr.get("state", 1),
            "center": pr.get("center", pr.get("burg", 1)), "burg": pr.get("burg", 1),
            "color": pr.get("color", "#888888"), "burgs": list(pr.get("burgs", [])),
        })

    doc = {
        "info": {
            "version": "feria-custom-1.0",
            "mapName": world_name,
            "width": width,
            "height": height,
            "seed": str(meta.get("sim_seed", 1)),
            "exportedAt": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        },
        "settings": {
            "mapName": world_name, "width": width, "height": height,
            "distanceUnit": "km", "distanceScale": 3.0,
            "mapCoordinates": {"latN": meta.get("lat_n", 55.0), "latS": meta.get("lat_s", -25.0)},
        },
        "mapCoordinates": {"latN": meta.get("lat_n", 55.0), "latS": meta.get("lat_s", -25.0)},
        "pack": {
            "features": [{"i": 0}, {"i": 1, "land": True, "type": "continent", "name": "Материк"}],
            "cultures": [{"i": 0, "name": "Wildlands", "type": "Generic"}, {"i": 1, "name": "Wildlands", "type": "Generic"}],
            "states": states_raw,
            "burgs": burgs_raw,
            "religions": [{"i": 0, "name": "No religion"}],
            "provinces": provs_raw,
            "markers": list(w.get("markers", [])),
            "routes": [],
            "cells": {"biome": [], "state": [], "culture": [], "burg": [], "province": []},
        },
        "feria_custom_geo": copy.deepcopy(w.get("custom_geo") or {"land": [], "lakes": [], "rivers": []}),
        "feria_overrides": {
            "states": {str(sid): {"uk": st["uk"], "gov": st["gov_text"], "coins": st.get("coins"), "lore": st.get("lore", "")}
                       for sid, st in sim.states.items()},
            "burgs": {str(bid): {"uk": b["uk"]} for bid, b in sim.burgs.items()},
        },
    }
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
    return doc
