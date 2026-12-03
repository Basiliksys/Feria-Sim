# -*- coding: utf-8 -*-
"""Practical GM tools (D&D 5e): retail prices, travel routes, and quest hooks."""
import hashlib
import heapq
import math
import random
import re
import uuid

from . import lore_data as LD
from . import engine as E
from . import politics as PO

COIN_NAMES = [("pp", 1_000_000), ("gp", 10_000), ("sp", 100), ("cp", 1)]

# Stable ids from goods_default.json. LD.GOOD_IDS wins when the core workstream
# has installed it; the local table keeps D&D tools working on older saves.
_FALLBACK_GOOD_IDS = {
    "wood": 1, "stone": 2, "marble": 3, "iron": 4, "copper": 5, "tin": 6,
    "silver": 7, "gold": 8, "grain": 9, "cattle": 10, "fish": 11, "game": 12,
    "wine": 13, "olives": 14, "honey": 15, "salt": 16, "dates": 17,
    "horses": 18, "elephants": 19, "camels": 20, "hemp": 21, "pearls": 22,
    "gemstones": 23, "dyes": 24, "incense": 25, "silk": 26, "spices": 27,
    "amber": 28, "furs": 29, "sheep": 30, "slaves": 31, "tar": 32,
    "saltpeter": 33, "coal": 34, "oil": 35, "mahogany": 36, "whales": 37,
    "sugarcane": 38, "tea": 39, "tobacco": 40, "clay": 41, "white_sand": 42,
    "leather": 43, "cloth": 44, "garments": 45, "ceramics": 46, "glass": 47,
    "ropes": 48, "paper": 49, "ink": 50, "books": 51, "sails": 52,
    "ships": 53, "boots": 54, "harnesses": 55, "barrels": 56, "bronze": 57,
    "tools": 58, "arms": 59, "gunpowder": 60, "artillery": 61, "coins": 62,
    "jewelry": 63, "preserved_food": 64, "vinegar": 65, "cheese": 66,
    "beer": 67, "liquor": 68, "candles": 69, "soap": 70, "perfume": 71,
}


def _gid(name, fallback=None):
    """Resolve a canonical good id without breaking on older lore modules."""
    ids = getattr(LD, "GOOD_IDS", None)
    if isinstance(ids, dict) and name in ids:
        try:
            return int(ids[name])
        except (TypeError, ValueError):
            pass
    if fallback is not None:
        try:
            return int(fallback)
        except (TypeError, ValueError):
            pass
    # Unknown ids must not make catalog construction fail on a partial save.
    return int(_FALLBACK_GOOD_IDS.get(name, 0))

RETAIL_CATEGORIES = [
    "Tavern & Food",
    "Gear & Supplies",
    "Weapons & Armor",
    "Transport & Mounts",
    "Services & Magic",
]

RETAIL_CATALOG = [
    # Tavern & Food
    dict(id="ale_mug", name="Mug of Ale", cat="Tavern & Food", base_mm=400, weights={_gid("beer"): 0.7, _gid("grain"): 0.3}, rust=False, units=1),
    dict(id="wine_flask", name="Flask of Wine", cat="Tavern & Food", base_mm=2500, weights={_gid("wine"): 1.0}, rust=False, units=1),
    dict(id="inn_poor", name="Inn: Poor Meal & Lodging", cat="Tavern & Food", base_mm=600, weights={_gid("grain"): 0.7, _gid("coal"): 0.3}, rust=False, units=1),
    dict(id="inn_modest", name="Inn: Modest Lodging", cat="Tavern & Food", base_mm=2000, weights={_gid("grain"): 0.4, _gid("cattle"): 0.3, _gid("beer"): 0.3}, rust=False, units=1),
    dict(id="inn_comf", name="Inn: Comfortable Lodging", cat="Tavern & Food", base_mm=8000, weights={_gid("cattle"): 0.4, _gid("cheese"): 0.3, _gid("wine"): 0.3}, rust=False, units=1),
    dict(id="inn_wealthy", name="Inn: Wealthy Lodging", cat="Tavern & Food", base_mm=25000, weights={_gid("wine"): 0.4, _gid("spices"): 0.3, _gid("jewelry"): 0.3}, rust=False, units=1),
    dict(id="rations", name="Trail Rations (1 day)", cat="Tavern & Food", base_mm=1500, weights={_gid("preserved_food"): 0.6, _gid("grain"): 0.4}, rust=False, units=1),
    # Gear & Supplies
    dict(id="torch_bundle", name="Torches (bundle of 5)", cat="Gear & Supplies", base_mm=100, weights={_gid("wood"): 0.6, _gid("tar"): 0.4}, rust=False, units=5),
    dict(id="lamp_oil", name="Lamp Oil (flask)", cat="Gear & Supplies", base_mm=500, weights={_gid("oil"): 0.6, _gid("whales"): 0.4}, rust=False, units=1),
    dict(id="rope_50", name="Hempen Rope (50 ft)", cat="Gear & Supplies", base_mm=1000, weights={_gid("ropes"): 0.7, _gid("hemp"): 0.3}, rust=False, units=1),
    dict(id="artisan_tools", name="Artisan's Tools", cat="Gear & Supplies", base_mm=50000, weights={_gid("tools"): 0.8, _gid("iron"): 0.2}, rust=True, units=1),
    dict(id="travel_clothes", name="Traveler's Clothes & Cloak", cat="Gear & Supplies", base_mm=15000, weights={_gid("garments"): 0.6, _gid("boots"): 0.4}, rust=False, units=1),
    # Weapons & Armor
    dict(id="spear_dagger", name="Spear or Dagger", cat="Weapons & Armor", base_mm=10000, weights={_gid("arms"): 0.7, _gid("wood"): 0.3}, rust=True, units=1),
    dict(id="longsword", name="Longsword / Battleaxe", cat="Weapons & Armor", base_mm=120000, weights={_gid("arms"): 0.7, _gid("iron"): 0.3}, rust=True, units=1),
    dict(id="longbow", name="Longbow & Quiver (20 arrows)", cat="Weapons & Armor", base_mm=180000, weights={_gid("wood"): 0.5, _gid("arms"): 0.5}, rust=False, units=1),
    dict(id="leather_armor", name="Leather Armor", cat="Weapons & Armor", base_mm=80000, weights={_gid("leather"): 0.8, _gid("garments"): 0.2}, rust=False, units=1),
    dict(id="chain_mail", name="Chain Mail", cat="Weapons & Armor", base_mm=550000, weights={_gid("arms"): 0.6, _gid("iron"): 0.4}, rust=True, units=1),
    dict(id="plate_armor", name="Full Plate Armor", cat="Weapons & Armor", base_mm=4500000, weights={_gid("arms"): 0.7, _gid("iron"): 0.3}, rust=True, units=1),
    # Transport & Mounts
    dict(id="draft_horse", name="Draft Horse", cat="Transport & Mounts", base_mm=250000, weights={_gid("horses"): 1.0}, rust=False, units=1),
    dict(id="warhorse", name="Warhorse / Riding Horse", cat="Transport & Mounts", base_mm=650000, weights={_gid("horses"): 0.8, _gid("harnesses"): 0.2}, rust=False, units=1),
    dict(id="wagon", name="Wagon with Harness", cat="Transport & Mounts", base_mm=150000, weights={_gid("wood"): 0.6, _gid("harnesses"): 0.4}, rust=False, units=1),
    dict(id="ship_ticket", name="Ship Passage (per 100 km)", cat="Transport & Mounts", base_mm=10000, weights={_gid("ships"): 0.6, _gid("sails"): 0.4}, rust=False, units=1),
    # Services & Magic
    dict(id="healing_potion", name="Potion of Healing (minor)", cat="Services & Magic", base_mm=350000, weights={_gid("incense"): 0.4, _gid("liquor"): 0.3, _gid("glass"): 0.3}, rust=False, units=1),
    dict(id="spell_scroll_1", name="1st-Level Spell Scroll", cat="Services & Magic", base_mm=250000, weights={_gid("paper"): 0.4, _gid("ink"): 0.4, _gid("books"): 0.2}, rust=False, units=1),
    dict(id="guard_hire", name="Hire Guard / Guide (per day)", cat="Services & Magic", base_mm=10000, weights={_gid("grain"): 0.5, _gid("arms"): 0.5}, rust=False, units=1),
    dict(id="forge_repair", name="Smithy Weapon or Armor Repair", cat="Services & Magic", base_mm=15000, weights={_gid("tools"): 0.6, _gid("coal"): 0.4}, rust=True, units=1),
]

BLACK_MARKET_CATALOG = [
    dict(id="smuggled_alchemist_fire", name="Smuggled Alchemist's Fire", cat="Black Market", base_mm=450000, weights={_gid("oil"): 0.4, _gid("saltpeter"): 0.4, _gid("glass"): 0.2}, rust=False, units=1),
    dict(id="shadow_elixir", name="Forbidden Shadow Elixir", cat="Black Market", base_mm=850000, weights={_gid("spices"): 0.4, _gid("liquor"): 0.4, _gid("incense"): 0.2}, rust=False, units=1),
    dict(id="forged_pass", name="Forged Travel Writ", cat="Black Market", base_mm=200000, weights={_gid("paper"): 0.5, _gid("ink"): 0.5}, rust=False, units=1),
]

PARTY_ASSET_CATALOG = {
    "caravan": dict(id="caravan", name="Party Trade Caravan", cost_zm=400.0, income_zm=25.0, port_only=False, mode_bonus="wagon", note="Generates steady hauling income and provides wagons for travel."),
    "ship": dict(id="ship", name="Private Schooner / Brigantine", cost_zm=950.0, income_zm=55.0, port_only=True, mode_bonus="ship", note="Port cities only: unlocks sea trade and free naval passage."),
    "tavern": dict(id="tavern", name="Private Tavern / Inn", cost_zm=600.0, income_zm=35.0, port_only=False, mode_bonus=None, note="Monthly income and +2 party reputation in the state each year."),
    "manor": dict(id="manor", name="Fortified Manor / Party Base", cost_zm=1200.0, income_zm=60.0, port_only=False, mode_bonus=None, note="Serves as party headquarters; replenishes supplies on visits."),
    "workshop": dict(id="workshop", name="Alchemical / Artisan Workshop", cost_zm=750.0, income_zm=45.0, port_only=False, mode_bonus=None, note="-15% on gear, potions, and magical services in the city."),
}

MODES = {
    "foot": dict(name="On foot", land_km=36.0, sea_km=95.0, day_mm=1500),
    "wagon": dict(name="Wagon / caravan", land_km=28.0, sea_km=90.0, day_mm=4500),
    "horse": dict(name="Mounted", land_km=55.0, sea_km=95.0, day_mm=8500),
    "ship": dict(name="By ship (sea priority)", land_km=36.0, sea_km=115.0, day_mm=12000),
}


def _value_to_mm():
    """Conversion rate with a safe fallback for legacy lore modules."""
    try:
        v = float(LD.VALUE_TO_MM)
    except (AttributeError, TypeError, ValueError):
        v = 10000.0
    return v if math.isfinite(v) and v > 0 else 10000.0


def fmt_mm(mm: float) -> str:
    """Format retail cost in coins without dropping small denominations."""
    val = int(round(mm))
    if val <= 0:
        return "0 cp"
    parts = []
    for name, size in COIN_NAMES:
        q, val = divmod(val, size)
        if q:
            parts.append(f"{q} {name}")
    return " ".join(parts) if parts else "0 cp"


def _km_factor(sim):
    """Convert metadata distance units to kilometers."""
    try:
        unit = str((((sim.w.get("meta") or {}).get("units") or {}).get("distance") or {}).get("unit", "km") or "km").strip().lower()
    except AttributeError:
        unit = "km"
    return 1.609344 if unit in ("mi", "mile", "miles") else 1.0


def _dist_km(sim, a, b):
    try:
        scale = float((((sim.w.get("meta") or {}).get("units") or {}).get("distance") or {}).get("scale", 3.0) or 3.0)
    except (TypeError, ValueError):
        scale = 3.0
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"]) * scale * _km_factor(sim)


def _edge_km(sim, edge):
    """Market network edge distance in km (accounting for metadata units)."""
    try:
        d = float(edge.get("dist", 0.0))
    except (TypeError, ValueError):
        d = 0.0
    return max(d, 1.0) * _km_factor(sim)


def _has_black_rust(sim, sid, st_uk):
    t = sim.tick_index()
    for mod in sim.w.get("mods", []):
        if mod.get("scope") == "state" and mod.get("id") == sid and mod.get("src") == "black_rust" and mod.get("until", 0) > t:
            return True
    for ev in sim.w.get("active_events", []):
        if ev.get("key") == "black_rust" and ev.get("until", t + 1) > t:
            if sid in (ev.get("states") or []) or ev.get("target") == st_uk:
                return True
    return False


def city_retail_prices(sim, burg_id):
    """Calculate retail D&D prices for shops, taverns, smithies, and transport in a city."""
    bid = int(burg_id)
    if bid not in sim.burgs:
        raise KeyError(f"City {burg_id} not found")
    b = sim.burgs[bid]
    m = sim.markets[b["market"]]
    sid = b["state"]
    st = sim.states[sid]
    has_rust = _has_black_rust(sim, sid, st["uk"])
    in_war = bool(PO.in_war(sim, sid))
    is_cap = bool(b.get("capital"))
    tax_rate = st.get("sales_tax", 0.04) * max(st.get("tax_mult", 1.0), 0.5)
    blds = set(b.get("buildings") or ())
    has_bm = "black_market" in blds
    has_tower = "mage_tower" in blds
    party = sim.w.get("party") if isinstance(sim.w.get("party"), dict) else {}
    rep_score = int((party.get("reputation") or {}).get("states", {}).get(str(sid), 0)) if party else 0
    rep_score = max(-100, min(100, rep_score))
    rep_mult = (1.0 - rep_score * 0.002) if rep_score >= 0 else (1.0 - rep_score * 0.003)
    has_workshop = any(isinstance(a, dict) and a.get("kind") == "workshop" and a.get("burg_id") == bid
                       for a in (party.get("assets") or ()))

    catalog = list(RETAIL_CATALOG) + (list(BLACK_MARKET_CATALOG) if has_bm else [])
    cats = list(RETAIL_CATEGORIES) + (["Black Market"] if has_bm else [])

    reserved = m.get("shop_reserved") or {}
    items = []
    for item in catalog:
        raw_ratio = 0.0
        w_tot = 0.0
        for g, wt in item["weights"].items():
            gobj = sim.goods.get(g)
            if not gobj:
                continue
            base = max(float(gobj["value"]), 0.1)
            cur = float(m["price"].get(g, base))
            raw_ratio += wt * (cur / base)
            w_tot += wt
        raw_ratio = (raw_ratio / w_tot) if w_tot > 0 else 1.0
        mult = (max(raw_ratio, 0.2) ** 0.72) * (1.0 + tax_rate) * rep_mult
        if is_cap:
            mult *= 1.06
        if item.get("rust") and has_rust:
            mult *= 1.65
        if in_war and item["cat"] == "Weapons & Armor":
            mult *= 1.20
        if has_tower and item["cat"] == "Services & Magic":
            mult *= 0.85
        if has_workshop and item["cat"] in ("Services & Magic", "Gear & Provisions"):
            mult *= 0.85
        mm = max(10, int(round(item["base_mm"] * mult)))
        pct = int(round((mm / item["base_mm"]) * 100))
        if pct >= 210:
            status = "Critical Shortage"
        elif pct >= 140:
            status = "Shortage"
        elif pct <= 75:
            status = "Surplus"
        else:
            status = "In Stock"
        # Real availability is computed from effective stock: raw stock
        # minus stock already reserved for other listings. Reserved stock is never
        # consumed by the purchase itself (see purchase_shop_item).
        need_units = max(float(item.get("units", 1) or 1), 1e-9)
        wsum = sum(item["weights"].values()) or 1.0
        stock = {}
        per_unit = {}
        for g in item["weights"]:
            try:
                raw_stock = float(m.get("stock", {}).get(g, 0.0))
                raw_reserved = float(reserved.get(g, 0.0))
            except (TypeError, ValueError):
                raw_stock, raw_reserved = 0.0, 0.0
            eff = max(0.0, raw_stock - raw_reserved)
            stock[g] = eff
            per_unit[g] = max(need_units * (float(item["weights"][g]) / wsum), 1e-9)
        ratios = [stock[g] / per_unit[g] for g in stock]
        # Small epsilon prevents losing one unit due to float noise.
        available = max(0, int(math.floor(min(ratios) + 1e-9))) if ratios else 0
        if available <= 0:
            status = "Out of Stock"
        items.append(dict(
            id=item["id"], name=item["name"], cat=item["cat"],
            base_mm=item["base_mm"], base_coins=fmt_mm(item["base_mm"]),
            mm=mm, coins=fmt_mm(mm), pct=pct, status=status,
            available=available, units=need_units, stock={str(g): round(v, 1) for g, v in stock.items()},
        ))

    return dict(
        burg_id=bid, burg_uk=b["uk"], state_id=sid, state_uk=st["uk"],
        market_id=m["id"], market_uk=m["uk"], coins_name=st.get("coins", "Gold Coin"),
        modifiers=dict(
            tax_pct=round(tax_rate * 100, 1),
            is_capital=is_cap,
            in_war=in_war,
            black_rust=has_rust,
            food_index=round(sim.price_index("food", sid), 2),
            party_rep=rep_score,
            rep_mult=round(rep_mult, 3),
            buildings=list(blds),
            black_market=has_bm,
            mage_tower=has_tower,
        ),
        categories=cats,
        items=items,
    )


def purchase_shop_item(sim, burg_id, item_id, qty=1):
    """Deduct a purchased D&D item from market stock and return a receipt."""
    bid = int(burg_id)
    if bid not in sim.burgs:
        raise KeyError(f"City {burg_id} not found")
    try:
        q = float(qty)
        if not math.isfinite(q):
            raise ValueError("quantity must be finite")
        count = int(max(1.0, min(99.0, q)))
    except (TypeError, ValueError, OverflowError):
        count = 1
    retail = city_retail_prices(sim, bid)
    item = next((it for it in retail["items"] if it["id"] == str(item_id)), None)
    if item is None:
        return dict(ok=False, reason="Item not found in catalog")
    if item["available"] < count:
        return dict(ok=False, reason=f"Only {item['available']} available in market", available=item["available"])
    all_cat = list(RETAIL_CATALOG) + list(BLACK_MARKET_CATALOG)
    catalog = next((x for x in all_cat if x["id"] == item["id"]), None)
    if catalog is None:
        return dict(ok=False, reason="Item not found in catalog")
    m = sim.markets[sim.burgs[bid]["market"]]
    stock = m.setdefault("stock", {})
    # shop_reserved is only read in city_retail_prices: a sale must not reduce
    # the reserve, otherwise reserved items would never sell out.
    wsum = sum(catalog["weights"].values()) or 1.0
    for g, wt in catalog["weights"].items():
        take = count * float(catalog.get("units", 1) or 1) * (wt / wsum)
        try:
            before = float(stock.get(g, 0.0))
        except (TypeError, ValueError):
            before = 0.0
        stock[g] = max(0.0, before - take)
    mm_cost = item["mm"] * count
    value_cost = mm_cost / _value_to_mm()
    # Off-ledger retail: revenue goes only to market (shop) capital.
    # The treasury gets no separate share from the same sum — otherwise money
    # would double. Tax is already baked into the retail price (tax_rate).
    m["capital"] = float(m.get("capital", 0.0) or 0.0) + max(0.0, value_cost * 0.5)
    sim.log("gm", f"Purchase in {retail['burg_uk']}: {item['name']} x{count} for {fmt_mm(mm_cost)}.")
    # Recompute availability from effective stock rather than the
    # cached value from the previous calculation.
    fresh = next((it for it in city_retail_prices(sim, bid)["items"] if it["id"] == item["id"]), None)
    return dict(ok=True, item=item["name"], qty=count, mm=mm_cost, coins=fmt_mm(mm_cost),
                available=fresh["available"] if fresh else max(0, item["available"] - count))


def travel_route(sim, from_burg_id, to_burg_id, mode="foot"):
    """Plot a route between two cities, computing time, cost, hazards, and D&D encounters."""
    b1_id, b2_id = int(from_burg_id), int(to_burg_id)
    if b1_id not in sim.burgs or b2_id not in sim.burgs:
        raise KeyError("One of the cities was not found")
    if mode not in MODES:
        mode = "foot"
    mc = MODES[mode]
    b1, b2 = sim.burgs[b1_id], sim.burgs[b2_id]

    def _node_info(node):
        kind, nid = node
        if kind == "b":
            bb = sim.burgs[nid]
            return dict(name=bb["uk"], x=bb["x"], y=bb["y"], state=bb["state"], market=bb["market"],
                        feature=bb.get("feature"), port=bb.get("port", False))
        mk = sim.markets[nid]
        cb = sim.burgs[mk["center"]]
        return dict(name=mk["uk"], x=cb["x"], y=cb["y"], state=sim.market_state[nid], market=nid,
                    feature=cb.get("feature"), port=cb.get("port", False))

    if b1_id == b2_id:
        st1 = sim.states[b1["state"]]
        return dict(
            from_id=b1_id, from_uk=b1["uk"], to_id=b2_id, to_uk=b2["uk"],
            mode=mode, mode_name=mc["name"],
            total_km=0.0, total_days=0.0, cost_mm=0, cost_coins="0 cp",
            danger_score=0, danger_level="Safe",
            legs=[], hazards=[], encounters=["Quiet stop in the destination city."],
            points=[dict(x=b1["x"], y=b1["y"], name=b1["uk"], sea=False, state_uk=st1["uk"])],
        )

    adj = {}

    def _add_edge(u, v, dist_km, sea):
        speed = mc["sea_km"] if sea else mc["land_km"]
        days = dist_km / max(speed, 1.0)
        if sea and mode != "ship":
            days += 0.5  # waiting for a passing ship / ferry
        pref = 0.75 if (sea and mode == "ship") else (1.6 if (sea and mode != "ship") else 1.0)
        wt = max(days * pref, 0.01)
        adj.setdefault(u, []).append((v, wt, dist_km, days, bool(sea)))
        adj.setdefault(v, []).append((u, wt, dist_km, days, bool(sea)))

    # Market network
    for e in sim.edges:
        dist_km = _edge_km(sim, e)
        _add_edge(("m", e["a"]), ("m", e["b"]), dist_km, bool(e["sea"]))

    # Direct edge between nearby cities on the same landmass
    direct_km = _dist_km(sim, b1, b2)
    same_land = (b1.get("feature") == b2.get("feature")) and (b1.get("feature") is not None)
    if (b1["market"] == b2["market"] or same_land) and direct_km < 260.0:
        d_road = max(1.0, direct_km * 1.22)
        _add_edge(("b", b1_id), ("b", b2_id), d_road, not same_land and not (b1["market"] == b2["market"]))

    # Link start and end cities to their markets and 3 nearest markets
    mk_list = [(mid, sim.burgs[m["center"]]) for mid, m in sim.markets.items()]
    for bid, bb in ((b1_id, b1), (b2_id, b2)):
        seen_m = set()
        cand_m = []
        own = bb["market"]
        if own in sim.markets:
            seen_m.add(own)
            cand_m.append((own, sim.burgs[sim.markets[own]["center"]]))
        near = sorted(mk_list, key=lambda pair: _dist_km(sim, bb, pair[1]))
        for mid, cb in near:
            if mid not in seen_m:
                seen_m.add(mid)
                cand_m.append((mid, cb))
            if len(cand_m) >= 4:
                break
        for mid, cb in cand_m:
            dkm = _dist_km(sim, bb, cb) * 1.15
            sea = (bb.get("feature") != cb.get("feature")) and (bb.get("port") or cb.get("port"))
            if bb.get("feature") != cb.get("feature") and not (bb.get("port") or cb.get("port")):
                sea = True
            _add_edge(("b", bid), ("m", mid), max(dkm, 0.5), bool(sea))

    start, goal = ("b", b1_id), ("b", b2_id)
    pq = [(0.0, start)]
    best = {start: 0.0}
    prev = {}
    while pq:
        cost, u = heapq.heappop(pq)
        if u == goal:
            break
        if cost > best.get(u, 1e18):
            continue
        for v, wt, d_km, days, sea in adj.get(u, []):
            nc = cost + wt
            if nc < best.get(v, 1e18):
                best[v] = nc
                prev[v] = (u, d_km, days, sea)
                heapq.heappush(pq, (nc, v))

    # If graphs are disconnected (rare edge case) — direct route
    if goal not in prev and start != goal:
        d_km = max(1.0, direct_km * 1.25)
        sea = b1.get("feature") != b2.get("feature")
        spd = mc["sea_km"] if sea else mc["land_km"]
        path_edges = [(start, goal, d_km, d_km / spd, sea)]
    else:
        path_edges = []
        cur = goal
        while cur != start:
            u, d_km, days, sea = prev[cur]
            path_edges.append((u, cur, d_km, days, sea))
            cur = u
        path_edges.reverse()

    legs = []
    points = []
    route_states = set()
    route_markets = set()
    route_burgs = {b1_id, b2_id}
    has_sea = False
    has_land = False
    sea_km_total = 0.0
    total_km = 0.0
    total_days = 0.0

    for idx, (u, v, d_km, days, sea) in enumerate(path_edges):
        iu, iv = _node_info(u), _node_info(v)
        if idx == 0:
            points.append(dict(x=iu["x"], y=iu["y"], name=iu["name"], sea=False))
        points.append(dict(x=iv["x"], y=iv["y"], name=iv["name"], sea=bool(sea)))
        sid = iv["state"]
        route_states.add(iu["state"])
        route_states.add(iv["state"])
        route_markets.add(iu["market"])
        route_markets.add(iv["market"])
        total_km += d_km
        total_days += days
        if sea:
            has_sea = True
            sea_km_total += d_km
        else:
            has_land = True
        legs.append(dict(
            from_name=iu["name"], to_name=iv["name"],
            dist_km=round(d_km, 1), days=round(days, 1), sea=bool(sea),
            state_id=sid, state_uk=sim.sname(sid),
        ))

    # Travel cost adjusted for food prices
    food_avg = sum(sim.price_index("food", s) for s in route_states) / max(len(route_states), 1)
    sea_fare = (sea_km_total / 100.0) * 10000.0 * (1.2 if mode == "ship" else 1.0)
    cost_mm = int(round((total_days * mc["day_mm"] * (0.6 + 0.4 * food_avg)) + sea_fare))

    # Threats and danger
    hazards = []
    danger = 6  # base danger of untamed roads
    war_states = set()
    for wr in sim.w.get("wars", []):
        ws = set(wr["attackers"]) | set(wr["defenders"])
        hit = ws & route_states
        if hit:
            war_states |= hit
            hazards.append(f"War '{wr['name']}' affects states along the route ({', '.join(sim.sname(s) for s in sorted(hit))}).")
    danger += min(50, 25 * len(war_states))

    t = sim.tick_index()
    for ep in sim.w.get("epidemics", []):
        m_hits = [mid for mid in ep.get("markets", {}) if mid in route_markets]
        if m_hits:
            danger += 25
            hazards.append(f"Epidemic '{ep['name']}' in markets: {', '.join(sim.markets[mid]['uk'] for mid in m_hits)}.")

    hazard_keys = {
        "bandit_roads", "piracy_surge", "sea_storm", "harsh_winter",
        "monster_horde", "undead_incursion", "dragon_attack", "peasant_revolt",
    }
    state_names = {sim.sname(s) for s in route_states}
    market_names = {sim.markets[mid]["uk"] for mid in route_markets if mid in sim.markets}
    burg_names = {sim.bname(bid) for bid in route_burgs}
    all_target_names = state_names | market_names | burg_names
    seen_ev = set()
    for ev in sim.w.get("active_events", []):
        if ev.get("until", t + 1) <= t or ev.get("key") not in hazard_keys:
            continue
        tgt = ev.get("target")
        if tgt in all_target_names or any(s in route_states for s in (ev.get("states") or [])):
            sig = (ev["key"], tgt)
            if sig in seen_ev:
                continue
            seen_ev.add(sig)
            danger += 10 + 5 * int(ev.get("sev", 1))
            hazards.append(f"{ev['title']} ({tgt}): {ev['text']}")

    cold_max = max((E.season(sim.w["date"]["month"], sim.lat[bid])[1] for bid in (b1_id, b2_id)), default=0.0)
    if cold_max > 0.35:
        danger += 12
        hazards.append(f"Severe winter cold ({LD.MONTHS_UK[sim.w['date']['month'] - 1]}): extra risk of frostbite and snowdrifts.")

    danger = min(100, max(0, int(round(danger))))
    if danger >= 70:
        d_level = "Deadly"
    elif danger >= 45:
        d_level = "Dangerous"
    elif danger >= 20:
        d_level = "Moderate Risk"
    else:
        d_level = "Safe"

    # Danger now has mechanical weight: slower and costlier travel, not just flavor.
    risk_days = total_days * (1.0 + danger / 400.0)
    cost_mm = int(round(cost_mm * (1.0 + danger / 200.0)))

    # Encounters for the D&D session. Danger level determines which three
    # encounters are selected — high risk crowds out quiet options.
    encounter_pool = []
    if war_states:
        encounter_pool.append("A military patrol or band of deserters demands papers or a toll at the crossing.")
    if has_sea:
        encounter_pool.append("A pirate schooner or sea serpent stalks the vessel in open waters.")
    if any("undead" in h.lower() or "monster" in h.lower() or "dragon" in h.lower() for h in hazards):
        encounter_pool.append("An ambush of monsters or undead near an abandoned outpost / ruins along the road.")
    if any("epidemic" in h.lower() or "plague" in h.lower() for h in hazards):
        encounter_pool.append("A quarantine cordon of guards and a crowd of refugees outside the city gate.")
    if has_land:
        encounter_pool.append("A broken merchant wagon blocks the road; traders ask for an escort to the nearest market.")
    if cold_max > 0.35:
        encounter_pool.append("A sudden blizzard or pack of hungry wolves forces travelers to seek shelter at an inn.")
    fallbacks = [
        "A traveling bard or guild herald shares fresh rumors about prices and neighbor intrigues.",
        "Highwaymen staged a fake roadblock and demand a toll to pass.",
        "A mysterious alchemist caravan seeks a guide in exchange for a discount on potions.",
    ]
    for fb in fallbacks:
        if fb not in encounter_pool:
            encounter_pool.append(fb)
    rotation = (danger // 20) % len(encounter_pool)
    encounters = [encounter_pool[(rotation + i) % len(encounter_pool)] for i in range(3)]

    return dict(
        from_id=b1_id, from_uk=b1["uk"], to_id=b2_id, to_uk=b2["uk"],
        mode=mode, mode_name=mc["name"],
        total_km=round(total_km, 1), total_days=round(risk_days, 1),
        cost_mm=cost_mm, cost_coins=fmt_mm(cost_mm),
        danger_score=danger, danger_level=d_level,
        legs=legs, hazards=hazards, encounters=encounters, points=points,
    )


def generate_quest_hooks(sim, state_id=None, limit=10, include_claimed=False, include_accepted=False):
    """Generate adventure quests and rumors for the party from active events, wars, epidemics, and shortages."""
    try:
        sid_filter = int(state_id) if state_id not in (None, "", "all") else None
    except (TypeError, ValueError, OverflowError):
        sid_filter = None
    state_name_filter = sim.sname(sid_filter) if sid_filter is not None and sid_filter in sim.states else None
    t = sim.tick_index()
    hooks = []

    def _matches(ev_states, tgt_name):
        if sid_filter is None:
            return True
        if sid_filter in (ev_states or []):
            return True
        if tgt_name == state_name_filter:
            return True
        for bid in sim.state_burgs.get(sid_filter, []):
            b = sim.burgs[bid]
            if tgt_name in (b["uk"], sim.markets[b["market"]]["uk"]):
                return True
        return False

    def _gov_for_target(tgt_name, ev_states):
        for b in sim.burgs.values():
            if b["uk"] == tgt_name or sim.markets[b["market"]]["uk"] == tgt_name:
                pr = sim.provinces.get(b.get("province"))
                if pr and pr.get("governor"):
                    return f"{pr['governor']['name']} ({pr['uk']})"
        for sid in (ev_states or []):
            pids = sim.state_provinces.get(sid, [])
            if pids:
                pr = sim.provinces[pids[0]]
                if pr.get("governor"):
                    return f"{pr['governor']['name']} ({pr['uk']})"
        return None

    # 0. Imported quest hooks from Obsidian
    for cq in (sim.w.get("custom_quests") or []):
        if not isinstance(cq, dict) or not cq.get("title"):
            continue
        q_st = str(cq.get("state_uk") or "").strip().lower()
        q_loc = str(cq.get("location") or "").strip().lower()
        if sid_filter is not None and state_name_filter:
            sf_low = state_name_filter.lower()
            if sf_low not in q_st and q_st not in sf_low and sf_low not in q_loc:
                continue
        hooks.append(dict(
            title=str(cq["title"])[:96],
            category=str(cq.get("category") or "Obsidian Note")[:40],
            location=str(cq.get("location") or state_name_filter or "World")[:80],
            state_uk=str(cq.get("state_uk") or state_name_filter or "World")[:80],
            patron=str(cq.get("patron") or "From GM Vault")[:80],
            reward=str(cq.get("reward") or "Story reward")[:48],
            urgency=str(cq.get("urgency") or "Normal")[:32],
            text=str(cq.get("text") or "")[:300],
        ))

    # 1. Active events
    ev_patrons = {
        "mine_collapse": ("Miners Guild", "Economy", "Rescue trapped miners and clear the collapsed tunnel"),
        "monster_horde": ("City Council & Watch", "Combat", "Repel monster raids on border villages and locate their lair"),
        "dungeon_breach": ("Arcane Collegium", "Exploration", "Seal the dungeon breach pouring forth aberrations"),
        "dragon_attack": ("Royal Governor", "Combat", "Track down the dragon raiding homesteads or evacuate the treasury"),
        "undead_incursion": ("Order of Iconoclasts", "Occult", "Destroy the necromantic nexus and rescue refugees"),
        "piracy_surge": ("Maritime Merchants League", "Maritime", "Ambush the pirate flotilla and recover stolen cargo"),
        "bandit_roads": ("Merchant Guild", "Escort", "Escort a caravan along the perilous road and defeat the bandit leader"),
        "black_rust": ("Smiths Guild", "Investigation", "Trace the source of the Black Rust curse and secure a protective reagent"),
        "guild_strike": ("City Magistrate", "Diplomacy", "Mediate the dispute between guilds and merchants or expose agitators"),
        "noble_conspiracy": ("Privy Chancellery", "Intrigue", "Expose court conspirators before a rebellion erupts"),
        "peasant_revolt": ("Local Prefect", "Diplomacy", "Negotiate with rebel leaders or quell the uprising"),
    }
    for ev in sorted(sim.w.get("active_events", []), key=lambda x: -x.get("sev", 1)):
        if ev.get("until", t + 1) <= t:
            continue
        tgt = ev.get("target", "World")
        if not _matches(ev.get("states"), tgt):
            continue
        sev = int(ev.get("sev", 1))
        patron, cat, summary = ev_patrons.get(
            ev["key"], ("Local Authorities", "Adventure", f"Help townsfolk overcome the aftermath of '{ev['title']}'")
        )
        gov_patron = _gov_for_target(tgt, ev.get("states"))
        if gov_patron and ev["key"] in ("monster_horde", "dragon_attack", "undead_incursion", "peasant_revolt", "bandit_roads", "dungeon_breach"):
            patron = gov_patron
        reward_zm = 60 * sev + (40 if ev["key"] in ("dragon_attack", "undead_incursion", "black_rust") else 0)
        hooks.append(dict(
            title=f"{ev['title']}: {tgt}",
            category=cat,
            location=tgt,
            state_uk=tgt if any(st["uk"] == tgt for st in sim.states.values()) else "Region",
            patron=patron,
            reward=f"{reward_zm} gp",
            urgency=f"Severity {sev}",
            text=f"{summary}. Hook: {ev['text']}",
        ))

    # 1b. Sieges, province occupations, and disloyal governor plots
    for pid, pr in sim.provinces.items():
        sid = pr["state"]
        occ = pr.get("occupied_by")
        if sid_filter is not None and sid != sid_filter and occ != sid_filter:
            continue
        gov = pr.get("governor") or {}
        if pr.get("siege", 0.0) > 0:
            hooks.append(dict(
                title=f"Break the Siege: {pr['uk']}",
                category="War",
                location=sim.bname(pr.get("burg")),
                state_uk=sim.sname(sid),
                patron=f"{gov.get('name', 'Commandant')} ({pr['uk']})",
                reward="180 gp",
                urgency=f"Siege {pr['siege']:.0f}%",
                text=f"Enemy forces besiege {sim.bname(pr.get('burg'))}, capital of {pr['uk']}. A sortie or blockade run is urgently needed.",
            ))
        elif occ:
            hooks.append(dict(
                title=f"Resistance in Occupied {pr['uk']}",
                category="War",
                location=pr["uk"],
                state_uk=sim.sname(sid),
                patron=f"Loyalists ({sim.sname(sid)})",
                reward="160 gp",
                urgency="Occupation",
                text=f"Province {pr['uk']} is occupied by {sim.sname(occ)}. Local partisans seek aid for sabotage or rescuing the captive governor.",
            ))
        elif gov.get("loyalty", 70.0) < 35.0:
            hooks.append(dict(
                title=f"Governor's Plot: {pr['uk']}",
                category="Intrigue",
                location=sim.bname(pr.get("burg")),
                state_uk=sim.sname(sid),
                patron=f"Privy Chancellery ({sim.sname(sid)})",
                reward="130 gp",
                urgency=f"Loyalty {gov.get('loyalty', 0):.0f}%",
                text=f"{gov.get('name', 'The Governor')} is suspected of separatism and secret parleys. The party can expose the plot — or join the rebels.",
            ))

    # 2. Wars
    for wr in sim.w.get("wars", []):
        ws = wr["attackers"] + wr["defenders"]
        if sid_filter is not None and sid_filter not in ws:
            continue
        a_uk = ", ".join(sim.sname(s) for s in wr["attackers"])
        d_uk = ", ".join(sim.sname(s) for s in wr["defenders"])
        hooks.append(dict(
            title=f"War Commission ({wr['name']})",
            category="War",
            location=d_uk,
            state_uk=a_uk,
            patron="Army HQ / Smugglers",
            reward="150 gp + spoils",
            urgency="Urgent",
            text=f"War rages between {a_uk} and {d_uk} (score {wr['score']:+.0f}). Rear scouting, prisoner rescue, or covert supply runs are needed.",
        ))

    # 3. Epidemics
    for ep in sim.w.get("epidemics", []):
        for mid in list(ep.get("markets", {}))[:3]:
            if mid not in sim.markets:
                continue
            ms = sim.market_state[mid]
            if sid_filter is not None and ms != sid_filter:
                continue
            hooks.append(dict(
                title=f"Quarantine & Remedies: {sim.markets[mid]['uk']}",
                category="Relief",
                location=sim.markets[mid]["uk"],
                state_uk=sim.sname(ms),
                patron="Healers Order / Magistrate",
                reward="120 gp",
                urgency="High",
                text=f"Outbreak of '{ep['name']}' in {sim.markets[mid]['uk']}. Urgent delivery of alchemical reagents or carrier isolation is required.",
            ))

    # 4. Acute commodity shortages
    scarcities = []
    for mid, m in sim.markets.items():
        ms = sim.market_state[mid]
        if sid_filter is not None and ms != sid_filter:
            continue
        for g, p in m.get("price", {}).items():
            base = max(sim.goods[g]["value"], 1.0)
            ratio = p / base
            if ratio >= 4.2 and sim.goods[g]["value"] >= 3:
                scarcities.append((ratio, mid, g, p))
    scarcities.sort(reverse=True)
    for ratio, mid, g, p in scarcities[:4]:
        g_uk = LD.good_uk(g, sim.goods)
        ms = sim.market_state[mid]
        hooks.append(dict(
            title=f"Delivery Contract: {g_uk} -> {sim.markets[mid]['uk']}",
            category="Trade",
            location=sim.markets[mid]["uk"],
            state_uk=sim.sname(ms),
            patron="Local Merchant House",
            reward=f"{int(round(ratio * 25))} gp + % of profit",
            urgency=f"Price {int(ratio * 100)}%",
            text=f"Acute shortage of '{g_uk}' at {sim.markets[mid]['uk']} ({fmt_mm(p * _value_to_mm())} per {sim.goods[g]['unit']}). Merchants pay handsomely for safe shipment escort.",
        ))

    if not hooks:
        hooks.append(dict(
            title="Diplomatic Courier Escort",
            category="Travel",
            location="Capital",
            state_uk=state_name_filter or "World",
            patron="Chancellery",
            reward="50 gp",
            urgency="Normal",
            text="The realm is relatively calm; the guild offers paid courier protection between neighboring markets.",
        ))

    # Accepted quests are no longer re-offered as fresh listings — the
    # active quests list is separate. Use an explicit flag to include them.
    board = sim.w.get("quests") or {}
    if not isinstance(board, dict):
        board = {}
    if include_accepted and isinstance(board.get("active"), list):
        for q in board["active"]:
            if not isinstance(q, dict):
                continue
            if sid_filter is not None and q.get("state_uk") not in (state_name_filter, "World"):
                continue
            hooks.insert(0, dict(q, accepted=True))

    for h in hooks:
        sig = "|".join(str(h.get(k, "")) for k in ("title", "category", "location", "patron"))
        h.setdefault("id", "q-" + hashlib.sha1(sig.encode("utf-8")).hexdigest()[:10])

    if not include_claimed:
        claimed = set()
        for key in ("claimed", "active", "completed", "expired"):
            for q in (board.get(key) or []):
                claimed.add(str(q.get("id")) if isinstance(q, dict) else str(q))
        hooks = [h for h in hooks if str(h.get("id")) not in claimed]
    return hooks[:limit]


def _quest_due(q, fallback):
    """Safely read due_tick: malformed/non-numeric values do not break expiry."""
    try:
        v = q.get("due_tick", fallback) if isinstance(q, dict) else fallback
        if v is None or isinstance(v, bool):
            return fallback
        return int(v)
    except (TypeError, ValueError, OverflowError):
        return fallback


def _due_offset(hook):
    """Deadline depends on quest urgency/severity."""
    urg = str((hook or {}).get("urgency") or "").lower()
    m = re.search(r"\d+", urg)
    sev = int(m.group(0)) if m else 0
    span = max(6, 20 - 2 * sev) if sev else 18
    if any(k in urg for k in ("urgent", "high", "siege", "occupation", "терміново", "висока", "облога", "окупація")):
        span = min(span, 12)
    elif "normal" in urg or "звичайна" in urg:
        span = max(span, 20)
    return max(3, min(60, span))


def _quest_store(sim):
    board = sim.w.get("quests")
    if not isinstance(board, dict):
        board = {}
        sim.w["quests"] = board
    for key in ("active", "completed", "expired", "claimed"):
        if not isinstance(board.get(key), list):
            board[key] = []
    try:
        board["next_id"] = int(board.get("next_id", 1))
    except (TypeError, ValueError, OverflowError):
        board["next_id"] = 1
    # Coerce due_tick once on load so every consumer sees a plain int.
    fallback = sim.tick_index() + 18
    for q in board["active"]:
        if isinstance(q, dict):
            q["due_tick"] = _quest_due(q, fallback)
    return board


def _reward_zm(text):
    """Parse plain and grouped coin sums: '120 gp', '1 200 gp', '1,200 gp'."""
    m = re.search(r"(\d+(?:[\s,\u00a0]\d+)*)\s*(?:gp|зм)", str(text or ""), re.IGNORECASE)
    if not m:
        return 0
    digits = re.sub(r"\D", "", m.group(1))
    return int(digits) if digits else 0


def _state_id_by_uk(sim, uk):
    if uk in (None, "", "World", "Region", "Світ", "Регіон"):
        return None
    for sid, st in sim.states.items():
        if st.get("uk") == uk or st.get("name") == uk:
            return sid
    return None


def accept_quest(sim, quest_id, state_id=None):
    """Accept a quest from the board; reward is not paid yet."""
    board = _quest_store(sim)
    raw_id = str(quest_id)
    # Re-accepting any already claimed ID is disallowed.
    for key in ("active", "completed", "expired"):
        for q in board[key]:
            if not isinstance(q, dict):
                continue
            if str(q.get("id")) == raw_id or str(q.get("quest_id")) == raw_id:
                return q if key == "active" else None
    if raw_id in {str(x) for x in board["claimed"]}:
        return None
    hook = next((h for h in generate_quest_hooks(sim, state_id, limit=200)
                 if str(h.get("id")) == raw_id), None)
    if hook is None:
        return None
    qid = int(board["next_id"])
    board["next_id"] = qid + 1
    tick = sim.tick_index()
    quest = dict(hook, quest_id=qid, accepted_tick=tick,
                 due_tick=tick + _due_offset(hook), status="active")
    board["active"].append(quest)
    board["claimed"].append(str(hook["id"]))
    sim.log("gm", f"Accepted quest '{quest['title']}' (reward {quest.get('reward', '—')}).")
    return quest


def complete_quest(sim, quest_id, success=True):
    """Complete a quest and deduct/pay the reward from the sponsor state's treasury."""
    board = _quest_store(sim)
    quest = next((q for q in board["active"] if isinstance(q, dict) and
                  (str(q.get("id")) == str(quest_id) or str(q.get("quest_id")) == str(quest_id))), None)
    if quest is None:
        return None
    board["active"].remove(quest)
    sid = _state_id_by_uk(sim, quest.get("state_uk"))
    reward_zm = max(0, _reward_zm(quest.get("reward")))
    paid = 0.0
    if success and sid:
        try:
            available = max(0.0, float(sim.states[sid].get("treasury", 0.0)))
        except (TypeError, ValueError, OverflowError):
            available = 0.0
        paid = min(reward_zm, available)
        sim.states[sid]["treasury"] = available - paid
    note = ""
    if not success:
        note = "No reward paid: quest failed."
    elif not sid:
        note = "No reward paid: patron state not found."
    out = dict(quest, status="completed" if success else "failed",
               completed_tick=sim.tick_index(), paid_zm=int(paid), payment_note=note)
    board["completed"].append(out)
    # Update D&D party purse and reputation
    p = ensure_party(sim)
    if success:
        p["gold_zm"] = round(float(p.get("gold_zm", 0.0)) + paid, 2)
        if sid:
            adjust_party_rep(sim, "state", sid, 10)
    elif sid:
        adjust_party_rep(sim, "state", sid, -8)
    sim.log("gm", f"Quest '{quest['title']}': {'completed' if success else 'failed'}." +
            (f" Paid {int(paid)} gp." if paid else " No reward paid."))
    return out


def expire_quests(sim):
    """Close expired quests; called by GM or before reporting."""
    board = _quest_store(sim)
    t = sim.tick_index()
    expired = [q for q in board["active"] if isinstance(q, dict) and _quest_due(q, t + 1) <= t]
    for q in expired:
        board["active"].remove(q)
        board["expired"].append(dict(q, status="expired", expired_tick=t))
        sim.log("gm", f"Quest '{q.get('title', q.get('id', '—'))}' expired.")
    return len(expired)


def generate_npc(sim, state_id=None, role=None):
    """Generate an NPC name, traits, and hook from lore and current events."""
    sid = None
    if state_id not in (None, "", "all"):
        try:
            cand = int(state_id)
        except (TypeError, ValueError, OverflowError):
            cand = None
        if cand in sim.states:
            sid = cand
    st = sim.states.get(sid) if sid is not None else None
    culture = str((st or {}).get("culture") or "Generic")
    syllable_table = getattr(LD, "CULTURE_SYLLABLES", {}) or {}
    syllables = syllable_table.get(culture) or syllable_table.get("Generic")
    role_txt = role if isinstance(role, str) else ("" if role is None else str(role))
    role_txt = role_txt.strip()[:64]
    npcs = sim.w.get("npcs")
    if not isinstance(npcs, list):
        npcs = []
    # Each call within the same tick should yield a distinct NPC.
    seed = (sim.w.get("meta") or {}).get("sim_seed", 1)
    rng = random.Random(f"{seed}-npc-{sim.tick_index()}-{sid}-{role_txt}-{len(npcs)}-{uuid.uuid4().hex[:8]}")

    custom_npcs = [n for n in (sim.w.get("custom_npcs") or []) if isinstance(n, dict) and n.get("name")]
    if custom_npcs:
        pool = list(custom_npcs)
        if st is not None:
            st_uk_l = str(st.get("uk") or "").lower()
            st_nm_l = str(st.get("name") or "").lower()
            by_st = [
                n for n in pool
                if any(
                    k and (k in str(n.get(fld) or "").lower() or str(n.get(fld) or "").lower() in k)
                    for k in (st_uk_l, st_nm_l)
                    for fld in ("state_uk", "location", "faction")
                )
            ]
            if by_st:
                pool = by_st
        if role_txt:
            r_low = role_txt.lower()
            by_role = [
                n for n in pool
                if r_low in str(n.get("role") or "").lower() or r_low in str(n.get("hook") or "").lower()
            ]
            if by_role:
                pool = by_role
        if pool:
            picked = rng.choice(pool)
            return dict(
                name=str(picked["name"])[:64],
                role=role_txt or str(picked.get("role") or "figure")[:64],
                faction=str(picked.get("faction") or (st or {}).get("uk") or "World")[:80],
                traits=list(picked.get("traits") or ["From Obsidian notes"]),
                hook=str(picked.get("hook") or "Active in this region")[:180],
                location=str(picked.get("location") or (sim.sname(sid) if sid is not None else "World"))[:80],
            )

    if isinstance(syllables, (list, tuple)) and len(syllables) >= 2 and syllables[0] and syllables[1]:
        name = str(rng.choice(syllables[0])) + str(rng.choice(syllables[1]))
    else:
        name = "Wanderer"
    name = name.strip()[:64] or "Wanderer"
    roles = ["merchant", "governor", "knight", "alchemist", "herald", "bandit", "priestess", "captain"]
    role_out = role_txt or rng.choice(roles)
    traits = rng.sample(["irritable", "always keeps their word", "in debt to a guild", "secret patron", "scarred hand",
                         "thrill-seeker", "suspicious of strangers", "connected at court"], 2)
    try:
        hooks = generate_quest_hooks(sim, sid, limit=5)
    except Exception:
        hooks = []
    hook = "Seeking work in the nearest city"
    if hooks:
        picked = rng.choice(hooks)
        hook = str((picked.get("title") if isinstance(picked, dict) else picked) or hook)[:160]
    candidates = [g.get("name") for g in (sim.w.get("guilds") or []) if isinstance(g, dict)] or \
                 [x.get("uk") for x in sim.states.values() if isinstance(x, dict)] or ["Local Community"]
    candidates = [str(x).strip()[:80] for x in candidates if str(x or "").strip()]
    faction = rng.choice(candidates) if candidates else "Local Community"
    return dict(name=name, role=role_out, faction=faction, traits=traits, hook=hook,
                location=sim.sname(sid) if sid is not None else "World")


# ---------------------------------------------------------------------------
# D&D player party tracker on the world map, assets, and scene generator
# ---------------------------------------------------------------------------
def ensure_party(sim):
    """Return or initialize the player party object in `world["party"]`."""
    w = sim.w
    p = w.get("party")
    if not isinstance(p, dict):
        p = {}
        w["party"] = p
    burgs = sorted(sim.burgs.values(), key=lambda b: (-int(bool(b.get("capital"))), -float(b.get("pop", 0.0))))
    default_bid = burgs[0]["id"] if burgs else None
    try:
        bid = int(p.get("burg_id"))
    except (TypeError, ValueError, OverflowError):
        bid = default_bid
    if bid not in sim.burgs:
        bid = default_bid
    b = sim.burgs.get(bid, {})
    p["name"] = str(p.get("name") or "Seekers Company")[:80]
    p["burg_id"] = bid
    p["x"] = round(float(b.get("x", 0.0)), 1)
    p["y"] = round(float(b.get("y", 0.0)), 1)
    try:
        g_val = float(p.get("gold_zm", 250.0))
        p["gold_zm"] = round(max(0.0, g_val if math.isfinite(g_val) else 250.0), 2)
    except (TypeError, ValueError, OverflowError):
        p["gold_zm"] = 250.0
    try:
        sup = float(p.get("supplies_days", 14.0))
        p["supplies_days"] = round(max(0.0, sup if math.isfinite(sup) else 14.0), 1)
    except (TypeError, ValueError, OverflowError):
        p["supplies_days"] = 14.0
    try:
        lvl = int(p.get("level", 3))
        p["level"] = max(1, min(20, lvl))
    except (TypeError, ValueError, OverflowError):
        p["level"] = 3
    mode = str(p.get("mode") or "foot")
    p["mode"] = mode if mode in MODES else "foot"
    rep = p.get("reputation")
    if not isinstance(rep, dict):
        rep = {}
        p["reputation"] = rep
    for k in ("states", "guilds"):
        sub = rep.get(k)
        if not isinstance(sub, dict):
            rep[k] = {}
        else:
            clean = {}
            for tk, tv in sub.items():
                try:
                    clean[str(tk)] = max(-100, min(100, int(tv)))
                except (TypeError, ValueError, OverflowError):
                    pass
            rep[k] = clean
    if not isinstance(p.get("assets"), list):
        p["assets"] = []
    if not isinstance(p.get("log"), list):
        p["log"] = []
    return p


def adjust_party_rep(sim, scope, target_id, delta):
    """Adjust party reputation with a state or guild within [-100, +100]."""
    p = ensure_party(sim)
    sc = "guilds" if str(scope).lower().startswith("guild") else "states"
    key = str(target_id)
    try:
        dv = int(round(float(delta)))
    except (TypeError, ValueError, OverflowError):
        dv = 0
    cur = int(p["reputation"][sc].get(key, 0))
    nxt = max(-100, min(100, cur + dv))
    p["reputation"][sc][key] = nxt
    return nxt


def update_party(sim, name=None, level=None, mode=None, gold_delta=None, gold_zm=None,
                 supplies_delta=None, supplies_days=None, rep_scope=None, rep_target=None, rep_delta=None):
    """Update party parameters (name, level, gold, supplies, reputation)."""
    p = ensure_party(sim)
    if name is not None and str(name).strip():
        p["name"] = str(name).strip()[:80]
    if level is not None:
        try:
            p["level"] = max(1, min(20, int(level)))
        except (TypeError, ValueError, OverflowError):
            pass
    if mode is not None and str(mode) in MODES:
        p["mode"] = str(mode)
    if gold_zm is not None:
        try:
            v = float(gold_zm)
            if math.isfinite(v):
                p["gold_zm"] = round(max(0.0, v), 2)
        except (TypeError, ValueError, OverflowError):
            pass
    if gold_delta is not None:
        try:
            v = float(gold_delta)
            if math.isfinite(v):
                p["gold_zm"] = round(max(0.0, float(p["gold_zm"]) + v), 2)
        except (TypeError, ValueError, OverflowError):
            pass
    if supplies_days is not None:
        try:
            v = float(supplies_days)
            if math.isfinite(v):
                p["supplies_days"] = round(max(0.0, v), 1)
        except (TypeError, ValueError, OverflowError):
            pass
    if supplies_delta is not None:
        try:
            v = float(supplies_delta)
            if math.isfinite(v):
                p["supplies_days"] = round(max(0.0, float(p["supplies_days"]) + v), 1)
        except (TypeError, ValueError, OverflowError):
            pass
    if rep_scope and rep_target is not None and rep_delta is not None:
        adjust_party_rep(sim, rep_scope, rep_target, rep_delta)
    return p


def move_party(sim, to_burg_id, mode=None, consume_supplies=True):
    """Move party token to another city, consume supplies, and generate a scene."""
    p = ensure_party(sim)
    cur_bid = p.get("burg_id")
    dst_bid = int(to_burg_id)
    if dst_bid not in sim.burgs:
        raise ValueError("Destination city not found")
    eff_mode = str(mode) if (mode in MODES) else p.get("mode", "foot")
    route = travel_route(sim, cur_bid, dst_bid, mode=eff_mode) if cur_bid in sim.burgs else travel_route(sim, dst_bid, dst_bid, mode=eff_mode)
    dst_b = sim.burgs[dst_bid]
    p["burg_id"] = dst_bid
    p["x"] = round(float(dst_b["x"]), 1)
    p["y"] = round(float(dst_b["y"]), 1)
    p["mode"] = eff_mode

    days_used = float(route.get("total_days", 0.0))
    gold_spent = 0.0
    if consume_supplies and days_used > 0:
        cur_sup = float(p.get("supplies_days", 0.0))
        if cur_sup >= days_used:
            p["supplies_days"] = round(cur_sup - days_used, 1)
        else:
            shortage_ratio = (days_used - cur_sup) / max(days_used, 1.0)
            p["supplies_days"] = 0.0
            gold_spent = round((route.get("cost_mm", 0) / 10000.0) * shortage_ratio, 2)
            p["gold_zm"] = round(max(0.0, float(p["gold_zm"]) - gold_spent), 2)
        # If the party owns an estate in the destination city, refill basic supplies
        if any(a.get("kind") == "manor" and a.get("burg_id") == dst_bid for a in p.get("assets", [])):
            p["supplies_days"] = max(float(p["supplies_days"]), 14.0)

    d = sim.w["date"]
    entry = dict(
        y=d["year"], m=d["month"],
        from_uk=route["from_uk"], to_uk=route["to_uk"],
        days=route["total_days"], danger=route["danger_score"],
        mode=route["mode_name"],
    )
    p["log"].append(entry)
    if len(p["log"]) > 30:
        del p["log"][:len(p["log"]) - 30]
    sim.log("party", f"Party '{p['name']}' arrived in {dst_b['uk']} ({route['mode_name']}, {route['total_days']} d., risk {route['danger_score']}/100).",
            burg=dst_bid, state=dst_b["state"], sev=2)
    scene = generate_scene(sim, dst_bid, scene_kind="road" if days_used > 0 else "tavern")
    return dict(party=p, route=route, scene=scene, gold_spent_zm=gold_spent)


def buy_party_asset(sim, kind, burg_id=None, name=None):
    """Purchase a caravan, ship, tavern, estate, or workshop for the party."""
    p = ensure_party(sim)
    k = str(kind)
    spec = PARTY_ASSET_CATALOG.get(k)
    if not spec:
        raise ValueError("Unknown party asset type")
    bid = int(burg_id) if burg_id not in (None, "") else p.get("burg_id")
    if bid not in sim.burgs:
        raise ValueError("City for asset not found")
    b = sim.burgs[bid]
    if spec.get("port_only") and not b.get("port"):
        raise ValueError("A ship can only be purchased in a port city")
    cost = float(spec["cost_zm"])
    if float(p.get("gold_zm", 0.0)) < cost:
        raise ValueError(f"Insufficient party gold: {cost:.0f} gp required")
    p["gold_zm"] = round(float(p["gold_zm"]) - cost, 2)
    asset_name = str(name or f"{spec['name']} ({b['uk']})")[:80]
    aid = f"pa_{len(p['assets']) + 1}_{uuid.uuid4().hex[:5]}"
    rec = dict(
        id=aid, kind=k, name=asset_name,
        burg_id=bid, burg_uk=b["uk"], state_uk=sim.sname(b["state"]),
        cost_zm=cost, income_zm=float(spec["income_zm"]),
        note=spec["note"],
    )
    p["assets"].append(rec)
    if spec.get("mode_bonus"):
        p["mode"] = spec["mode_bonus"]
    sim.log("party", f"Party '{p['name']}' purchased asset: {asset_name} for {cost:.0f} gp.",
            burg=bid, state=b["state"], sev=2)
    return dict(party=p, asset=rec)


def generate_scene(sim, burg_id=None, scene_kind="auto"):
    """Generate a contextual D&D scene (tavern, road, governor court, black market) for the GM."""
    p = ensure_party(sim)
    bid = int(burg_id) if burg_id not in (None, "") else p.get("burg_id")
    if bid not in sim.burgs:
        raise KeyError("City not found")
    b = sim.burgs[bid]
    sid = b["state"]
    st = sim.states[sid]
    pr = sim.provinces.get(b.get("province")) or {}
    gov = pr.get("governor") or {}
    mk = sim.markets.get(b.get("market")) or {}
    blds = set(b.get("buildings") or ())
    in_war = bool(PO.in_war(sim, sid))
    siege = float(pr.get("siege", 0.0) or 0.0)
    occ = pr.get("occupied_by") or b.get("occupied_by")
    rep = int((p.get("reputation") or {}).get("states", {}).get(str(sid), 0))
    hooks = generate_quest_hooks(sim, sid, limit=3)

    kind = str(scene_kind or "auto").lower()
    if kind == "auto":
        if "black_market" in blds:
            kind = "market"
        elif siege > 0 or occ or float(gov.get("loyalty", 70.0)) < 40.0:
            kind = "court"
        else:
            kind = "tavern"

    seed = (sim.w.get("meta") or {}).get("sim_seed", 1)
    rng = random.Random(f"{seed}-scene-{sim.tick_index()}-{bid}-{kind}-{len(p.get('log', []))}")
    npc = generate_npc(sim, state_id=sid, role={"tavern": "innkeeper", "road": "guard captain", "court": "governor's advisor", "market": "smuggler"}.get(kind, "merchant"))

    if kind == "road":
        title = f"Encounter on the Approaches to {b['uk']}"
        atmosphere = (
            f"The road through {pr.get('uk', st['uk'])} is watched by {('military patrols' if in_war else 'road wardens')}. "
            + ("Siege artillery echoes nearby." if siege > 0 else "Wagons crowd the roadside.")
        )
        checks = [
            f"Perception (Wisdom) DC {12 + (3 if in_war else 0)}: spot an ambush or broken bridge in time.",
            "Survival (Wisdom) DC 13: find a safe detour or smuggler tracks.",
            f"Persuasion (Charisma) DC {13 - (2 if rep >= 25 else 0)}: talk past the crossing guards without a bribe.",
        ]
        comp = rng.choice([
            "An overturned merchant wagon with valuable cargo blocks the road before the bridge.",
            "A scout detachment demands travel papers or double war toll.",
            "Tracks of monsters or deserters appear along the road at dusk.",
        ])
    elif kind == "court":
        title = f"Audience at {b['uk']} Keep ({pr.get('uk', st['uk'])})"
        loy = float(gov.get("loyalty", 70.0))
        atmosphere = (
            f"Halls of {gov.get('name', 'the local governor')} (crown loyalty: {loy:.0f}%). "
            + ("Vassals whisper of rebellion." if loy < 40 else "Vigilant guards inspect every visitor.")
        )
        checks = [
            "Insight (Wisdom) DC 14: discern the hidden motives of the governor and their faction.",
            "History / Nobility (Intelligence) DC 12: address the court with proper etiquette and heraldry.",
            f"Persuasion (Charisma) DC {15 - (2 if rep >= 30 else (-2 if rep <= -30 else 0))}: negotiate access to storehouses or treasury.",
        ]
        comp = rng.choice([
            "Mid-audience, a courier bursts in with urgent news of enemy forces.",
            "The governor secretly offers the party a deal behind the crown's back.",
            "A local guild agent recognizes the party in the antechamber.",
        ])
    elif kind == "market":
        has_bm = "black_market" in blds
        title = f"{'Shadow Stalls of the Black Market' if has_bm else 'Grand Bazaar'} in {b['uk']}"
        food_i = round(sim.price_index("food", sid), 2)
        atmosphere = (
            f"At {mk.get('uk', b['uk'])} market, food index is {food_i}x. "
            + ("Under-the-counter whispers trade in contraband and forged charters." if has_bm else "Merchants haggle fiercely over fresh tariffs.")
        )
        checks = [
            "Investigation (Intelligence) DC 13: track who is cornering scarce goods or running smuggling.",
            "Sleight of Hand / Stealth (Dexterity) DC 14: slip into a closed auction or guard your purse.",
            "Intimidation / Persuasion (Charisma) DC 13: cut the markup or earn a secret discount.",
        ]
        comp = rng.choice([
            "The city watch suddenly cordons off the square for a contraband sweep.",
            "A mysterious broker seeks couriers to move cargo across an embargo zone.",
            "Counterfeit goods bearing a famous merchant house's stamp surface at the stalls.",
        ])
    else:
        title = f"Evening at a Tavern in {b['uk']}"
        atmosphere = (
            f"A warm common room in {b['uk']} ({st['uk']}); party reputation here: {rep:+d}. "
            + ("Borderland refugees argue quietly in the corner." if sim.w.get("migration_flows") else "Travelers swap news from the high roads.")
        )
        checks = [
            "Charisma (Performance / Persuasion) DC 11: question regulars for city secrets and earn free lodging.",
            "Perception (Wisdom) DC 13: spot a spy eavesdropping by the hearth.",
            "Athletics / Constitution DC 12: win a friendly wager or stomach the local strong brew.",
        ]
        comp = rng.choice([
            "An exhausted courier slams a sealed letter onto the table and collapses.",
            "The innkeeper begs the party to break up a brawl between mercenaries of rival states.",
            "A familiar patron slips into the booth with an urgent new commission.",
        ])

    return dict(
        kind=kind, title=title, burg_id=bid, burg_uk=b["uk"], state_uk=st["uk"],
        province_uk=pr.get("uk", st["uk"]), party_rep=rep,
        atmosphere=atmosphere, npc=npc, checks=checks, complication=comp,
        hooks=[dict(title=h["title"], reward=h["reward"], patron=h["patron"]) for h in hooks[:2]],
    )
