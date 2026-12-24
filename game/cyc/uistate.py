"""Everything the game window shows, as one JSON-friendly snapshot.

The window never changes the game directly: it shows this snapshot and sends
ordinary game commands (the same ones you can type). That keeps single
player, the host and players who join a multiplayer game identical."""
import math

from . import VERSION, data, world, bank, calc, taxes, geography, company as co
from .util import fmt_day, date_of, add_workdays, days_too_late

TRIM = {"inbox": 150, "outbox": 60, "ledger": 120}


def _tools():
    from . import commands_rental
    return {k: dict(v, rent=commands_rental.tool_rent(k)) for k, v in data.TOOLS.items()}


def static_data():
    """Catalogues and the country: the same for every player of this version."""
    return {
        "version": VERSION, "country": data.COUNTRY,
        "fields": data.FIELDS, "root_fields": data.ROOT_FIELDS, "jobs": data.JOBS, "tools": _tools(),
        "vehicles": data.VEHICLES, "categories": data.CATEGORIES, "courses": data.COURSES,
        "regulations": {k: {"name": v["name"], "on": v["on"], "prepare": v.get("prepare", "")} for k, v in data.REGULATIONS.items()},
        "suppliers": {k: {"name": v["name"], "sells": v["sells"], "fields": v.get("fields"), "lead": v["lead"],
                          "stock_days": data.SUPPLY.get(k, {}).get("stock_days")} for k, v in data.SUPPLIERS.items()},
        "cities": data.CITIES, "city_size": data.CITY_SIZE, "lez": data.LEZ_CITIES, "default_city": data.DEFAULT_CITY,
        "layouts": {city: geography.layout(city) for city in data.CITIES},
        "loan_terms": bank.TERMS, "wages": data.WAGES,
    }


def _alerts(g, pid):
    from .engine import COMMANDS
    try:
        text = COMMANDS["status"](g, pid, g.active(pid), [], "")
    except Exception:
        return []
    if "Attention:" not in text:
        return []
    lines = text.split("Attention:", 1)[1].split("\n")[1:]
    return [l.strip()[2:] for l in lines if l.strip().startswith("- ")]


def _wo_days(wo):
    job = data.JOBS[wo["job"]]
    left = max(0.0, wo["hours_total"] - wo["hours_done"])
    crew = max(1, len(wo["crew"]) or job["crew"])
    return max(1, int(math.ceil(left / (7.0 * crew))))


def _company(g, pid, comp):
    day = g.s["day"]
    out = {k: v for k, v in comp.items() if k not in TRIM and k not in ("events", "tax", "bank")}
    for k, n in TRIM.items():
        out[k] = comp.get(k, [])[-n:]
    reqs = {}
    for rid, r in comp["requests"].items():
        r = dict(r)
        if r["status"] in ("open", "quoted"):
            try:
                r["_fair"] = round(co.request_fair(g, r))
            except Exception:
                r["_fair"] = None
            r["_banned"] = world.job_banned(g, r["job"])
        from .util import add_months
        r["_accept_until"] = add_months(r["desired"], 1)
        reqs[rid] = r
    out["requests"] = reqs
    calcs = {}
    for cid, cl in comp["calcs"].items():
        cl = dict(cl)
        cost, price, margin = calc.totals(cl)
        cl.update({"_cost": cost, "_price": price, "_margin": round(margin, 1), "_status": calc.status_of(comp, cl)})
        if cl["status"] == "draft" and cl["request"] in comp["requests"]:
            try:
                cl["_probs"] = calc.checklist(g, comp, cl)
            except Exception:
                cl["_probs"] = []
        calcs[cid] = cl
    out["calcs"] = calcs
    wos = {}
    busy = {}
    for wid, w in comp["workorders"].items():
        w = dict(w)
        if w["status"] in ("planning", "scheduled", "in_progress"):
            try:
                bl, _, _ = co.wo_blockers(g, comp, comp["workorders"][wid], max(day, w["scheduled"] or day))
            except Exception:
                bl = []
            w["_blockers"] = bl
            from . import scheduling as sch
            w["_hours"] = sch.hours_needed(g, comp, comp["workorders"][wid])
            w["_days"] = max(1, int(math.ceil(w["_hours"] / float(sch.HOURS))))
            w["_slots"] = sch.slots(g, comp, comp["workorders"][wid])
            w["_mat"] = sch.materials_day(comp, w)
            w["_missed"] = co.missed_open(w, day)
            agreed = co.wanted_day(w)
            w["_agreed"] = agreed
            w["_late"] = days_too_late(w["scheduled"], agreed) if w["scheduled"] is not None else 0
            if w["_slots"]:
                w["_end"] = w["_slots"][-1][0]
            for e in w["crew"]:
                busy.setdefault(e, []).append(wid)
        wos[wid] = w
    out["workorders"] = wos
    emps = {}
    for eid, e in comp["employees"].items():
        e = dict(e)
        e["_busy"] = busy.get(eid, [])
        e["perf"] = e.get("perf", [])[-10:]
        emps[eid] = e
    out["employees"] = emps
    b = bank.state(comp)
    grade, offs, limit = bank.offers(g, comp)
    out["bank"] = dict(b, rating=grade, offers=offs, limit=limit, debt=round(bank.debt(comp), 2))
    t = taxes.state(comp)
    out["tax"] = {"returns": t["returns"], "bills": t["bills"], "accountant": t.get("accountant"),
                  "late_count": t.get("late_count", 0), "liabilities": round(taxes.liabilities(comp), 2)}
    out["_monthly"] = co.monthly_costs(g, comp)
    out["_valuation"] = round(co.valuation(g, comp))
    out["_credit_hold"] = co.credit_hold(g, comp)
    from . import commands_stock
    out["_stock"] = commands_stock.overview(g, comp)
    from . import commands_customer
    out["_swaps"] = {w["id"]: [o["id"] for o in commands_customer.swap_candidates(g, comp, w)]
                     for w in comp["workorders"].values() if commands_customer.open_request(w)}
    for r in out["_stock"]:
        r["free"] = commands_stock.free_stock(comp, r["id"])
    from . import commands_workshop as cw, commands_temp as ct, commands_valuation as cv
    out["_workshop"] = {"designs": cw.overview(g, comp), "sales": cw.state(comp)["sales"][-40:],
                        "can": [{"cat": k, "name": data.CATEGORIES[k]["name"], "market": cw.market_price(g, k), "hours": cw.unit_hours(g, k),
                                 "dev": {q: cw.dev_cost(g, k, q) for q in cw.QUALITY}, "parts": {q: round(cw.market_price(g, k) * v[0], 2) for q, v in cw.QUALITY.items()}}
                                for k in cw.can_design(comp)]}
    out["_temp_pool"] = list(ct.pool(g, comp).values())
    out["_agency"] = ct.AGENCY
    out["_valuation_fees"] = {b["id"]: cv.fee(b["asking"]) for b in g.s["world"]["market"].values()}
    out["_valuation_fees"].update({x["id"]: cv.fee(co.valuation(g, x)) for x in g.s["companies"].values() if x["owner"] != comp["owner"]})
    from . import commands_collect, commands_court
    invs = {}
    for iid, inv in comp["invoices"].items():
        if inv["status"] in ("sent", "collector", "partly paid", "written off"):
            inv = dict(inv, _ignored=commands_collect.ignored(inv, g.s["day"]), _collect=commands_collect.why_not(g, inv),
                       _court=commands_court.why_not(g, inv), _owed=commands_court.outstanding(inv))
        invs[iid] = inv
    out["invoices"] = invs
    from . import commands_customer
    out["contracts"] = {k: dict(mc, _debts=[i["id"] for i in commands_customer.debts(g, comp, mc["customer"])])
                        for k, mc in comp["contracts"].items()}
    out["_alerts"] = _alerts(g, pid)
    out["_unlockable"] = [f for f, x in data.FIELDS.items()
                          if f not in comp["fields"] and all(r in comp["fields"] for r in x["requires"])]
    out["_distances"] = {city: world.distance(comp["hq"], city) for city in data.CITIES}
    return out


def snapshot(g, pid):
    day = g.s["day"]
    w = g.s["world"]
    p = g.s["players"].get(pid)
    comp = g.active(pid)
    names = {k: v["name"] for k, v in g.s["players"].items()}
    companies = []
    for x in g.s["companies"].values():
        companies.append({"id": x["id"], "name": x["name"], "owner": x["owner"], "owner_name": names.get(x["owner"], x["owner"]),
                          "hq": x["hq"], "fields": x["fields"], "reputation": round(x["reputation"]),
                          "staff": len(x["employees"]), "value": round(co.valuation(g, x)),
                          "mine": x["owner"] == pid})
    from . import supply
    products = {}
    for k, m in w["products"].items():
        left = supply.left(g, m) if m["status"] == "discontinued" else None
        if m["status"] != "discontinued" or left or day - (m.get("discontinue_day") or 0) < 120:
            products[k] = dict(m, _price=world.product_price(g, m), _left=left)
    ws = bank.world_state(g)
    market = [{"id": b["id"], "name": b["name"], "fields": b.get("fields", []), "city": b.get("city"),
               "asking": b.get("asking"), "staff": len(b.get("employees", {})), "reputation": b.get("reputation")}
              for b in w.get("market", {}).values()]
    mine = set(x["id"] for x in g.s["companies"].values() if x["owner"] == pid)
    offers = [o for o in w.get("offers", {}).values() if o.get("buyer") in mine or o.get("target") in mine or o.get("by") == pid]
    tenders = []
    for t in w.get("tenders", {}).values():
        if t["status"] == "open" or day - t.get("deadline", day) < 30:
            tt = {k: v for k, v in t.items() if k != "bids"}
            tt["_my_bid"] = next((v for k, v in t.get("bids", {}).items() if k in mine), None)
            tt["_bids"] = len(t.get("bids", {}))
            tenders.append(tt)
    snap = {
        "version": VERSION, "day": day, "date": fmt_day(day), "weekday": date_of(day).strftime("%A"),
        "mode": g.s["mode"], "pid": pid, "player": p["name"] if p else pid,
        "ready": bool(p and p.get("ready")),
        "waiting": g.ready_status() if g.s["mode"] == "multi" else [],
        "players": [{"id": k, "name": v["name"], "online": k in g.connected, "ready": v.get("ready", False),
                     "companies": len(v["companies"])} for k, v in g.s["players"].items()],
        "group": [{"id": x["id"], "name": x["name"], "active": p is not None and x["id"] == p.get("active")}
                  for x in g.s["companies"].values() if x["owner"] == pid],
        "companies": companies,
        "world": {
            "news": w["news"][-80:], "regs": {k: v for k, v in w["regs"].items()},
            "products": products, "tenders": tenders, "market": market, "offers": offers,
            "base_rate": ws["base"], "rate_history": ws["history"],
            "contractors": w.get("contractors", {}),
        },
        "company": _company(g, pid, comp) if comp else None,
    }
    return snap
