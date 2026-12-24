"""The shared world: regulations, product lifecycles, businesses for sale and
public tenders. Everything here is public information that all players see."""
import random

from . import data
from .util import add_workdays, date_of, fmt_day, money, business_name, person_name, c

CAT_CODES = {k: data.CAT_CODE.get(k) or ("".join(p[0] for p in k.split("_")).upper() if "_" in k else k[:2].upper())
             for k in data.CATEGORIES}


# ------------------------------------------------------------------ setup
def init_world(g):
    w = g.s["world"]
    w.setdefault("regs", {rid: {"active": False, "until": None, "since": None} for rid in data.REGULATIONS})
    w.setdefault("products", {})
    w.setdefault("market", {})
    w.setdefault("tenders", {})
    w.setdefault("news", [])
    w.setdefault("offers", {})
    have = set(m["category"] for m in w["products"].values())
    if True:                       # new categories also reach older saves
        for cat, info in data.CATEGORIES.items():
            if cat in have:
                continue
            for brand in info["brands"]:
                gen = random.randint(2, 4)
                old = _new_model(g, cat, brand, gen - 1, -random.randint(200, 500))
                cur = _new_model(g, cat, brand, gen, -random.randint(10, 150))
                # some older generations are already at end of life
                if random.random() < 0.5:
                    old["status"] = "eol"
                    old["discontinue_day"] = random.randint(40, 330)
                else:
                    old["status"] = "discontinued"
                    old["discontinue_day"] = -random.randint(1, 60)
                cur["cost"] = max(cur["cost"], old["cost"])
    from .geography import migrate_city
    for b in w["market"].values():
        b["city"] = migrate_city(b["city"])
    for t in w["tenders"].values():
        t["city"] = migrate_city(t["city"])
    while len(w["market"]) < 5:
        _new_market_business(g)


def _new_model(g, cat, brand, gen, released):
    info = data.CATEGORIES[cat]
    lo, hi = info["lead"]
    mid = g.new_id("M")
    m = {"id": mid, "category": cat, "brand": brand, "gen": gen,
         "name": "%s %s-%d" % (brand, CAT_CODES[cat], gen),
         "cost": round(info["cost"] * random.uniform(0.85, 1.2) * (1 + 0.04 * gen)),
         "lead": random.randint(lo, hi), "released": released,
         "status": "active", "discontinue_day": None}
    g.s["world"]["products"][mid] = m
    return m


# ------------------------------------------------------------------ queries
def active_regs(g):
    return [rid for rid, r in g.s["world"]["regs"].items() if r["active"]]


def reg_effect(g, key):
    """Collect an effect across all active regulations."""
    out = {} if key in ("demand", "tolerance", "cert", "tool") else ([] if key == "ban" else 1.0)
    for rid in active_regs(g):
        eff = data.REGULATIONS[rid].get(key)
        if eff is None:
            continue
        if isinstance(out, dict):
            for k, v in eff.items():
                if key in ("demand", "tolerance"):
                    out[k] = out.get(k, 1.0) * v
                else:
                    out[k] = v
        elif isinstance(out, list):
            out.extend(eff)
        elif isinstance(eff, bool):
            out = True
        else:
            out *= eff
    return out


def lez_active(g):
    return any(data.REGULATIONS[r].get("lez") for r in active_regs(g))


def product_price(g, model):
    return round(model["cost"] * reg_effect(g, "product"))


def orderable_models(g, cat):
    return [m for m in g.s["world"]["products"].values()
            if m["category"] == cat and m["status"] in ("active", "eol")]


def newest_model(g, cat, brand=None):
    ms = [m for m in orderable_models(g, cat) if brand is None or m["brand"] == brand]
    ms = [m for m in ms if m["status"] == "active"] or ms
    return max(ms, key=lambda m: (m["gen"], m["released"])) if ms else None


def successor(g, model):
    """Best replacement for a model: the newest active model, preferably of the same brand."""
    ms = [m for m in g.s["world"]["products"].values()
          if m["category"] == model["category"] and m["status"] == "active" and m["id"] != model["id"]]
    if not ms:
        return newest_model(g, model["category"])
    same = [m for m in ms if m["brand"] == model["brand"]]
    return max(same or ms, key=lambda m: (m["gen"], m["released"]))


def job_requirements(g, job_id):
    """Return (certs, tools) needed for a job, including regulation extras."""
    job = data.JOBS[job_id]
    certs = {data.FIELDS[job["field"]]["cert"]}
    tools = set(job["tools"])
    rc, rt = reg_effect(g, "cert"), reg_effect(g, "tool")
    keys = [job["field"]] + (["roof"] if job.get("roof") else []) + (["fgas"] if job.get("fgas") else [])
    for k in keys:
        if k in rc:
            certs.add(rc[k])
        if k in rt:
            tools.add(rt[k])
    return certs, tools


def job_banned(g, job_id):
    return job_id in reg_effect(g, "ban")


def fair_price(g, job_id, model_id=None, qty=None):
    job = data.JOBS[job_id]
    qty = qty or job.get("qty", 1)
    prod = 0
    if job["system"]:
        m = g.s["world"]["products"].get(model_id) if model_id else newest_model(g, job["system"])
        if m:
            prod = product_price(g, m) * qty
    return data.job_hours(job_id, qty) * data.HOURLY_MARKET_RATE + prod * 1.25 + data.job_materials(job_id, qty) * 1.2


def distance(a, b):
    (x1, y1), (x2, y2) = data.CITIES[a], data.CITIES[b]
    return max(5, int(((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5 * 1.25))


# ------------------------------------------------------------------ announcements
def notice_day(day):
    """The same date NOTICE_MONTHS calendar months later (or the last day of that month)."""
    import calendar
    import datetime
    d = date_of(day)
    m = d.month - 1 + data.NOTICE_MONTHS
    y, m = d.year + m // 12, m % 12 + 1
    target = datetime.date(y, m, min(d.day, calendar.monthrange(y, m)[1]))
    return day + (target - d).days


def upcoming_regs(g):
    """Announced regulations that are not in force yet: [(rid, starts)]."""
    return sorted(((rid, r["starts"]) for rid, r in g.s["world"]["regs"].items() if not r["active"] and r.get("starts") is not None),
                  key=lambda x: x[1])


def _activate(g, r, reg, day, announced=None):
    r["active"] = True
    r["since"] = day
    r["until"] = day + random.randint(*reg["dur"])
    g.news(c("NEW REGULATION", "yellow", "b") + " %s: %s%s" % (
        reg["name"], reg["on"], " (announced %s)" % fmt_day(announced) if announced is not None else ""), important=True)


def _notice_mail(g, reg, starts, left):
    from . import company as co
    subject = ("New regulation from %s: %s" if left > 30 else "Reminder: %s - %s") % (fmt_day(starts), reg["name"])
    for comp in g.s["companies"].values():
        if comp.get("bankrupt"):
            continue
        body = "The government of %s announces: %s\n\nIt comes into force on %s (in %d days).\n\nWhat you can do now: %s" % (
            data.COUNTRY, reg["on"], fmt_day(starts), left, reg.get("prepare", "-"))
        if reg.get("lez"):
            combustion = [v["id"] for v in comp["vehicles"].values() if not data.VEHICLES[v["type"]].get("electric")]
            if combustion:
                body += "\n\nYour vans that are not electric: %s. Zero-emission cities: %s." % (
                    ", ".join(combustion), ", ".join(data.LEZ_CITIES))
        co.mail(g, comp, "Government of %s" % data.COUNTRY, subject, body)
        g.company_event(comp, c("REGULATION", "yellow") + " %s from %s (in %d days). %s" % (reg["name"], fmt_day(starts), left, reg.get("prepare", "")))


# ------------------------------------------------------------------ daily tick
def world_day(g, day):
    w = g.s["world"]
    # regulations switch on and are reverted again later
    for rid, r in w["regs"].items():
        reg = data.REGULATIONS[rid]
        if r["active"] and day >= r["until"]:
            r["active"] = False
            r["until"] = None
            g.news(c("REGULATION REVERTED", "yellow", "b") + " %s: %s" % (reg["name"], reg["off"]), important=True)
        elif not r["active"] and r.get("starts") is not None:
            left = r["starts"] - day
            if left <= 0:
                announced = r.pop("announced", None)
                r.pop("starts")
                _activate(g, r, reg, day, announced)
            elif left in (30, 7):
                g.news(c("REGULATION REMINDER", "yellow", "b") + " %s comes into force in %d days (%s). %s" % (
                    reg["name"], left, fmt_day(r["starts"]), reg.get("prepare", "")), important=True)
                _notice_mail(g, reg, r["starts"], left)
        elif not r["active"] and day > 15 and random.random() < reg["chance"]:
            if reg.get("notice"):
                r["announced"] = day
                r["starts"] = notice_day(day)
                g.news(c("REGULATION ANNOUNCED", "yellow", "b") + " From %s: %s %s" % (
                    fmt_day(r["starts"]), reg["on"], reg.get("prepare", "")), important=True)
                _notice_mail(g, reg, r["starts"], r["starts"] - day)
            else:
                _activate(g, r, reg, day)

    # product lifecycle: new generations come out, old ones are discontinued
    for m in list(w["products"].values()):
        if m["status"] == "eol" and m["discontinue_day"] - day in (90, 30):
            _eol_mail(g, m, day, reminder=True)
        if m["status"] == "eol" and day >= m["discontinue_day"]:
            m["status"] = "discontinued"
            succ = successor(g, m)
            g.news(c("DISCONTINUED", "red") + " %s (%s) can no longer be ordered.%s" % (
                m["name"], data.CATEGORIES[m["category"]]["name"],
                " Successor: %s [%s]" % (succ["name"], succ["id"]) if succ else ""))
    for cat, info in data.CATEGORIES.items():
        if random.random() < 0.006:
            brand = random.choice(info["brands"])
            gens = [m["gen"] for m in w["products"].values() if m["category"] == cat and m["brand"] == brand]
            gen = (max(gens) if gens else 0) + 1
            new = _new_model(g, cat, brand, gen, day)
            olds = [m for m in w["products"].values() if m["category"] == cat and m["brand"] == brand
                    and m["status"] == "active" and m["id"] != new["id"]]
            for o in olds:
                new["cost"] = max(new["cost"], round(o["cost"] * random.uniform(1.0, 1.1)))
            g.news(c("NEW SYSTEM", "green") + " %s released: %s [%s], %s, lead time %d working days." % (
                brand, new["name"], new["id"], money(product_price(g, new)), new["lead"]))
            for o in olds:
                announce_eol(g, o, day, "replaced by the new %s" % new["name"])
    # sometimes a supplier stops a product line or component without a direct successor
    if random.random() < 0.004:
        cands = [m for m in w["products"].values() if m["status"] == "active"
                 and sum(1 for x in w["products"].values() if x["category"] == m["category"] and x["status"] == "active") >= 3]
        if cands:
            announce_eol(g, random.choice(cands), day, "the manufacturer stops producing a key component")

    # businesses for sale
    for bid, b in list(w["market"].items()):
        if random.random() < 0.004:
            del w["market"][bid]
            g.news("%s was bought by an outside investor and is no longer for sale." % b["name"])
    if len(w["market"]) < 4 or (len(w["market"]) < 8 and random.random() < 0.01):
        b = _new_market_business(g)
        g.news(c("FOR SALE", "magenta") + " %s (%s, %d staff) is for sale, asking %s." % (
            b["name"], ", ".join(data.FIELDS[f]["name"] for f in b["fields"]), len(b["employees"]), money(b["asking"])))

    from . import bank, b2b, supply
    bank.world_day(g, day)
    b2b.world_day(g, day)
    supply.daily(g, day)
    # public tenders
    open_t = [t for t in w["tenders"].values() if t["status"] == "open"]
    if len(open_t) < 3 and day > 5 and random.random() < 0.04:
        _new_tender(g, day)
    for t in open_t:
        if day >= t["deadline"]:
            _resolve_tender(g, t, day)


def announce_eol(g, m, day, reason):
    """Suppliers announce a discontinuation one year in advance."""
    m["status"] = "eol"
    m["discontinue_day"] = day + 365
    g.news(c("END OF LIFE", "yellow") + " %s will be discontinued on %s (%s)." % (m["name"], fmt_day(m["discontinue_day"]), reason))
    _eol_mail(g, m, day, reason=reason)


def _eol_mail(g, m, day, reason="", reminder=False):
    from .company import mail
    fields = {j["field"] for j in data.JOBS.values() if j["system"] == m["category"]}
    succ = successor(g, m)
    for comp in g.s["companies"].values():
        if not fields & set(comp["fields"]):
            continue
        stock = comp["inventory"].get(m["id"], 0)
        open_wos = [w["id"] for w in comp["workorders"].values() if w.get("model") == m["id"]
                    and w["status"] in ("planning", "scheduled") and not w["po"] and not w["materials_ready"]]
        days_left = m["discontinue_day"] - day
        body = ("%s\n\n%s will no longer be supplied after %s (%d days from now)%s.\n"
                "You can still order it until then (a last-time buy for spare parts or open jobs).\n%s%s%s" % (
                    "REMINDER - end of life" if reminder else "Product termination notice",
                    m["name"], fmt_day(m["discontinue_day"]), days_left, (" because " + reason) if reason else "",
                    ("Recommended successor: %s [%s].\n" % (succ["name"], succ["id"])) if succ and succ["id"] != m["id"] else "",
                    ("You have %d in stock. Sell what you do not need: 'sellstock %s' (or Sell in the stock room).\n" % (stock, m["id"])) if stock else "",
                    ("Work orders that still need this product: %s\n" % ", ".join(open_wos)) if open_wos else ""))
        mail(g, comp, "%s product management (via TechWholesale BV)" % m["brand"],
             "%s: %s discontinued per %s" % ("Reminder" if reminder else "End of life notice", m["name"], fmt_day(m["discontinue_day"])), body)


# ------------------------------------------------------------------ market
def _new_market_business(g):
    from .company import make_employee
    field = random.choice(list(data.FIELDS))
    fields = []

    def add(f):
        for p in data.FIELDS[f]["requires"]:
            add(p)
        if f not in fields:
            fields.append(f)
    add(field)
    certs = [data.FIELDS[f]["cert"] for f in fields]
    emps = {}
    for i in range(random.randint(2, 7)):
        role = "technician" if i < 2 or random.random() < 0.6 else "apprentice"
        e = make_employee(g, role, random.randint(1, 4), certs if role == "technician" else certs[:1])
        emps[e["id"]] = e
    tools = {}
    for jid, job in data.JOBS.items():
        if job["field"] in fields:
            for t in job["tools"]:
                tools[t] = max(tools.get(t, 0), random.randint(1, 2))
    vehicles = {}
    for _ in range(random.randint(1, 3)):
        vt = random.choice(["small_van", "large_van", "ev_van", "box_truck"])
        vid = g.new_id("V")
        vehicles[vid] = {"id": vid, "type": vt, "status": "active", "rental_until": None, "bought": 0}
    rep = random.randint(30, 80)
    cash = random.randint(5, 40) * 1000
    value = cash + sum(data.VEHICLES[v["type"]]["price"] * 0.6 for v in vehicles.values()) + \
        sum(data.TOOLS[t]["price"] * q * 0.5 for t, q in tools.items()) + \
        sum(4000 + 2000 * e["skill"] for e in emps.values()) + rep * 900 + \
        sum(data.FIELDS[f]["license"] for f in fields)
    bid = g.new_id("BIZ")
    b = {"id": bid, "name": "%s %s" % (random.choice(["Van", "De", "Firma", "Bureau"]) if random.random() < 0.3 else "",
                                         business_name().split()[0] + " " + random.choice(
                                             ["Techniek", "Installations", "Services", "Systems", "Engineering"])),
         "fields": fields, "employees": emps, "tools": tools, "vehicles": vehicles,
         "reputation": rep, "cash": cash, "asking": int(value * random.uniform(1.1, 1.4) / 1000) * 1000,
         "city": random.choice(list(data.CITIES))}
    b["name"] = b["name"].strip()
    g.s["world"]["market"][bid] = b
    return b


# ------------------------------------------------------------------ tenders
def _new_tender(g, day):
    jobs = [j for j, v in data.JOBS.items() if v["w_biz"] > 0]
    jid = random.choice(jobs)
    job = data.JOBS[jid]
    n = random.randint(3, 8)
    city = random.choice(list(data.CITIES))
    issuer = random.choice(["Municipality of %s" % city, "%s Housing Association" % city,
                            "Province office %s" % city, "%s University" % city, "%s Hospital" % city])
    model = newest_model(g, job["system"]) if job["system"] else None
    fair = fair_price(g, jid, model["id"] if model else None) * n
    tid = g.new_id("T")
    t = {"id": tid, "issuer": issuer, "job": jid, "units": n, "city": city,
         "model": model["id"] if model else None,
         "title": "%s: %s at %d locations" % (issuer, job["name"], n),
         "deadline": add_workdays(day, random.randint(8, 15)), "reserve": round(fair * 1.3),
         "fair": round(fair), "bids": {}, "status": "open", "winner": None, "price": None}
    g.s["world"]["tenders"][tid] = t
    g.news(c("TENDER", "cyan", "b") + " [%s] %s. Field: %s. Bids close %s. Use 'tenders' and 'bid'." % (
        tid, t["title"], data.FIELDS[job["field"]]["name"], fmt_day(t["deadline"])), important=True)


def _resolve_tender(g, t, day):
    npc = t["fair"] * random.uniform(0.9, 1.25)
    t["status"] = "closed"
    best = None
    for cid, price in t["bids"].items():
        if cid in g.s["companies"] and price <= t["reserve"] and price <= npc:
            if best is None or price < best[1]:
                best = (cid, price)
    if not best:
        g.news("TENDER %s awarded to an outside contractor for %s." % (t["id"], money(npc)))
        t["winner"] = "outside contractor"
        t["price"] = round(npc)
        return
    cid, price = best
    comp = g.s["companies"][cid]
    t["winner"] = comp["name"]
    t["price"] = price
    g.news(c("TENDER WON", "green", "b") + " %s won %s for %s." % (comp["name"], t["title"], money(price)))
    from .company import add_customer, create_workorder
    cust = add_customer(g, comp, t["issuer"], "business", t["city"],
                        contact=person_name(), notes="Public tender %s" % t["id"])
    job = data.JOBS[t["job"]]
    wo = create_workorder(g, comp, cust["id"], t["job"], t["model"], (job.get("qty", 1)) * t["units"],
                          price, add_workdays(day, 20), quote=None)
    wo["hours_total"] = job["hours"] * t["units"]
    g.company_event(comp, "You won tender %s! Work order %s created for %s." % (t["id"], wo["id"], money(price)))
