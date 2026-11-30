# -*- coding: utf-8 -*-
"""Текстові звіти та генерація нотаток Obsidian."""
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

# Обмеження для Journal-імпорту: звіт не має читати нескінченний файл.
MAX_JOURNAL_LINES = 50_000
_UNSAFE_NAME_RE = re.compile(r'[\\/:*?"<>|#^\[\]]')


def fmt_n(x):
    x = float(x)
    if abs(x) >= 1e6:
        return f"{x/1e6:.2f} млн"
    if abs(x) >= 1e3:
        return f"{x/1e3:.1f} тис."
    return f"{x:.0f}"


def safe(name):
    """Ім'я файлу зі світових даних: без шляхів, '.'/'..' та порожніх значень."""
    s = _UNSAFE_NAME_RE.sub("", str(name if name is not None else "")).strip()
    if not s or s in (".", "..") or not s.strip(". "):
        return ""
    return s


def file_name(name, fallback="Без назви"):
    return (safe(name) or fallback) + ".md"


def _num(value, default=0.0):
    try:
        f = float(value)
        return f if math.isfinite(f) else default
    except (TypeError, ValueError, OverflowError):
        return default


def md_escape(value):
    """Спільне екранування рядків світу для Markdown і YAML."""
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
        raise ValueError(f"Шлях {path!r} виходить за межі сховища {vault!r}")
    if used is not None:
        key = os.path.normcase(target)
        if key in used:
            base, ext = os.path.splitext(target)
            i = 2
            while os.path.normcase(f"{base}-{i}{ext}") in used:
                i += 1
            target = f"{base}-{i}{ext}"
            print(f"Попередження: дублікат назви {path!r} → {os.path.basename(target)}")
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
    lines = [f"Дата: {E.date_str(w)}   Війн: {len(w['wars'])}   Подій у журналі: {len(w['journal'])}"]
    tot_pop = sum(st.get("pop", 0) for st in sim.states.values())
    tot_gdp = sum(st.get("gdp", 0) for st in sim.states.values())
    lines.append(f"Населення світу: {fmt_n(tot_pop)}   ВВП/міс: {fmt_n(tot_gdp)} од.   Індекс цін їжі: {sim.price_index('food'):.2f}")
    top = sorted(sim.states.items(), key=lambda kv: -kv[1].get("gdp", 0))[:12]
    lines.append("\nТоп держав за ВВП:")
    lines.append(f"{'Держава':<32} {'Насел.':>10} {'ВВП':>10} {'Казна':>10} {'Стаб':>5} {'Сила':>11}")
    for sid, st in top:
        s = state_summary(sim, sid)
        lines.append(f"{st['uk'][:31]:<32} {fmt_n(s['pop']):>10} {fmt_n(s['gdp']):>10} {fmt_n(s['treasury']):>10} {s['stab']:>5.0f} {fmt_n(s['power']):>11}")
    if w["wars"]:
        lines.append("\nВійни:")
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
    return (f"{md_escape(wr.get('name', '—'))}: [{a}] ↔ [{d}] з {since}, рахунок {score:+.0f} "
            f"(+ на користь агресора), захоплено міст: {len(wr.get('captured') or [])}")


def wars_text(sim):
    w = sim.w
    if not w["wars"]:
        return "Активних війн немає."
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
             f"Правитель: {r['name']}" + (f", {r['age']} р." if r["age"] else "") + f"; риси: {', '.join(LD.RULER_TRAITS[t]['label'] for t in r['traits'])}",
             f"Культура: {st['culture_name']}; релігія: {st['religion_name']}; валюта: {st['coins']}",
             f"Населення {fmt_n(s['pop'])}; міст {len(sim.state_burgs.get(sid, []))}; столиця {sim.bname(st['capital'])}",
             f"ВВП/міс {fmt_n(s['gdp'])}; казна {fmt_n(s['treasury'])} (борг {fmt_n(s['debt'])}); дохід {fmt_n(s['rev'])}, витрати {fmt_n(s['exp'])}",
             f"Стабільність {s['stab']:.0f}; легітимність {st['legitimacy']:.0f}; виснаження війною {st['war_exhaustion']:.0f}; задоволення їжею {st['food_sat']*100:.0f}%",
             f"Армія: {', '.join(f'{u} {n}' for u, n in st['army'].items())} (сила {fmt_n(s['power'])}, готовність {st['readiness']:.2f})"]
    low, high = top_relations(sim, sid, 4)
    lines.append("Найгірші відносини: " + ", ".join(f"{sim.sname(o)} ({sc:+.0f})" for sc, o in low))
    lines.append("Найкращі відносини: " + ", ".join(f"{sim.sname(o)} ({sc:+.0f})" for sc, o in high))
    ws = PO.in_war(sim, sid)
    if ws:
        lines.append("Війни: " + "; ".join(wr["name"] for wr in ws))
    return "\n".join(lines)


def city_text(sim, bid):
    b = sim.burgs[bid]
    m = sim.markets[b["market"]]
    sid = b["state"]
    lines = [f"{b['uk']} ({b['name']}) — {sim.sname(sid)}; ринок {m['uk']}",
             f"Населення: міське {fmt_n(b['pop'])}, сільське {fmt_n(b['rural'])}; {'порт, ' if b['port'] else ''}{'мури, ' if b['walls'] else ''}{'храм' if b['temple'] else ''}",
             "Задоволення потреб: " + ", ".join(f"{LD.CATEGORY_UK[c]} {v*100:.0f}%" for c, v in b.get("sat", {}).items()),
             "Ціни ринку (відхилення від бази):"]
    rows = []
    for g, p in m["price"].items():
        base = max(float(sim.goods[g]["value"]), 1e-9)
        rows.append((p / base, g, p))
    rows.sort()
    for r, g, p in rows[:6] + rows[-6:]:
        lines.append(f"  {LD.good_uk(g, sim.goods):<18}{p:7.2f} од. ({LD.fmt_coins(p)}) {r*100:5.0f}% бази, запас {m['stock'].get(g,0):9.1f}")
    retail = DT.city_retail_prices(sim, bid)
    lines.append("Роздрібні D&D-ціни (витяг):")
    for it in retail["items"][:8]:
        lines.append(f"  {it['name']:<32} {it['coins']} ({it['pct']}% бази, {it['status']})")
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
    geo_line = f"Географія: {reg.get('band', '—')}" + (f", біом {reg['biome']}" if reg.get("biome") is not None else "")
    if reg.get("coast"):
        geo_line += ", узбережжя"
    if reg.get("river"):
        geo_line += ", річка"
    if center_geo.get("lat") is not None:
        geo_line += f"; широта {center_geo['lat']}°"
    pop_tot = sum(b["pop"] + b["rural"] for b in p_burgs)
    status = f"Окупована ({sim.sname(occ)})" if occ else (f"В облозі ({pr.get('siege', 0):.0f}%)" if pr.get("siege", 0) > 0 else ("Корінна земля" if core == sid else f"Анексована (корінна: {sim.sname(core)})"))
    lines = [
        f"{pr['uk']} ({pr['name']}) — {sim.sname(sid)} [{status}]",
        f"Адмін. центр: {sim.bname(pr.get('burg'))}; населення провінції: {fmt_n(pop_tot)} ({len(p_burgs)} міст)",
        f"Намісник: {gov.get('name', '—')}" + (f", {gov['age']} р." if gov.get("age") else "") + f"; риси: {traits}; лояльність: {gov.get('loyalty', 70):.0f}%",
        f"Герб: {pr.get('blazon', '—')}",
        f"Економічний профіль: {pr.get('specialty', '—')}",
        geo_line,
        f"Регіональні товари: {reg_specialties or '—'}",
        f"Лор: {pr.get('lore', '—')}",
        "Міста провінції: " + ", ".join(f"{b['uk']} ({fmt_n(b['pop'] + b['rural'])})" for b in p_burgs[:10]),
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Obsidian
# ---------------------------------------------------------------------------
HDR = "---\ntags: [симуляція, авто]\nоновлено: \"{d}\"\n---\n> [!warning] Файл генерується автоматично (`python -m feria_sim report`). Ручні правки буде перезаписано.\n\n"


def _w(path, text, vault=None, used=None):
    """Атомарний запис із перевіркою, що файл лишається всередині vault."""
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
            vault = os.path.join(DEFAULT_VAULT, safe(sim.w.get("meta", {}).get("world_name", "Світ")))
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
    print(f"Нотатки Obsidian оновлено: {n} файлів → {vault}")


def write_dashboard(sim, vault, hdr, used=None):
    w = sim.w
    tot_pop = sum(st.get("pop", 0) for st in sim.states.values())
    tot_gdp = sum(st.get("gdp", 0) for st in sim.states.values())
    L = [hdr, f"# Дашборд симуляції Ферії\n\n**Дата:** {md_escape(E.date_str(w))}  \n**Населення світу:** {fmt_n(tot_pop)}  \n"
         f"**ВВП за місяць:** {fmt_n(tot_gdp)} од. (1 од. = {md_escape(LD.fmt_coins(1))})  \n**Індекс цін на їжу:** {sim.price_index('food'):.2f} (1.00 = база)  \n"
         f"**Активних війн:** {len(w.get('wars') or [])}  \n\nНавігація: [[Наступна сесія]] · [[Війни]] · [[Товари]] · [[Квести]] · [[Маршрути та небезпека]] · [[Персонажі та фракції]] · [[Гільдії та найманці]] · [[Похід на Кірос]] · [[Правила симуляції]]\n"]
    L.append("\n## Держави (за ВВП)\n\n| Держава | Континент | Населення | ВВП/міс | Казна | Стабільність | Армія (сила) | Годування |\n|---|---|---:|---:|---:|---:|---:|---:|")
    for sid, st in sorted(sim.states.items(), key=lambda kv: -_num(kv[1].get("gdp"), 0.0)):
        s = state_summary(sim, sid)
        uk = md_escape(st.get("uk", "—"))
        slink = safe(st.get("uk")) or "Без назви"
        L.append(f"| [[Держави/{slink}\\|{uk}]] | {md_escape(st.get('continent'))} | {fmt_n(s['pop'])} | "
                 f"{fmt_n(s['gdp'])} | {fmt_n(s['treasury'])} | {s['stab']:.0f} | {fmt_n(s['power'])} | "
                 f"{_num(st.get('food_sat'))*100:.0f}% |")
    L.append("\n## Війни\n")
    L.append("\n".join("- " + wars_line(sim, wr) for wr in (w.get("wars") or []) if isinstance(wr, dict)) or "Мир.")
    L.append("\n## Активні події\n")
    ev = sorted((e for e in (w.get("active_events") or []) if isinstance(e, dict)),
                key=lambda e: -_num(e.get("sev"), 1.0))[:25]
    y0 = _num((w.get("meta") or {}).get("start_year", LD.START_YEAR), LD.START_YEAR)
    lines = []
    for e in ev:
        until = _num(e.get("until"), 0.0)
        lines.append(f"- **{md_escape(e.get('title'))}** ({md_escape(e.get('target'))}, ступінь {_num(e.get('sev'), 1.0):.0f}, "
                     f"до {int(until) // 12 + int(y0)} р.): {md_escape(e.get('text'))}")
    L.append("\n".join(lines) or "—")
    L.append("\n## Останні важливі події\n")
    for r in [r for r in (w.get("journal") or []) if isinstance(r, dict) and _num(r.get("sev"), 1.0) >= 2][-30:][::-1]:
        L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}")
    _w(os.path.join(vault, "Дашборд.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def _extract_gm_notes(path):
    """Зберігає ручний розділ '## Нотатки Майстра' між повторними генераціями нотатки."""
    if not os.path.isfile(path):
        return ""
    try:
        txt = open(path, encoding="utf-8").read()
    except (OSError, UnicodeError):
        return ""
    m = re.search(r'(?m)^## Нотатки Майстра\s*\n(.*)', txt, re.DOTALL)
    if not m:
        return ""
    body = m.group(1)
    nxt = re.search(r'(?m)^##\s+', body)
    if nxt:
        body = body[:nxt.start()]
    return body.strip()


def write_states(sim, vault, hdr, used=None):
    n = 0
    states_dir = os.path.join(vault, "Держави")
    for sid, st in sim.states.items():
        burgs_list = sim.state_burgs.get(sid, [])
        if not burgs_list:
            continue
        fname = file_name(st.get("uk"))
        target_path = os.path.join(states_dir, fname)
        old_gm_notes = _extract_gm_notes(target_path)
        s = state_summary(sim, sid)
        r = st.get("ruler") or {}
        fm = (f"---\ntags: [симуляція, авто, держава]\nstate_id: {int(sid)}\n"
              f"назва_укр: {yaml_scalar(st.get('uk'))}\n"
              f"оновлено: {yaml_scalar(E.date_str(sim.w))}\n"
              f"континент: {yaml_scalar(st.get('continent'))}\n"
              f"правитель: {yaml_scalar(r.get('name', '—'))}\n"
              f"династія: {yaml_scalar(r.get('dynasty', ''))}\n"
              f"валюта: {yaml_scalar(st.get('coins'))}\n"
              f"устрій: {yaml_scalar(st.get('gov_text'))}\n"
              f"населення: {int(_num(s['pop']))}\nввп_міс: {_num(s['gdp']):.1f}\nказна: {_num(s['treasury']):.1f}\n"
              f"стабільність: {_num(s['stab']):.1f}\nсила_армії: {_num(s['power']):.1f}\n"
              f"війни: {len(PO.in_war(sim, sid))}\n---\n")
        uk = md_escape(st.get("uk", "—"))
        lore = md_escape(st.get("lore"))
        L = [fm, "> [!warning] Файл генерується автоматично (секція «Нотатки Майстра» нижче зберігається).\n", f"# {uk}\n",
             f"*{md_escape(st.get('full_name'))}* · {md_escape(st.get('continent'))} · [[Світ]]\n",
             lore + "\n" if lore else ""]
        traits = ", ".join(md_escape((LD.RULER_TRAITS.get(t) or {}).get("label", t))
                           for t in (r.get("traits") or []))
        age = r.get("age")
        L.append(f"- **Правитель:** {md_escape(r.get('name', '—'))}" + (f" ({_num(age):.0f} р.)" if age else "") +
                 f" — {traits}")
        L.append(f"- **Форма правління:** {md_escape(st.get('gov_text'))}\n"
                 f"- **Культура / релігія:** {md_escape(st.get('culture_name'))} / {md_escape(st.get('religion_name'))}\n"
                 f"- **Валюта:** {md_escape(st.get('coins'))}")
        L.append(f"- **Населення:** {fmt_n(s['pop'])} · **міст:** {len(burgs_list)} · "
                 f"**столиця:** {md_escape(sim.bname(st.get('capital')))}")
        L.append(f"- **Економіка:** ВВП/міс {fmt_n(s['gdp'])} од.; казна {fmt_n(s['treasury'])} "
                 f"({md_escape(LD.fmt_coins(s['treasury']))}); борг {fmt_n(s['debt'])}")
        ib = st.get("income_breakdown") or {}
        if isinstance(ib, dict) and ib:
            L.append("- **Бюджет/міс:** " + ", ".join(f"{md_escape(k)} {_num(v):,.0f}" for k, v in ib.items()))
        L.append(f"- **Стабільність:** {_num(st.get('stability')):.0f} · легітимність {_num(st.get('legitimacy')):.0f} · "
                 f"виснаження війною {_num(st.get('war_exhaustion')):.0f} · їжа {_num(st.get('food_sat'))*100:.0f}%")
        army = st.get("army") or {}
        if not isinstance(army, dict):
            army = {}
        L.append("- **Армія:** " + ", ".join(f"{md_escape(u)} {_num(c):.0f}" for u, c in army.items()) +
                 f" (сила {fmt_n(s['power'])}, готовність {_num(st.get('readiness')):.2f})")
        mercs = st.get("mercs") or []
        if isinstance(mercs, list) and mercs:
            L.append("- **Найманці:** " + ", ".join(md_escape(m.get("name", "—")) for m in mercs if isinstance(m, dict)))
        ws = PO.in_war(sim, sid)
        L.append("\n## Війни\n" + ("\n".join("- " + wars_line(sim, wr) for wr in ws if isinstance(wr, dict)) or "Мир."))
        low, high = top_relations(sim, sid, 5)
        L.append("\n## Відносини\n\n**Найгірші:** " +
                 ", ".join(f"{md_escape(sim.sname(o))} ({_num(sc):+.0f})" for sc, o in low) +
                 "\n\n**Найкращі:** " +
                 ", ".join(f"{md_escape(sim.sname(o))} ({_num(sc):+.0f})" for sc, o in high))
        bl = sorted(burgs_list, key=lambda b: -_num(sim.burgs[b].get("pop")))[:12]
        L.append("\n## Найбільші міста\n\n| Місто | Населення | Ринок | Особливості |\n|---|---:|---|---|")
        for b in bl:
            bb = sim.burgs[b]
            mk = sim.markets.get(bb.get("market")) or {}
            mk_name = md_escape(mk.get("uk", "—"))
            L.append(f"| {md_escape(bb.get('uk'))} | {fmt_n(_num(bb.get('pop')) + _num(bb.get('rural')))} | "
                     f"[[Ринки/{safe(mk.get('uk')) or 'Без назви'}\\|{mk_name}]] | "
                     f"{'столиця ' if bb.get('capital') else ''}{'порт ' if bb.get('port') else ''}"
                     f"{'мури ' if bb.get('walls') else ''}{'храм' if bb.get('temple') else ''} |")
        pids = sim.state_provinces.get(sid, [])
        if pids:
            L.append("\n## Провінції та намісники\n\n| Провінція | Центр | Намісник | Лояльність | Спеціалізація | Статус |\n|---|---|---|---:|---|---|")
            for pid in sorted(pids, key=lambda x: -sum(_num(sim.burgs[b].get("pop")) + _num(sim.burgs[b].get("rural"))
                                                       for b in (sim.provinces.get(x) or {}).get("burgs", []) if b in sim.burgs))[:25]:
                pr = sim.provinces.get(pid) or {}
                gov = pr.get("governor") or {}
                occ = pr.get("occupied_by")
                siege = _num(pr.get("siege"))
                st_str = (f"Окупована ({md_escape(sim.sname(occ))})" if occ else
                          (f"Облога {siege:.0f}%" if siege > 0 else
                           ("Корінна" if pr.get("core_state", sid) == sid else
                            f"Анексована ({md_escape(sim.sname(pr.get('core_state')))})")))
                L.append(f"| {md_escape(pr.get('uk'))} | {md_escape(sim.bname(pr.get('burg')))} | "
                         f"{md_escape(gov.get('name', '—'))} | {_num(gov.get('loyalty'), 70):.0f}% | "
                         f"{md_escape(pr.get('specialty', '—'))} | {st_str} |")
        L.append(f"\n## Ціни в державі\n\nІндекс цін на їжу: **{sim.price_index('food', sid):.2f}**, "
                 f"побут: {sim.price_index('utilities', sid):.2f}, розкіш: {sim.price_index('luxury', sid):.2f} "
                 f"(множник до роздрібних цін з [[Ціна]]).")
        cap = st.get("capital")
        cap_id = cap if isinstance(cap, int) and cap in sim.burgs else (bl[0] if bl else None)
        if cap_id in sim.burgs:
            try:
                retail = DT.city_retail_prices(sim, cap_id)
                L.append(f"\n### Роздрібні D&D-ціни ({md_escape(retail['burg_uk'])})\n\n"
                         f"| Позиція | Ціна | % бази | Наявність |\n|---|---:|---:|---|")
                for it in retail["items"][:12]:
                    L.append(f"| {md_escape(it.get('name'))} | {md_escape(it.get('coins'))} | "
                             f"{it.get('pct')}% | {md_escape(it.get('status'))} |")
            except Exception:
                pass
        ev = [r for r in (sim.w.get("journal") or []) if isinstance(r, dict) and
              (sid in (r.get("states") or []) or r.get("state") == sid)][-12:][::-1]
        L.append("\n## Хроніка\n" + "\n".join(
            f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}" for r in ev))
        L.append("\n## Нотатки Майстра\n" + (old_gm_notes + "\n" if old_gm_notes else ""))
        _w(os.path.join(states_dir, fname), "\n".join(L) + "\n", vault=vault, used=used)
        n += 1

    # Не чіпаємо чужі нотатки: генератор не повинен архівувати користувацькі файли.
    return n


def write_markets(sim, vault, hdr, used=None):
    n = 0
    for mid, m in sim.markets.items():
        sid = sim.market_state.get(mid)
        sname = md_escape(sim.sname(sid))
        L = [hdr, f"# Ринок {md_escape(m.get('uk'))}\n",
             f"Держава: [[Держави/{safe(sim.sname(sid)) or 'Без назви'}\\|{sname}]] · "
             f"міст на ринку: {len(m.get('burgs') or [])} · торгових шляхів: {len(m.get('edges') or [])}\n"]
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
            routes.append(f"{md_escape(other.get('uk', '—'))} ({_num(e.get('dist')):.0f} км, "
                          f"{'море' if e.get('sea') else 'суша'}, потік {_num(e.get('flow')):.0f})")
        L.append("**Маршрути:** " + "; ".join(routes) + "\n")
        L.append("| Товар | Ціна | Монети | % бази | Запас |\n|---|---:|---|---:|---:|")
        for g in sorted(m.get("price") or {}, key=lambda g: -_num((sim.goods.get(g) or {}).get("value"))):
            p = _num(m["price"][g])
            base = max(_num((sim.goods.get(g) or {}).get("value")), 1e-9)
            unit = md_escape((sim.goods.get(g) or {}).get("unit", "—"))
            L.append(f"| {md_escape(LD.good_uk(g, sim.goods))} ({unit}) | {p:.2f} | {md_escape(LD.fmt_coins(p))} | "
                     f"{p/base*100:.0f}% | {_num((m.get('stock') or {}).get(g)):.0f} |")
        _w(os.path.join(vault, "Ринки", file_name(m.get("uk"))), "\n".join(L) + "\n", vault=vault, used=used)
        n += 1
    return n


def write_goods(sim, vault, hdr, used=None):
    L = [hdr, "# Товари: світові ціни\n\nОдиниця вартості = 1 віз зерна ≈ 1 зм (оптові лоти, не роздріб).\n",
         "| Товар | Одиниця | База | Мін | Середня | Макс | Де дешево | Де дорого |\n|---|---|---:|---:|---:|---:|---|---|"]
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
    _w(os.path.join(vault, "Товари.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_journal(sim, vault, hdr, used=None):
    """Експорт журналу: лише коректні роки/місяці, обмежений обсяг, без чужих шляхів."""
    import json
    default_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "save", "journal.jsonl")
    rows = [r for r in (sim.w.get("journal") or []) if isinstance(r, dict)][:MAX_JOURNAL_LINES]
    if not rows:
        path = getattr(sim, "journal_path", None)
        meta = sim.w.get("meta") or {}
        meta_path = meta.get("journal_file")
        # Шлях із метаданих світу не є довіреним: приймаємо лише сусідній файл.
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
    journal_dir = os.path.join(vault, "Журнал")
    written = 0
    for y in sorted(by_year):
        rs = by_year[y]
        # y вже int, але перевірка контейнера лишається обов'язковою.
        target = os.path.join(journal_dir, f"{int(y)}.md")
        if not _within(journal_dir, target):
            continue
        L = [hdr, f"# Журнал {y} {era}\n"]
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
    # війни
    L = [hdr, "# Війни\n\n## Активні\n"]
    L.append("\n".join("- " + wars_line(sim, wr) for wr in (w.get("wars") or []) if isinstance(wr, dict)) or "Мир.")
    L.append("\n## Завершені\n")
    for h in (w.get("war_history") or [])[-60:][::-1]:
        if not isinstance(h, dict):
            continue
        L.append(f"- {md_escape(h.get('name'))} ({md_escape(h.get('start'))}–{md_escape(h.get('end') or '…')}): "
                 f"{md_escape(sim.sname(h.get('attacker')))} проти {md_escape(sim.sname(h.get('defender')))}" +
                 (f" — {md_escape(h.get('result'))}" if h.get("result") else ""))
    _w(os.path.join(vault, "Війни.md"), "\n".join(L) + "\n", vault=vault, used=used)
    # гільдії
    L = [hdr, "# Гільдії та найманці\n\n## Гільдії\n\n| Гільдія | Тип | Місто | Багатство | Монополії |\n|---|---|---|---:|---|"]
    for g in (w.get("guilds") or []):
        if not isinstance(g, dict):
            continue
        goods = ", ".join(md_escape(LD.good_uk(x, sim.goods)) for x in (g.get("goods") or []))
        L.append(f"| {md_escape(g.get('name'))} | {md_escape(g.get('kind'))} | "
                 f"{md_escape(sim.bname(g.get('burg')))} ({md_escape(sim.sname(g.get('state')))}) | "
                 f"{fmt_n(_num(g.get('wealth')))} | {goods} |")
    L.append("\n## Найманці\n")
    for m in (w.get("mercs") or []):
        if not isinstance(m, dict):
            continue
        emp = (md_escape(sim.sname(m.get("employer")))
               if m.get("employer") and sim.tick_index() < _num(m.get("contract_end")) else "вільні")
        home = md_escape(sim.sname(m.get("home"))) if m.get("home") else "—"
        L.append(f"- **{md_escape(m.get('name'))}** — {_num(m.get('size')):.0f} бійців ({md_escape(m.get('unit'))}); "
                 f"база: {home}; зараз: {emp}")
    L.append("\n## Ордени\n")
    for o in (w.get("orders") or []):
        if not isinstance(o, dict):
            continue
        owner = md_escape(sim.sname(o.get("state"))) if o.get("state") else "наддержавний"
        L.append(f"- **{md_escape(o.get('name'))}** — {_num(o.get('strength')):.0f} ({md_escape(o.get('unit'))}), держава: {owner}")
    _w(os.path.join(vault, "Гільдії та найманці.md"), "\n".join(L) + "\n", vault=vault, used=used)
    # похід
    cr = w.get("crusade") or {}
    L = [hdr, f"# {md_escape(cr.get('name'))}\n\n**Фаза:** {md_escape(cr.get('phase'))} · "
              f"готовність постачання {_num(cr.get('progress'))*100:.0f}% · "
              f"результат: {md_escape(cr.get('result') or 'невідомий')}\n",
         "**Спонсори:** " + ", ".join(md_escape(sim.sname(s)) for s in (cr.get("sponsors") or []) if s in sim.states) + "\n",
         "Дивись [[Четвертий Похід на Кірос]] та [[Хронологія Епох і Походи на Кірос]]."]
    L.append("\n## Журнал Походу\n")
    for r in [r for r in (w.get("journal") or []) if isinstance(r, dict) and r.get("kind") == "crusade"]:
        L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* — {md_escape(r.get('text'))}")
    _w(os.path.join(vault, "Похід на Кірос.md"), "\n".join(L) + "\n", vault=vault, used=used)
    n = (3 + write_quests(sim, vault, hdr, used=used) +
         write_route_notes(sim, vault, hdr, used=used) +
         write_npc_notes(sim, vault, hdr, used=used) +
         write_gm_notes(sim, vault, hdr, used=used))
    _w(os.path.join(vault, "Правила симуляції.md"), rules_text(sim, hdr), vault=vault, used=used)
    return n + 1


def write_quests(sim, vault, hdr, used=None):
    # Експорт не змінює стан світу: прострочення обробляє ГМ через dnd_tools.
    board = sim.w.get("quests") or {}
    if not isinstance(board, dict):
        board = {}
    L = [hdr, "# Квести та доручення\n\nАктивні справи й чутки, зібрані з подій, війн, епідемій і дефіцитів.\n"]
    L.append("## Прийняті\n")
    active = [q for q in (board.get("active") or []) if isinstance(q, dict)]
    L.append("\n".join(
        f"- **{md_escape(q.get('title'))}** ({md_escape(q.get('patron', '—'))}, нагорода "
        f"{md_escape(q.get('reward', '—'))}, термін до tick {md_escape(q.get('due_tick', '—'))}): "
        f"{md_escape(q.get('text', ''))}" for q in active) or "- Немає активних доручень.")
    L.append("\n## Дошка оголошень\n")
    try:
        hooks = DT.generate_quest_hooks(sim, limit=12)
    except Exception:
        hooks = []
    for h in hooks:
        if not isinstance(h, dict):
            continue
        L.append(f"- **[{md_escape(h.get('category'))}] {md_escape(h.get('title'))}** — "
                 f"{md_escape(h.get('patron', '—'))}; нагорода {md_escape(h.get('reward', '—'))}. "
                 f"{md_escape(h.get('text', ''))}")
    L.append("\n## Завершені\n")
    for q in [q for q in (board.get("completed") or []) if isinstance(q, dict)][-12:][::-1]:
        L.append(f"- {md_escape(q.get('title'))} — {md_escape(q.get('status'))}, "
                 f"виплачено {_num(q.get('paid_zm')):.0f} зм")
    _w(os.path.join(vault, "Квести.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_route_notes(sim, vault, hdr, used=None):
    top = sorted(sim.burgs.values(), key=lambda b: -(_num(b.get("pop")) + _num(b.get("rural"))))[:8]
    L = [hdr, "# Маршрути та небезпека\n\nОцінка шляхів між найбільшими містами для планування D&D-сесії.\n"]
    highways = [r for r in (sim.w.get("trade_routes") or []) if isinstance(r, dict)]
    if highways:
        L.append("## Готові караванні магістралі\n")
        L.append("| Маршрут | Ринків | Відстань | Море | Провідність |")
        L.append("|---|---|---:|---|---:|")
        geo = getattr(sim, "geography", None) or {}
        mgeo = geo.get("market_geo") or {}
        regions = geo.get("regions") or {}
        spec_lines = []
        for r in highways[:32]:
            mids = r.get("markets") or []
            names = [sim.markets.get(m, {}).get("uk", str(m)) for m in mids]
            L.append(f"| {md_escape(r.get('name', '—'))} | {len(names)} | {_num(r.get('dist')):.0f} | "
                     f"{'так' if r.get('sea') else 'ні'} | {_num(r.get('cap')):.1f} |")
            found = set()
            for mid in mids:
                region = regions.get((mgeo.get(mid) or {}).get("region")) or {}
                found.update(g for g in (region.get("specialties") or []) if g in sim.goods)
            if found:
                spec_lines.append(f"- **{md_escape(r.get('name', '—'))}**: " +
                                  md_escape(", ".join(LD.good_uk(g, sim.goods) for g in sorted(found))))
        L.append("")
        if spec_lines:
            L.append("### Спеціалізації вздовж магістралей\n")
            L.extend(spec_lines)
            L.append("")
    L.append("| Звідки | Куди | Режим | Км | Днів | Вартість | Небезпека | Зустрічі |")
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
    _w(os.path.join(vault, "Маршрути та небезпека.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_gm_notes(sim, vault, hdr, used=None):
    """Експорт булавок і нотаток майстра гри; текст не інтерпретується як HTML."""
    edits = (getattr(sim, "w", {}) or {}).get("gm_edits") or {}
    notes = [n for n in (edits.get("notes") or []) if isinstance(n, dict)]
    L = [hdr, "# GM-нотатки\n\nБулавки, додані майстром гри поверх карти й ринків.\n"]
    if not notes:
        L.append("- Нотаток немає.")
    for n in notes:
        links = []
        mid = n.get("market")
        bid = n.get("burg")
        pid = n.get("province")
        if mid in sim.markets:
            links.append("ринок " + md_escape(sim.markets[mid].get("uk", str(mid))))
        if bid in sim.burgs:
            links.append("місто " + md_escape(sim.burgs[bid].get("uk", str(bid))))
        if pid in sim.provinces:
            links.append("провінція " + md_escape(sim.provinces[pid].get("uk", str(pid))))
        place = "; ".join(links) or f"координати {_num(n.get('x')):.0f}, {_num(n.get('y')):.0f}"
        L.append(f"- **[{md_escape(n.get('color', 'brass'))}] {md_escape(n.get('title', 'Нотатка'))}** — {place}: "
                 f"{md_escape(n.get('text', ''))}")
    _w(os.path.join(vault, "GM-нотатки.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def write_npc_notes(sim, vault, hdr, used=None):
    L = [hdr, "# Персонажі та фракції\n\nГотові заготовки для швидкого запуску сцени.\n"]
    for _ in range(6):
        try:
            npc = DT.generate_npc(sim)
        except Exception:
            continue
        if not isinstance(npc, dict):
            continue
        L.append(f"\n## {md_escape(npc.get('name'))} — {md_escape(npc.get('role'))}\n")
        traits = ", ".join(md_escape(t) for t in (npc.get("traits") or []))
        L.append(f"- **Фракція:** {md_escape(npc.get('faction'))}\n- **Місце:** {md_escape(npc.get('location'))}\n"
                 f"- **Риси:** {traits}\n- **Привід:** {md_escape(npc.get('hook'))}")
    L.append("\n## Гільдії й держустанови\n")
    for g in (sim.w.get("guilds") or []):
        if isinstance(g, dict):
            L.append(f"- {md_escape(g.get('name'))} ({md_escape(g.get('kind', '—'))}), "
                     f"база: {md_escape(sim.bname(g.get('burg')))}")
    _w(os.path.join(vault, "Персонажі та фракції.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


def rules_text(sim, hdr):
    cfg = sim.w.get("config", {}) or {}
    goods_n = len(sim.goods)
    event_n = len(getattr(LD, "EVENT_TABLE", {}))
    recipes_n = sum(len(g.get("recipes", [])) for g in sim.goods.values())
    return f"""{hdr}
# Правила симуляції економіки та подій

Крок = 1 місяць. Світ: {len(sim.states)} держав, {len(sim.burgs)} міст, {len(sim.markets)} ринків, {goods_n} товарів, {recipes_n} варіантів рецептів.

1. **Виробництво.** Сировина за біомом/родовищем плюс ремесло міст. Рецепти обираються щомісяця за поточними цінами; збиткові цехи зупиняються. Сезонність за широтою.
2. **Торгівля.** Частина вантажу йде караванами готовими магістралями карти (`trade_routes`): між столицями й найбільшими ринками, з транзитом і митом на кожній ділянці. Попарна торгівля лишається як «остання миля» й послаблена на маршрутних ребрах. Торгівля обмежена капіталом ринку; один товар не можна перепродати двічі в тому ж місяці.
3. **Споживання.** Їжа, побут, будівництво, розкіш. Попит помірно реагує на ціну; нестача впливає на смертність і стабільність.
4. **Ціни.** `ціна = база × (цільовий запас / запас)^0.5`, межі 0.3×…6× бази; згладжування 35%/міс.
5. **Держави.** Податки, утримання армії, закупівля спорядження. Борг викликає жорстку економію; позики гільдій реально переказуються в казну.
6. **Політика.** Відносини (-100…100), війни, облоги, анексії з поступовою асиміляцією; технології обмежені й повільно повертаються до бази.
7. **Події.** {event_n} типів; частота масштабується розміром світу, кількість на місяць обмежена. Деякі події мають варіанти рішень для ГМ.
8. **D&D інструменти.** Роздрібні ціни залежать від ринку, податків, війни й Іржі; маршрути мають реальну надбавку за небезпеку; квести можна приймати й закривати.
9. **Географія й спецтовари.** Біом, широтний пояс, порт/річка й провінція з .map визначають регіональні specialty. Їх виробляють конверсією частини базової сировини зі збереженням вартості; далі вони беруть участь у торгівлі, цінах і караванах на загальних підставах.

**Налаштування:** event_rate={md_escape(cfg.get('event_rate', 1))}, war_rate={md_escape(cfg.get('war_rate', 1))}, carry_cap={md_escape(cfg.get('carry_cap', 1.65))}, tech_cap={md_escape(cfg.get('tech_cap', 3.0))}.
**Монети:** 1 од. = 1 зм = 100 см = 10 000 мм.
**Керування:** `python -m feria_sim run --months 1 --report`, `fire`, `declare`, `peace`, `set`, `city`, `price`, `retail`, `route`, `quests`, `npc`, `undo`.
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
    L = [hdr, f"# Підготовка до наступної сесії ({md_escape(E.date_str(w))})\n",
         "Швидке зведення для Майстра гри: останні події, готові квестові гачки та роздрібні D&D-ціни у найбільших містах.\n",
         "## Події за останні 3 місяці\n"]
    if recent:
        for r in recent:
            L.append(f"- *{month_name(r.get('m'))} {md_escape(r.get('y'))}* "
                     f"(`{md_escape(r.get('kind'))}`) — {md_escape(r.get('text'))}")
    else:
        L.append("- За останні місяці великих змін не зафіксовано.")

    L.append("\n## Квестові гачки та чутки для партії\n")
    try:
        hooks = DT.generate_quest_hooks(sim, limit=10)
    except Exception:
        hooks = []
    for h in hooks:
        if not isinstance(h, dict):
            continue
        L.append(f"- **[{md_escape(h.get('category'))}] {md_escape(h.get('title'))}** "
                 f"(*{md_escape(h.get('patron'))}*, нагорода: **{md_escape(h.get('reward'))}**, "
                 f"{md_escape(h.get('urgency'))}): {md_escape(h.get('text'))}")

    L.append("\n## Роздрібні D&D-ціни у 6 найбільших містах\n")
    top_cities = sorted(sim.burgs.values(), key=lambda b: -(_num(b.get("pop")) + _num(b.get("rural"))))[:6]
    if top_cities:
        pick_ids = ["inn_modest", "rations", "longsword", "chain_mail", "warhorse", "healing_potion"]
        names = {it.get("id"): it.get("name", "—") for it in DT.RETAIL_CATALOG}
        cols = [md_escape(names.get(pid, pid)) for pid in pick_ids]
        L.append("| Місто (Держава) | " + " | ".join(cols) + " |")
        L.append("|---|" + "|".join("---:" for _ in cols) + "|")
        for b in top_cities:
            try:
                rt = DT.city_retail_prices(sim, b["id"])
            except Exception:
                continue
            by_id = {it.get("id"): it.get("coins", "—") for it in rt.get("items", [])}
            L.append(f"| {md_escape(b.get('uk'))} ({md_escape(sim.sname(b.get('state')))}) | " +
                     " | ".join(md_escape(by_id.get(pid, "—")) for pid in pick_ids) + " |")

    _w(os.path.join(vault, "Наступна сесія.md"), "\n".join(L) + "\n", vault=vault, used=used)
    return 1


# ---------------------------------------------------------------------------
# Двостороння синхронізація Obsidian → overrides.json та стан світу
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
    """Імпортує ручні правки з `Держави/*.md` у `sim.states` та `overrides.json`."""
    if not vault:
        if sim.w.get("meta", {}).get("is_feria", True):
            vault = DEFAULT_VAULT
        else:
            vault = os.path.join(DEFAULT_VAULT, safe(sim.w.get("meta", {}).get("world_name", "Світ")))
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
        new_uk = fm.get("назва_укр", "").strip()
        if not new_uk:
            hm = re.search(r'(?m)^#\s+(.+)$', txt)
            if hm:
                new_uk = hm.group(1).strip()
        if new_uk and new_uk != "—" and new_uk != st.get("uk"):
            st["uk"] = new_uk
            changes["uk"] = new_uk

        new_ruler = fm.get("правитель", "").strip()
        if new_ruler and new_ruler != "—" and new_ruler != (st.get("ruler") or {}).get("name"):
            st.setdefault("ruler", {})["name"] = new_ruler
            changes["ruler"] = new_ruler

        new_coins = fm.get("валюта", "").strip()
        if new_coins and new_coins != "—" and new_coins != st.get("coins"):
            st["coins"] = new_coins
            changes["coins"] = new_coins

        new_gov = fm.get("устрій", "").strip()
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
        sim.log("gm", f"Імпортовано правки з Obsidian ({len(updated)} держав → overrides.json).", sev=2)

    return dict(ok=True, updated_states=updated, count=len(updated), vault=vault, overrides_path=overrides_path)


# ---------------------------------------------------------------------------
# Експорт готових JSON-пакетів для Foundry VTT (D&D 5e / Item Piles)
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
    """Генерує JSON-пакети акторів NPC, крамниць Item Piles та журналів для Foundry VTT."""
    target_dir = os.path.abspath(out_dir or DEFAULT_FOUNDRY_DIR)

    # 1) Актори NPC (створені ГМ + намісники провідних провінцій)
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
                    biography=dict(value=f"<p><b>Роль:</b> {n.get('role','')}</p>"
                                       f"<p><b>Фракція:</b> {n.get('faction','')}</p>"
                                       f"<p><b>Локація:</b> {n.get('location','')}</p>"
                                       f"<p><b>Риси:</b> {', '.join(n.get('traits', []))}</p>"
                                       f"<p><b>Привід:</b> {n.get('hook','')}</p>"),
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
                    biography=dict(value=f"<p>Намісник провінції <b>{pr.get('uk')}</b> ({sim.sname(pr.get('state'))}).</p>"
                                       f"<p>Лояльність короні: {gov.get('loyalty', 70):.0f}%</p>"
                                       f"<p>Герб: {pr.get('blazon', '')}</p>"),
                ),
            ),
            flags={"feria-sim": dict(source="governor", province_id=pid, state_id=pr.get("state"))},
        ))

    # 2) Крамниці (Item Piles / торгові таблиці міст)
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
                type="loot" if it["cat"] == "Чорний ринок" else "equipment",
                system=dict(
                    quantity=it["available"],
                    price=dict(value=gp, denomination="gp"),
                    description=dict(value=f"Категорія: {it['cat']} | Статус: {it['status']} ({it['pct']}% бази)"),
                ),
                flags={"feria-sim": dict(id=it["id"], coins=it["coins"], mm=it["mm"], status=it["status"])},
            ))
        shops.append(dict(
            burg_id=cid,
            name=f"Крамниця: {rt['burg_uk']}",
            state_uk=rt["state_uk"],
            coins_name=rt["coins_name"],
            modifiers=rt["modifiers"],
            items=fv_items,
        ))

    # 3) Журнали світу (Держави, Війни, Пакти, Партія)
    journals = []
    pacts_lines = []
    for p in sim.w.get("pacts") or ():
        if isinstance(p, dict):
            pacts_lines.append(f"<li><b>{p.get('kind')}</b>: {sim.sname(p.get('a'))} ↔ {sim.sname(p.get('b'))}</li>")
    journals.append(dict(
        name=f"Ферія — Огляд світу ({E.date_str(sim.w)})",
        pages=[dict(
            name="Зведення та дипломатія",
            type="text",
            text=dict(format=1, content=f"<pre>{status_text(sim)}</pre><h3>Дипломатичні пакти</h3><ul>{''.join(pacts_lines) or '<li>Немає</li>'}</ul>"),
        )],
    ))
    for sid, st in sorted(sim.states.items(), key=lambda kv: -_num(kv[1].get("gdp")))[:20]:
        journals.append(dict(
            name=st["uk"],
            pages=[dict(
                name="Паспорт держави",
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
# Імпорт тексту та автоматичне підтягування даних зі сховища Obsidian (.md)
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
    """Очищує Markdown та вікі-посилання `[[Ціль|Текст]]` до звичайного тексту."""
    t = str(s or "")
    t = re.sub(r"\[\[[^\]|]+\|([^\]]+)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]+)\]\]", r"\1", t)
    t = t.replace("==", "")
    t = re.sub(r"[*_`]+", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _strip_parens_eng(s):
    """Розділяє українську назву та англійський/альтернативний запис у дужках."""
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
    """Перетворює текстове населення ('~1,665,000', '2.5 млн', '40 тис.') у тисячі осіб."""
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
    """Шукає координати карти у форматах 'x: 1760.53, y: 343.69' або 'X=840 Y=495'."""
    s = str(text or "")
    m = re.search(r"\bx\s*[:=]\s*([-+]?\d+(?:\.\d+)?)\s*[,;\s/|]+\s*y\s*[:=]\s*([-+]?\d+(?:\.\d+)?)", s, re.IGNORECASE)
    if m:
        return round(float(m.group(1)), 1), round(float(m.group(2)), 1)
    m2 = re.search(r"координат\w*[^0-9-]*\(?\s*(\d{2,4}(?:\.\d+)?)\s*[,;]\s*(\d{2,4}(?:\.\d+)?)\s*\)?", s, re.IGNORECASE)
    if m2:
        return round(float(m2.group(1)), 1), round(float(m2.group(2)), 1)
    return None, None


def _split_list_items(val):
    """Розбиває перелік назв міст/провінцій, прибираючи 'тощо' та дужки."""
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
    """Відсіює чорнові ігрові підрахунки худоби, ремісників, сторожі й таймерів будівництва."""
    s = _strip_obsidian_markup(line).strip()
    if not s:
        return False
    return bool(_SCRATCHPAD_NOISE_RE.search(s))


def _infer_context_from_path(filename):
    """Витягує державу, місто та континент із ієрархії папок сховища Obsidian."""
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
    """Витягує ключі з YAML frontmatter і рядків вигляду 'Ключ: Значення' або 'Ключ - Значення'."""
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
    """Парсить усі Markdown-таблиці в список `(headers_lower, rows_of_dicts)`."""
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
    """Знаходить згадки відомих товарів із довідника в тексті нотатки."""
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
    """Витягує NPC як із карток 'Ім'я:/Раса:/Клас:', так і зі списків секцій NPC."""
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
    """Витягує квестові зачіпки із розділів 'Зачіпки для Гравців' / 'Квести'."""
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
    """Виявляє знакові локації (вежі, цитаделі, крипти, руїни тощо) для маркерів карти."""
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
    """Вибирає описовий лор із секцій або змістовних абзаців, ігноруючи чорнові підрахунки."""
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
    """Витягує іменованих персонажів із рядків 'Титул - Ім'я' та з тексту з титулами."""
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
    """Витягує правителя, міста/регіони та NPC із таблиць 'Аристократи.md'."""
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
    """Витягує явні згадки держав і міст із неструктурованого тексту за тригерними словами."""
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
    """Парсить довільну (навіть неструктуровану) нотатку Obsidian (.md) у структурований пакет даних."""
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
    """Об'єднує результати парсингу кількох нотаток Obsidian без дублікатів."""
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
    """Сканує сховище Obsidian (.md файли) і збирає структуровану інформацію світу."""
    vault = str(vault_path or "").strip()
    if not vault:
        vault = DEFAULT_USER_VAULT if os.path.isdir(DEFAULT_USER_VAULT) else DEFAULT_VAULT
    if not os.path.isdir(vault):
        raise ValueError(f"Папку сховища Obsidian не знайдено: {vault}")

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
    """Шукає існуючу державу за повною назвою або коренем без форми правління."""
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
    """Застосовує витягнуті з Obsidian дані у живий світ і журнал симуляції."""
    from . import map_builder as MB

    if not isinstance(parsed, dict):
        raise ValueError("Очікується словник розпарсених даних Obsidian")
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

    # Нечітке зіставлення назв держав із наявними у sim.states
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
                # Лише для нових міст без координат розставляємо точки навколо столиці держави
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

    # Дозаписуємо культуру, релігію, правителя та лор у державах/містах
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
    sim.log("gm", f"Імпортовано дані з нотаток Obsidian (елементів: {total}).", sev=2)
    return dict(
        ok=True,
        counts=dict(counts),
        message=f"Імпортовано з Obsidian: {total} елементів.",
    )
