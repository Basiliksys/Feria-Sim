# -*- coding: utf-8 -*-
"""Правки майстра гри над живим світом.

Усе зберігається в ``world["gm_edits"]`` (versioned блок v1): нотатки на карті,
додатковий попит ринків, стан ребер і кастомні магістралі. Модуль навмисно
не редагує ``world["edges"]``: маршрути лише посилаються на вже існуючі ребра.
Клієнтські значення завжди перевіряються й перераховуються на сервері.
"""
import math

from . import lore_data as LD, routes as RT

VERSION = 1
COLORS = ("brass", "oxblood", "verdigris", "parchment", "slate")
MAX_NOTES = 200
MAX_ROUTES = 64
MAX_ENTRIES = 500
MAX_TEXT_FIELD = 2000
KINDS = ("note", "market", "edge", "route")
ACTIONS = ("upsert", "delete")


def _finite(value, default=0.0):
    if isinstance(value, bool):
        return default
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return v if math.isfinite(v) else default


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def _int(value, default=None, lo=None, hi=None):
    """Канонічне ціле: bool і '01' не приймаємо."""
    if value is None or isinstance(value, bool):
        return default
    try:
        if isinstance(value, float):
            if not math.isfinite(value) or not value.is_integer():
                return default
        iv = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    if isinstance(value, str) and str(value).strip() != str(iv):
        return default
    if lo is not None and iv < lo:
        return default
    if hi is not None and iv > hi:
        return default
    return iv


def _key(value):
    iv = _int(value, lo=0)
    return str(iv) if iv is not None else None


def _text(value, limit, default=""):
    if value is None:
        return default
    s = str(value)
    s = "".join(ch for ch in s if ch == "\n" or ch == "\t" or ord(ch) >= 32)
    return s.strip()[:limit]


def _known(sim, kind, value):
    """ID об'єкта, який справді існує у світі (None для необов'язкового посилання)."""
    if value is None or value == "":
        return None
    iid = _int(value, lo=0)
    if iid is None or sim is None:
        return iid
    table = {
        "market": getattr(sim, "markets", {}),
        "burg": getattr(sim, "burgs", {}),
        "province": getattr(sim, "provinces", {}),
        "good": getattr(sim, "goods", {}),
    }.get(kind)
    return iid if table is not None and iid in table else None


def _edge_limit(sim, w):
    if sim is not None:
        return len(getattr(sim, "edges", ()) or ())
    edges = w.get("edges") if isinstance(w.get("edges"), list) else []
    return len(edges)


def _world_size(w):
    meta = w.get("meta") if isinstance(w.get("meta"), dict) else {}
    width = _clamp(_finite(meta.get("width"), 1200.0), 1.0, 1e7)
    height = _clamp(_finite(meta.get("height"), 800.0), 1.0, 1e7)
    return width, height


def _note(sim, w, raw, used=None):
    if not isinstance(raw, dict):
        return None
    nid = _text(raw.get("id"), 64)
    if not nid or (used is not None and nid in used):
        return None
    width, height = _world_size(w)
    color = _text(raw.get("color"), 20, "brass")
    if color not in COLORS:
        color = "brass"
    out = dict(
        id=nid,
        x=round(_clamp(_finite(raw.get("x"), 0.0), 0.0, width), 1),
        y=round(_clamp(_finite(raw.get("y"), 0.0), 0.0, height), 1),
        title=_text(raw.get("title"), 120) or "Нотатка",
        text=_text(raw.get("text"), MAX_TEXT_FIELD),
        color=color,
    )
    for key in ("market", "burg", "province"):
        out[key] = _known(sim, key, raw.get(key))
    return out


def ensure_edits(w, sim=None):
    """Створює/санітизує блок правок; повертає канонічний словник."""
    if not isinstance(w, dict):
        return dict(v=VERSION, notes=[], markets={}, edges={}, routes=[])
    raw = w.get("gm_edits")
    if not isinstance(raw, dict):
        raw = {}
    out = dict(v=VERSION, notes=[], markets={}, edges={}, routes=[])

    used = set()
    notes = raw.get("notes") if isinstance(raw.get("notes"), list) else []
    for item in notes[:MAX_NOTES]:
        note = _note(sim, w, item, used)
        if note is not None:
            used.add(note["id"])
            out["notes"].append(note)

    markets = raw.get("markets") if isinstance(raw.get("markets"), dict) else {}
    goods = getattr(sim, "goods", {}) if sim is not None else {}
    for mid_raw, payload in list(markets.items())[:MAX_ENTRIES]:
        mid = _key(mid_raw)
        if mid is None or (sim is not None and _int(mid) not in sim.markets):
            continue
        want = payload.get("want") if isinstance(payload, dict) else None
        if not isinstance(want, dict):
            continue
        clean = {}
        for gid_raw, qty in list(want.items())[:MAX_ENTRIES]:
            gid = _key(gid_raw)
            if gid is None or (goods and _int(gid) not in goods):
                continue
            q = _clamp(_finite(qty, 0.0), 0.0, 100.0)
            if q > 0.0:
                clean[gid] = round(q, 3)
        if clean:
            out["markets"][mid] = dict(want=clean)

    edge_limit = _edge_limit(sim, w)
    edges = raw.get("edges") if isinstance(raw.get("edges"), dict) else {}
    for ei_raw, payload in list(edges.items())[:MAX_ENTRIES]:
        ei = _int(ei_raw, lo=0, hi=max(0, edge_limit - 1))
        if ei is None or not isinstance(payload, dict):
            continue
        condition = _clamp(_finite(payload.get("condition"), 1.0), 0.2, 1.0)
        cap_mult = _clamp(_finite(payload.get("cap_mult"), 1.0), 0.2, 3.0)
        if condition >= 1.0 and cap_mult == 1.0:
            continue
        out["edges"][str(ei)] = dict(
            condition=round(condition, 3), cap_mult=round(cap_mult, 3))
    used_routes = set()
    routes_raw = raw.get("routes") if isinstance(raw.get("routes"), list) else []
    for item in routes_raw[:MAX_ROUTES]:
        route = _route_from_saved(sim, item, used_routes, out["edges"])
        if route is not None:
            used_routes.add(route["id"])
            out["routes"].append(route)

    w["gm_edits"] = out
    return out


def _route_from_saved(sim, raw, used=None, edge_overrides=None):
    """Перевіряє збережений маршрут і перераховує dist/cap/sea з ребер."""
    if not isinstance(raw, dict) or sim is None:
        return None
    rid = _int(raw.get("id"), lo=1000, hi=10 ** 9)
    if rid is None or (used is not None and rid in used):
        return None
    mids = [_int(x, lo=0) for x in (raw.get("markets") if isinstance(raw.get("markets"), list) else [])]
    legs = [_int(x, lo=0, hi=max(0, len(sim.edges) - 1))
            for x in (raw.get("edges") if isinstance(raw.get("edges"), list) else [])]
    if len(mids) < 2 or len(legs) != len(mids) - 1:
        return None
    if any(x is None or x not in sim.markets for x in mids) or any(x is None for x in legs):
        return None
    if len(set(mids)) != len(mids) or len(set(legs)) != len(legs):
        return None
    cur = mids[0]
    for ei in legs:
        e = sim.edges[ei]
        if cur == e.get("a"):
            cur = e["b"]
        elif cur == e.get("b"):
            cur = e["a"]
        else:
            return None
    if cur != mids[-1]:
        return None
    return _route_metrics(sim, rid, _text(raw.get("name"), 120) or f"Маршрут {rid}",
                          mids, legs, edge_overrides)


def _route_metrics(sim, rid, name, mids, legs, edge_overrides=None):
    dist = sum(max(0.0, _finite(sim.edges[ei].get("dist"), 0.0)) for ei in legs)
    caps = []
    source = edge_overrides if edge_overrides is not None else (getattr(sim, "gm_edge", {}) or {})
    for ei in legs:
        e = sim.edges[ei]
        override = source.get(str(ei)) or source.get(ei) or {}
        mult = _clamp(_finite(override.get("cap_mult"), 1.0), 0.2, 3.0)
        caps.append(max(0.1, _finite(e.get("cap"), 1.0)) * mult)
    return dict(
        id=rid, name=name, markets=list(mids), edges=list(legs),
        dist=round(dist, 1), cap=round(min(caps), 3),
        sea=any(bool(sim.edges[ei].get("sea")) for ei in legs),
    )


def _build_route(sim, payload, edits):
    """Будує неперервний маршрут тільки з існуючих ребер карти."""
    raw_mids = payload.get("markets")
    if not isinstance(raw_mids, (list, tuple)) or len(raw_mids) < 2:
        raw_mids = [payload.get("from"), payload.get("to")]
    if len(raw_mids) < 2:
        raise ValueError("Вкажіть принаймні два ринки")
    mids = []
    for raw in raw_mids:
        mid = _int(raw, lo=0)
        if mid is None or mid not in sim.markets:
            raise ValueError("Невірний ринок у маршруті")
        if mid in mids:
            raise ValueError("Маршрут не може повторювати ринок")
        mids.append(mid)

    legs = []
    for a, b in zip(mids, mids[1:], strict=False):
        part = RT.shortest_path(sim, a, b)
        if part is None:
            raise ValueError(f"Немає шляху між ринками {a} та {b}")
        legs.extend(part)
    if not legs or len(set(legs)) != len(legs):
        raise ValueError("Маршрут містить петлю або не існує")

    path = [mids[0]]
    cur = mids[0]
    for ei in legs:
        e = sim.edges[ei]
        if cur == e.get("a"):
            cur = e["b"]
        elif cur == e.get("b"):
            cur = e["a"]
        else:
            raise ValueError("Маршрут не є неперервним")
        path.append(cur)
    if path[-1] != mids[-1]:
        raise ValueError("Кінцевий ринок маршруту не збігається")

    existing = {r["id"] for r in edits["routes"]}
    rid = _int(payload.get("id"), lo=1000, hi=10 ** 9)
    if rid is None:
        rid = max([999] + [x for x in existing]) + 1
    if rid > 10 ** 9:
        raise ValueError("Занадто багато кастомних маршрутів")
    default_name = " → ".join(sim.markets[mid].get("uk", str(mid)) for mid in mids)
    name = _text(payload.get("name"), 120) or default_name
    return _route_metrics(sim, rid, name, path, legs, edits["edges"])


def effective_edge(sim, ei):
    """Фактичні (condition, cap_mult) ребра з правками ГМ."""
    value = (getattr(sim, "gm_edge", {}) or {}).get(ei) or {}
    condition = _clamp(_finite(value.get("condition"), 1.0), 0.2, 1.0)
    cap_mult = _clamp(_finite(value.get("cap_mult"), 1.0), 0.2, 3.0)
    return condition, cap_mult


def apply_edits(sim):
    """Застосовує правки до runtime-полів симуляції (ідемпотентно)."""
    edits = ensure_edits(sim.w, sim)
    gm_want = {}
    for mid_raw, payload in edits["markets"].items():
        mid = int(mid_raw)
        if mid in sim.markets:
            gm_want[mid] = {int(g): q for g, q in payload["want"].items()}
    gm_edge = {int(ei): dict(v) for ei, v in edits["edges"].items()
               if 0 <= int(ei) < len(sim.edges)}
    sim.gm_want = gm_want
    sim.gm_edge = gm_edge
    for mid, m in sim.markets.items():
        # Без правок не додаємо нових полів у ринки старих сейвів.
        bias = gm_want.get(mid)
        if bias:
            m["gm_want"] = dict(bias)
        else:
            m.pop("gm_want", None)

    base = []
    for r in sim.w.get("trade_routes", []) or []:
        if not isinstance(r, dict):
            continue
        rid = _int(r.get("id"), lo=0)
        if rid is not None and rid < 1000 and RT._valid_route(r, sim):
            base.append(r)
    custom = []
    for raw in edits["routes"]:
        r = dict(raw)
        if RT._valid_route(r, sim):
            custom.append(r)
    clean = base + custom
    sim.w["trade_routes"] = clean
    sim.routes_by_id = {int(r["id"]): r for r in clean}
    return edits


def validate_edit(sim, kind, action, payload):
    """Перевіряє запит без мутації світу; повертає план для ``commit_edit``."""
    if kind not in KINDS:
        raise ValueError("Невідомий тип правки (note, market, edge або route)")
    if action not in ACTIONS:
        raise ValueError("Невідома дія (upsert або delete)")
    if not isinstance(payload, dict):
        raise ValueError("Тіло правки має бути об'єктом")
    edits = ensure_edits(sim.w, sim)

    if kind == "note":
        raw = payload.get("note") if isinstance(payload.get("note"), dict) else payload
        nid = _text(raw.get("id") or payload.get("id"), 64)
        existing = {n["id"]: n for n in edits["notes"]}
        if action == "delete":
            if not nid or nid not in existing:
                raise ValueError("Нотатку не знайдено")
            return dict(kind=kind, action=action, data=dict(id=nid))
        if not nid:
            used = existing
            idx = 1
            while f"n{idx}" in used:
                idx += 1
            nid = f"n{idx}"
        for coord in ("x", "y"):
            if coord not in raw or _finite(raw.get(coord), None) is None:
                raise ValueError(f"Координата {coord} має бути скінченним числом")
        for link in ("market", "burg", "province"):
            value = raw.get(link)
            if value not in (None, "") and _known(sim, link, value) is None:
                raise ValueError(f"Посилання {link} не знайдено")
        note = _note(sim, sim.w, dict(raw, id=nid))
        if note is None:
            raise ValueError("Невірні дані нотатки")
        return dict(kind=kind, action=action, data=note)

    if kind == "market":
        mid = _int(payload.get("market"), lo=0)
        gid = _int(payload.get("good"), lo=0)
        if mid is None or mid not in sim.markets:
            raise ValueError("Ринок не знайдено")
        if gid is None or gid not in sim.goods:
            raise ValueError("Товар не знайдено")
        if action == "delete":
            return dict(kind=kind, action=action, data=dict(market=mid, good=gid))
        want = _clamp(_finite(payload.get("want"), -1.0), 0.0, 100.0)
        if want <= 0.0:
            raise ValueError("Попит має бути в межах 0..100")
        return dict(kind=kind, action=action,
                    data=dict(market=mid, good=gid, want=round(want, 3)))

    if kind == "edge":
        ei = _int(payload.get("edge"), lo=0, hi=max(0, len(sim.edges) - 1))
        if ei is None:
            raise ValueError("Ребро не знайдено")
        current = edits["edges"].get(str(ei), {})
        if action == "delete":
            if str(ei) not in edits["edges"]:
                raise ValueError("Правку ребра не знайдено")
            return dict(kind=kind, action=action, data=dict(edge=ei))
        condition = _clamp(_finite(payload.get("condition"),
                                   _finite(current.get("condition"), 1.0)), 0.2, 1.0)
        cap_mult = _clamp(_finite(payload.get("cap_mult"),
                                  _finite(current.get("cap_mult"), 1.0)), 0.2, 3.0)
        if condition >= 1.0 and cap_mult == 1.0:
            raise ValueError("Немає правки: задайте condition або cap_mult")
        return dict(kind=kind, action=action,
                    data=dict(edge=ei, condition=round(condition, 3), cap_mult=round(cap_mult, 3)))

    rid = _int(payload.get("id"), lo=1000, hi=10 ** 9)
    existing = {r["id"] for r in edits["routes"]}
    if action == "delete":
        if rid is None or rid not in existing:
            raise ValueError("Кастомний маршрут не знайдено")
        return dict(kind=kind, action=action, data=dict(id=rid))
    route = _build_route(sim, payload, edits)
    return dict(kind=kind, action=action, data=route)


def commit_edit(sim, plan):
    """Застосовує перевірений план і повертає повідомлення для журналу."""
    edits = ensure_edits(sim.w, sim)
    kind, action, data = plan["kind"], plan["action"], plan["data"]

    if kind == "note":
        before = len(edits["notes"])
        edits["notes"] = [n for n in edits["notes"] if n["id"] != data["id"]]
        if action == "upsert":
            edits["notes"].append(data)
            message = f"нотатка «{data['title']}» збережена"
        else:
            message = "нотатка видалена" if len(edits["notes"]) < before else "нотатка не знайдена"
    elif kind == "market":
        mid, gid = str(data["market"]), str(data["good"])
        bucket = edits["markets"].setdefault(mid, dict(want={}))
        if not isinstance(bucket, dict) or not isinstance(bucket.get("want"), dict):
            bucket = dict(want={})
            edits["markets"][mid] = bucket
        if action == "delete":
            bucket["want"].pop(gid, None)
            if not bucket["want"]:
                edits["markets"].pop(mid, None)
            message = "правка попиту видалена"
        else:
            bucket["want"][gid] = data["want"]
            message = f"попит {LD.good_uk(int(gid), sim.goods)} на ринку {mid}: {data['want']}"
    elif kind == "edge":
        ei = str(data["edge"])
        if action == "delete":
            edits["edges"].pop(ei, None)
            message = f"правка ребра #{ei} видалена"
        else:
            edits["edges"][ei] = dict(condition=data["condition"], cap_mult=data["cap_mult"])
            message = f"ребро #{ei}: стан {data['condition']}, пропускна здатність ×{data['cap_mult']}"
    else:
        rid = data["id"]
        edits["routes"] = [r for r in edits["routes"] if r["id"] != rid]
        if action == "upsert":
            edits["routes"].append(data)
            message = f"маршрут «{data['name']}» збережено"
        else:
            message = f"маршрут #{rid} видалено"

    sim.w["gm_edits"] = edits
    apply_edits(sim)
    return message
