# -*- coding: utf-8 -*-
"""Text reports, Obsidian Markdown vault sync, and Foundry VTT export."""
import collections
import json
import math
import os
import re
import tempfile

from . import lore_data as LD
from . import engine as E
from . import politics as PO
from . import dnd_tools as DT

DEFAULT_VAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                             "DnD1", "D&D1", "Симуляція")
DEFAULT_USER_VAULT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                  "DnD1", "D&D1")
DEFAULT_FOUNDRY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                   "DnD1", "D&D1", "Foundry_Imports")

# Limit for journal import: report must not read an unbounded file.
MAX_JOURNAL_LINES = 50_000
_UNSAFE_NAME_RE = re.compile(r'[\\/:*?"<>|#^\[\]]')


def fmt_n(x):
    x = float(x)
    if abs(x) >= 1e6:
        return f"{x/1e6:.2f}M"
    if abs(x) >= 1e3:
        return f"{x/1e3:.1f}k"
    return f"{x:.0f}"


def safe(name):
    """Safe filename from world data: no path separators, '.'/'..', or empty values."""
    s = _UNSAFE_NAME_RE.sub("", str(name if name is not None else "")).strip()
    if not s or s in (".", "..") or not s.strip(". "):
        return ""
    return s


def file_name(name, fallback="Untitled"):
    return (safe(name) or fallback) + ".md"


def _num(value, default=0.0):
    try:
        f = float(value)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError, OverflowError):
        return default


def md_escape(value):
    """Shared escaping of world strings for Markdown and YAML."""
    s = "" if value is None else str(value)
    s = s.replace("\\", "\\\\")
    for ch in ("|", "[", "]", "<", ">", "`", "*", "_"):
        s = s.replace(ch, "\\" + ch)
    return (s.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")).strip()


def yaml_scalar(value):
    return '"' + md_escape(value).replace('"', '\\"') + '"'


def _bounded_int(value, lo, hi):
    try:
        if isinstance(value, bool):
            return None
        v = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return v if lo <= v <= hi else None


def month_name(m):
    months = getattr(LD, "MONTHS_UK", []) or []
    try:
        mi = int(m)
    except (TypeError, ValueError, OverflowError):
        return str(m if m is not None else "—")
    if 1 <= mi <= len(months):
        return str(months[mi - 1])
    return str(mi)


def _within(root, path):
    root = os.path.realpath(root)
    try:
        return os.path.commonpath([root, os.path.realpath(path)]) == root
    except (ValueError, OSError):
        return False


def _vault_target(vault, path, used=None):
    root = os.path.abspath(vault)
    target = os.path.abspath(path)
    if not _within(root, target):
        raise ValueError(f"Path {path!r} escapes vault {vault!r}")
    if used is not None:
        key = os.path.normcase(target)
        if key in used:
            base, ext = os.path.splitext(target)
            i = 2
            while os.path.normcase(f"{base}-{i}{ext}") in used:
                i += 1
            target = f"{base}-{i}{ext}"
            print(f"Warning: duplicate name {path!r} -> {os.path.basename(target)}")
        used.add(os.path.normcase(target))
    return target


def sstate(sim, sid):
    return sim.states[sid]


def state_summary(sim, sid):
    st = sim.states[sid]
    heads = PO.heads(st)
    return dict(
        pop=st.get("pop", 0), gdp=st.get("gdp", 0.0), treasury=st["treasury"], stab=st["stability"],
        power=PO.state_power(sim, sid), heads=heads, rev=st.get("rev", 0.0), exp=st.get("exp", 0.0),
        food=st["food_sat"], debt=st["debt"],
    )


def status_text(sim):
    w = sim.w
    lines = [f"Date: {E.date_str(w)}   Wars: {len(w['wars'])}   Journal events: {len(w['journal'])}"]
    tot_pop = sum(st.get("pop", 0) for st in sim.states.values())
    tot_gdp = sum(st.get("gdp", 0) for st in sim.states.values())
    lines.append(f"World population: {fmt_n(tot_pop)}   GDP/mo: {fmt_n(tot_gdp)} u.   Food price index: {sim.price_index('food'):.2f}")
    top = sorted(sim.states.items(), key=lambda kv: -kv[1].get("gdp", 0))[:12]
    lines.append("\nTop states by GDP:")
    lines.append(f"{'State':<32} {'Pop.':>10} {'GDP':>10} {'Treasury':>10} {'Stab':>5} {'Power':>11}")
    for sid, st in top:
        s = state_summary(sim, sid)
        lines.append(f"{st['uk'][:31]:<32} {fmt_n(s['pop']):>10} {fmt_n(s['gdp']):>10} {fmt_n(s['treasury']):>10} {s['stab']:>5.0f} {fmt_n(s['power']):>11}")
    if w["wars"]:
        lines.append("\nWars:")
        for wr in w["wars"]:
            lines.append("  " + wars_line(sim, wr))
    return "\n".join(lines)


def wars_line(sim, wr):
    a = ", ".join(md_escape(sim.sname(x)) for x in (wr.get("attackers") or []))
    d = ", ".join(md_escape(sim.sname(x)) for x in (wr.get("defenders") or []))
    try:
        score = float(wr.get("score", 0.0))
    except (TypeError, ValueError):
        score = 0.0
    since = f"{month_name(wr.get('start_month'))[:3]} {wr.get('start_year', '—')}"
    return (f"{md_escape(wr.get('name', '—'))}: [{a}] <-> [{d}] since {since}, score {score:+.0f} "
            f"(+ favors aggressor), cities captured: {len(wr.get('captured') or [])}")


def wars_text(sim):
    w = sim.w
    if not w["wars"]:
        return "No active wars."
    return "\n".join(wars_line(sim, wr) for wr in w["wars"])


def top_relations(sim, sid, n=5):
    rows = []
    for o in sim.states:
        if o == sid:
            continue
        rows.append((PO.rel_get(sim, sid, o), o))
    rows.sort()
    return rows[:n], rows[-n:][::-1]


def state_text(sim, sid):
    st = sim.states[sid]
    s = state_summary(sim, sid)
    r = st["ruler"]
    lines = [f"{st['uk']} ({st['name']}) — {st['continent']}, {st['gov_text']}",
             f"Ruler: {r['name']}" + (f", age {r['age']}" if r["age"] else "") + f"; traits: {', '.join(LD.RULER_TRAITS[t]['label'] for t in r['traits'])}",
             f"Culture: {st['culture_name']}; religion: {st['religion_name']}; currency: {st['coins']}",
             f"Population {fmt_n(s['pop'])}; cities {len(sim.state_burgs.get(sid, []))}; capital {sim.bname(st['capital'])}",
             f"GDP/mo {fmt_n(s['gdp'])}; treasury {fmt_n(s['treasury'])} (debt {fmt_n(s['debt'])}); revenue {fmt_n(s['rev'])}, expense {fmt_n(s['exp'])}",
             f"Stability {s['stab']:.0f}; legitimacy {st['legitimacy']:.0f}; war exhaustion {st['war_exhaustion']:.0f}; food satisfaction {st['food_sat']*100:.0f}%",
             f"Army: {', '.join(f'{u} {n}' for u, n in st['army'].items())} (power {fmt_n(s['power'])}, readiness {st['readiness']:.2f})"]
    low, high = top_relations(sim, sid, 4)
    lines.append("Worst relations: " + ", ".join(f"{sim.sname(o)} ({sc:+.0f})" for sc, o in low))
    lines.append("Best relations: " + ", ".join(f"{sim.sname(o)} ({sc:+.0f})" for sc, o in high))
    ws = PO.in_war(sim, sid)
    if ws:
        lines.append("Wars: " + "; ".join(wr["name"] for wr in ws))
    return "\n".join(lines)


def city_text(sim, bid):
    b = sim.burgs[bid]
    m = sim.markets[b["market"]]
    sid = b["state"]
    lines = [f"{b['uk']} ({b['name']}) — {sim.sname(sid)}; market {m['uk']}",
             f"Population: urban {fmt_n(b['pop'])}, rural {fmt_n(b['rural'])}; {'port, ' if b['port'] else ''}{'walls, ' if b['walls'] else ''}{'temple' if b['temple'] else ''}",
             "Needs satisfaction: " + ", ".join(f"{LD.CATEGORY_UK[c]} {v*100:.0f}%" for c, v in b.get("sat", {}).items()),
             "Market prices (% of base):"]
    rows = []
    for g, p in m["price"].items():
        base = max(float(sim.goods[g]["value"]), 1e-9)
        rows.append((p / base, g, p))
    rows.sort()
    for r, g, p in rows[:6] + rows[-6:]:
        lines.append(f"  {LD.good_uk(g, sim.goods):<18}{p:7.2f} u. ({LD.fmt_coins(p)}) {r*100:5.0f}% base, stock {m['stock'].get(g,0):9.1f}")
    retail = DT.city_retail_prices(sim, bid)
    lines.append("Retail D&D prices (excerpt):")
    for it in retail["items"][:8]:
        lines.append(f"  {it['name']:<32} {it['coins']} ({it['pct']}% base, {it['status']})")
    return "\n".join(lines)


def province_text(sim, pid):
    pr = sim.provinces[pid]
    sid = pr["state"]
    core = pr.get("core_state", sid)
    occ = pr.get("occupied_by")
    gov = pr.get("governor") or {}
    traits = ", ".join(LD.GOVERNOR_TRAITS.get(t, {}).get("label", t) for t in gov.get("traits", []))
    p_burgs = sorted((sim.burgs[b] for b in pr.get("burgs", []) if b in sim.burgs), key=lambda x: -x["pop"])
    geo = getattr(sim, "geography", None) or {}
    reg = (geo.get("regions") or {}).get(pid) or {}
    reg_specialties = ", ".join(LD.good_uk(g, sim.goods) for g in (reg.get("specialties") or [])
                                if g in sim.goods)
    center_geo = (geo.get("market_geo") or {}).get(sim.burgs.get(pr.get("burg"), {}).get("market")) or {}
    geo_line = f"Geography: {reg.get('band', '—')}" + (f", biome {reg['biome']}" if reg.get("biome") is not None else "")
    if reg.get("coast"):
        geo_line += ", coast"
    if reg.get("river"):
        geo_line += ", river"
    if center_geo.get("lat") is not None:
        geo_line += f"; latitude {center_geo['lat']}°"
    pop_tot = sum(b["pop"] + b["rural"] for b in p_burgs)
    status = f"Occupied ({sim.sname(occ)})" if occ else (f"Besieged ({pr.get('siege', 0):.0f}%)" if pr.get("siege", 0) > 0 else ("Core territory" if core == sid else f"Annexed (core: {sim.sname(core)})"))
    lines = [
        f"{pr['uk']} ({pr['name']}) — {sim.sname(sid)} [{status}]",
        f"Admin hub: {sim.bname(pr.get('burg'))}; province population: {fmt_n(pop_tot)} ({len(p_burgs)} cities)",
        f"Governor: {gov.get('name', '—')}" + (f", age {gov['age']}" if gov.get("age") else "") + f"; traits: {traits}; loyalty: {gov.get('loyalty', 70):.0f}%",
        f"Blazon: {pr.get('blazon', '—')}",
        f"Economic profile: {pr.get('specialty', '—')}",
        geo_line,
        f"Regional goods: {reg_specialties or '—'}",
        f"Lore: {pr.get('lore', '—')}",
        "Province cities: " + ", ".join(f"{b['uk']} ({fmt_n(b['pop'] + b['rural'])})" for b in p_burgs[:10]),
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Obsidian
# ---------------------------------------------------------------------------
HDR = "---\ntags: [simulation, auto]\nupdated: \"{d}\"\n---\n> [!warning] Auto-generated (`python -m feria_sim report`). Manual edits will be overwritten.\n\n"


def _w(path, text, vault=None, used=None):
    """Atomic write verifying the target file stays inside the vault."""
    target = _vault_target(vault, path, used) if vault is not None else os.path.abspath(path)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", suffix=".md", dir=os.path.dirname(target))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, target)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def write_all(sim, vault=None):
    if not vault:
        if sim.w.get("meta", {}).get("is_feria", True):
            vault = DEFAULT_VAULT
        else:
            vault = os.path.join(DEFAULT_VAULT, safe(sim.w.get("meta", {}).get("world_name", "World")))
    d = E.date_str(sim.w)
    hdr = HDR.format(d=d)
    used = set()
    n = 0
    n += write_dashboard(sim, vault, hdr, used=used)
    n += write_states(sim, vault, hdr, used=used)
    n += write_markets(sim, vault, hdr, used=used)
    n += write_goods(sim, vault, hdr, used=used)
    n += write_journal(sim, vault, hdr, used=used)
    n += write_misc(sim, vault, hdr, used=used)
    n += write_session_prep(sim, vault, hdr, used=used)
    print(f"Obsidian notes updated: {n} files -> {vault}")


def write_dashboard(sim, vault, hdr, used=None):
    w = sim.w
    tot_pop = sum(st.get("pop", 0) for st in sim.states.values())
    tot_gdp = sum(st.get("gdp", 0) for st in sim.states.values())
    L = [hdr, f"# Feria Simulation Dashboard\n\n**Date:** {md_escape(E.date_str(w))}  \n**World Population:** {fmt_n(tot_pop)}  \n"
         f"**Monthly GDP:** {fmt_n(tot_gdp)} u. (1 u. = {md_escape(LD.fmt_coins(1))})  \n**Food Price Index:** {sim.price_index('food'):.2f} (1.00 = base)  \n"
         f"**Active Wars:** {len(w.get('wars') or [])}  \n\nNavigation: [[Next Session]] · [[Wars]] · [[Goods]] · [[Quests]] · [[Routes & Hazards]] · [[Characters & Factions]] · [[Guilds & Mercenaries]] · [[Crusade to Kiros]] · [[Simulation Rules]]\n"]
    L.append("\n## States (by GDP)\n\n| State | Continent | Population | GDP/mo | Treasury | Stability | Army Power | Food Sat. |\n|---|---|---:|---:|---:|---:|---:|---:|")
    for sid, st in sorted(sim.states.items(), key=lambda kv: -_num(kv[1].get("gdp"), 0.0)):
        s = state_summary(sim, sid)
        uk = md_escape(st.get("uk", "—"))
        slink = safe(st.get("uk")) or "Untitled"
        L.append(f"| [[States/{slink}\\|{uk}]] | {md_escape(st.get('continent'))} | {fmt_n(s['pop'])} | "
                 f"{fmt_n(s['gdp'])} | {fmt_n(s['treasury'])} | {s['stab']:.0f} | {fmt_n(s['power'])} | "
                 f"{_num(st.get('food_sat'))*100:.0f}% |")
    L.append("\n## Wars\n")
    L.append("\n".join("- " + wars_line(sim, wr) for wr in (w.get("wars") or []) if isinstance(wr, dict)) or "Peace.")
    L.append("\n## Active Events\n")
    ev = sorted((e for e in (w.get("active_events") or []) if isinstance(e, dict)),
                key=lambda e: -_num(e.get("sev"), 1.0))[:25]
    y0 = _num((w.get("meta") or {}).get("start_year", LD.START_YEAR), LD.START_YEAR)
    lines = []
    for e in ev:
        until = _num(e.get("until"), 0.0)
        lines.append(f"- **{md_escape(e.get('title'))}** ({md_escape(e.get('target'))}, severity {_num(e.get('sev'), 1.0):.0f}, "
                     f"until {int(until) // 12 + int(y0)}): {md_escape(e.get('text'))}")
    L.append("\n".join(lines) or "—")
    L.append("\n## Recent Major Events\n")
    for r in [r for r in (w.get("journal") or []) if isinstance(r, dict) and _num(r.get("sev"), 1.0) >= 2][-30:][::-1]:
        L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}")
    _w(os.path.join(vault, "Dashboard.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def _extract_gm_notes(path):
    """Preserve the manual '## GM Notes' section across note regenerations."""
    if not os.path.isfile(path):
        return ""
    try:
        txt = open(path, encoding="utf-8").read()
    except (OSError, UnicodeError):
        return ""
    m = re.search(r'(?m)^## (?:GM Notes|Нотатки Майстра)\s*\n(.*)', txt, re.DOTALL)
    if not m:
        return ""
    body = m.group(1)
    nxt = re.search(r'(?m)^##\s+', body)
    if nxt:
        body = body[:nxt.start()]
    return body.strip()


def write_states(sim, vault, hdr, used=None):
    n = 0
    states_dir = os.path.join(vault, "States")
    for sid, st in sim.states.items():
        burgs_list = sim.state_burgs.get(sid, [])
        if not burgs_list:
            continue
        fname = file_name(st.get("uk"))
        target_path = os.path.join(states_dir, fname)
        old_gm_notes = _extract_gm_notes(target_path)
        s = state_summary(sim, sid)
        r = st.get("ruler") or {}
        fm = (f"---\ntags: [simulation, auto, state]\nstate_id: {int(sid)}\n"
              f"name_uk: {yaml_scalar(st.get('uk'))}\n"
              f"updated: {yaml_scalar(E.date_str(sim.w))}\n"
              f"continent: {yaml_scalar(st.get('continent'))}\n"
              f"ruler: {yaml_scalar(r.get('name', '—'))}\n"
              f"dynasty: {yaml_scalar(r.get('dynasty', ''))}\n"
              f"coins: {yaml_scalar(st.get('coins'))}\n"
              f"gov: {yaml_scalar(st.get('gov_text'))}\n"
              f"population: {int(_num(s['pop']))}\ngdp_month: {_num(s['gdp']):.1f}\ntreasury: {_num(s['treasury']):.1f}\n"
              f"stability: {_num(s['stab']):.1f}\narmy_power: {_num(s['power']):.1f}\n"
              f"wars: {len(PO.in_war(sim, sid))}\n---\n")
        uk = md_escape(st.get("uk", "—"))
        lore = md_escape(st.get("lore"))
        L = [fm, "> [!warning] Auto-generated file (the '## GM Notes' section below is preserved).\n", f"# {uk}\n",
             f"*{md_escape(st.get('full_name'))}* · {md_escape(st.get('continent'))} · [[World]]\n",
             lore + "\n" if lore else ""]
        traits = ", ".join(md_escape((LD.RULER_TRAITS.get(t) or {}).get("label", t))
                           for t in (r.get("traits") or []))
        age = r.get("age")
        L.append(f"- **Ruler:** {md_escape(r.get('name', '—'))}" + (f" (age {_num(age):.0f})" if age else "") +
                 f" — {traits}")
        L.append(f"- **Government:** {md_escape(st.get('gov_text'))}\n"
                 f"- **Culture / Religion:** {md_escape(st.get('culture_name'))} / {md_escape(st.get('religion_name'))}\n"
                 f"- **Currency:** {md_escape(st.get('coins'))}")
        L.append(f"- **Population:** {fmt_n(s['pop'])} · **cities:** {len(burgs_list)} · "
                 f"**capital:** {md_escape(sim.bname(st.get('capital')))}")
        L.append(f"- **Economy:** GDP/mo {fmt_n(s['gdp'])} u.; treasury {fmt_n(s['treasury'])} "
                 f"({md_escape(LD.fmt_coins(s['treasury']))}); debt {fmt_n(s['debt'])}")
        ib = st.get("income_breakdown") or {}
        if isinstance(ib, dict) and ib:
            L.append("- **Budget/mo:** " + ", ".join(f"{md_escape(k)} {_num(v):,.0f}" for k, v in ib.items()))
        L.append(f"- **Stability:** {_num(st.get('stability')):.0f} · legitimacy {_num(st.get('legitimacy')):.0f} · "
                 f"war exhaustion {_num(st.get('war_exhaustion')):.0f} · food {_num(st.get('food_sat'))*100:.0f}%")
        army = st.get("army") or {}
        if not isinstance(army, dict):
            army = {}
        L.append("- **Army:** " + ", ".join(f"{md_escape(u)} {_num(c):.0f}" for u, c in army.items()) +
                 f" (power {fmt_n(s['power'])}, readiness {_num(st.get('readiness')):.2f})")
        mercs = st.get("mercs") or []
        if isinstance(mercs, list) and mercs:
            L.append("- **Mercenaries:** " + ", ".join(md_escape(m.get("name", "—")) for m in mercs if isinstance(m, dict)))
        ws = PO.in_war(sim, sid)
        L.append("\n## Wars\n" + ("\n".join("- " + wars_line(sim, wr) for wr in ws if isinstance(wr, dict)) or "Peace."))
        low, high = top_relations(sim, sid, 5)
        L.append("\n## Relations\n\n**Worst:** " +
                 ", ".join(f"{md_escape(sim.sname(o))} ({_num(sc):+.0f})" for sc, o in low) +
                 "\n\n**Best:** " +
                 ", ".join(f"{md_escape(sim.sname(o))} ({_num(sc):+.0f})" for sc, o in high))
        bl = sorted(burgs_list, key=lambda b: -_num(sim.burgs[b].get("pop")))[:12]
        L.append("\n## Largest Cities\n\n| City | Population | Market | Features |\n|---|---:|---|---|")
        for b in bl:
            bb = sim.burgs[b]
            mk = sim.markets.get(bb.get("market")) or {}
            mk_name = md_escape(mk.get("uk", "—"))
            L.append(f"| {md_escape(bb.get('uk'))} | {fmt_n(_num(bb.get('pop')) + _num(bb.get('rural')))} | "
                     f"[[Markets/{safe(mk.get('uk')) or 'Untitled'}\\|{mk_name}]] | "
                     f"{'capital ' if bb.get('capital') else ''}{'port ' if bb.get('port') else ''}"
                     f"{'walls ' if bb.get('walls') else ''}{'temple' if bb.get('temple') else ''} |")
        pids = sim.state_provinces.get(sid, [])
        if pids:
            L.append("\n## Provinces & Governors\n\n| Province | Hub | Governor | Loyalty | Specialty | Status |\n|---|---|---|---:|---|---|")
            for pid in sorted(pids, key=lambda x: -sum(_num(sim.burgs[b].get("pop")) + _num(sim.burgs[b].get("rural"))
                                                       for b in (sim.provinces.get(x) or {}).get("burgs", []) if b in sim.burgs))[:25]:
                pr = sim.provinces.get(pid) or {}
                gov = pr.get("governor") or {}
                occ = pr.get("occupied_by")
                siege = _num(pr.get("siege"))
                st_str = (f"Occupied ({md_escape(sim.sname(occ))})" if occ else
                          (f"Siege {siege:.0f}%" if siege > 0 else
                           ("Core" if pr.get("core_state", sid) == sid else
                            f"Annexed ({md_escape(sim.sname(pr.get('core_state')))})")))
                L.append(f"| {md_escape(pr.get('uk'))} | {md_escape(sim.bname(pr.get('burg')))} | "
                         f"{md_escape(gov.get('name', '—'))} | {_num(gov.get('loyalty'), 70):.0f}% | "
                         f"{md_escape(pr.get('specialty', '—'))} | {st_str} |")
        L.append(f"\n## State Prices\n\nFood price index: **{sim.price_index('food', sid):.2f}**, "
                 f"utilities: {sim.price_index('utilities', sid):.2f}, luxury: {sim.price_index('luxury', sid):.2f} "
                 f"(multiplier for retail prices).")
        cap = st.get("capital")
        cap_id = cap if isinstance(cap, int) and cap in sim.burgs else (bl[0] if bl else None)
        if cap_id in sim.burgs:
            try:
                retail = DT.city_retail_prices(sim, cap_id)
                L.append(f"\n### Retail D&D Prices ({md_escape(retail['burg_uk'])})\n\n"
                         f"| Item | Price | % base | Availability |\n|---|---:|---:|---|")
                for it in retail["items"][:12]:
                    L.append(f"| {md_escape(it.get('name'))} | {md_escape(it.get('coins'))} | "
                             f"{it.get('pct')}% | {md_escape(it.get('status'))} |")
            except Exception:
                pass
        ev = [r for r in (sim.w.get("journal") or []) if isinstance(r, dict) and
              (sid in (r.get("states") or []) or r.get("state") == sid)][-12:][::-1]
        L.append("\n## Chronicle\n" + "\n".join(
            f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}" for r in ev))
        L.append("\n## GM Notes\n" + (old_gm_notes + "\n" if old_gm_notes else ""))
        _w(os.path.join(states_dir, fname), "\n".join(L) + "\n", vault=vault, used=used)
        n += 1

    # Do not touch external notes: generator must not archive user files.
    return n


def write_markets(sim, vault, hdr, used=None):
    n = 0
    for mid, m in sim.markets.items():
        sid = sim.market_state.get(mid)
        sname = md_escape(sim.sname(sid))
        L = [hdr, f"# Market {md_escape(m.get('uk'))}\n",
             f"State: [[States/{safe(sim.sname(sid)) or 'Untitled'}\\|{sname}]] · "
             f"cities in market: {len(m.get('burgs') or [])} · trade routes: {len(m.get('edges') or [])}\n"]
        routes = []
        for ei in (m.get("edges") or []):
            edges = sim.edges
            if isinstance(edges, dict):
                e = edges.get(ei)
            elif isinstance(edges, (list, tuple)) and 0 <= int(ei) < len(edges):
                e = edges[int(ei)]
            else:
                e = None
            if not isinstance(e, dict):
                continue
            o = e.get("b") if e.get("a") == mid else e.get("a")
            other = sim.markets.get(o) or {}
            routes.append(f"{md_escape(other.get('uk', '—'))} ({_num(e.get('dist')):.0f} km, "
                          f"{'sea' if e.get('sea') else 'land'}, flow {_num(e.get('flow')):.0f})")
        L.append("**Routes:** " + "; ".join(routes) + "\n")
        L.append("| Good | Price | Coins | % base | Stock |\n|---|---:|---|---:|---:|")
        for g in sorted(m.get("price") or {}, key=lambda g: -_num((sim.goods.get(g) or {}).get("value"))):
            p = _num(m["price"][g])
            base = max(_num((sim.goods.get(g) or {}).get("value")), 1e-9)
            unit = md_escape((sim.goods.get(g) or {}).get("unit", "—"))
            L.append(f"| {md_escape(LD.good_uk(g, sim.goods))} ({unit}) | {p:.2f} | {md_escape(LD.fmt_coins(p))} | "
                     f"{p/base*100:.0f}% | {_num((m.get('stock') or {}).get(g)):.0f} |")
        _w(os.path.join(vault, "Markets", file_name(m.get("uk"))), "\n".join(L) + "\n", vault=vault, used=used)
        n += 1
    return n


def write_goods(sim, vault, hdr, used=None):
    L = [hdr, "# Goods: World Prices\n\nValue unit = 1 grain cart ≈ 1 gp (wholesale lots, not retail).\n",
         "| Good | Unit | Base | Min | Avg | Max | Cheapest | Most Expensive |\n|---|---|---:|---:|---:|---:|---|---|"]
    markets = [m for m in sim.markets.values() if isinstance(m, dict)]
    for g in sorted(sim.goods):
        rows = sorted((_num((m.get("price") or {}).get(g)), m.get("uk", "—")) for m in markets)
        if not rows:
            continue
        avg = sum(p for p, _ in rows) / len(rows)
        good = sim.goods.get(g) or {}
        L.append(f"| {md_escape(LD.good_uk(g, sim.goods))} | {md_escape(good.get('unit', '—'))} | "
                 f"{md_escape(good.get('value', '—'))} | {rows[0][0]:.2f} | {avg:.2f} | {rows[-1][0]:.2f} | "
                 f"{md_escape(rows[0][1])} | {md_escape(rows[-1][1])} |")
    _w(os.path.join(vault, "Goods.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_journal(sim, vault, hdr, used=None):
    """Export journal: valid years/months only, bounded size, no external paths."""
    import json
    default_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save", "journal.jsonl")
    rows = [r for r in (sim.w.get("journal") or []) if isinstance(r, dict)][:MAX_JOURNAL_LINES]
    if not rows:
        path = getattr(sim, "journal_path", None)
        meta = sim.w.get("meta") or {}
        meta_path = meta.get("journal_file")
        # Path from world metadata is untrusted: accept sibling file only.
        if not path and meta_path and _within(os.path.dirname(default_path), str(meta_path)):
            path = meta_path
        path = path or default_path
        try:
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    for line in f:
                        if len(rows) >= MAX_JOURNAL_LINES:
                            break
                        if not line.strip():
                            continue
                        try:
                            rec = json.loads(line)
                        except (ValueError, TypeError):
                            continue
                        if isinstance(rec, dict):
                            rows.append(rec)
        except (OSError, UnicodeError):
            pass
    by_year = collections.defaultdict(list)
    for r in rows:
        y = _bounded_int(r.get("y"), 1, 9999)
        m = _bounded_int(r.get("m"), 1, 12)
        if y is None or m is None:
            continue
        by_year[y].append(dict(r, y=y, m=m))
    era = md_escape((sim.w.get("meta") or {}).get("era", LD.ERA_SHORT))
    journal_dir = os.path.join(vault, "Journal")
    written = 0
    for y in sorted(by_year):
        rs = by_year[y]
        # y is already int, but container validation remains mandatory.
        target = os.path.join(journal_dir, f"{int(y)}.md")
        if not _within(journal_dir, target):
            continue
        L = [hdr, f"# Journal {y} {era}\n"]
        cur = None
        for r in rs:
            if r["m"] != cur:
                cur = r["m"]
                L.append(f"\n### {month_name(cur)}\n")
            L.append(f"- `{md_escape(r.get('kind'))}` {md_escape(r.get('text'))}")
        _w(target, "\n".join(L) + "\n", vault=vault, used=used)
        written += 1
    return written


def write_misc(sim, vault, hdr, used=None):
    w = sim.w
    # wars
    L = [hdr, "# Wars\n\n## Active\n"]
    L.append("\n".join("- " + wars_line(sim, wr) for wr in (w.get("wars") or []) if isinstance(wr, dict)) or "Peace.")
    L.append("\n## Concluded\n")
    for h in (w.get("war_history") or [])[-60:][::-1]:
        if not isinstance(h, dict):
            continue
        L.append(f"- {md_escape(h.get('name'))} ({md_escape(h.get('start'))}–{md_escape(h.get('end') or '…')}): "
                 f"{md_escape(sim.sname(h.get('attacker')))} vs {md_escape(sim.sname(h.get('defender')))}" +
                 (f" — {md_escape(h.get('result'))}" if h.get("result") else ""))
    _w(os.path.join(vault, "Wars.md"), "\n".join(L) + "\n", vault=vault, used=used)
    # guilds
    L = [hdr, "# Guilds & Mercenaries\n\n## Guilds\n\n| Guild | Type | City | Wealth | Monopolies |\n|---|---|---|---:|---|"]
    for g in (w.get("guilds") or []):
        if not isinstance(g, dict):
            continue
        goods = ", ".join(md_escape(LD.good_uk(x, sim.goods)) for x in (g.get("goods") or []))
        L.append(f"| {md_escape(g.get('name'))} | {md_escape(g.get('kind'))} | "
                 f"{md_escape(sim.bname(g.get('burg')))} ({md_escape(sim.sname(g.get('state')))}) | "
                 f"{fmt_n(_num(g.get('wealth')))} | {goods} |")
    L.append("\n## Mercenaries\n")
    for m in (w.get("mercs") or []):
        if not isinstance(m, dict):
            continue
        emp = (md_escape(sim.sname(m.get("employer")))
               if m.get("employer") and sim.tick_index() < _num(m.get("contract_end")) else "free")
        home = md_escape(sim.sname(m.get("home"))) if m.get("home") else "—"
        L.append(f"- **{md_escape(m.get('name'))}** — {_num(m.get('size')):.0f} troops ({md_escape(m.get('unit'))}); "
                 f"base: {home}; current: {emp}")
    L.append("\n## Orders\n")
    for o in (w.get("orders") or []):
        if not isinstance(o, dict):
            continue
        owner = md_escape(sim.sname(o.get("state"))) if o.get("state") else "supranational"
        L.append(f"- **{md_escape(o.get('name'))}** — {_num(o.get('strength')):.0f} ({md_escape(o.get('unit'))}), state: {owner}")
    _w(os.path.join(vault, "Guilds & Mercenaries.md"), "\n".join(L) + "\n", vault=vault, used=used)
    # crusade
    cr = w.get("crusade") or {}
    L = [hdr, f"# {md_escape(cr.get('name'))}\n\n**Phase:** {md_escape(cr.get('phase'))} · "
              f"supply readiness {_num(cr.get('progress'))*100:.0f}% · "
              f"result: {md_escape(cr.get('result') or 'unknown')}\n",
         "**Sponsors:** " + ", ".join(md_escape(sim.sname(s)) for s in (cr.get("sponsors") or []) if s in sim.states) + "\n",
         "See [[Fourth Crusade to Kiros]] and [[Era Chronology]]."]
    L.append("\n## Crusade Log\n")
    for r in [r for r in (w.get("journal") or []) if isinstance(r, dict) and r.get("kind") == "crusade"]:
        L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}")
    _w(os.path.join(vault, "Crusade to Kiros.md"), "\n".join(L) + "\n", vault=vault, used=used)
    n = (3 + write_quests(sim, vault, hdr, used=used) +
         write_route_notes(sim, vault, hdr, used=used) +
         write_npc_notes(sim, vault, hdr, used=used) +
         write_gm_notes(sim, vault, hdr, used=used))
    _w(os.path.join(vault, "Simulation Rules.md"), rules_text(sim, hdr), vault=vault, used=used)
    return n + 1


def write_quests(sim, vault, hdr, used=None):
    # Export does not mutate world state: expiry is handled by the GM via dnd_tools.
    board = sim.w.get("quests") or {}
    if not isinstance(board, dict):
        board = {}
    L = [hdr, "# Quests & Contracts\n\nActive contracts and rumors gathered from events, wars, epidemics, and shortages.\n"]
    L.append("## Accepted\n")
    active = [q for q in (board.get("active") or []) if isinstance(q, dict)]
    L.append("\n".join(
        f"- **{md_escape(q.get('title'))}** ({md_escape(q.get('patron', '—'))}, reward "
        f"{md_escape(q.get('reward', '—'))}, due tick {md_escape(q.get('due_tick', '—'))}): "
        f"{md_escape(q.get('text', ''))}" for q in active) or "- No active contracts.")
    L.append("\n## Quest Board\n")
    try:
        hooks = DT.generate_quest_hooks(sim, limit=12)
    except Exception:
        hooks = []
    for h in hooks:
        if not isinstance(h, dict):
            continue
        L.append(f"- **[{md_escape(h.get('category'))}] {md_escape(h.get('title'))}** — "
                 f"{md_escape(h.get('patron', '—'))}; reward {md_escape(h.get('reward', '—'))}. "
                 f"{md_escape(h.get('text', ''))}")
    L.append("\n## Concluded\n")
    for q in [q for q in (board.get("completed") or []) if isinstance(q, dict)][-12:][::-1]:
        L.append(f"- {md_escape(q.get('title'))} — {md_escape(q.get('status'))}, "
                 f"paid {_num(q.get('paid_zm')):.0f} gp")
    _w(os.path.join(vault, "Quests.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_route_notes(sim, vault, hdr, used=None):
    top = sorted(sim.burgs.values(), key=lambda b: -(_num(b.get("pop")) + _num(b.get("rural"))))[:8]
    L = [hdr, "# Routes & Hazards\n\nRoute assessments between major cities for D&D session prep.\n"]
    highways = [r for r in (sim.w.get("trade_routes") or []) if isinstance(r, dict)]
    if highways:
        L.append("## Established Caravan Highways\n")
        L.append("| Route | Markets | Distance | Sea | Capacity |")
        L.append("|---|---|---:|---|---:|")
        geo = getattr(sim, "geography", None) or {}
        mgeo = geo.get("market_geo") or {}
        regions = geo.get("regions") or {}
        spec_lines = []
        for r in highways[:32]:
            mids = r.get("markets") or []
            names = [sim.markets.get(m, {}).get("uk", str(m)) for m in mids]
            L.append(f"| {md_escape(r.get('name', '—'))} | {len(names)} | {_num(r.get('dist')):.0f} | "
                     f"{'yes' if r.get('sea') else 'no'} | {_num(r.get('cap')):.1f} |")
            found = set()
            for mid in mids:
                region = regions.get((mgeo.get(mid) or {}).get("region")) or {}
                found.update(g for g in (region.get("specialties") or []) if g in sim.goods)
            if found:
                spec_lines.append(f"- **{md_escape(r.get('name', '—'))}**: " +
                                  md_escape(", ".join(LD.good_uk(g, sim.goods) for g in sorted(found))))
        L.append("")
        if spec_lines:
            L.append("### Specialties Along Highways\n")
            L.extend(spec_lines)
            L.append("")
    L.append("| From | To | Mode | Km | Days | Cost | Hazard | Encounters |")
    L.append("|---|---|---|---:|---:|---:|---|---|")
    for a in top:
        for b in top:
            if a.get("id", 0) >= b.get("id", 0):
                continue
            try:
                rt = DT.travel_route(sim, a["id"], b["id"], mode="wagon")
            except Exception:
                continue
            L.append(f"| {md_escape(a.get('uk'))} | {md_escape(b.get('uk'))} | {md_escape(rt.get('mode_name'))} | "
                     f"{rt.get('total_km')} | {rt.get('total_days')} | {md_escape(rt.get('cost_coins'))} | "
                     f"{rt.get('danger_score')} ({md_escape(rt.get('danger_level'))}) | "
                     f"{len(rt.get('encounters') or [])} |")
    _w(os.path.join(vault, "Routes & Hazards.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_gm_notes(sim, vault, hdr, used=None):
    """Export GM pins and notes; text is not interpreted as HTML."""
    edits = (getattr(sim, "w", {}) or {}).get("gm_edits") or {}
    notes = [n for n in (edits.get("notes") or []) if isinstance(n, dict)]
    L = [hdr, "# GM Notes\n\nPins added by the GM over the map and markets.\n"]
    if not notes:
        L.append("- No notes.")
    for n in notes:
        links = []
        mid = n.get("market")
        bid = n.get("burg")
        pid = n.get("province")
        if mid in sim.markets:
            links.append("market " + md_escape(sim.markets[mid].get("uk", str(mid))))
        if bid in sim.burgs:
            links.append("city " + md_escape(sim.burgs[bid].get("uk", str(bid))))
        if pid in sim.provinces:
            links.append("province " + md_escape(sim.provinces[pid].get("uk", str(pid))))
        place = "; ".join(links) or f"coords {_num(n.get('x')):.0f}, {_num(n.get('y')):.0f}"
        L.append(f"- **[{md_escape(n.get('color', 'brass'))}] {md_escape(n.get('title', 'Note'))}** — {place}: "
                 f"{md_escape(n.get('text', ''))}")
    _w(os.path.join(vault, "GM Notes.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_npc_notes(sim, vault, hdr, used=None):
    L = [hdr, "# Characters & Factions\n\nReady-to-use NPCs and organizations for quick scene setup.\n"]
    for _ in range(6):
        try:
            npc = DT.generate_npc(sim)
        except Exception:
            continue
        if not isinstance(npc, dict):
            continue
        L.append(f"\n## {md_escape(npc.get('name'))} — {md_escape(npc.get('role'))}\n")
        traits = ", ".join(md_escape(t) for t in (npc.get("traits") or []))
        L.append(f"- **Faction:** {md_escape(npc.get('faction'))}\n- **Location:** {md_escape(npc.get('location'))}\n"
                 f"- **Traits:** {traits}\n- **Hook:** {md_escape(npc.get('hook'))}")
    L.append("\n## Guilds & Institutions\n")
    for g in (sim.w.get("guilds") or []):
        if isinstance(g, dict):
            L.append(f"- {md_escape(g.get('name'))} ({md_escape(g.get('kind', '—'))}), "
                     f"base: {md_escape(sim.bname(g.get('burg')))}")
    _w(os.path.join(vault, "Characters & Factions.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def rules_text(sim, hdr):
    cfg = sim.w.get("config", {}) or {}
    goods_n = len(sim.goods)
    event_n = len(getattr(LD, "EVENT_TABLE", {}))
    recipes_n = sum(len(g.get("recipes", [])) for g in sim.goods.values())
    return f"""{hdr}
# Economic & Event Simulation Rules

Step = 1 month. World: {len(sim.states)} states, {len(sim.burgs)} cities, {len(sim.markets)} markets, {goods_n} goods, {recipes_n} recipe variants.

1. **Production.** Raw extraction by biome/deposit plus city crafts. Recipes are chosen monthly by current prices; unprofitable workshops pause. Latitude-based seasonality.
2. **Trade.** Cargo moves via caravans along map highways (`trade_routes`) between capitals and major markets, with transit and tariffs per leg. Pairwise trade remains as last-mile exchange and is attenuated on highway edges. Trade is capped by market capital; goods cannot be resold twice in the same month.
3. **Consumption.** Food, utilities, construction, luxury. Demand responds moderately to price; shortages affect mortality and stability.
4. **Prices.** `price = base * (target_stock / stock)^0.5`, clamped 0.3x..6x base; 35%/mo smoothing.
5. **States.** Taxes, army upkeep, equipment procurement. High debt triggers austerity; guild loans transfer real gold to the treasury.
6. **Politics.** Relations (-100..100), wars, sieges, annexations with gradual assimilation; tech is capped and slowly decays toward baseline.
7. **Events.** {event_n} event types; rate scales with world size, capped per month. Select events offer GM choices.
8. **D&D Tools.** Retail prices reflect market state, taxes, war, and Black Rust; routes carry real danger penalties; quests can be accepted and completed.
9. **Geography & Specialties.** Biome, latitude belt, port/river, and province determine regional specialties, converted from base raw supply at conserved value.

**Config:** event_rate={md_escape(cfg.get('event_rate', 1))}, war_rate={md_escape(cfg.get('war_rate', 1))}, carry_cap={md_escape(cfg.get('carry_cap', 1.65))}, tech_cap={md_escape(cfg.get('tech_cap', 3.0))}.
**Coins:** 1 u. = 1 gp = 100 sp = 10,000 cp.
**CLI:** `python -m feria_sim run --months 1 --report`, `fire`, `declare`, `peace`, `set`, `city`, `price`, `retail`, `route`, `quests`, `npc`, `undo`.
"""


def write_session_prep(sim, vault, hdr, used=None):
    w = sim.w
    cur_t = sim.tick_index()
    y0 = _num((w.get("meta") or {}).get("start_year", LD.START_YEAR), LD.START_YEAR)
    recent = []
    for r in (w.get("journal") or []):
        if not isinstance(r, dict):
            continue
        try:
            if ((_num(r.get("y"), 0.0) - y0) * 12 + _num(r.get("m"), 1.0) - 1) >= cur_t - 3:
                recent.append(r)
        except (TypeError, ValueError):
            continue
    recent = recent[-25:][::-1]
    L = [hdr, f"# Next Session Prep ({md_escape(E.date_str(w))})\n",
         "Quick GM summary: recent events, ready quest hooks, and retail D&D prices in major cities.\n",
         "## Events Over the Last 3 Months\n"]
    if recent:
        for r in recent:
            L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* "
                     f"(`{md_escape(r.get('kind'))}`) — {md_escape(r.get('text'))}")
    else:
        L.append("- No major changes recorded recently.")

    L.append("\n## Quest Hooks & Rumors for the Party\n")
    try:
        hooks = DT.generate_quest_hooks(sim, limit=10)
    except Exception:
        hooks = []
    for h in hooks:
        if not isinstance(h, dict):
            continue
        L.append(f"- **[{md_escape(h.get('category'))}] {md_escape(h.get('title'))}** "
                 f"(*{md_escape(h.get('patron'))}*, reward: **{md_escape(h.get('reward'))}**, "
                 f"{md_escape(h.get('urgency'))}): {md_escape(h.get('text'))}")

    L.append("\n## Retail D&D Prices in Top 6 Cities\n")
    top_cities = sorted(sim.burgs.values(), key=lambda b: -(_num(b.get("pop")) + _num(b.get("rural"))))[:6]
    if top_cities:
        pick_ids = ["inn_modest", "rations", "longsword", "chain_mail", "warhorse", "healing_potion"]
        names = {it.get("id"): it.get("name", "—") for it in DT.RETAIL_CATALOG}
        cols = [md_escape(names.get(pid, pid)) for pid in pick_ids]
        L.append("| City (State) | " + " | ".join(cols) + " |")
        L.append("|---|" + "|".join("---:" for _ in cols) + "|")
        for b in top_cities:
            try:
                rt = DT.city_retail_prices(sim, b["id"])
            except Exception:
                continue
            by_id = {it.get("id"): it.get("coins", "—") for it in rt.get("items", [])}
            L.append(f"| {md_escape(b.get('uk'))} ({md_escape(sim.sname(b.get('state')))}) | " +
                     " | ".join(md_escape(by_id.get(pid, "—")) for pid in pick_ids) + " |")

    _w(os.path.join(vault, "Next Session.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


# ---------------------------------------------------------------------------
# Two-way sync Obsidian -> overrides.json and world state
# ---------------------------------------------------------------------------
def _parse_frontmatter(text):
    m = re.match(r'^---\s*\n(.*?)\n---\s*\n', text, re.DOTALL)
    if not m:
        return {}
    meta = {}
    for line in m.group(1).splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
            v = v[1:-1].replace('\\"', '"').replace('\\\\', '\\')
            for ch in ("|", "[", "]", "<", ">", "`", "*", "_"):
                v = v.replace("\\" + ch, ch)
        meta[k] = v
    return meta


def sync_from_obsidian(sim, vault=None, overrides_path=None):
    """Import manual edits from `States/*.md` (or legacy `Держави/*.md`) into `sim.states` and `overrides.json`."""
    if not vault:
        if sim.w.get("meta", {}).get("is_feria", True):
            vault = DEFAULT_VAULT
        else:
            vault = os.path.join(DEFAULT_VAULT, safe(sim.w.get("meta", {}).get("world_name", "World")))
    states_dir = os.path.join(vault, "States")
    if not os.path.isdir(states_dir):
        states_dir = os.path.join(vault, "Держави")
    if not os.path.isdir(states_dir):
        return dict(ok=True, updated_states=[], count=0, vault=vault)

    if overrides_path is None:
        overrides_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "overrides.json")

    ov = {}
    if os.path.isfile(overrides_path):
        try:
            with open(overrides_path, encoding="utf-8") as f:
                ov = json.load(f)
        except (OSError, ValueError, TypeError):
            ov = {}
    if not isinstance(ov, dict):
        ov = {}
    world_name = sim.w.get("meta", {}).get("world_name", "Feria")
    is_feria = bool(sim.w.get("meta", {}).get("is_feria", True))
    worlds = ov.setdefault("worlds", {})
    w_bucket = worlds.setdefault(world_name, {})
    ov_states = w_bucket.setdefault("states", {})
    if is_feria and "states" not in ov:
        ov["states"] = ov_states

    by_uk = {str(st.get("uk", "")).strip().lower(): sid for sid, st in sim.states.items()}
    updated = []

    for fn in sorted(os.listdir(states_dir)):
        if not fn.lower().endswith(".md"):
            continue
        fpath = os.path.join(states_dir, fn)
        if not _within(vault, fpath):
            continue
        try:
            txt = open(fpath, encoding="utf-8").read()
        except (OSError, UnicodeError):
            continue
        fm = _parse_frontmatter(txt)
        sid = None
        if fm.get("state_id"):
            try:
                cand = int(fm["state_id"])
                if cand in sim.states:
                    sid = cand
            except (TypeError, ValueError):
                pass
        if sid is None:
            stem = os.path.splitext(fn)[0].strip().lower()
            sid = by_uk.get(stem)
        if sid is None or sid not in sim.states:
            continue

        st = sim.states[sid]
        changes = {}
        new_uk = (fm.get("name_uk") or fm.get("назва_укр") or "").strip()
        if not new_uk:
            hm = re.search(r'(?m)^#\s+(.+)$', txt)
            if hm:
                new_uk = hm.group(1).strip()
        if new_uk and new_uk != "—" and new_uk != st.get("uk"):
            st["uk"] = new_uk
            changes["uk"] = new_uk

        new_ruler = (fm.get("ruler") or fm.get("правитель") or "").strip()
        if new_ruler and new_ruler != "—" and new_ruler != (st.get("ruler") or {}).get("name"):
            st.setdefault("ruler", {})["name"] = new_ruler
            changes["ruler"] = new_ruler

        new_coins = (fm.get("coins") or fm.get("валюта") or "").strip()
        if new_coins and new_coins != "—" and new_coins != st.get("coins"):
            st["coins"] = new_coins
            changes["coins"] = new_coins

        new_gov = (fm.get("gov") or fm.get("устрій") or "").strip()
        if new_gov and new_gov != "—" and new_gov != st.get("gov_text"):
            st["gov_text"] = new_gov
            changes["gov"] = new_gov

        notes = _extract_gm_notes(fpath)
        if notes and notes != (st.get("lore") or "").strip():
            st["lore"] = notes
            changes["lore"] = notes

        if changes:
            rec = ov_states.setdefault(str(sid), {})
            if isinstance(rec, dict):
                rec.update(changes)
            updated.append(dict(id=sid, uk=st["uk"], fields=sorted(changes)))

    if updated:
        os.makedirs(os.path.dirname(os.path.abspath(overrides_path)) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".ov-", suffix=".json", dir=os.path.dirname(os.path.abspath(overrides_path)) or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(ov, f, ensure_ascii=False, indent=2)
            os.replace(tmp, overrides_path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        sim.log("gm", f"Imported edits from Obsidian ({len(updated)} states -> overrides.json).", sev=2)

    return dict(ok=True, updated_states=updated, count=len(updated), vault=vault, overrides_path=overrides_path)


# ---------------------------------------------------------------------------
# Export ready JSON packs for Foundry VTT (D&D 5e / Item Piles)
# ---------------------------------------------------------------------------
def _write_json_atomic(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".fvtt-", suffix=".json", dir=os.path.dirname(os.path.abspath(path)) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def export_foundry_vtt(sim, out_dir=None, burg_id=None):
    """Generate JSON packs of NPC actors, Item Piles shops, and journals for Foundry VTT."""
    target_dir = os.path.abspath(out_dir or DEFAULT_FOUNDRY_DIR)

    # 1) NPC actors (GM-created + governors of major provinces)
    actors = []
    for n in (sim.w.get("npcs") or ()):
        if not isinstance(n, dict):
            continue
        actors.append(dict(
            name=n.get("name", "NPC"),
            type="npc",
            system=dict(
                details=dict(
                    type=dict(value="humanoid"),
                    biography=dict(value=f"<p><b>Role:</b> {n.get('role','')}</p>"
                                       f"<p><b>Faction:</b> {n.get('faction','')}</p>"
                                       f"<p><b>Location:</b> {n.get('location','')}</p>"
                                       f"<p><b>Traits:</b> {', '.join(n.get('traits', []))}</p>"
                                       f"<p><b>Hook:</b> {n.get('hook','')}</p>"),
                ),
            ),
            flags={"feria-sim": dict(source="npc_generator", role=n.get("role"))},
        ))
    for pid, pr in list(sim.provinces.items())[:40]:
        gov = pr.get("governor") or {}
        if not gov.get("name"):
            continue
        actors.append(dict(
            name=gov["name"],
            type="npc",
            system=dict(
                details=dict(
                    type=dict(value="humanoid"),
                    biography=dict(value=f"<p>Governor of province <b>{pr.get('uk')}</b> ({sim.sname(pr.get('state'))}).</p>"
                                       f"<p>Crown loyalty: {gov.get('loyalty', 70):.0f}%</p>"
                                       f"<p>Blazon: {pr.get('blazon', '')}</p>"),
                ),
            ),
            flags={"feria-sim": dict(source="governor", province_id=pid, state_id=pr.get("state"))},
        ))

    # 2) Shops (Item Piles / city trade tables)
    city_ids = []
    if burg_id is not None:
        try:
            bid_i = int(burg_id)
            if bid_i in sim.burgs:
                city_ids.append(bid_i)
        except (TypeError, ValueError):
            pass
    for b in sorted(sim.burgs.values(), key=lambda x: (-int(bool(x.get("capital"))), -_num(x.get("pop")))):
        if len(city_ids) >= 12:
            break
        if b["id"] not in city_ids:
            city_ids.append(b["id"])
    shops = []
    for cid in city_ids:
        rt = DT.city_retail_prices(sim, cid)
        fv_items = []
        for it in rt["items"]:
            gp = round(it["mm"] / 10000.0, 2)
            fv_items.append(dict(
                name=it["name"],
                type="loot" if it["cat"] in ("Black Market", "Чорний ринок") else "equipment",
                system=dict(
                    quantity=it["available"],
                    price=dict(value=gp, denomination="gp"),
                    description=dict(value=f"Category: {it['cat']} | Status: {it['status']} ({it['pct']}% base)"),
                ),
                flags={"feria-sim": dict(id=it["id"], coins=it["coins"], mm=it["mm"], status=it["status"])},
            ))
        shops.append(dict(
            burg_id=cid,
            name=f"Shop: {rt['burg_uk']}",
            state_uk=rt["state_uk"],
            coins_name=rt["coins_name"],
            modifiers=rt["modifiers"],
            items=fv_items,
        ))

    # 3) World journals (States, Wars, Pacts, Party)
    journals = []
    pacts_lines = []
    for p in sim.w.get("pacts") or ():
        if isinstance(p, dict):
            pacts_lines.append(f"<li><b>{p.get('kind')}</b>: {sim.sname(p.get('a'))} ↔ {sim.sname(p.get('b'))}</li>")
    journals.append(dict(
        name=f"Feria — World Overview ({E.date_str(sim.w)})",
        pages=[dict(
            name="Summary & Diplomacy",
            type="text",
            text=dict(format=1, content=f"<pre>{status_text(sim)}</pre><h3>Diplomatic Pacts</h3><ul>{''.join(pacts_lines) or '<li>None</li>'}</ul>"),
        )],
    ))
    for sid, st in sorted(sim.states.items(), key=lambda kv: -_num(kv[1].get("gdp")))[:20]:
        journals.append(dict(
            name=st["uk"],
            pages=[dict(
                name="State Passport",
                type="text",
                text=dict(format=1, content=f"<pre>{state_text(sim, sid)}</pre>"),
            )],
        ))

    files = [
        os.path.join(target_dir, "actors_npcs.json"),
        os.path.join(target_dir, "shops_markets.json"),
        os.path.join(target_dir, "journals_world.json"),
    ]
    _write_json_atomic(files[0], actors)
    _write_json_atomic(files[1], shops)
    _write_json_atomic(files[2], journals)

    return dict(
        ok=True,
        out_dir=target_dir,
        files=files,
        counts=dict(actors=len(actors), shops=len(shops), journals=len(journals)),
        actors=actors,
        shops=shops,
        journals=journals,
    )


# ---------------------------------------------------------------------------
# Import text and auto-extract data from Obsidian vault (.md)
# ---------------------------------------------------------------------------
_STATE_HINT_WORDS = (
    "імперія", "королівство", "князівство", "герцогство", "республіка",
    "теократія", "орден", "ханство", "каганат", "султанат",
    "конфедерація", "вільне місто", "маркграфство", "графство",
)
_STATE_PREFIX_RE = re.compile(
    r"^(?:велике\s+герцогство|об['’]єднане\s+королівство|вільне\s+місто|"
    r"імперія|королівство|князівство|герцогство|республіка|теократія|"
    r"орден|ханство|каганат|султанат|конфедерація|маркграфство|графство)\s+",
    re.IGNORECASE,
)


def _strip_obsidian_markup(s):
    """Strip Markdown formatting and wiki-links `[[Target|Text]]` to plain text."""
    t = str(s or "")
    t = re.sub(r"\[\[[^\]|]+\|([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    t = t.replace("==", "")
    t = re.sub(r"[*_`]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _strip_parens_eng(s):
    """Split localized name and parenthesized English/alternate label."""
    clean = _strip_obsidian_markup(s)
    eng = ""
    m = re.match(r"^(.*?)\s*\(([^()]+)\)\s*$", clean)
    if m:
        head = m.group(1).strip()
        tail = m.group(2).strip()
        if head and re.search(r"[A-Za-z]", tail):
            clean = head
            eng = tail.split("/")[0].strip()
    return clean, eng


def _parse_pop_k(s):
    """Convert population text ('~1,665,000', '2.5M', '40k') into thousands."""
    txt = _strip_obsidian_markup(s).lower()
    if not txt:
        return None
    m_mln = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:млн|million|m\b)", txt)
    if m_mln:
        return round(float(m_mln.group(1).replace(",", ".")) * 1000.0, 2)
    m_tis = re.search(r"(\d+(?:[.,\s]\d+)*)\s*(?:тис|тыс|k\b)", txt)
    if m_tis:
        num = m_tis.group(1).replace(" ", "").replace(",", ".")
        try:
            return round(float(num), 2)
        except ValueError:
            pass
    m_num = re.search(r"(\d[\d,\s\u00a0]*(?:\.\d+)?)", txt)
    if not m_num:
        return None
    raw_num = m_num.group(1).replace(" ", "").replace("\u00a0", "").replace(",", "")
    try:
        val = float(raw_num)
    except ValueError:
        return None
    return round(val / 1000.0 if val >= 200.0 else val, 2)


def _parse_xy_coords(text):
    """Find map coordinates in formats like 'x: 1760.53, y: 343.69' or 'X=840 Y=495'."""
    s = str(text or "")
    m = re.search(r"\bx\s*[:=]\s*([-+]?\d+(?:\.\d+)?)\s*[,;\s/|]+\s*y\s*[:=]\s*([-+]?\d+(?:\.\d+)?)", s, re.IGNORECASE)
    if m:
        return round(float(m.group(1)), 1), round(float(m.group(2)), 1)
    m2 = re.search(r"координат\w*[^0-9-]*\(?\s*(\d{2,4}(?:\.\d+)?)\s*[,;]\s*(\d{2,4}(?:\.\d+)?)\s*\)?", s, re.IGNORECASE)
    if m2:
        return round(float(m2.group(1)), 1), round(float(m2.group(2)), 1)
    return None, None


def _split_list_items(val):
    """Split a list of city/province names, stripping trailing 'etc.' and parens."""
    raw = _strip_obsidian_markup(val)
    if not raw or raw in ("—", "-"):
        return []
    out = []
    seen = set()
    for part in re.split(r"[,;]+", raw):
        item = re.sub(r"\s*\b(?:тощо|та ін\.?|і т\.д\.?|and others)\b\.?", "", part, flags=re.IGNORECASE).strip(" .")
        item, _ = _strip_parens_eng(item)
        if not item or len(item) < 2:
            continue
        k = item.lower()
        if k not in seen:
            seen.add(k)
            out.append(item)
    return out


_GENERIC_NOTE_STEMS = {
    "основна інформація", "основне", "аристократи", "центр", "фракції",
    "контори", "опис", "pasted", "note", "main", "readme", "інформація",
}
_SCRATCHPAD_NOISE_RE = re.compile(
    r"(?:"
    r"^\s*\d+\s*[-–—]?\s*(?:шт|кузнец|кухар|плотник|м['’]ясник|сержант|людей|робітник|воїн|кз\b)"
    r"|^\s*(?:стража\s*\(|початок\s+будівництв|трати\s*[-–—:]|податок\s+в\s+місяць|"
    r"жалування\s+\d+|через\s+\d+\s+тижн|ручна\s+сокира|сіл\s+навколо|казна\s*[-–—]\s*-?\d|"
    r"-\s*\d+\s+за\s+найманих|канцеляр[іії]+\s+\d|стіни\s*[-–—]\s*за\s+\d|"
    r"дит\s*будинок\s*[-–—]\s*за\s+\d|\d+-кз\b)"
    r")",
    re.IGNORECASE,
)


def _is_scratchpad_noise_line(line):
    """Filter out noisy draft counts of livestock, laborers, guards, and build timers."""
    s = _strip_obsidian_markup(line).strip()
    if not s:
        return False
    return bool(_SCRATCHPAD_NOISE_RE.search(s))


def _infer_context_from_path(filename):
    """Extract state, city, and continent from Obsidian vault folder hierarchy."""
    norm = str(filename or "note.md").replace("\\", "/").strip("/")
    parts = [p for p in norm.split("/") if p]
    base = parts[-1] if parts else "note.md"
    stem_raw = os.path.splitext(base)[0].strip()
    is_cap_file = bool(re.search(r"\(столиц[яі]\)", stem_raw, re.IGNORECASE))
    stem_clean = re.sub(r"\((?:столиц[яі]|місто|порт)\)", "", stem_raw, flags=re.IGNORECASE).strip()
    stem_clean, stem_eng = _strip_parens_eng(stem_clean)
    dirs = parts[:-1]
    continent = ""
    folder_state = ""
    skip_dirs = {"країни", "міста", "локації", "світ", "основна інф", "гра", "npc", "фракції", "організації", "держави"}
    for idx, d in enumerate(dirs):
        m_cont = re.match(r"^континент\s+(.+)$", d.strip(), re.IGNORECASE)
        if m_cont:
            continent = m_cont.group(1).strip()
            continue
        dl = d.strip().lower()
        if dl not in skip_dirs and dl not in _GENERIC_NOTE_STEMS and idx >= len(dirs) - 2:
            folder_state = d.strip()
    is_generic_stem = stem_clean.lower() in _GENERIC_NOTE_STEMS or stem_clean.lower().startswith("основн")
    source_label = "/".join(parts[-2:]) if len(parts) >= 2 else base
    return dict(
        stem=stem_clean,
        stem_eng=stem_eng,
        is_generic_stem=is_generic_stem,
        is_cap_file=is_cap_file,
        folder_state=folder_state,
        continent=continent,
        source=source_label,
    )


def _extract_markdown_kv(text):
    """Extract keys from YAML frontmatter and 'Key: Value' or 'Key - Value' lines."""
    kv = dict(_parse_frontmatter(text))
    for line in str(text or "").splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "---", "|", ">")) or _is_scratchpad_noise_line(s):
            continue
        clean_line = re.sub(r"^[-*•]\s+", "", s)
        segs = clean_line.split("|") if "|" in clean_line else [clean_line]
        for seg in segs:
            m = re.match(
                r"^(?:\*\*|__)?([А-Яа-яІіЇїЄєҐґA-Za-z][А-Яа-яІіЇїЄєҐґA-Za-z0-9\s'()-]{1,42}?)"
                r"(?:\*\*|__)?\s*(?::|\s+[-–—]\s+)\s*(?:\*\*|__)?(.+)$",
                seg.strip(),
            )
            if not m:
                continue
            k = _strip_obsidian_markup(m.group(1)).lower()
            v = _strip_obsidian_markup(m.group(2))
            if k and v and k not in kv:
                kv[k] = v
    return kv


def _parse_markdown_tables(text):
    """Parse all Markdown tables into a list of `(headers_lower, rows_of_dicts)`."""
    tables = []
    lines = str(text or "").splitlines()
    i = 0
    while i + 1 < len(lines):
        ln = lines[i].strip()
        nxt = lines[i + 1].strip()
        if ln.startswith("|") and nxt.startswith("|") and re.match(r"^\|[\s:|-]+\|?$", nxt):
            headers = [_strip_obsidian_markup(c).lower() for c in ln.strip("|").split("|")]
            i += 2
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [_strip_obsidian_markup(c) for c in lines[i].strip().strip("|").split("|")]
                row = {headers[idx]: (cells[idx] if idx < len(cells) else "") for idx in range(len(headers)) if headers[idx]}
                rows.append(row)
                i += 1
            tables.append((headers, rows))
            continue
        i += 1
    return tables


def _detect_goods_in_text(text):
    """Find mentions of known goods from the catalog in note text."""
    low = _strip_obsidian_markup(text).lower()
    raw_names, craft_names = [], []
    raw_cat_ids = {"Сировина", "Їжа та напої", "Екзотика й скарби", "Стратегічна сировина", "Спецресурси"}
    for gid, guk in sorted((getattr(LD, "GOODS_UK", {}) or {}).items()):
        name = str(guk or "").strip()
        if len(name) < 4:
            continue
        stem = name.lower()
        if len(stem) >= 5:
            stem = stem[:-1]
        if re.search(r"(?<![а-яіїєґ])" + re.escape(stem), low):
            cat = (getattr(LD, "GOOD_CATS", {}) or {}).get(gid, "")
            target = raw_names if (cat in raw_cat_ids or gid <= 42) else craft_names
            if name not in target:
                target.append(name)
    return raw_names[:6], craft_names[:6]


def _extract_obsidian_npcs(text, default_state=""):
    """Extract NPCs from both 'Name:/Race:/Class:' cards and NPC section lists."""
    npcs = []
    seen = set()

    # Формат 1: картки через '---' або послідовність 'Ім'я: ...'
    blocks = re.split(r"(?m)^\s*---\s*$", str(text or ""))
    for blk in blocks:
        if not re.search(r"(?im)^(?:[-*]\s*)?(?:\*\*)?Ім['’]я(?:\*\*)?\s*:", blk):
            continue
        kv = _extract_markdown_kv(blk)
        name = kv.get("ім'я") or kv.get("ім’я") or kv.get("name") or ""
        name, _ = _strip_parens_eng(name)
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        role = kv.get("клас") or kv.get("посада") or kv.get("роль") or "постать"
        tags = re.findall(r"#([А-Яа-яІіЇїЄєҐґA-Za-z0-9_-]+)", blk)
        loc = default_state or (tags[0] if tags else "Світ")
        race = kv.get("раса") or ""
        lvl = kv.get("рівень") or ""
        desc = kv.get("опис") or kv.get("характер") or ""
        traits = [x for x in (race, f"Рівень {lvl}" if lvl else "", kv.get("світогляд") or "") if x]
        npcs.append(dict(
            name=name[:64],
            role=_strip_obsidian_markup(role)[:64],
            faction=tags[1] if len(tags) > 1 else loc,
            traits=traits or ["З імпорту Obsidian"],
            hook=(desc or f"Згадується в нотатках ({loc})")[:180],
            location=loc[:80],
            state_uk=loc[:80],
        ))

    # Формат 2: секції ## ... Постаті та Персонажі (NPC)
    sec_m = re.search(r"(?im)^##+\s*[^\n]*(?:NPC|Персонажі|Постаті)[^\n]*\n(.*?)(?=^##\s|\Z)", str(text or ""), re.DOTALL)
    if sec_m:
        cur = None
        for ln in sec_m.group(1).splitlines():
            m_head = re.match(r"^\s*[-*]\s+\*\*(.+?)\*\*\s*$", ln)
            if m_head:
                nm, _ = _strip_parens_eng(m_head.group(1))
                if nm and nm.lower() not in seen:
                    seen.add(nm.lower())
                    cur = dict(
                        name=nm[:64],
                        role="постать",
                        faction=default_state or "Світ",
                        traits=[],
                        hook="",
                        location=default_state or "Світ",
                        state_uk=default_state or "",
                    )
                    npcs.append(cur)
                else:
                    cur = None
            elif cur is not None:
                m_sub = re.match(r"^\s+[-*]\s+\*?(Посада|Роль|Характер|Опис)\s*:?\*?\s*:?\s*(.+)$", ln, re.IGNORECASE)
                if m_sub:
                    k_sub = m_sub.group(1).lower()
                    v_sub = _strip_obsidian_markup(m_sub.group(2))
                    if k_sub in ("посада", "роль"):
                        cur["role"] = v_sub[:64]
                    else:
                        cur["hook"] = v_sub[:180]
    return npcs


def _extract_obsidian_quests(text, default_loc="", default_state=""):
    """Extract quest hooks from 'Adventure Hooks' / 'Quests' sections."""
    quests = []
    seen = set()
    pattern = r"(?im)^##+\s*[^\n]*(?:Зачіпки|Adventure Hooks|Квести|Завдання)[^\n]*\n(.*?)(?=^##\s|\Z)"
    for sec in re.findall(pattern, str(text or ""), re.DOTALL):
        for ln in sec.splitlines():
            m = re.match(r"^\s*(?:[-*]|\d+\.)\s+\*\*(.+?)\*\*[:\s-]*(.+)$", ln)
            if not m:
                continue
            title = _strip_obsidian_markup(m.group(1)).rstrip(":")
            body = _strip_obsidian_markup(m.group(2))
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            rw_m = re.search(r"(\d+(?:[\s,]\d+)*\s*(?:зм|золот\w*|пм|см))", body, re.IGNORECASE)
            quests.append(dict(
                title=title[:96],
                category="Нотатка Obsidian",
                location=default_loc or default_state or "Світ",
                state_uk=default_state or "Світ",
                patron=default_loc or "Зі сховища Майстра",
                reward=rw_m.group(1) if rw_m else "Нагорода за сюжетом",
                urgency="Звичайна",
                text=body[:280],
            ))
    return quests


def _extract_obsidian_markers(text, default_x=None, default_y=None, context_name=""):
    """Detect notable locations (towers, citadels, crypts, ruins, etc.) for map markers."""
    rules = [
        (r"(?:Онікс\w*|Магічн\w*)\s+(?:Веж\w*|Башт\w*)|Філіал\s+Башти", "tower"),
        (r"Цитадел\w*[^.\n]{0,40}|Фортец\w+\s+[А-ЯІЇЄҐ][^.\n]{2,30}", "fort"),
        (r"Крипт\w+\s+[А-ЯІЇЄҐ][^.\n]{2,30}|Підземелл\w+|Водян\w+\s+штольн\w+", "dungeon"),
        (r"Руїн\w+\s+[А-ЯІЇЄҐ][^.\n]{2,30}", "ruins"),
        (r"Шахт\w+\s+[А-ЯІЇЄҐ][^.\n]{2,30}|Рудник\w*\s+[А-ЯІЇЄҐ][^.\n]{2,30}", "mine"),
        (r"Портал\w*\s+[А-ЯІЇЄҐ][^.\n]{2,30}|Брам\w+\s+у\s+[А-ЯІЇЄҐ][^.\n]{2,30}", "portal"),
        (r"Вулкан\w*\s+[А-ЯІЇЄҐ][^.\n]{2,30}", "volcano"),
        (r"Святилищ\w+\s+[А-ЯІЇЄҐ][^.\n]{2,30}|Дольмен\w*", "shrine"),
    ]
    markers = []
    seen = set()
    clean = _strip_obsidian_markup(text)
    for idx, (rx, mtype) in enumerate(rules):
        for m in re.finditer(rx, clean):
            label = m.group(0).strip(" .,:;")
            if len(label) < 4 or label.lower() in seen:
                continue
            seen.add(label.lower())
            mx = round((default_x or 800.0) + ((idx % 3) - 1) * 14.0, 1) if default_x is not None else None
            my = round((default_y or 450.0) + ((idx // 3) - 1) * 12.0, 1) if default_y is not None else None
            mk = dict(name=label[:72], type=mtype, notes=f"Джерело: {context_name}" if context_name else "Імпорт Obsidian")
            if mx is not None and my is not None:
                mk["x"] = mx
                mk["y"] = my
            markers.append(mk)
            if len(markers) >= 4:
                return markers
    return markers


def _extract_lore_text(text, max_chars=700):
    """Select descriptive lore from sections or meaningful paragraphs, ignoring draft counts."""
    gm_sec = re.search(r"(?im)^##\s*Нотатки Майстра\s*\n(.*?)(?=^##\s|\Z)", str(text or ""), re.DOTALL)
    if gm_sec and gm_sec.group(1).strip():
        return _strip_obsidian_markup(gm_sec.group(1))[:max_chars]
    paras = []
    bullets = []
    for ln in str(text or "").splitlines():
        s = ln.strip()
        if not s or s.startswith(("#", "---", "|", ">", "[[")) or _is_scratchpad_noise_line(s):
            continue
        if s.startswith(("-", "*", "•")):
            cb = _strip_obsidian_markup(re.sub(r"^[-*•]\s+", "", s))
            if len(cb) >= 40 and ":" in cb:
                bullets.append(cb)
            continue
        c = _strip_obsidian_markup(s)
        if len(c) >= 35:
            paras.append(c)
        if sum(len(p) for p in paras) >= max_chars:
            break
    chosen = paras if paras else bullets
    return " ".join(chosen)[:max_chars]


_TITLE_NPC_ROLES = (
    r"Король|Королева|Принц|Принцеса|Імператор|Імператриця|Князь|Княгиня|"
    r"Герцог|Герцогиня|Маркграф|Маркграфиня|Маркіз|Маркіза|Граф|Графиня|"
    r"Барон|Баронеса|Ярл|Архімаг|Бургомістр|Управляючий|Камердинер|Канцлер|"
    r"Намісник|Полковник|Лорд-Канцлер|Сер"
)
_NAME_STOP_WORDS = {
    "світ", "світу", "люди", "землі", "місто", "держава", "імперія", "королівство",
    "князівство", "герцогство", "республіка", "теократія", "невідомо", "немає",
    "тут", "там", "вона", "вони", "його", "її", "всі", "усі", "сенат", "орден",
    "північ", "південь", "схід", "захід", "центр", "столиця", "фортеця", "порт",
    "разом", "тощо", "інше", "новий", "старий", "великий", "малий", "головний",
}


def _extract_titled_npcs(text, default_state="", source="note.md"):
    """Extract named characters from 'Title - Name' lines and titled prose."""
    npcs = []
    seen = set()

    def _add(nm, role, hook=""):
        clean_nm, _ = _strip_parens_eng(nm)
        clean_nm = re.sub(r"^(?:I|II|III|IV|V)\b", "", clean_nm).strip(" .,:;-—")
        parts = clean_nm.split()
        if not parts or len(clean_nm) < 3 or parts[0].lower() in _NAME_STOP_WORDS:
            return
        if not re.match(r"^[А-ЯІЇЄҐA-Z]", parts[0]):
            return
        key = clean_nm.lower()
        if key in seen:
            return
        seen.add(key)
        npcs.append(dict(
            name=clean_nm[:64],
            role=role[:64],
            faction=default_state or "Світ",
            traits=["Із нотаток Obsidian"],
            hook=(hook or f"Згадується в {source}")[:180],
            location=default_state or "Світ",
            state_uk=default_state or "",
            source=source,
        ))

    # 1) Рядки формату 'Король - Валеріан Грімвальд', 'Учитель до 14 - Корнеліус Абет(65 років) 1200зм/м'
    for ln in str(text or "").splitlines():
        s = _strip_obsidian_markup(ln).strip()
        if not s or _is_scratchpad_noise_line(s):
            continue
        m_kv = re.match(
            r"^(?:[-*•]\s*)?([А-ЯІЇЄҐ][А-Яа-яІіЇїЄєҐґ0-9\s]{1,28}?)\s*(?::|\s+[-–—]\s+)\s*"
            r"([А-ЯІЇЄҐ][а-яіїєґ'’-]+(?:\s+(?:де|д['’]|фон|ван|аль|[А-ЯІЇЄҐ][а-яіїєґ'’-]+)){0,3})",
            s,
        )
        if m_kv:
            k_role = m_kv.group(1).strip()
            v_name = m_kv.group(2).strip()
            if re.search(rf"\b(?:{_TITLE_NPC_ROLES}|Учитель|Володар|Лідер|Голова)\b", k_role, re.IGNORECASE):
                _add(v_name, k_role, s)
                continue

        # 2) Рядки 'Маркіза Астрід', 'Барон Ульріх' або у реченні 'Король Олден Тілбрід'
        rx_title = re.compile(
            rf"\b({_TITLE_NPC_ROLES})\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]+(?:\s+(?:де|д['’]|фон|ван|Аль|[А-ЯІЇЄҐ][а-яіїєґ'’-]+)){{0,2}})"
        )
        for mt in rx_title.finditer(s):
            _add(mt.group(2), mt.group(1), s)
    return npcs


def _parse_aristocrat_tables(tables, state_uk, source="note.md"):
    """Extract ruler, cities/regions, and NPCs from noble tables."""
    npcs, burgs, provs = [], [], []
    ruler_found = ""
    for headers, rows in tables:
        has_noble_col = any(
            any(tok in h for tok in ("голова", "титул", "дім", "лорд", "лідер"))
            for h in headers
        )
        if not has_noble_col or "місто" in headers:
            continue
        for row in rows:
            head_val = next((row[h] for h in headers if any(t in h for t in ("голова", "титул", "лідер", "лорд"))), "")
            house_val = next((row[h] for h in headers if "дім" in h or "родин" in h), "")
            res_val = next((row[h] for h in headers if any(t in h for t in ("резиденц", "регіон", "володін"))), "")
            pos_val = next((row[h] for h in headers if any(t in h for t in ("позиц", "характер", "сфера", "вплив"))), "")
            head_clean, _ = _strip_parens_eng(head_val)
            if not head_clean:
                continue
            m_t = re.match(rf"^({_TITLE_NPC_ROLES})\s+(.+)$", head_clean)
            role = m_t.group(1) if m_t else (house_val or "Аристократ")
            name = m_t.group(2) if m_t else head_clean
            if not ruler_found and re.match(r"^(?:Король|Королева|Імператор|Імператриця|Князь)\b", head_clean, re.IGNORECASE):
                ruler_found = name
            res_clean, _ = _strip_parens_eng(res_val)
            m_city = re.search(r"(?:Місто|Фортеця|Столиця)\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]+)", res_clean)
            if m_city:
                burgs.append(dict(uk=m_city.group(1), state=state_uk, source=source))
            m_prov = re.search(r"(?:Землі|Регіон|Провінція|Півострів)\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]+)", res_clean)
            if m_prov:
                provs.append(dict(uk=m_prov.group(1), state=state_uk, governor_name=name, source=source))
            npcs.append(dict(
                name=name[:64],
                role=role[:64],
                faction=(house_val or state_uk or "Шляхта")[:80],
                traits=[x for x in (house_val, res_clean[:40]) if x],
                hook=(pos_val or res_clean or "Голова аристократичного дому")[:180],
                location=(state_uk or res_clean or "Світ")[:80],
                state_uk=(state_uk or "")[:80],
                source=source,
            ))
    return ruler_found, npcs, burgs, provs


def _extract_prose_entities(raw, default_state="", existing_states=None, existing_burgs=None, source="note.md"):
    """Extract explicit state and city mentions from unstructured text via trigger words."""
    st_out, bg_out = [], []
    seen_s = {s.lower() for s in (existing_states or ())}
    seen_b = {b.lower() for b in (existing_burgs or ())}
    state_rx = re.compile(
        r"\b(Велике\s+герцогство|Королівство|Імперія|Князівство|Герцогство|Республіка|Теократія)\s+"
        r"([А-ЯІЇЄҐ][а-яіїєґ'’-]{2,22})"
    )
    city_rx = re.compile(
        r"\b(?:місто|порт|фортеця|столиця|твердиня)\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]{2,22})"
    )
    for ln in str(raw or "").splitlines():
        if _is_scratchpad_noise_line(ln):
            continue
        clean = _strip_obsidian_markup(ln)
        for m in state_rx.finditer(clean):
            form = m.group(1).strip()
            root = m.group(2).strip(" .,:;")
            if root.lower() in _NAME_STOP_WORDS or len(root) < 3:
                continue
            full = f"{form} {root}"
            if full.lower() not in seen_s and root.lower() not in seen_s:
                seen_s.add(full.lower())
                seen_s.add(root.lower())
                st_out.append(dict(uk=full, gov_text=form, source=source))
        for m in city_rx.finditer(clean):
            cname = m.group(1).strip(" .,:;")
            if cname.lower() in _NAME_STOP_WORDS or cname.lower() in seen_b or cname.lower() in seen_s:
                continue
            seen_b.add(cname.lower())
            b_rec = dict(uk=cname, source=source)
            if default_state:
                b_rec["state"] = default_state
            if "порт " in m.group(0).lower():
                b_rec["port"] = True
            bg_out.append(b_rec)
    return st_out, bg_out


def parse_obsidian_markdown(text, filename="note.md", sim=None):
    """Parse any (even unstructured) Obsidian note (.md) into a structured data bundle."""
    raw = str(text or "").replace("\r\n", "\n")
    out = dict(
        world_meta={}, states=[], burgs=[], provinces=[],
        markers=[], goods=[], npcs=[], quests=[], summary={},
    )
    if not raw.strip():
        return out

    path_ctx = _infer_context_from_path(filename)
    source_label = path_ctx["source"]

    # Перевіряємо, чи це багатосекційна нотатка з кількома державами (### 1. «Королівство» Нулфод ...)
    sub_matches = list(re.finditer(r"(?m)^###\s+(?:\d+\.\s*)?(.+)$", raw))
    if len(sub_matches) >= 2:
        sub_state_docs = []
        for idx, m in enumerate(sub_matches):
            sub_title = _strip_obsidian_markup(m.group(1))
            start = m.end()
            end = sub_matches[idx + 1].start() if idx + 1 < len(sub_matches) else len(raw)
            body = raw[start:end].strip()
            sub_low = (sub_title + " " + body[:240]).lower()
            is_sub_state = (
                any(w in sub_low for w in _STATE_HINT_WORDS)
                and any(k in sub_low for k in ("столиц", "центральне місто", "населення", "тайли"))
            )
            if is_sub_state:
                clean_title = re.sub(r'[«»"\']', "", sub_title).strip()
                clean_title = re.sub(r"\s*\([^)]+\)\s*$", "", clean_title).strip()
                sub_doc = parse_obsidian_markdown(
                    f"# {clean_title}\n{body}",
                    filename=f"{source_label}#{clean_title}",
                    sim=sim,
                )
                sub_state_docs.append(sub_doc)
        if len(sub_state_docs) >= 2:
            merged_sub = _merge_parsed_obsidian(sub_state_docs)
            for s in merged_sub["states"]:
                if path_ctx["continent"] and not s.get("continent"):
                    s["continent"] = path_ctx["continent"]
                s["source"] = source_label
            for bucket in ("burgs", "provinces", "npcs", "quests", "markers", "goods"):
                for it in merged_sub[bucket]:
                    it["source"] = source_label
            return merged_sub

    kv = _extract_markdown_kv(raw)
    tables = _parse_markdown_tables(raw)
    h1_m = re.search(r"(?m)^#\s+(.+)$|^###\s+(.+)$", raw)
    if h1_m:
        title_raw = (h1_m.group(1) or h1_m.group(2) or "").strip()
    elif path_ctx["is_generic_stem"] and path_ctx["folder_state"]:
        title_raw = path_ctx["folder_state"]
    else:
        title_raw = path_ctx["stem"]

    # Якщо заголовок у родовому відмінку («Аристократія та Лорди Королівства Тілбрід») -> називний («Королівство Тілбрід»)
    m_arist = re.search(
        r"\b(Королівства|Імперії|Князівства|Герцогства|Республіки|Теократії)\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]+)",
        title_raw,
        re.IGNORECASE,
    )
    if m_arist:
        nom_map = {
            "королівства": "Королівство",
            "імперії": "Імперія",
            "князівства": "Князівство",
            "герцогства": "Герцогство",
            "республіки": "Республіка",
            "теократії": "Теократія",
        }
        form_word = nom_map.get(m_arist.group(1).lower(), m_arist.group(1))
        title_raw = f"{form_word} {m_arist.group(2)}"

    title_uk, title_eng = _strip_parens_eng(title_raw)
    title_low = title_uk.lower()

    # Метадані світу (рік, ера, назва світу)
    yr_m = re.search(r"\b(\d{3,4})\s*рік\b", raw, re.IGNORECASE)
    if yr_m:
        out["world_meta"]["year"] = int(yr_m.group(1))
    era_m = re.search(r"\b(Ера\s+[А-Яа-яІіЇїЄєҐґ'-]+)", raw)
    if era_m:
        out["world_meta"]["era"] = era_m.group(1).strip()
    if kv.get("світ"):
        out["world_meta"]["world_name"] = kv["світ"]
    elif raw.lstrip().startswith("Ферія\n"):
        out["world_meta"]["world_name"] = "Ферія"

    cap_key_val = (
        kv.get("столиця") or kv.get("центральне місто")
        or kv.get("центральне місто-вузол") or kv.get("центр") or ""
    )
    gov_key_val = kv.get("форма правління") or kv.get("устрій") or kv.get("тип правління") or ""

    has_arist_table = any(
        any("голова" in h or "титул" in h or "дім" in h for h in hdrs) and "місто" not in hdrs
        for hdrs, _ in tables
    )
    has_state_fields = bool(
        kv.get("state_id") or cap_key_val or gov_key_val
        or kv.get("головні міста") or kv.get("головні провінції та міста")
        or kv.get("найбільші аристократичні сім'ї")
        or any(title_low.startswith(p) or p in title_low for p in _STATE_HINT_WORDS)
        or (path_ctx["is_generic_stem"] and path_ctx["folder_state"] and not path_ctx["is_cap_file"])
        or has_arist_table
    )
    has_city_fields = bool(
        (not has_state_fields or path_ctx["is_cap_file"]) and (
            path_ctx["is_cap_file"]
            or kv.get("належність") or kv.get("держава") or kv.get("координати карти")
            or kv.get("герб міста") or kv.get("військовий гарнізон")
            or re.search(r"(?im)^##+[^\n]*(?:Райони|Міста|Ярус)", raw)
            or (path_ctx["folder_state"] and path_ctx["folder_state"].lower() != title_low and not path_ctx["is_generic_stem"])
        )
    )

    lore_snippet = _extract_lore_text(raw)
    raw_goods, craft_goods = _detect_goods_in_text(raw)
    coords_x, coords_y = _parse_xy_coords(kv.get("координати карти") or raw)

    # 1) Парсинг паспорта / нотатки Держави
    if has_state_fields and title_uk and not path_ctx["is_cap_file"]:
        gov_val = gov_key_val
        if not gov_val:
            for p in _STATE_HINT_WORDS:
                if title_low.startswith(p):
                    gov_val = title_uk.split()[0]
                    break
        cap_name, _ = _strip_parens_eng(cap_key_val)
        cap_name = re.sub(r",.*$", "", cap_name).strip()
        ruler_name = kv.get("правитель") or kv.get("імператор") or kv.get("король") or ""
        if not ruler_name:
            lead_m = re.search(r"(?im)\*\*Лідер:\*\*\s*([^\n]+)", raw)
            if lead_m:
                ruler_name, _ = _strip_parens_eng(lead_m.group(1).split(",")[0])
        pop_k = _parse_pop_k(kv.get("населення") or "")
        st_rec = dict(uk=kv.get("назва_укр") or title_uk, source=source_label)
        if title_eng:
            st_rec["name"] = title_eng
        if gov_val:
            st_rec["gov_text"] = gov_val
        if path_ctx["continent"]:
            st_rec["continent"] = path_ctx["continent"]
        if cap_name and cap_name != "—":
            st_rec["capital_name"] = cap_name
        if ruler_name and ruler_name != "—":
            st_rec["ruler_name"] = _strip_parens_eng(ruler_name)[0]
        if kv.get("валюта") and kv["валюта"] != "—":
            st_rec["coins"] = kv["валюта"]
        if kv.get("культура"):
            st_rec["culture_name"] = _strip_parens_eng(kv["культура"])[0]
        if kv.get("релігія"):
            st_rec["religion_name"] = _strip_parens_eng(kv["релігія"])[0]
        if kv.get("казна") or kv.get("скарбниця"):
            tr_m = re.search(r"\d+(?:\.\d+)?", str(kv.get("казна") or kv.get("скарбниця")))
            if tr_m:
                st_rec["treasury"] = float(tr_m.group(0))
        if pop_k is not None:
            st_rec["pop_k"] = pop_k
        if lore_snippet:
            st_rec["lore"] = lore_snippet
        out["states"].append(st_rec)

        # Провінції та міста зі списків держави
        prov_src = ""
        for k_p, v_p in kv.items():
            if k_p.startswith("провінц"):
                prov_src = v_p
                break
        for p_name in _split_list_items(prov_src):
            out["provinces"].append(dict(uk=p_name, state=st_rec["uk"], source=source_label))

        cities_src = kv.get("головні міста") or kv.get("головні провінції та міста") or ""
        city_names = _split_list_items(cities_src)
        if cap_name and cap_name != "—" and cap_name not in city_names:
            city_names.insert(0, cap_name)
        for c_name in city_names:
            out["burgs"].append(dict(
                uk=c_name,
                state=st_rec["uk"],
                capital=(bool(cap_name) and c_name.lower() == cap_name.lower()),
                port=("порт" in raw.lower() and c_name.lower() in raw.lower()),
                source=source_label,
            ))

        # Таблиці міст, провінцій та аристократів всередині нотатки держави
        seen_burgs = {b["uk"].lower(): b for b in out["burgs"]}
        seen_provs = {p["uk"].lower(): p for p in out["provinces"]}
        for headers, rows in tables:
            if "місто" in headers:
                for row in rows:
                    c_uk, _ = _strip_parens_eng(row.get("місто") or "")
                    if not c_uk:
                        continue
                    b_rec = seen_burgs.get(c_uk.lower())
                    if b_rec is None:
                        b_rec = dict(uk=c_uk, state=st_rec["uk"], source=source_label)
                        out["burgs"].append(b_rec)
                        seen_burgs[c_uk.lower()] = b_rec
                    b_pop = _parse_pop_k(row.get("населення") or "")
                    if b_pop is not None:
                        b_rec["pop"] = b_pop
                    feats = (row.get("особливості") or "").lower()
                    if "столиц" in feats:
                        b_rec["capital"] = True
                    if "порт" in feats:
                        b_rec["port"] = True
                    if "мур" in feats:
                        b_rec["walls"] = True
            elif "провінція" in headers:
                for row in rows:
                    p_uk, _ = _strip_parens_eng(row.get("провінція") or "")
                    if not p_uk:
                        continue
                    pr_rec = seen_provs.get(p_uk.lower())
                    if pr_rec is None:
                        pr_rec = dict(uk=p_uk, state=st_rec["uk"], source=source_label)
                        out["provinces"].append(pr_rec)
                        seen_provs[p_uk.lower()] = pr_rec
                    if row.get("намісник") and row["намісник"] != "—":
                        pr_rec["governor_name"] = row["намісник"]
                    if row.get("спеціалізація") and row["спеціалізація"] != "—":
                        pr_rec["specialty"] = row["спеціалізація"]
                    if row.get("лояльність"):
                        lm = re.search(r"\d+", row["лояльність"])
                        if lm:
                            pr_rec["loyalty"] = int(lm.group(0))

        # Таблиця аристократії («Дім | Голова роду та титул | Резиденція / Регіон»)
        ar_ruler, ar_npcs, ar_burgs, ar_provs = _parse_aristocrat_tables(tables, st_rec["uk"], source=source_label)
        if ar_ruler and not st_rec.get("ruler_name"):
            st_rec["ruler_name"] = ar_ruler
        out["npcs"].extend(ar_npcs)
        for ab in ar_burgs:
            if ab["uk"].lower() not in seen_burgs:
                seen_burgs[ab["uk"].lower()] = ab
                out["burgs"].append(ab)
        for ap in ar_provs:
            if ap["uk"].lower() not in seen_provs:
                seen_provs[ap["uk"].lower()] = ap
                out["provinces"].append(ap)

    # Нумеровані списки держав/автономій: '1. **Кре (Grand Duchy of Cre):** Центр Бландфорд (*Blandford*), населення ~58,500'
    for ln in raw.splitlines():
        m_num = re.match(r"^\s*\d+\.\s+\*\*([^*]+)\*\*\s*(?:[:—–-]\s*(.+))?$", ln)
        if not m_num:
            continue
        head_clean, head_eng = _strip_parens_eng(m_num.group(1).rstrip(":"))
        tail = _strip_obsidian_markup(m_num.group(2) or "")
        if not (re.search(r"(?:Duchy|Kingdom|Empire|Republic|Diocese|Місто|Королівство)", m_num.group(1), re.IGNORECASE)
                or re.search(r"\b(?:Центр|Столиця)\s+[А-ЯІЇЄҐ]", tail)):
            continue
        st_item = dict(uk=head_clean, source=source_label)
        if head_eng:
            st_item["name"] = head_eng
        if path_ctx["continent"]:
            st_item["continent"] = path_ctx["continent"]
        npop = _parse_pop_k(tail)
        if npop is not None:
            st_item["pop_k"] = npop
        m_cen = re.search(r"(?:Центр|Столиця)\s+([А-ЯІЇЄҐ][а-яіїєґ'’-]+)", tail)
        if m_cen:
            st_item["capital_name"] = m_cen.group(1)
            out["burgs"].append(dict(
                uk=m_cen.group(1),
                state=head_clean,
                capital=True,
                port=("порт" in raw.lower()),
                pop=npop or 10.0,
                source=source_label,
            ))
        out["states"].append(st_item)

    # 2) Парсинг нотатки окремого Міста / Фортеці
    state_ctx = ""
    if has_city_fields and title_uk:
        owner_raw = kv.get("належність") or kv.get("держава") or path_ctx["folder_state"] or ""
        owner_clean, _ = _strip_parens_eng(owner_raw.split("(")[0].strip())
        state_ctx = owner_clean
        b_pop = _parse_pop_k(kv.get("населення") or "") or 8.0
        low_raw = raw.lower()
        b_rec = dict(
            uk=title_uk,
            name=title_eng or title_uk,
            state=owner_clean,
            pop=b_pop,
            capital=bool(path_ctx["is_cap_file"] or "столиця держави" in low_raw),
            port=bool(re.search(r"\b(?:порт|пристань|гавань)\b", low_raw) and "безпечної гавані" not in low_raw),
            walls=bool(re.search(r"цитадел|фортец|бастіон|мури|брама|гарнізон", low_raw)),
            create_market=True,
            source=source_label,
        )
        if coords_x is not None and coords_y is not None:
            b_rec["x"] = coords_x
            b_rec["y"] = coords_y
        if raw_goods:
            b_rec["raw"] = raw_goods
        if craft_goods:
            b_rec["crafts"] = craft_goods
        if lore_snippet:
            b_rec["lore"] = lore_snippet
        out["burgs"].append(b_rec)
        if owner_clean and not any(s.get("uk", "").lower() == owner_clean.lower() for s in out["states"]):
            out["states"].append(dict(uk=owner_clean, source=source_label))
        for mk in _extract_obsidian_markers(raw, coords_x, coords_y, context_name=title_uk):
            mk["source"] = source_label
            out["markers"].append(mk)
    elif has_state_fields:
        state_ctx = out["states"][0]["uk"] if out["states"] else title_uk
    elif path_ctx["folder_state"]:
        state_ctx = path_ctx["folder_state"]

    # 2б) Згадки держав та міст у неструктурованій прозі (тригерні слова)
    prose_states, prose_burgs = _extract_prose_entities(
        raw,
        default_state=state_ctx or (out["states"][0]["uk"] if out["states"] else ""),
        existing_states=[s.get("uk") for s in out["states"]],
        existing_burgs=[b.get("uk") for b in out["burgs"]],
        source=source_label,
    )
    out["states"].extend(prose_states)
    out["burgs"].extend(prose_burgs)

    # 3) Таблиці кастомних товарів
    for headers, rows in tables:
        if "товар" in headers and ("база" in headers or "ціна" in headers):
            for row in rows:
                g_name, _ = _strip_parens_eng(row.get("товар") or "")
                p_m = re.search(r"\d+(?:\.\d+)?", row.get("база") or row.get("ціна") or "")
                if g_name and p_m and len(g_name) >= 2:
                    existing_uk = {str(v).lower() for v in (getattr(LD, "GOODS_UK", {}) or {}).values()}
                    if g_name.lower() not in existing_uk:
                        out["goods"].append(dict(name=g_name[:48], kind="raw", value=float(p_m.group(0)), source=source_label))

    # 4) NPC (структуровані + титуловані з вільного тексту) та квестові зачіпки
    seen_npc_names = {str(n.get("name") or "").lower() for n in out["npcs"]}
    for npc_list in (
        _extract_obsidian_npcs(raw, default_state=state_ctx or title_uk),
        _extract_titled_npcs(raw, default_state=state_ctx or title_uk, source=source_label),
    ):
        for n in npc_list:
            nk = str(n.get("name") or "").lower()
            if nk and nk not in seen_npc_names:
                seen_npc_names.add(nk)
                n.setdefault("source", source_label)
                out["npcs"].append(n)
    for q in _extract_obsidian_quests(raw, default_loc=title_uk, default_state=state_ctx or title_uk):
        q["source"] = source_label
        out["quests"].append(q)

    out["summary"] = {
        k: len(out[k]) for k in ("states", "burgs", "provinces", "markers", "goods", "npcs", "quests")
    }
    return out


def _merge_parsed_obsidian(docs):
    """Merge parsed results from multiple Obsidian notes without duplicates."""
    merged = dict(
        world_meta={}, states=[], burgs=[], provinces=[],
        markers=[], goods=[], npcs=[], quests=[], summary={},
    )
    st_idx, bg_idx, pr_idx = {}, {}, {}
    mk_seen, gd_seen, npc_seen, q_seen = set(), set(), set(), set()

    def _merge_dict(dst, src):
        for k, v in src.items():
            if v not in (None, "", [], {}):
                if k not in dst or dst[k] in (None, "", [], {}):
                    dst[k] = v
                elif k == "lore" and len(str(v)) > len(str(dst[k])):
                    dst[k] = v

    for doc in docs:
        if not isinstance(doc, dict):
            continue
        for k, v in (doc.get("world_meta") or {}).items():
            if v and k not in merged["world_meta"]:
                merged["world_meta"][k] = v
        for s in doc.get("states") or []:
            key = str(s.get("uk") or s.get("name") or "").strip().lower()
            if not key:
                continue
            if key in st_idx:
                _merge_dict(st_idx[key], s)
            else:
                cp = dict(s)
                st_idx[key] = cp
                merged["states"].append(cp)
        for b in doc.get("burgs") or []:
            key = str(b.get("uk") or b.get("name") or "").strip().lower()
            if not key:
                continue
            if key in bg_idx:
                _merge_dict(bg_idx[key], b)
            else:
                cp = dict(b)
                bg_idx[key] = cp
                merged["burgs"].append(cp)
        for pr in doc.get("provinces") or []:
            key = str(pr.get("uk") or pr.get("name") or "").strip().lower()
            if not key:
                continue
            if key in pr_idx:
                _merge_dict(pr_idx[key], pr)
            else:
                cp = dict(pr)
                pr_idx[key] = cp
                merged["provinces"].append(cp)
        for mk in doc.get("markers") or []:
            key = str(mk.get("name") or "").strip().lower()
            if key and key not in mk_seen:
                mk_seen.add(key)
                merged["markers"].append(dict(mk))
        for gd in doc.get("goods") or []:
            key = str(gd.get("name") or "").strip().lower()
            if key and key not in gd_seen:
                gd_seen.add(key)
                merged["goods"].append(dict(gd))
        for npc in doc.get("npcs") or []:
            key = str(npc.get("name") or "").strip().lower()
            if key and key not in npc_seen:
                npc_seen.add(key)
                merged["npcs"].append(dict(npc))
        for q in doc.get("quests") or []:
            key = str(q.get("title") or "").strip().lower()
            if key and key not in q_seen:
                q_seen.add(key)
                merged["quests"].append(dict(q))

    merged["summary"] = {
        k: len(merged[k]) for k in ("states", "burgs", "provinces", "markers", "goods", "npcs", "quests")
    }
    return merged


def scan_obsidian_vault(vault_path=None, sim=None, max_files=150):
    """Scan an Obsidian vault (.md files) and gather structured world data."""
    vault = str(vault_path or "").strip()
    if not vault:
        vault = DEFAULT_USER_VAULT if os.path.isdir(DEFAULT_USER_VAULT) else DEFAULT_VAULT
    if not os.path.isdir(vault):
        raise ValueError(f"Obsidian vault folder not found: {vault}")

    docs = []
    scanned = 0
    skip_dirs = {".obsidian", ".trash", "Foundry_Imports", "node_modules", ".git"}
    for root, dirs, files in os.walk(vault):
        dirs[:] = [d for d in sorted(dirs) if d not in skip_dirs and not d.startswith(".")]
        for fn in sorted(files):
            if not fn.lower().endswith(".md"):
                continue
            fpath = os.path.join(root, fn)
            if not _within(vault, fpath):
                continue
            try:
                if os.path.getsize(fpath) > 512 * 1024:
                    continue
                with open(fpath, encoding="utf-8") as f:
                    txt = f.read()
            except (OSError, UnicodeError):
                continue
            rel_path = os.path.relpath(fpath, vault)
            docs.append(parse_obsidian_markdown(txt, filename=rel_path, sim=sim))
            scanned += 1
            if scanned >= max_files:
                break
        if scanned >= max_files:
            break

    res = _merge_parsed_obsidian(docs)
    res["vault"] = os.path.abspath(vault)
    res["files_scanned"] = scanned
    return res


def _match_existing_state_id(sim, state_name):
    """Find an existing state by full name or root without government prefix."""
    q = str(state_name or "").strip().lower()
    if not q:
        return None
    q_stem = _STATE_PREFIX_RE.sub("", q).strip()
    for sid, st in sim.states.items():
        cand_uk = str(st.get("uk") or "").strip().lower()
        cand_nm = str(st.get("name") or "").strip().lower()
        if q in (cand_uk, cand_nm):
            return sid
        if q_stem and q_stem == _STATE_PREFIX_RE.sub("", cand_uk).strip():
            return sid
    return None


def apply_obsidian_import(sim, parsed, geo_path=None, overrides_path=None, include=None):
    """Apply extracted Obsidian data into the live world and simulation journal."""
    from . import map_builder as MB

    if not isinstance(parsed, dict):
        raise ValueError("Expected parsed Obsidian data dict")
    inc = set(include) if isinstance(include, (list, tuple, set)) else {
        "meta", "goods", "states", "burgs", "provinces", "markers", "npcs", "quests"
    }

    payload = {}
    if "meta" in inc and isinstance(parsed.get("world_meta"), dict):
        wm = parsed["world_meta"]
        meta_out = {k: wm[k] for k in ("world_name", "era") if wm.get(k)}
        if meta_out:
            payload["meta"] = meta_out
        if wm.get("year"):
            try:
                sim.w.setdefault("date", {})["year"] = int(wm["year"])
            except (TypeError, ValueError):
                pass

    if "goods" in inc and parsed.get("goods"):
        payload["goods"] = list(parsed["goods"])

    # Fuzzy-match state names against existing sim.states
    alias_to_real = {}
    states_payload = []
    if "states" in inc:
        for s in parsed.get("states") or []:
            if not isinstance(s, dict):
                continue
            sc = dict(s)
            matched_sid = _match_existing_state_id(sim, sc.get("uk") or sc.get("name"))
            if matched_sid is not None:
                sc["id"] = matched_sid
                alias_to_real[str(sc.get("uk") or "").lower()] = sim.states[matched_sid]["uk"]
            states_payload.append(sc)
        if states_payload:
            payload["states"] = states_payload

    mw = float(sim.w.get("meta", {}).get("width") or 1652.0)
    mh = float(sim.w.get("meta", {}).get("height") or 924.0)

    if "burgs" in inc and parsed.get("burgs"):
        existing_burgs_low = {str(bb.get("uk") or "").strip().lower() for bb in sim.burgs.values()}
        burgs_payload = []
        for idx, b in enumerate(parsed["burgs"]):
            if not isinstance(b, dict):
                continue
            bc = dict(b)
            st_ref = str(bc.get("state") or "").strip()
            if st_ref:
                mapped_sid = _match_existing_state_id(sim, st_ref)
                if mapped_sid is not None:
                    bc["state"] = mapped_sid
                elif st_ref.lower() in alias_to_real:
                    bc["state"] = alias_to_real[st_ref.lower()]
            b_low = str(bc.get("uk") or bc.get("name") or "").strip().lower()
            if ("x" not in bc or "y" not in bc) and b_low not in existing_burgs_low:
                # Place points around the state capital only for new cities lacking coordinates
                sid_hint = bc.get("state") if isinstance(bc.get("state"), int) else _match_existing_state_id(sim, st_ref)
                cap_b = sim.burgs.get(sim.states.get(sid_hint, {}).get("capital")) if sid_hint in sim.states else None
                cx = float(cap_b["x"]) if cap_b else mw * 0.5
                cy = float(cap_b["y"]) if cap_b else mh * 0.5
                ang = (idx * 2.39996)
                dist = 32.0 + (idx % 5) * 14.0
                bc["x"] = round(max(20.0, min(mw - 20.0, cx + math.cos(ang) * dist)), 1)
                bc["y"] = round(max(20.0, min(mh - 20.0, cy + math.sin(ang) * dist)), 1)
            burgs_payload.append(bc)
        if burgs_payload:
            payload["burgs"] = burgs_payload

    if "provinces" in inc and parsed.get("provinces"):
        provs_payload = []
        for pr in parsed["provinces"]:
            if not isinstance(pr, dict):
                continue
            pc = dict(pr)
            st_ref = str(pc.get("state") or "").strip()
            if st_ref:
                mapped_sid = _match_existing_state_id(sim, st_ref)
                if mapped_sid is not None:
                    pc["state"] = mapped_sid
            provs_payload.append(pc)
        if provs_payload:
            payload["provinces"] = provs_payload

    if "markers" in inc and parsed.get("markers"):
        payload["markers"] = list(parsed["markers"])

    counts = collections.Counter()
    if payload:
        res_imp = MB.import_custom_data(sim, payload, geo_path=geo_path)
        if res_imp.get("error"):
            return res_imp
        counts.update(res_imp.get("counts") or {})

    # Backfill culture, religion, ruler, and lore on states/cities
    for s in states_payload:
        sid = s.get("id") or _match_existing_state_id(sim, s.get("uk") or s.get("name"))
        if sid in sim.states:
            st = sim.states[sid]
            if s.get("culture_name"):
                st["culture_name"] = str(s["culture_name"])[:64]
            if s.get("religion_name"):
                st["religion_name"] = str(s["religion_name"])[:64]
            if s.get("lore"):
                st["lore"] = str(s["lore"])[:1200]
            if s.get("ruler_name"):
                st.setdefault("ruler", {})["name"] = str(s["ruler_name"])[:80]

    for b in parsed.get("burgs") or []:
        if not isinstance(b, dict) or not b.get("lore"):
            continue
        b_low = str(b.get("uk") or "").strip().lower()
        for bb in sim.burgs.values():
            if str(bb.get("uk") or "").strip().lower() == b_low:
                bb["lore"] = str(b["lore"])[:1200]
                break

    if "npcs" in inc and parsed.get("npcs"):
        store_npcs = sim.w.setdefault("custom_npcs", [])
        if not isinstance(store_npcs, list):
            store_npcs = []
            sim.w["custom_npcs"] = store_npcs
        by_nm = {str(n.get("name") or "").strip().lower(): n for n in store_npcs if isinstance(n, dict)}
        for npc in parsed["npcs"]:
            if not isinstance(npc, dict) or not npc.get("name"):
                continue
            key = str(npc["name"]).strip().lower()
            if key in by_nm:
                by_nm[key].update(npc)
            else:
                cp = dict(npc)
                store_npcs.append(cp)
                by_nm[key] = cp
                counts["npcs"] += 1

    if "quests" in inc and parsed.get("quests"):
        store_q = sim.w.setdefault("custom_quests", [])
        if not isinstance(store_q, list):
            store_q = []
            sim.w["custom_quests"] = store_q
        by_title = {str(q.get("title") or "").strip().lower(): q for q in store_q if isinstance(q, dict)}
        for q in parsed["quests"]:
            if not isinstance(q, dict) or not q.get("title"):
                continue
            key = str(q["title"]).strip().lower()
            if key in by_title:
                by_title[key].update(q)
            else:
                cp = dict(q)
                store_q.append(cp)
                by_title[key] = cp
                counts["quests"] += 1

    total = sum(counts.values())
    sim.log("gm", f"Imported data from Obsidian notes (items: {total}).", sev=2)
    return dict(
        ok=True,
        counts=dict(counts),
        message=f"Imported from Obsidian: {total} items.",
    )
