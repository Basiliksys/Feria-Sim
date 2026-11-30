# -*- coding: utf-8 -*-
"""Командний рядок симуляції Ферії.

  python -m feria_sim init   [--map ШЛЯХ] [--seed N]      імпорт карти + калібрування
  python -m feria_sim run    [--months N] [--report]       прогнати N місяців
  python -m feria_sim status                               зведення світу
  python -m feria_sim state  НАЗВА                         паспорт держави
  python -m feria_sim city   НАЗВА                         паспорт міста/ринку
  python -m feria_sim price  ТОВАР [--top N]               найдешевші/найдорожчі ринки
  python -m feria_sim events [--last N] [--kind K]         журнал подій
  python -m feria_sim wars                                 активні війни
  python -m feria_sim fire   КЛЮЧ [--target НАЗВА]         викликати подію вручну
  python -m feria_sim declare А Б                          оголосити війну (втручання майстра)
  python -m feria_sim set    держава поле значення         ручна правка (казна, податки…)
  python -m feria_sim peace  А Б                           укласти мир між державами
  python -m feria_sim config get [КЛЮЧ]                     перегляд налаштувань
  python -m feria_sim config set КЛЮЧ ЗНАЧЕННЯ              зміна налаштування
  python -m feria_sim choice UID CHOICE_ID                  вибір наслідку активної події
  python -m feria_sim quests accept ID                      прийняти квест із дошки
  python -m feria_sim quests complete ID [--fail]           закрити квест
  python -m feria_sim npc [--state NAME] [--role ROLE]      згенерувати персонажа
  python -m feria_sim shop CITY ITEM [--qty N]              купити товар у місті
  python -m feria_sim fork NAME                             створити гілку-знімок світу
  python -m feria_sim report [--vault ШЛЯХ]                 оновити нотатки Obsidian
"""
import argparse
import json
import os
import shutil
import sys
import time

from . import web
from . import lore_data as LD
from . import engine as E
from . import importer as IM
from . import worldgen as WG
from . import politics as PO
from . import events as EV
from . import report as RP
from . import dnd_tools as DT

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = os.path.join(ROOT, "save")
WORLD_FILE = os.path.join(SAVE_DIR, "world.json")
GEO_FILE = os.path.join(SAVE_DIR, "map_geo.json")
JOURNAL_FILE = os.path.join(SAVE_DIR, "journal.jsonl")
OVERRIDES = os.path.join(ROOT, "data", "overrides.json")
MAPS_DIR = os.path.join(SAVE_DIR, "maps")
_APP = None


def default_map():
    """Та сама логіка, що й у веб-панелі: env → save/maps → застарілий шлях."""
    return web.resolve_default_map(MAPS_DIR)


def get_app():
    """Один AppState на процес: undo, журнал і збереження працюють однаково в CLI й вебі."""
    global _APP
    if _APP is None:
        if not os.path.exists(WORLD_FILE):
            sys.exit("Світ ще не ініціалізовано: python -m feria_sim init")
        _APP = web.AppState(WORLD_FILE, JOURNAL_FILE)
        _APP.sim.journal_path = JOURNAL_FILE
    return _APP


def _load_sim():
    return get_app().sim


def _save(sim):
    get_app().save()


def find_state(sim, q):
    q = q.lower()
    for sid, st in sim.states.items():
        if q in (st["uk"].lower(), st["name"].lower(), st["full_name"].lower(), str(sid)):
            return sid
    for sid, st in sim.states.items():
        if q in st["uk"].lower() or q in st["name"].lower():
            return sid
    sys.exit(f"Державу «{q}» не знайдено")


def find_burg(sim, q):
    ql = q.lower()
    best = [b for b in sim.burgs.values() if ql in (b["name"].lower(), b["uk"].lower())]
    if not best:
        best = [b for b in sim.burgs.values() if ql in b["name"].lower() or ql in b["uk"].lower()]
    if not best:
        sys.exit(f"Місто «{q}» не знайдено")
    return max(best, key=lambda b: b["pop"])


def find_good(q):
    ql = q.lower()
    for gid, n in LD.GOODS_UK.items():
        if ql == n.lower() or ql == str(gid):
            return gid
    for gid, n in LD.GOODS_UK.items():
        if ql in n.lower():
            return gid
    sys.exit(f"Товар «{q}» не знайдено")


def find_province(sim, q):
    ql = q.lower()
    for pid, pr in sim.provinces.items():
        if ql in (pr["uk"].lower(), pr["name"].lower(), str(pid)):
            return pid
    for pid, pr in sim.provinces.items():
        if ql in pr["uk"].lower() or ql in pr["name"].lower():
            return pid
    sys.exit(f"Провінцію «{q}» не знайдено")


def cmd_init(a):
    t = time.time()
    src = a.map or default_map()
    if a.map and (not src or not os.path.exists(src)):
        known = web.list_saved_maps(MAPS_DIR, include_legacy=True)
        hint = ", ".join(m["path"] for m in known) or "немає"
        sys.exit(f"Файл карти не знайдено: {src}\nДоступні карти: {hint}\n"
                 "Вкажіть --map ШЛЯХ або змінну FERIA_MAP / FERIA_DEFAULT_MAP.")
    if src and os.path.exists(src):
        print(f"Імпорт карти: {src}")
        imp = IM.import_map(src)
        over = {}
        if os.path.exists(OVERRIDES):
            with open(OVERRIDES, encoding="utf-8") as f:
                over = json.load(f)
        world = WG.build_world(imp, seed=a.seed, overrides=over, start_year=a.year, era=a.era)
        # зберігаємо ключі як int-рядки; Sim працює з int
        world = E._intkeys(json.loads(json.dumps(world)))
        sim = E.Sim(world, seed=a.seed)
        WG.calibrate(sim)
        # старт: чисті історія та журнал
        world["history"] = dict(states=[], world=[])
        world["journal"] = []
        world["mods"] = []
        sim.log("start", f"Симуляцію розпочато: {E.date_str(world)}. Світ {world['meta']['world_name']}: "
                f"{len(world['states'])} держав, {len(world['burgs'])} міст, {len(world['markets'])} ринків.")
        geo_builder = lambda w_obj: IM.extract_map_geometry(src, w_obj)
    else:
        from . import map_builder as MB
        print("Карту .map/.json не вказано — генеруємо стартовий процедурний світ «Ферія»…")
        sim, _ = MB.create_custom_world(
            dict(
                name="Ферія",
                template="procedural",
                states=6,
                burgs=24,
                continents=2,
                seed=a.seed,
                year=a.year,
                era=a.era,
                save_to_library=True,
            ),
            maps_dir=MAPS_DIR,
        )
        geo_builder = None
    # init створює світ із нуля; спочатку готуємо нові файли, і лише потім замінюємо старі.
    new = sim.w.pop("_new_journal", [])
    os.makedirs(SAVE_DIR, exist_ok=True)
    journal_tmp = JOURNAL_FILE + f".init-{os.getpid()}.tmp"
    with open(journal_tmp, "w", encoding="utf-8") as f:
        for r in new:
            f.write(json.dumps(r, ensure_ascii=False, allow_nan=False) + "\n")
    world_tmp = WORLD_FILE + f".init-{os.getpid()}.tmp"
    E.save_world(sim.w, world_tmp)
    os.replace(journal_tmp, JOURNAL_FILE)
    os.replace(world_tmp, WORLD_FILE)
    undo_dir = os.path.join(SAVE_DIR, "undo")
    if os.path.isdir(undo_dir):
        shutil.rmtree(undo_dir, ignore_errors=True)
    global _APP
    _APP = None
    if geo_builder is not None:
        IM.save_map_geo(geo_builder(sim.w), GEO_FILE)
    else:
        from . import map_builder as MB
        MB.rebuild_custom_geometry(sim, GEO_FILE)
    print(f"Готово за {time.time() - t:.1f} с → {WORLD_FILE}")


def cmd_run(a):
    app = get_app()
    app._push_undo(f"+{a.months} міс. (CLI)")
    sim = app.sim
    t = time.time()
    start = E.date_str(sim.w)

    def prog(i, n):
        if i % 12 == 0 or i == n:
            print(f"  … {i}/{n} міс. ({time.time() - t:.0f} с)", flush=True)
    sim.run(a.months, prog)
    app.save()
    print(f"{start} → {E.date_str(sim.w)} ({time.time() - t:.1f} с)")
    if a.report:
        RP.write_all(sim, a.vault)
    cmd_digest(sim, a.digest)


def cmd_digest(sim, n=15):
    new = [r for r in sim.w["journal"] if r.get("sev", 1) >= 3][-n:]
    print("\nОстанні важливі події:")
    for r in new:
        print(f"  [{LD.MONTHS_UK[r['m']-1][:3]} {r['y']}] {r['text']}")


def cmd_status(a):
    sim = _load_sim()
    print(RP.status_text(sim))


def cmd_state(a):
    sim = _load_sim()
    print(RP.state_text(sim, find_state(sim, a.name)))


def cmd_city(a):
    sim = _load_sim()
    print(RP.city_text(sim, find_burg(sim, a.name)["id"]))


def cmd_price(a):
    sim = _load_sim()
    g = find_good(a.good)
    top = max(1, min(int(a.top), 100))
    rows = sorted(((m["price"].get(g, 0), m["uk"], m["stock"].get(g, 0), sim.market_state[mid]) for mid, m in sim.markets.items()))
    base = sim.goods[g]["value"]
    print(f"{LD.good_uk(g, sim.goods)} (база {base} од. = {LD.fmt_coins(base)}/{sim.goods[g]['unit']})")
    print("Найдешевше:")
    for p, n, s, sid in rows[:top]:
        print(f"  {n:<18} {p:6.2f} од. ({LD.fmt_coins(p)}), запас {s:8.1f}  [{sim.sname(sid)}]")
    print("Найдорожче:")
    for p, n, s, sid in rows[-top:][::-1]:
        print(f"  {n:<18} {p:6.2f} од. ({LD.fmt_coins(p)}), запас {s:8.1f}  [{sim.sname(sid)}]")


def cmd_events(a):
    sim = _load_sim()
    j = sim.w["journal"]
    if a.kind:
        j = [r for r in j if r["kind"] == a.kind]
    last = max(1, min(int(a.last), 1000))
    for r in j[-last:]:
        print(f"[{LD.MONTHS_UK[r['m']-1][:3]} {r['y']}] ({r['kind']}) {r['text']}")


def cmd_wars(a):
    sim = _load_sim()
    print(RP.wars_text(sim))


def cmd_fire(a):
    app = get_app()
    sim = app.sim
    spec = LD.EVENT_TABLE.get(a.key)
    if not spec:
        sys.exit("Невідомий ключ. Доступні: " + ", ".join(LD.EVENT_TABLE))
    tgt = None
    sc = spec["scope"]
    if a.target:
        if sc == "state":
            tgt = find_state(sim, a.target)
        elif sc == "burg":
            tgt = find_burg(sim, a.target)["id"]
        elif sc == "market":
            tgt = find_burg(sim, a.target)["market"]
        else:
            sys.exit("Для цієї події --target не підтримується")
    res = app.fire_event(a.key, tgt, a.sev)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "—")


def cmd_declare(a):
    app = get_app()
    x, y = find_state(app.sim, a.a), find_state(app.sim, a.b)
    res = app.declare_war(x, y)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "")


def cmd_peace(a):
    app = get_app()
    sim = app.sim
    x, y = find_state(sim, a.a), find_state(sim, a.b)
    if x == y:
        sys.exit("Не можна укласти мир держави з собою")
    war = next((wr for wr in sim.w.get("wars", [])
                if (x in wr.get("attackers", []) and y in wr.get("defenders", []))
                or (y in wr.get("attackers", []) and x in wr.get("defenders", []))), None)
    if war is None:
        sys.exit("Активної війни між цими державами немає")
    res = app.end_war(war["id"])
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "")


def cmd_set(a):
    app = get_app()
    sim = app.sim
    sid = find_state(sim, a.state)
    st = sim.states[sid]
    if a.field not in ("treasury", "tax_mult", "stability", "legitimacy", "poll_tax", "sales_tax", "debt"):
        sys.exit("Дозволені поля: treasury, tax_mult, stability, legitimacy, poll_tax, sales_tax, debt")
    old = st[a.field]
    res = app.set_state_field(sid, a.field, a.value)
    if res.get("error"):
        sys.exit(res["error"])
    print(f"{st['uk']}.{a.field}: {old} → {a.value}")


def cmd_report(a):
    app = get_app()
    app.vault = a.vault or app.vault
    RP.write_all(app.sim, app.vault)


def cmd_serve(a):
    web.run_server(WORLD_FILE, JOURNAL_FILE, host=a.host, port=a.port,
                   vault=a.vault, open_browser=not a.no_browser)


def cmd_retail(a):
    sim = _load_sim()
    b = find_burg(sim, a.city)
    d = DT.city_retail_prices(sim, b["id"])
    mods = d["modifiers"]
    flags = [f"податок {mods['tax_pct']}%", f"індекс їжі {mods['food_index']:.2f}x"]
    if mods["is_capital"]:
        flags.append("столиця")
    if mods["in_war"]:
        flags.append("війна")
    if mods["black_rust"]:
        flags.append("Чорна Іржа")
    print(f"Роздрібні D&D-ціни: {d['burg_uk']} ({d['state_uk']}, ринок {d['market_uk']}) — {', '.join(flags)}")
    print(f"{'Позиція':<36} {'Категорія':<22} {'Ціна':>12} {'База':>7}  {'Наявність'}")
    for it in d["items"]:
        print(f"{it['name'][:35]:<36} {it['cat'][:21]:<22} {it['coins']:>12} {it['pct']:>5}%  {it['status']}")


def cmd_route(a):
    sim = _load_sim()
    b1, b2 = find_burg(sim, a.src), find_burg(sim, a.dst)
    r = DT.travel_route(sim, b1["id"], b2["id"], mode=a.mode)
    print(f"Маршрут: {r['from_uk']} → {r['to_uk']} ({r['mode_name']})")
    print(f"Відстань: {r['total_km']} км · Час: {r['total_days']} днів · Витрати: {r['cost_coins']} · Ризик: {r['danger_score']}/100 ({r['danger_level']})")
    if r["legs"]:
        print("\nВідрізки шляху:")
        for lg in r["legs"]:
            env = "море" if lg["sea"] else "суша"
            print(f"  {lg['from_name']} → {lg['to_name']} ({lg['state_uk']}): {lg['dist_km']} км, {lg['days']} дн., {env}")
    print("\nЗагрози:")
    if r["hazards"]:
        for h in r["hazards"]:
            print(f"  - {h}")
    else:
        print("  - Особливих загроз уздовж маршруту не виявлено.")
    print("\nМожливі D&D-зустрічі:")
    for enc in r["encounters"]:
        print(f"  * {enc}")


def cmd_quests(a):
    app = get_app()
    action = getattr(a, "action", None)
    if action == "accept":
        if not a.quest_id:
            sys.exit("Вкажіть ID квесту: quests accept ID")
        sid = find_state(app.sim, a.state) if a.state else None
        res = app.quest_accept(a.quest_id, state_id=sid)
        if res.get("error"):
            sys.exit(res["error"])
        q = res["quest"]
        print(f"Прийнято: {q.get('title', a.quest_id)} (ID {q.get('quest_id', a.quest_id)})")
        return
    if action == "complete":
        if not a.quest_id:
            sys.exit("Вкажіть ID квесту: quests complete ID")
        res = app.quest_complete(a.quest_id, success=not a.fail)
        if res.get("error"):
            sys.exit(res["error"])
        q = res["quest"]
        print(f"{'Успішно' if not a.fail else 'Провалено'}: {q.get('title', a.quest_id)} "
              f"(виплачено {q.get('paid_zm', 0)} зм)")
        return
    sid = find_state(app.sim, a.state) if a.state else None
    hooks = DT.generate_quest_hooks(app.sim, state_id=sid)
    print(f"Квестові гачки ({len(hooks)}):")
    for i, h in enumerate(hooks, 1):
        print(f"{i}. [{h['category']}] {h['title']} — {h['patron']} | Нагорода: {h['reward']} ({h['urgency']})")
        print(f"   {h['text']}")


def cmd_undo(a):
    res = get_app().undo()
    if res.get("error"):
        sys.exit(res["error"])
    ov = res["overview"]
    print(f"{res['message']} (поточна дата: {ov['date']})")


def cmd_province(a):
    sim = _load_sim()
    pid = find_province(sim, a.name)
    print(RP.province_text(sim, pid))


def cmd_config(a):
    app = get_app()
    if a.action == "set":
        if not a.key or a.value is None:
            sys.exit("Використання: config set КЛЮЧ ЗНАЧЕННЯ")
        res = app.set_config(key=a.key, value=a.value)
        if res.get("error"):
            sys.exit(res["error"])
        print(res["message"])
        print(f"{a.key} = {res['config'].get(a.key)}")
        return
    data = app.config_data()["config"]
    if a.key:
        if a.key not in data:
            sys.exit(f"Невідомий ключ: {a.key}")
        print(f"{a.key} = {data[a.key]}")
        return
    for k in sorted(data):
        print(f"{k} = {data[k]}")


def cmd_choice(a):
    app = get_app()
    res = app.apply_event_choice(a.uid, a.choice_id)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "Вибір застосовано")


def cmd_npc(a):
    app = get_app()
    sid = find_state(app.sim, a.state) if a.state else None
    res = app.generate_npc(state_id=sid, role=a.role)
    if res.get("error"):
        sys.exit(res["error"])
    n = res["npc"]
    print(f"{n['name']} — {n['role']} ({n['faction']}, {n['location']})")
    print(f"Риси: {', '.join(n.get('traits', []))}")
    print(f"Привід: {n.get('hook', '')}")


def cmd_shop(a):
    app = get_app()
    sim = app.sim
    b = find_burg(sim, a.city)
    retail = DT.city_retail_prices(sim, b["id"])
    q = str(a.item).strip().lower()
    item = next((it for it in retail["items"]
                 if str(it["id"]).lower() == q or str(it["name"]).lower() == q), None)
    if item is None:
        item = next((it for it in retail["items"] if q in str(it["name"]).lower()), None)
    if item is None:
        sys.exit("Товар не знайдено. Доступні ID: " + ", ".join(it["id"] for it in retail["items"]))
    res = app.shop_buy(b["id"], item["id"], a.qty)
    if res.get("error"):
        sys.exit(res["error"])
    r = res["receipt"]
    print(f"Куплено: {r['item']} ×{r['qty']} за {r['coins']} "
          f"({retail['burg_uk']}, залишилось {r['available']} шт.)")


def cmd_fork(a):
    res = get_app().fork(a.name)
    if res.get("error"):
        sys.exit(res["error"])
    print(f"{res['message']} (слот {res['slot']['id']})")


def cmd_build(a):
    app = get_app()
    if a.road is not None:
        res = app.build_road(a.road, target_kind=a.target_kind)
    else:
        if not a.city or not a.structure:
            sys.exit("Вкажіть місто та споруду (або --road EDGE_IDX)")
        b = find_burg(app.sim, a.city)
        res = app.build_structure(b["id"], a.structure)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "Збудовано")


def cmd_pact(a):
    app = get_app()
    x, y = find_state(app.sim, a.a), find_state(app.sim, a.b)
    res = app.set_pact(x, y, a.kind, active=not a.cancel)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "Пакт оновлено")


def cmd_party(a):
    app = get_app()
    act = a.action or "status"
    if act == "move":
        if not a.city:
            sys.exit("Вкажіть --city для переміщення партії")
        b = find_burg(app.sim, a.city)
        res = app.party_move(b["id"], mode=a.mode)
        if res.get("error"):
            sys.exit(res["error"])
        print(res["message"])
        print("Сцена:", res["scene"]["title"])
        return
    if act == "asset":
        if not a.kind:
            sys.exit("Вкажіть --kind для активу (caravan, ship, tavern, manor, workshop)")
        bid = find_burg(app.sim, a.city)["id"] if a.city else None
        res = app.party_asset(a.kind, burg_id=bid)
        if res.get("error"):
            sys.exit(res["error"])
        print(res["message"])
        return
    if act == "rep":
        if not a.state or a.delta is None:
            sys.exit("Вкажіть --state та --delta")
        sid = find_state(app.sim, a.state)
        res = app.party_update(rep_scope="state", rep_target=sid, rep_delta=a.delta)
        print(f"Репутація у {app.sim.sname(sid)}: {res['party']['reputation']['states'].get(str(sid), 0)}")
        return
    if act == "scene":
        bid = find_burg(app.sim, a.city)["id"] if a.city else None
        res = app.party_scene(burg_id=bid, kind=a.kind or "auto")
        if res.get("error"):
            sys.exit(res["error"])
        sc = res["scene"]
        print(f"[{sc['kind']}] {sc['title']}")
        print(sc["atmosphere"])
        for ch in sc.get("checks", []):
            print(" -", ch)
        return
    d = app.party_data()
    p = d["party"]
    print(f"Партія: {p['name']} (рівень {p['level']}) | Локація: {d['burg_uk']} ({d['state_uk']})")
    print(f"Золото: {p['gold_zm']} зм | Припаси: {p['supplies_days']} дн. | Спосіб руху: {p['mode']}")
    print(f"Активи ({len(p.get('assets', []))}): " + ", ".join(x["name"] for x in p.get("assets", [])) if p.get("assets") else "Активи: немає")


def cmd_sync_obsidian(a):
    app = get_app()
    if getattr(a, "file", None):
        if not os.path.isfile(a.file):
            sys.exit(f"Файл нотатки не знайдено: {a.file}")
        with open(a.file, encoding="utf-8") as f:
            txt = f.read()
        res = app.import_obsidian({"action": "apply", "files": [{"name": os.path.basename(a.file), "content": txt}]})
    elif getattr(a, "scan_all", False):
        res = app.import_obsidian({"action": "apply", "vault": a.vault or RP.DEFAULT_USER_VAULT})
    else:
        res = app.sync_obsidian(vault=a.vault)
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or f"Оновлено держав: {res.get('count', 0)}")


def cmd_foundry(a):
    app = get_app()
    bid = find_burg(app.sim, a.city)["id"] if a.city else None
    res = app.foundry_export_data(burg_id=bid, out_dir=a.out)
    print(f"Foundry VTT JSON експортовано у {res['out_dir']} "
          f"(NPC: {res['counts']['actors']}, крамниць: {res['counts']['shops']}, журналів: {res['counts']['journals']})")


def cmd_map_builder(a):
    from . import map_builder as MB
    app = get_app()
    act = a.mb_action
    if act == "create":
        res = app.create_custom_map(dict(
            name=a.name or "Новий Світ",
            template=a.template,
            states_count=a.states,
            burgs_count=a.burgs,
            continents=a.continents,
            width=a.width,
            height=a.height,
            year=a.year,
            era=a.era,
            seed=a.seed,
            save_to_library=not a.no_save,
        ))
    elif act == "add-state":
        res = app.world_entity("state", "create", dict(
            uk=a.name, name=a.name, gov_text=a.form, color=a.color,
            capital_name=a.capital_name, x=a.x, y=a.y, create_capital=bool(a.capital_name or (a.x is not None and a.y is not None)),
        ))
    elif act == "add-city":
        sid = find_state(app.sim, a.state) if a.state else next(iter(app.sim.states))
        res = app.world_entity("burg", "create", dict(
            uk=a.name, name=a.name, state=sid, x=a.x, y=a.y,
            pop=a.pop, capital=a.capital, port=a.port, create_market=True,
        ))
    elif act == "add-province":
        sid = find_state(app.sim, a.state) if a.state else next(iter(app.sim.states))
        bid = find_burg(app.sim, a.city)["id"] if a.city else app.sim.states[sid].get("capital")
        res = app.world_entity("province", "create", dict(uk=a.name, state=sid, burg=bid))
    elif act == "add-route":
        ba = find_burg(app.sim, a.src)["id"]
        bb = find_burg(app.sim, a.dst)["id"]
        res = app.world_entity("edge", "create", dict(burg_a=ba, burg_b=bb, kind=a.kind))
    elif act == "add-marker":
        res = app.world_entity("marker", "create", dict(name=a.name, type=a.type, x=a.x, y=a.y, notes=a.notes or ""))
    elif act == "import":
        if not a.file or not os.path.exists(a.file):
            sys.exit("Вкажіть існуючий JSON-файл через --file")
        with open(a.file, encoding="utf-8") as f:
            payload = json.load(f)
        res = app.import_custom_data(payload)
    elif act == "export":
        doc = MB.export_custom_map(app.sim, out_path=a.out)
        if not a.out:
            exp = app.export_map_data(save_name=a.name, save_to_library=True)
            print(f"Карту збережено у бібліотеку: {exp['saved_path']}")
        else:
            print(f"Карту експортовано у {a.out} ({len(doc['pack']['states']) - 1} держав)")
        return
    elif act == "from-image":
        if not a.file or not os.path.exists(a.file):
            sys.exit("Вкажіть існуючий файл зображення карти через --file")
        import base64
        with open(a.file, "rb") as f:
            raw_b64 = base64.b64encode(f.read()).decode("ascii")
        res_a = app.analyze_map_image(dict(
            filename=os.path.basename(a.file),
            content_b64=raw_b64,
            name=a.name,
            max_states=a.states,
            year=a.year,
            era=a.era,
            seed=a.seed,
        ))
        if res_a.get("error"):
            sys.exit(res_a["error"])
        res = app.finalize_map_image(dict(draft=res_a["draft"]))
    else:
        sys.exit(f"Невідома дія map-builder: {act}")
    if res.get("error"):
        sys.exit(res["error"])
    print(res.get("message") or "Готово.")


def cmd_setup(a):
    from . import image_mapper as IM_MAP

    print("=== Діагностика середовища Feria-Sim ===")
    pkgs = [
        ("PIL", "Pillow (зображення й прев’ю)"),
        ("numpy", "NumPy (векторизація)"),
        ("cv2", "OpenCV (сегментація карти зі скріна)"),
        ("shapely", "Shapely (полігони й кордони)"),
        ("lxml", "lxml (швидкий XML .map)"),
        ("orjson", "orjson (швидкий JSON)"),
        ("pydantic", "Pydantic (валідація)"),
    ]
    for mod, label in pkgs:
        try:
            __import__(mod)
            print(f"  [OK] {label}")
        except ImportError:
            print(f"  [--] {label} (не встановлено — див. pip install -e \".[all]\")")

    tess_dir = os.path.join(SAVE_DIR, "tessdata")
    if not getattr(a, "no_ocr", False):
        print("\n=== Налаштування Tesseract OCR (ukr+eng) ===")
        res = IM_MAP.setup_ocr_environment(install_tesseract=True, download_ukr=True, local_dir=tess_dir)
        st = res.get("status") or {}
        if res.get("ok"):
            print(f"  [OK] {res.get('message')}")
        else:
            print(f"  [!] {res.get('error')}")
            if st.get("path"):
                print(f"  Бінарник: {st['path']}, мови: {', '.join(st.get('langs') or []) or 'немає'}")
    else:
        st = IM_MAP.ocr_status(local_dir=tess_dir)
        print(f"\n=== OCR (перевірка без змін) ===\n  Tesseract: {st.get('path') or 'не знайдено'}, мови: {', '.join(st.get('langs') or []) or 'немає'}")

    print("\n=== Перевірка стартового світу ===")
    mode = web.ensure_initial_world(WORLD_FILE, JOURNAL_FILE)
    if mode == "existing":
        print(f"  [OK] Робочий світ уже готовий: {WORLD_FILE}")
    else:
        print(f"  [OK] Створено стартовий світ ({mode}) → {WORLD_FILE}")

    if getattr(a, "serve", False):
        print()
        web.run_server(
            WORLD_FILE,
            JOURNAL_FILE,
            host=getattr(a, "host", "127.0.0.1"),
            port=getattr(a, "port", 8765),
            open_browser=not getattr(a, "no_browser", False),
        )


def main(argv=None):
    p = argparse.ArgumentParser(prog="feria_sim", description="Симуляція економіки та подій світу Ферії")
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("init")
    s.add_argument("--map")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--year", type=int, default=LD.START_YEAR)
    s.add_argument("--era", default=LD.ERA_SHORT)
    s.set_defaults(f=cmd_init)
    s = sp.add_parser("run"); s.add_argument("--months", type=int, default=1); s.add_argument("--report", action="store_true")
    s.add_argument("--vault", default=None); s.add_argument("--digest", type=int, default=12); s.set_defaults(f=cmd_run)
    s = sp.add_parser("status"); s.set_defaults(f=cmd_status)
    s = sp.add_parser("state"); s.add_argument("name"); s.set_defaults(f=cmd_state)
    s = sp.add_parser("city"); s.add_argument("name"); s.set_defaults(f=cmd_city)
    s = sp.add_parser("price"); s.add_argument("good"); s.add_argument("--top", type=int, default=5); s.set_defaults(f=cmd_price)
    s = sp.add_parser("events"); s.add_argument("--last", type=int, default=20); s.add_argument("--kind"); s.set_defaults(f=cmd_events)
    s = sp.add_parser("wars"); s.set_defaults(f=cmd_wars)
    s = sp.add_parser("fire"); s.add_argument("key"); s.add_argument("--target"); s.add_argument("--sev", type=int); s.set_defaults(f=cmd_fire)
    s = sp.add_parser("declare"); s.add_argument("a"); s.add_argument("b"); s.set_defaults(f=cmd_declare)
    s = sp.add_parser("peace"); s.add_argument("a"); s.add_argument("b"); s.set_defaults(f=cmd_peace)
    s = sp.add_parser("set"); s.add_argument("state"); s.add_argument("field"); s.add_argument("value"); s.set_defaults(f=cmd_set)
    s = sp.add_parser("config", help="Перегляд і зміна налаштувань симуляції")
    s.add_argument("action", choices=("get", "set"))
    s.add_argument("key", nargs="?")
    s.add_argument("value", nargs="?")
    s.set_defaults(f=cmd_config)
    s = sp.add_parser("choice", help="Застосувати вибір наслідку активної події")
    s.add_argument("uid"); s.add_argument("choice_id"); s.set_defaults(f=cmd_choice)
    s = sp.add_parser("npc", help="Згенерувати персонажа для сесії")
    s.add_argument("--state", default=None); s.add_argument("--role", default=None); s.set_defaults(f=cmd_npc)
    s = sp.add_parser("shop", help="Купити товар у роздрібній крамниці міста")
    s.add_argument("city"); s.add_argument("item"); s.add_argument("--qty", type=int, default=1); s.set_defaults(f=cmd_shop)
    s = sp.add_parser("fork", help="Створити гілку-знімок поточного світу")
    s.add_argument("name"); s.set_defaults(f=cmd_fork)
    s = sp.add_parser("report"); s.add_argument("--vault", default=None); s.set_defaults(f=cmd_report)
    s = sp.add_parser("serve", help="Запустити веб-панель симуляції")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--vault", default=None)
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(f=cmd_serve)
    s = sp.add_parser("retail", help="Роздрібні D&D-ціни у місті"); s.add_argument("city"); s.set_defaults(f=cmd_retail)
    s = sp.add_parser("route", help="Маршрут і небезпека подорожі між містами")
    s.add_argument("src"); s.add_argument("dst")
    s.add_argument("--mode", choices=("foot", "wagon", "horse", "ship"), default="foot")
    s.set_defaults(f=cmd_route)
    s = sp.add_parser("quests", help="Дошка квестів: перегляд, прийняття, завершення")
    s.add_argument("action", nargs="?", choices=("accept", "complete"))
    s.add_argument("quest_id", nargs="?")
    s.add_argument("--state", default=None)
    s.add_argument("--fail", action="store_true")
    s.set_defaults(f=cmd_quests)
    s = sp.add_parser("undo", help="Відкотити останній крок симуляції"); s.set_defaults(f=cmd_undo)
    s = sp.add_parser("province", help="Паспорт провінції, її лор та намісник"); s.add_argument("name"); s.set_defaults(f=cmd_province)
    s = sp.add_parser("build", help="Збудувати міську споруду або модернізувати дорогу")
    s.add_argument("city", nargs="?"); s.add_argument("structure", nargs="?")
    s.add_argument("--road", type=int, default=None); s.add_argument("--target-kind", default=None)
    s.set_defaults(f=cmd_build)
    s = sp.add_parser("pact", help="Укласти або розірвати дипломатичний пакт (alliance, trade_pact, embargo)")
    s.add_argument("kind", choices=("alliance", "trade_pact", "embargo"))
    s.add_argument("a"); s.add_argument("b"); s.add_argument("--cancel", action="store_true")
    s.set_defaults(f=cmd_pact)
    s = sp.add_parser("party", help="Управління D&D-партією на карті світу")
    s.add_argument("action", nargs="?", choices=("status", "move", "asset", "rep", "scene"), default="status")
    s.add_argument("--city", default=None); s.add_argument("--mode", default=None)
    s.add_argument("--kind", default=None); s.add_argument("--state", default=None)
    s.add_argument("--delta", type=int, default=None)
    s.set_defaults(f=cmd_party)
    s = sp.add_parser("sync-obsidian", help="Імпортувати ручні правки або довільні нотатки з Obsidian у світ")
    s.add_argument("--vault", default=None)
    s.add_argument("--file", default=None, help="Імпортувати конкретний .md файл Obsidian")
    s.add_argument("--scan-all", action="store_true", help="Сканувати всі .md нотатки сховища й підтягнути держави/міста/NPC/квести")
    s.set_defaults(f=cmd_sync_obsidian)
    s = sp.add_parser("foundry", help="Експортувати JSON-пакети для Foundry VTT")
    s.add_argument("--out", default=None); s.add_argument("--city", default=None)
    s.set_defaults(f=cmd_foundry)
    s = sp.add_parser("map-builder", help="Конструктор власних карт і даних світу")
    s.add_argument("mb_action", choices=("create", "add-state", "add-city", "add-province", "add-route", "add-marker", "import", "export", "from-image"))
    s.add_argument("--name", default=None)
    s.add_argument("--template", choices=("procedural", "blank"), default="procedural")
    s.add_argument("--states", type=int, default=6)
    s.add_argument("--burgs", type=int, default=24)
    s.add_argument("--continents", type=int, default=2)
    s.add_argument("--width", type=int, default=1652)
    s.add_argument("--height", type=int, default=924)
    s.add_argument("--year", type=int, default=1000)
    s.add_argument("--era", default=LD.ERA_SHORT)
    s.add_argument("--seed", type=int, default=42)
    s.add_argument("--no-save", action="store_true")
    s.add_argument("--form", default="Королівство")
    s.add_argument("--color", default=None)
    s.add_argument("--capital-name", default=None)
    s.add_argument("--state", default=None)
    s.add_argument("--city", default=None)
    s.add_argument("--src", "--a", dest="src", default=None)
    s.add_argument("--dst", "--b", dest="dst", default=None)
    s.add_argument("--kind", default="road")
    s.add_argument("--type", default="ruins")
    s.add_argument("--notes", default="")
    s.add_argument("--x", type=float, default=None)
    s.add_argument("--y", type=float, default=None)
    s.add_argument("--pop", type=float, default=10.0)
    s.add_argument("--capital", action="store_true")
    s.add_argument("--port", action="store_true")
    s.add_argument("--file", default=None)
    s.add_argument("--out", default=None)
    s.set_defaults(f=cmd_map_builder)
    s = sp.add_parser("setup", help="Автоматичне налаштування середовища, OCR (ukr+eng) та стартового світу")
    s.add_argument("--no-ocr", action="store_true", help="Лише перевірити OCR без завантаження")
    s.add_argument("--serve", action="store_true", help="Одразу запустити веб-панель після сетапу")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(f=cmd_setup)
    a = p.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
