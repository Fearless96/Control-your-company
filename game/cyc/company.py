"""Company state and the daily simulation of one company."""
import random

from . import data, world, taxes, contracts, geography, calc, bank, b2b
from .util import (add_workdays, date_of, fmt_day, is_workday, money, person_name,
                   business_name, street, email_for, phone, domain_for, poisson, c, days_too_late)

HOURS_PER_DAY = 8


# ================================================================== creation
def make_employee(g, role, skill, certs, wage=None):
    eid = g.new_id("E")
    base = data.WAGES[role]
    return {"id": eid, "name": person_name(), "role": role, "skill": skill, "certs": list(certs),
            "wage": wage or int(base * (0.9 + 0.08 * skill) / 10) * 10, "status": "active",
            "start_day": 0, "training": None, "xp": 0, "morale": random.randint(60, 85),
            "last_contact": g.s["day"], "email": None, "phone": phone(),
            "slacking": 0, "perf": [], "warnings": 0, "leaving": None}


def new_company(g, owner, name, field, city, cash=50000, starter=True):
    cid = g.new_id("C")
    comp = {"id": cid, "name": name, "owner": owner, "hq": city, "fields": [field] if field else [],
            "cash": cash, "reputation": 50, "loan": 0, "employees": {}, "candidates": {},
            "tools": {}, "vehicles": {}, "inventory": {}, "customers": {}, "requests": {},
            "quotes": {}, "workorders": {}, "pos": {}, "invoices": {}, "bills": {}, "deposits": {},
            "inbox": [], "outbox": [], "ledger": [], "events": [], "licenses": {},
            "advert_until": -1, "prospects_today": 0, "founded": g.s["day"], "parent": None}
    ensure(comp)
    g.s["companies"][cid] = comp
    if starter and field:
        cert = data.FIELDS[field]["cert"]
        starters = []
        for role, skill, certs in (("technician", 2, [cert]), ("apprentice", 1, [])):
            e = make_employee(g, role, skill, certs)
            e["email"] = email_for(e["name"], domain_for(name))
            comp["employees"][e["id"]] = e
            starters.append(e)
        starters[1]["mentor"] = starters[0]["id"]     # the apprentice works with the technician
        for jid, job in data.JOBS.items():
            if job["field"] == field:
                for t in job["tools"]:
                    comp["tools"][t] = 1
        comp["tools"]["basic_toolkit"] = 2
        vid = g.new_id("V")
        comp["vehicles"][vid] = {"id": vid, "type": "small_van", "status": "active", "rental_until": None, "bought": g.s["day"]}
        for _ in range(3):
            random_customer(g, comp)
        for cu in list(comp["customers"].values())[:2]:
            jid = _pick_job(comp, cu["type"], g, comp["fields"])
            if jid:
                new_request(g, comp, cu["id"], jid)
        refresh_candidates(g, comp)
        mail(g, comp, "Chamber of Commerce", "Welcome, %s!" % name,
             "Your company is registered in %s. You start with a certified technician, an apprentice, "
             "a compact van and the basic tools for %s work. Type 'help' to see what you can do, and "
             "'guide' for a quick walkthrough." % (city, data.FIELDS[field]["name"]))
    return comp


def ensure(comp):
    """Add fields introduced by newer versions (keeps old saves working)."""
    comp.setdefault("contracts", {})
    comp.setdefault("supplier_contracts", {})
    comp.setdefault("purchase_log", [])
    taxes.state(comp)
    bank.state(comp)
    bank.sync(comp)
    comp.setdefault("calcs", {})
    comp.setdefault("rfqs", {})
    comp.setdefault("stock_min", {})
    comp.setdefault("stock_auto", False)
    comp.setdefault("tool_rentals", {})
    for e in comp["employees"].values():
        e.setdefault("slacking", 0)
        e.setdefault("perf", [])
        e.setdefault("warnings", 0)
        e.setdefault("leaving", None)
    comp["hq"] = geography.migrate_city(comp["hq"])
    for cu in comp["customers"].values():
        if cu["city"] not in data.CITIES:
            cu["city"] = geography.migrate_city(cu["city"])
            loc = geography.random_address(cu["city"], cu["type"])
            cu.update({k: loc[k] for k in ("street", "building", "floor", "district", "centre")})
    ev = comp.get("events", [])
    comp["events"] = [x if isinstance(x, dict) else {"day": 0, "text": x, "minor": False} for x in ev]
    return comp


def company_from_market(g, owner, biz):
    comp = new_company(g, owner, biz["name"], None, biz["city"], cash=biz["cash"], starter=False)
    comp["fields"] = list(biz["fields"])
    comp["employees"] = biz["employees"]
    comp["tools"] = biz["tools"]
    comp["vehicles"] = biz["vehicles"]
    comp["reputation"] = biz["reputation"]
    from . import commands_valuation
    h = commands_valuation.hidden(g, biz)
    for _ in range(h["customers"]):
        random_customer(g, comp)
    if h["debts"]:
        # unpaid supplier bills the seller did not mention: they come with the company
        bid = g.new_id("B")
        comp["bills"][bid] = {"id": bid, "po": "-", "supplier": "Suppliers of %s (before the takeover)" % biz["name"],
                              "amount": h["debts"], "due": g.s["day"] + 14, "status": "unpaid"}
        mail(g, comp, "Accounts payable", "Unpaid bills from before the takeover",
             "We found %s in unpaid supplier bills from before you bought %s. They are due on %s." % (
                 money(h["debts"]), biz["name"], fmt_day(g.s["day"] + 14)))
    refresh_candidates(g, comp)
    return comp


# ================================================================== helpers
def ledger(g, comp, amount, text, pl=None):
    """Change cash. pl='rev' or 'cost' also books it in the profit and loss account (for taxes)."""
    if pl:
        taxes.book(g, comp, pl, amount)
    comp["cash"] += amount
    comp["ledger"].append({"day": g.s["day"], "amount": round(amount, 2), "text": text})
    if len(comp["ledger"]) > 300:
        del comp["ledger"][:100]


book = taxes.book


def create_invoice(g, comp, customer_id, net, text, wo=None, contract=None):
    """Invoice a customer: VAT is added on top of the net price."""
    cu = comp["customers"][customer_id]
    day = g.s["day"]
    term = 14 if cu["type"] == "consumer" else 30
    pay_day = day + term + random.randint(-8, 5)
    if random.random() < 0.12:
        pay_day += random.randint(15, 45)
    from . import commands_collect
    ignores = 0 if cu.get("company") else commands_collect.payment_behaviour()     # reminders this customer ignores
    if ignores:
        pay_day = day + 10000                          # they do not pay by themselves
    gross = taxes.vat_on_sale(comp, net)
    taxes.book(g, comp, "rev", net)
    iid = g.new_id("INV")
    comp["invoices"][iid] = {"id": iid, "wo": wo or contract or "-", "customer": cu["id"], "amount": gross, "net": net,
                             "day": day, "due": day + term, "pay_day": max(day + 1, pay_day), "status": "sent", "reminders": 0,
                             "reminder_days": [], "ignores": ignores}
    sent(g, comp, cu["email"], "Invoice %s" % iid, "%s: %s + VAT = %s, payable within %d days." % (text, money(net), money(gross), term))
    if cu.get("company"):
        b2b.invoice_company(g, comp, comp["invoices"][iid], cu["company"], net)
    return comp["invoices"][iid]


def mail(g, comp, sender, subject, body, ref=None):
    mid = g.new_id("MAIL")
    comp["inbox"].append({"id": mid, "day": g.s["day"], "from": sender, "subject": subject,
                          "body": body, "read": False, "ref": ref})
    if len(comp["inbox"]) > 250:
        comp["inbox"] = [m for m in comp["inbox"] if not m["read"]][-200:]
    return mid


def sent(g, comp, to, subject, body):
    comp["outbox"].append({"id": g.new_id("OUT"), "day": g.s["day"], "to": to, "subject": subject, "body": body})
    if len(comp["outbox"]) > 200:
        del comp["outbox"][:50]


def add_customer(g, comp, name, ctype, city, contact=None, email=None, tel=None, addr=None, notes="",
                 building=None, floor=0):
    cust_id = g.new_id("CU")
    loc = geography.random_address(city, ctype)
    if addr:
        loc = {"street": addr, "building": building or ("house" if ctype == "consumer" else "office"),
               "floor": int(floor or 0), "district": "-", "centre": False}
    contact = contact or (name if ctype == "consumer" else person_name())
    if email is None:
        email = email_for(contact, domain_for(name) if ctype == "business" else None)
    cu = {"id": cust_id, "name": name, "type": ctype, "contact": contact, "email": email,
          "phone": tel or phone(), "street": loc["street"], "city": city, "notes": notes,
          "building": loc["building"], "floor": loc["floor"], "district": loc["district"], "centre": loc["centre"],
          "created": g.s["day"], "last_call": -99, "jobs_done": 0, "satisfaction": None}
    comp["customers"][cust_id] = cu
    return cu


def random_customer(g, comp, ctype=None, city=None):
    ctype = ctype or ("business" if random.random() < 0.3 else "consumer")
    if city is None:
        near = sorted(data.CITIES, key=lambda x: world.distance(comp["hq"], x))
        city = random.choice(near[:8])
    name = person_name() if ctype == "consumer" else business_name()
    return add_customer(g, comp, name, ctype, city)


def available_employees(comp, day):
    out = []
    for e in comp["employees"].values():
        if e["status"] != "active":
            continue
        t = e.get("training")
        if t and t["start"] <= day <= t["end"]:
            continue
        out.append(e)
    return out


def productivity(e):
    if e["role"] == "technician":
        return 0.7 + 0.1 * e["skill"]
    if e["role"] == "apprentice":
        return 0.45 + 0.05 * e["skill"]
    return 0.0


def has_office(comp, day):
    return any(e["role"] == "office" for e in available_employees(comp, day))


def wage_mult(g):
    return world.reg_effect(g, "wage")


def monthly_costs(g, comp):
    # temps are billed by their agency, not paid a wage
    wages = sum(e["wage"] for e in comp["employees"].values() if e["status"] == "active" and not e.get("temp")) * wage_mult(g)
    vmult = world.reg_effect(g, "vehicle")
    veh = 0
    for v in comp["vehicles"].values():
        if v["status"] == "active" and not v.get("rental_until"):
            spec = data.VEHICLES[v["type"]]
            veh += spec["monthly"] * (1 if spec["electric"] else vmult)
    rent = 800 + 120 * sum(1 for e in comp["employees"].values() if not e.get("temp"))
    interest = sum(ln["principal"] * ln["rate"] / 1200.0 for ln in comp.get("bank", {}).get("loans", {}).values() if ln["status"] == "active")
    out = {"wages": round(wages), "vehicles": round(veh), "rent": rent, "interest": round(interest)}
    out["accountant"] = data.ACCOUNTANT_FEE if comp.get("tax", {}).get("accountant") else 0
    return out


def estimate_daily_hours(g, comp, wo, crew=None, day=None):
    crew = crew if crew is not None else [comp["employees"][e] for e in wo["crew"] if e in comp["employees"]]
    cust = comp["customers"].get(wo["customer"])
    travel = 2 * world.distance(comp["hq"], cust["city"]) / 60.0 if cust else 1
    travel += geography.site_hours_lost(cust)
    return sum(max(0.5, HOURS_PER_DAY - travel) * productivity(e) for e in crew)


COMPLAINT_SUBJECT = "Complaint about the date of "


def revoke_date_complaints(g, comp, wo, quiet=False, new_day=None):
    """Take back date complaints that are no longer valid: the planned (or actual) start is within a month
    (31 days) of the agreed start. Gives back the satisfaction they cost. Returns how many were revoked."""
    if wo["status"] == "cancelled":
        return 0
    done = wo["status"] == "done"
    start = wo.get("started") if done else (new_day if new_day is not None else wo.get("scheduled"))
    if start is not None and days_too_late(start, wanted_day(wo)):
        return 0                                   # the current date is really too late: the complaint stands
    mails = [m for m in comp["inbox"] if m.get("ref") == wo["id"] and m["subject"].startswith(COMPLAINT_SUBJECT)]
    n = max(len(mails), wo.get("date_complaints", 0), 1 if wo.get("date_complained") is not None else 0)
    refund = 0
    if done and wo.get("satisfaction") is not None and start is not None:
        # the old check compared with the first requested date: give back what that wrongly cost at completion
        old = days_too_late(start, wo.get("desired")) if wo.get("desired") is not None else 0
        refund = min(25, 5 + old // 2) if old and not wo.get("late_refunded") else 0
    if not n and not refund:
        return 0
    for m in mails:
        m["subject"] = "[Withdrawn] " + m["subject"]
    wo.pop("date_complained", None)
    wo["date_complaints"] = 0
    give = 5 * n + refund
    if done:
        wo["late_refunded"] = True
        if wo.get("satisfaction") is not None:
            wo["satisfaction"] = min(100, wo["satisfaction"] + give)
            comp["reputation"] = max(0, min(100, comp["reputation"] + give / 8.0))
            cu = comp["customers"].get(wo["customer"])
            if cu and cu.get("satisfaction") is not None:
                cu["satisfaction"] = min(100, cu["satisfaction"] + give)
    else:
        wo["sat_adjust"] = min(0, wo.get("sat_adjust", 0) + 5 * n)
    cu = comp["customers"].get(wo["customer"])
    if cu and not quiet:
        mail(g, comp, cu["name"], "Complaint withdrawn (%s)" % wo["id"],
             "We looked again: %s is within a month of the agreed start (%s), which is fine for us. We withdraw our complaint about the date.\n\n%s" % (
                 ("the start on %s" % fmt_day(start)) if start is not None else "the job is no longer planned on that date",
                 fmt_day(wanted_day(wo)), cu["contact"]), ref=wo["id"])
    return n or 1


def revoke_invalid_complaints(g, comp):
    """Once per saved game: take back the date complaints made by the old check (1.18.2 and earlier)."""
    if comp.get("complaints_reviewed"):
        return 0
    comp["complaints_reviewed"] = 1
    total, wos = 0, []
    for wo in comp["workorders"].values():
        k = revoke_date_complaints(g, comp, wo, quiet=True)
        if k:
            total += k
            wos.append(wo["id"])
    if total:
        mail(g, comp, "Control your Company", "Date complaints withdrawn",
             "The check for planning more than a month after the agreed start used the wrong date. %d complaint(s) about %s were not valid "
             "and are withdrawn; the satisfaction they cost is given back." % (total, ", ".join(wos)))
        g.company_event(comp, c("COMPLAINTS WITHDRAWN", "green") + " %d date complaint(s) were not valid and are withdrawn (%s)." % (total, ", ".join(wos)))
    return total


def wanted_day(wo):
    """The start date agreed with the customer: the promised start of the accepted quote, or the new date
    they asked for themselves later. Planning up to a month (31 days) after it is fine."""
    return wo.get("agreed") if wo.get("agreed") is not None else wo.get("promised")


def create_workorder(g, comp, customer, job, model, qty, price, promised, quote=None):
    wid = g.new_id("WO")
    wo = {"id": wid, "customer": customer, "job": job, "model": model, "qty": qty, "price": price,
          "quote": quote, "promised": promised, "scheduled": None, "crew": [], "vehicle": None,
          "status": "planning", "hours_total": data.job_hours(job, qty), "hours_done": 0.0,
          "po": None, "materials_ready": False, "briefed": False, "informed": False,
          "delay_days": 0, "started": None, "completed": None, "invoice": None, "satisfaction": None,
          "created": g.s["day"], "notes": []}
    comp["workorders"][wid] = wo
    return wo


def credit_hold(g, comp):
    return any(b["status"] == "unpaid" and g.s["day"] > b["due"] + 30 for b in comp["bills"].values())


def valuation(g, comp):
    v = comp["cash"] - comp["loan"]
    v += sum(i["amount"] for i in comp["invoices"].values() if i["status"] != "paid")
    v += sum(d["amount"] for d in comp["deposits"].values())
    v -= sum(b["amount"] for b in comp["bills"].values() if b["status"] == "unpaid")
    v -= taxes.liabilities(comp)
    v += sum(mc["fee"] * 12 for mc in comp["contracts"].values() if mc["status"] == "active")
    for veh in comp["vehicles"].values():
        if veh["status"] == "active" and not veh.get("rental_until"):
            v += data.VEHICLES[veh["type"]]["price"] * 0.65
    v += sum(data.TOOLS[t]["price"] * q * 0.5 for t, q in comp["tools"].items())
    for mid, q in comp["inventory"].items():
        m = g.s["world"]["products"].get(mid)
        if m:
            v += m["cost"] * q * 0.8
    v += sum(3000 + 2000 * e["skill"] + 500 * len(e["certs"]) for e in comp["employees"].values()
             if e["status"] == "active" and not e.get("temp"))
    for d in comp.get("workshop", {}).get("designs", {}).values():
        v += d["stock"] * d["parts"] + (d["dev_cost"] * 0.5 if d["status"] == "ready" else 0)
    v += comp["reputation"] * 900
    v += sum(data.FIELDS[f]["license"] for f in comp["fields"])
    v += sum(wo["price"] * 0.15 for wo in comp["workorders"].values() if wo["status"] in ("planning", "scheduled", "in_progress"))
    return round(v)


# ================================================================== job market
def refresh_candidates(g, comp):
    comp["candidates"] = {}
    n = random.randint(2, 4) + (3 if comp.get("vacancy_until", -1) >= g.s["day"] else 0)
    all_fields = list(set(comp["fields"]) | set(data.ROOT_FIELDS))
    for _ in range(n):
        role = random.choices(["technician", "apprentice", "office"], [5, 3, 1])[0]
        skill = random.randint(1, 4) if role != "apprentice" else random.randint(1, 2)
        certs = []
        if role == "technician":
            f = random.choice(all_fields)
            chain = []

            def add(x):
                for p in data.FIELDS[x]["requires"]:
                    add(p)
                if x not in chain:
                    chain.append(x)
            add(f)
            if skill <= 2:
                chain = [x for x in chain if not data.FIELDS[x]["requires"]] or chain[:1]
            certs = [data.FIELDS[x]["cert"] for x in chain]
            for extra in ("cert_fgas", "cert_height"):
                if random.random() < 0.2:
                    certs.append(extra)
        e = make_employee(g, role, skill, certs)
        e["wage"] = int(e["wage"] * (1 + 0.04 * len(certs)) * random.uniform(0.95, 1.12) * wage_mult(g) / 10) * 10
        e["notice"] = random.choice([5, 10, 15, 20, 22])
        e["offer"] = None
        comp["candidates"][e["id"]] = e


# ================================================================== requests
WISHES = [  # (key, chance, note in the request)
    ("urgent", 0.10, "It is urgent: we would like this done as soon as possible."),
    ("price", 0.12, "We are comparing several offers; the price matters most to us."),
    ("premium", 0.08, "We want good quality: please quote a top-of-the-range system."),
    ("flexible", 0.10, "We are flexible about the date."),
    ("evening", 0.05, "Please call before you come; we are not always at home."),
]


def random_qty(job_id):
    job = data.JOBS[job_id]
    lo, hi = job.get("qty_range", (job.get("qty", 1), job.get("qty", 1)))
    if hi <= lo:
        return lo
    # most jobs are near the usual size, a few are much bigger
    return min(hi, max(lo, int(round(random.triangular(lo, hi, job.get("qty", lo))))))


def _pick_model(g, job, premium=False):
    if not job["system"]:
        return None
    models = world.orderable_models(g, job["system"])
    if not models:
        return None
    if premium:
        act = [m for m in models if m["status"] == "active"] or models
        return max(act, key=lambda m: (m["cost"], m["gen"]))["id"]
    if random.random() < 0.75:
        weights = [3 if m["status"] == "active" else 1 for m in models]
        return random.choices(models, weights)[0]["id"]
    return None


def item_text(g, it):
    job = data.JOBS[it["job"]]
    m = g.s["world"]["products"].get(it["model"]) if it.get("model") else None
    unit = job.get("unit")
    size = ""
    if job.get("qty_range") or it["qty"] > 1:
        size = " (%d %s%s)" % (it["qty"], unit or "unit", "s" if it["qty"] != 1 and not (unit or "unit").endswith("s") else "")
    return "%s%s%s" % (job["name"], size, (" with %s" % m["name"]) if m else "")


def request_items(req):
    """The main job plus the extra items of a combined order: [{job, model, qty}]."""
    return [{"job": req["job"], "model": req.get("model"), "qty": req["qty"]}] + [dict(x) for x in (req.get("extras") or [])]


def request_fair(g, req, models=None):
    """Typical market price for everything in the request (a little less for a combined order)."""
    items = request_items(req)
    total = 0
    for i, it in enumerate(items):
        mid = models[i] if models and i < len(models) and models[i] else it["model"]
        total += world.fair_price(g, it["job"], mid, it["qty"])
    return total * (0.97 if len(items) > 1 else 1.0)


def _pick_extras(g, comp, cust, main):
    """Other jobs the customer wants in the same quote."""
    fields, banned = comp["fields"], world.reg_effect(g, "ban")
    ok = lambda j: (j in data.JOBS and data.JOBS[j]["field"] in fields and j not in banned and not data.JOBS[j].get("maint")
                    and not (cust.get("building") == "apartment" and data.JOBS[j].get("roof"))
                    and (data.JOBS[j]["w_cons"] if cust["type"] == "consumer" else data.JOBS[j]["w_biz"]) > 0)
    pairs = [b for a, b in data.COMBOS if a == main and ok(b)] + [a for a, b in data.COMBOS if b == main and ok(a)]
    out = []
    n = 1 if random.random() < 0.7 else 2
    for _ in range(n):
        cand = [j for j in pairs if j not in out and j != main]
        if cand and random.random() < 0.75:
            out.append(random.choice(cand))
        else:
            j = _pick_job(comp, cust["type"], g, fields, cust)
            if j and j != main and j not in out:
                out.append(j)
    return out


def new_request(g, comp, customer_id, job_id, source="incoming", model_id=None, qty=None, extras=None, combine=False, wish=None):
    job = data.JOBS[job_id]
    cust = comp["customers"][customer_id]
    if wish is None and source in ("incoming", "promo mail", "phone call", "prospecting", "referral"):
        r = random.random()
        for key, chance, _ in WISHES:
            if r < chance:
                wish = key
                break
            r -= chance
    if job["system"] and not model_id:
        model_id = _pick_model(g, job, premium=wish == "premium")
    qty = qty or random_qty(job_id)
    if extras is None:
        extras = []
        if combine and random.random() < 0.25:
            for j in _pick_extras(g, comp, cust, job_id):
                extras.append({"job": j, "model": _pick_model(g, data.JOBS[j], premium=wish == "premium"), "qty": random_qty(j)})
    rid = g.new_id("R")
    hours = data.job_hours(job_id, qty) + sum(data.job_hours(x["job"], x["qty"]) for x in extras)
    req = {"id": rid, "customer": customer_id, "job": job_id, "model": model_id, "qty": qty,
           "desired": add_workdays(g.s["day"], random.randint(8, 30) + hours // 8),
           "budget": random.uniform(0.85, 1.32), "created": g.s["day"],
           "expires": add_workdays(g.s["day"], random.randint(6, 12)), "status": "open", "source": source}
    if extras:
        req["extras"] = [dict(x) for x in extras]
        req["expires"] = add_workdays(req["expires"], 2)          # bigger request, a bit more time to quote
    if wish:
        req["wish"] = wish
        req["note"] = next(t for k, _, t in WISHES if k == wish)
        if wish == "urgent":
            req["desired"] = add_workdays(g.s["day"], random.randint(3, 6))
            req["budget"] *= 1.10
        elif wish == "price":
            req["budget"] *= 0.90
        elif wish == "premium":
            req["budget"] *= 1.12
        elif wish == "flexible":
            req["desired"] = add_workdays(req["desired"], 10)
    comp["requests"][rid] = req
    items = request_items(req)
    if len(items) > 1:
        what = "the following, together in one quote:\n" + "\n".join("  - " + item_text(g, it) for it in items) + "\n"
    else:
        what = item_text(g, items[0]) + ".\n"
    body = "Hello,\n\nWe would like a quote for %sLocation: %s, %s\nPreferred start: around %s.\n" % (
        what, cust["street"], cust["city"], fmt_day(req["desired"]))
    if req.get("note"):
        body += req["note"] + "\n"
    body += "\nKind regards,\n%s\n%s | %s" % (cust["contact"], cust["email"], cust["phone"])
    title = job["name"] + (" + %d more" % (len(items) - 1) if len(items) > 1 else "")
    mail(g, comp, "%s <%s>" % (cust["name"], cust["email"]), "Quote request %s: %s" % (rid, title), body, ref=rid)
    return req


def _pick_job(comp, ctype, g, fields, cust=None):
    demand = world.reg_effect(g, "demand")
    banned = world.reg_effect(g, "ban")
    jobs, weights = [], []
    for jid, job in data.JOBS.items():
        if job["field"] not in fields or jid in banned or job.get("maint"):
            continue
        if cust and cust.get("building") == "apartment" and job.get("roof"):
            continue
        w = job["w_cons"] if ctype == "consumer" else job["w_biz"]
        w *= demand.get(job["field"], 1.0)
        if w > 0:
            jobs.append(jid)
            weights.append(w)
    return random.choices(jobs, weights)[0] if jobs else None


def generate_requests(g, comp, day):
    if not comp["fields"]:
        return
    demand = world.reg_effect(g, "demand")
    lam = 0.0
    for f in comp["fields"]:
        lam += 0.7 * demand.get(f, 1.0) / (1 + 0.15 * (len(comp["fields"]) - 1))
    lam *= 0.5 + comp["reputation"] / 100.0
    if comp["advert_until"] >= day:
        lam *= 1.6
    for _ in range(poisson(lam)):
        existing = list(comp["customers"].values())
        if existing and random.random() < 0.35:
            cust = random.choice(existing)
        else:
            cust = random_customer(g, comp)
            if cust["type"] == "business" and random.random() < 0.15:
                cust = b2b.contractor_customer(g, comp)
        jid = _pick_job(comp, cust["type"], g, comp["fields"], cust)
        if jid:
            contractor = "Contractor" in cust.get("notes", "")
            req = new_request(g, comp, cust["id"], jid, source="subcontract request" if contractor else "incoming", combine=not contractor)
            b2b.maybe_competitive(g, comp, req)
    # requests for branches this company cannot do yet: refer to sister companies
    if random.random() < 0.08:
        other = [f for f in data.FIELDS if f not in comp["fields"]]
        if other:
            f = random.choice(other)
            sister = next((s for s in g.group(comp) if f in s["fields"] and s["id"] != comp["id"]), None)
            if sister:
                cust = random_customer(g, sister)
                jid = _pick_job(sister, cust["type"], g, [f])
                if jid:
                    new_request(g, sister, cust["id"], jid, source="referral from %s" % comp["name"])
                    g.company_event(comp, "A customer asked for %s work; referred to sister company %s." % (
                        data.FIELDS[f]["name"], sister["name"]))
            else:
                g.company_event(comp, c("Missed opportunity:", "dim") + " a customer asked for %s work, which you do not offer (see 'fields')." % data.FIELDS[f]["name"])


# ================================================================== quotes
def customer_budget(g, comp, req):
    job = data.JOBS[req["job"]]
    fair = request_fair(g, req)
    tol = world.reg_effect(g, "tolerance").get(job["field"], 1.0)
    return fair * req["budget"] * (0.88 + comp["reputation"] / 400.0) * tol


def quote_ratio(g, comp, q, price=None):
    """How the price compares to what the customer wants to pay (<= 1 means acceptable)."""
    req = comp["requests"][q["request"]]
    ratio = (price or q["price"]) / customer_budget(g, comp, req)
    late = days_too_late(q["start"], req["desired"])
    if late:
        ratio += 0.08 + 0.012 * late
    if q.get("followed_up"):
        ratio -= 0.03
    if req["model"] and q["model"] != req["model"]:
        wished = g.s["world"]["products"].get(req["model"])
        ratio += 0.05 if wished and wished["status"] == "active" else -0.03
    return ratio


def accept_quote(g, comp, q, price=None, note="accepted"):
    """The customer accepts: the quote becomes a work order."""
    req = comp["requests"][q["request"]]
    cust = comp["customers"][req["customer"]]
    if price:
        q["price"] = price
    q["status"] = "accepted"
    req["status"] = "won"
    from . import supply
    items = request_items(req)
    models = [q["model"]] + list(q.get("models") or [it["model"] for it in items[1:]])
    lead = 2
    for it, mid in zip(items, models):
        m = g.s["world"]["products"].get(mid) if mid else None
        if m:
            lead = max(lead, supply.best_days(g, m, it["qty"]))
    promised = max(q["start"], add_workdays(g.s["day"], lead + 2))
    # the price is shared out over the jobs by their market value
    fairs = [world.fair_price(g, it["job"], mid, it["qty"]) for it, mid in zip(items, models)]
    shares = [round(q["price"] * f / sum(fairs), 2) for f in fairs] if len(items) > 1 else [q["price"]]
    if len(items) > 1:
        shares[0] = round(q["price"] - sum(shares[1:]), 2)
    wo = create_workorder(g, comp, cust["id"], req["job"], q["model"], req["qty"], shares[0], promised, q["id"])
    wo["desired"] = req["desired"]          # what they first asked for (the quote's start was agreed on top of that)
    if len(items) > 1:
        wos = [wo] + [create_workorder(g, comp, cust["id"], it["job"], mid, it["qty"], sh, promised, q["id"])
                      for it, mid, sh in zip(items[1:], models[1:], shares[1:])]
        for w in wos:
            w["desired"] = req["desired"]
        for w in wos:
            w["bundle"] = [x["id"] for x in wos]
        q["wos"] = [x["id"] for x in wos]
    if req.get("rfq"):
        wo["rfq_from"] = req["rfq"]
    calc = comp.get("calcs", {}).get(q.get("calc"))
    if calc:
        calc["wo"] = wo["id"]
    return wo


def evaluate_quote(g, comp, q, day):
    req = comp["requests"][q["request"]]
    cust = comp["customers"][req["customer"]]
    budget = customer_budget(g, comp, req)
    price = q["price"]
    ratio = price / budget
    late = days_too_late(q["start"], req["desired"])
    if late:
        # more than a month after the date they asked for: they complain, and it counts against your quote
        ratio += 0.08 + 0.012 * late
        if not q.get("date_complaint"):
            q["date_complaint"] = True
            mail(g, comp, "%s <%s>" % (cust["name"], cust["email"]), "Re: quote %s - start date" % q["id"],
                 "We asked for a start around %s, and you propose %s. That is more than a month later than we wanted. "
                 "We do not like waiting that long; can it not be sooner?\n\n%s" % (fmt_day(req["desired"]), fmt_day(q["start"]), cust["contact"]), ref=q["id"])
            g.company_event(comp, c("COMPLAINT", "yellow") + " %s: the start date of quote %s (%s) is more than a month after the date they asked for (%s)." % (
                cust["name"], q["id"], fmt_day(q["start"]), fmt_day(req["desired"])))
    if q.get("followed_up"):
        ratio -= 0.03
    if req["model"] and q["model"] != req["model"]:
        wished = g.s["world"]["products"].get(req["model"])
        if wished and wished["status"] == "active":
            ratio += 0.05      # customer wanted something else
        else:
            ratio -= 0.03      # you advised a newer system, appreciated
    who = "%s <%s>" % (cust["name"], cust["email"])
    if random.random() < 0.05 and ratio > 0.8:
        q["status"] = "refused"
        req["status"] = "lost"
        mail(g, comp, who, "Re: quote %s" % q["id"], "Thank you for your quote. We have decided to go with another company.\n\n%s" % cust["contact"], ref=q["id"])
        return "refused (went with a competitor)"
    if ratio <= 1.0:
        wo = accept_quote(g, comp, q)
        mail(g, comp, who, "Re: quote %s - accepted" % q["id"],
             "Great, we accept your quote of %s. We look forward to the installation, planned around %s.\n"
             "Please let us know the exact date.\n\n%s" % (money(price), fmt_day(q["start"]), cust["contact"]), ref=wo["id"])
        return "accepted -> work order %s" % ", ".join(wo.get("bundle") or [wo["id"]])
    if ratio <= 1.22 and q["rounds"] < 3:
        counter = round(min(price * 0.97, budget * random.uniform(0.9, 1.0)), -1)
        q["status"] = "countered"
        q["counter"] = counter
        mail(g, comp, who, "Re: quote %s - counter offer" % q["id"],
             "Thank you for the quote. %s is above our budget. Could you do it for %s?\n"
             "(Reply with: quote accept %s / quote counter %s <price> / quote withdraw %s)\n\n%s" % (
                 money(price), money(counter), q["id"], q["id"], q["id"], cust["contact"]), ref=q["id"])
        return "counter offer %s" % money(counter)
    q["status"] = "refused"
    req["status"] = "lost"
    mail(g, comp, who, "Re: quote %s - declined" % q["id"],
         "Thank you, but %s is too expensive for us. We will not proceed.\n\n%s" % (money(price), cust["contact"]), ref=q["id"])
    return "refused (too expensive or too late)"


# ================================================================== work
def wo_blockers(g, comp, wo, day, used_emps=(), used_veh=(), tool_use=None, apply=False):
    """Check whether a work order can be worked on today. Returns (blockers, crew, vehicle)."""
    job = data.JOBS[wo["job"]]
    tool_use = tool_use if tool_use is not None else {}
    blockers = []
    if world.job_banned(g, wo["job"]):
        blockers.append("job type is banned by regulation")
    if job["field"] not in comp["fields"]:
        blockers.append("company has no %s license" % data.FIELDS[job["field"]]["name"])
    if not wo["materials_ready"] and (job["system"] or job["materials"]):
        blockers.append("materials not delivered" if wo["po"] else "materials not ordered")
    avail = {e["id"] for e in available_employees(comp, day)}
    crew = [comp["employees"][e] for e in wo["crew"] if e in avail and e not in used_emps
            and comp["employees"][e]["role"] != "office"]
    veh = comp["vehicles"].get(wo["vehicle"]) if wo["vehicle"] else None
    if veh and veh["status"] == "reserved" and veh.get("rental_from", day) <= day:
        veh = dict(veh, status="active")          # rental van delivered on its first day
    if not veh or veh["status"] != "active":
        blockers.append("no vehicle assigned" if not veh else "rental van is booked from %s" % fmt_day(veh["rental_from"])
                        if veh["status"] == "reserved" else "vehicle not delivered yet")
        veh = None
    elif veh.get("rental_until") is not None and day >= veh["rental_until"]:
        blockers.append("the rental of %s has ended" % veh["id"])
        veh = None
    elif veh["id"] in used_veh:
        blockers.append("vehicle is in use on another job")
        veh = None
    if veh:
        spec = data.VEHICLES[veh["type"]]
        if spec["cargo"] < job["cargo"]:
            blockers.append("%s too small for this job (needs cargo class %d)" % (spec["name"], job["cargo"]))
        cust = comp["customers"].get(wo["customer"])
        # apprentices that travel by public or own transport do not need a seat in the van
        alone = [e for e in crew if own_way(wo, e) != "van"]
        riders = sorted([e for e in crew if own_way(wo, e) == "van"], key=lambda e: -productivity(e))[:spec["seats"]]
        crew = riders + alone
    if not crew:
        blockers.append("no crew available")
    elif not any(e["role"] == "technician" for e in crew):
        blockers.append("crew needs a technician (apprentices cannot work alone)")
    if crew and len(crew) < job["crew"]:
        blockers.append("needs at least %d crew" % job["crew"])
    certs, tools = world.job_requirements(g, wo["job"])
    from . import commands_rental
    have_tools = commands_rental.tools_on(comp, day)
    have = set()
    for e in crew:
        have |= set(e["certs"])
    for ct in certs:
        if crew and ct not in have:
            blockers.append("crew lacks '%s'" % data.COURSES[ct]["name"])
    for t in tools:
        if have_tools.get(t, 0) - tool_use.get(t, 0) < 1:
            blockers.append("tool missing or in use: %s" % data.TOOLS[t]["name"])
    return blockers, crew, veh


def own_way(wo, e):
    """How this person gets to the job: 'van', 'public' or 'own' (only apprentices travel on their own)."""
    if e["role"] != "apprentice":
        return "van"
    return wo.get("travel", {}).get(e["id"], "van")


def travel_cost(comp, wo, mode):
    """What one day of travelling on their own costs (there and back)."""
    cust = comp["customers"].get(wo["customer"])
    km = world.distance(comp["hq"], cust["city"]) if cust else 20
    if mode == "public":
        return round(max(data.PT_FARE_MIN, 2 * km * data.PT_FARE_KM), 2)
    if mode == "own":
        return round(2 * km * data.OWN_TRANSPORT_KM, 2)
    return 0.0


def public_transport_factor(comp, wo):
    """Public transport is slower than the van: part of the working day goes to the extra travel time."""
    cust = comp["customers"].get(wo["customer"])
    km = world.distance(comp["hq"], cust["city"]) if cust else 20
    return max(0.4, 1 - (km / 60.0) / HOURS_PER_DAY)


def note_missed(wo, day, hour, why):
    """Remember a planned day on which the work did not happen."""
    wo["missed"] = (wo.get("missed", []) + [{"day": day, "hour": hour, "why": why}])[-40:]


def missed_open(wo, today):
    """Missed planned days since the work order was last (re)planned, plus a start that has passed unnoticed."""
    since = wo.get("replanned", -1)
    out = [m for m in wo.get("missed", []) if m["day"] >= since]
    return out


def process_work(g, comp, day):
    """Each person, van and tool has an 8-hour day; work orders fill it from their start time."""
    from . import scheduling as sch, commands_rental
    active = [wo for wo in comp["workorders"].values()
              if wo["status"] in ("scheduled", "in_progress") and wo["scheduled"] is not None and wo["scheduled"] <= day
              and not (wo["status"] == "in_progress" and wo.get("resume") and wo["resume"][0] > day)]

    def start_hour(wo):
        res = wo.get("resume")
        if wo["status"] == "in_progress" and res and res[0] == day:
            return res[1]
        return wo.get("start_hour", 0) if wo["scheduled"] == day else 0
    active.sort(key=lambda w: (start_hour(w), w["scheduled"], int(w["id"][2:])))
    # today's planned window of every job (computed before any work is done): the work stays inside it
    window = {}
    for wo in active:
        today_slots = [x for x in sch.slots(g, comp, wo) if x[0] == day]
        if today_slots:
            window[wo["id"]] = (today_slots[0][1], today_slots[0][2])
    busy = {}                                    # resource -> hour it is free again today
    units = {t: [0] * q for t, q in commands_rental.tools_on(comp, day).items()}
    ot_used = {}                                 # employee -> overtime hours today
    for wo in active:
        job = data.JOBS[wo["job"]]
        planned_after = sum(s[2] - s[1] for s in sch.slots(g, comp, wo) if s[0] > day)
        blockers, crew, veh = wo_blockers(g, comp, wo, day, tool_use={})
        h0 = start_hour(wo)
        if not blockers:
            _, tools = world.job_requirements(g, wo["job"])
            h0 = max([h0] + [busy.get(e["id"], 0) for e in crew] + [busy.get(veh["id"], 0)] +
                     [min(units.get(t, [0])) for t in tools])
            if h0 >= sch.HOURS:
                held = [data.TOOLS[t]["name"] for t in tools if min(units.get(t, [0])) >= sch.HOURS]
                blockers = ["the %s is in use on another job all day" % ", ".join(held) if held
                            else "the crew or van is busy on another job all day"]
        if blockers:
            wo["delay_days"] += 1
            note_missed(wo, day, start_hour(wo), "; ".join(blockers))
            g.company_event(comp, c("BLOCKED", "red") + " %s (%s): %s" % (wo["id"], job["name"], "; ".join(blockers)))
            if wo["delay_days"] in (5, 15):
                cust = comp["customers"].get(wo["customer"])
                if cust:
                    mail(g, comp, cust["name"], "Where is my installation? (%s)" % wo["id"],
                         "We expected you on %s, but nobody showed up. Please contact us as soon as possible.\n\n%s" % (
                             fmt_day(wo["scheduled"]), cust["contact"]), ref=wo["id"])
                comp["reputation"] = max(0, comp["reputation"] - 1)
            if wo["delay_days"] >= 25:
                cancel_workorder(g, comp, wo, "The customer cancelled after %d days of delays." % wo["delay_days"])
            continue
        ids = [e["id"] for e in crew]
        end = window.get(wo["id"], (0, sch.HOURS))[1]
        if h0 >= end:
            wo["delay_days"] += 1
            note_missed(wo, day, start_hour(wo), "the crew or van is busy on another job in its planned time")
            g.company_event(comp, c("BLOCKED", "red") + " %s (%s): the crew or van is busy on another job in its planned time" % (wo["id"], job["name"]))
            continue
        # never longer than planned for today (with fewer people it does less; overtime and the planning catch up)
        used = min(end - h0, sch.hours_needed(g, comp, wo, ids))
        h1 = h0 + used
        for e in crew:
            busy[e["id"]] = h1
        busy[veh["id"]] = h1
        for t in tools:
            u = units.get(t)
            if u:
                u[u.index(min(u))] = h1
        first = wo["status"] == "scheduled"
        if first:
            wo["status"] = "in_progress"
            wo["started"] = day
            if not wo["informed"] and random.random() < 0.35:
                wo["informed"] = True
                wo["delay_days"] += 1
                note_missed(wo, day, h0, "the customer was not home (not informed)")
                g.company_event(comp, c("LOST DAY", "yellow") + " %s: the customer was not home - nobody told them you were coming (use 'notify')." % wo["id"])
                continue
        cust = comp["customers"].get(wo["customer"])
        if cust and world.lez_active(g) and cust["city"] in data.LEZ_CITIES and not data.VEHICLES[veh["type"]]["electric"] \
                and random.random() < data.LEZ_FINE_CHANCE:
            ledger(g, comp, -data.LEZ_FINE, "Zero-emission zone fine %s, %s (%s)" % (veh["id"], cust["city"], wo["id"]), pl="cost")
            g.company_event(comp, c("FINE", "red") + " %s drove into the zero-emission zone of %s with combustion van %s: fined %s." % (
                wo["id"], cust["city"], veh["id"], money(data.LEZ_FINE)))
        # every person on the job does one hour of work per hour on site (the work is shared out)
        expected = float(used) * len(crew)
        hours = 0.0
        for e in crew:
            own = float(used)
            real = own * (0.5 if e.get("slacking") else 1.0) * (0.85 if e.get("leaving") else 1.0)
            way = own_way(wo, e)
            if way != "van":
                if way == "public":
                    real *= public_transport_factor(comp, wo)
                cost = travel_cost(comp, wo, way)
                ledger(g, comp, -cost, "%s %s to %s (%s)" % (
                    "Public transport ticket" if way == "public" else "Mileage allowance", e["name"], wo["id"], fmt_day(day)), pl="cost")
            e["perf"] = (e.get("perf", []) + [[day, round(own, 2), round(real, 2)]])[-15:]
            hours += real
        if hours < expected * 0.85:
            noted = day - wo.get("low_note", -99) < 5
            if not noted:
                wo["low_note"] = day
            g.company_event(comp, c("LOW OUTPUT", "yellow") + " %s: the crew delivered %.1f of the %.1f hours you planned. ('review <employee>', 'visit %s')" % (
                wo["id"], hours, expected, wo["id"]), minor=noted)
        if first and not wo["briefed"]:
            hours *= 0.5
            wo["briefed"] = True
            g.company_event(comp, c("SLOW START", "yellow") + " %s: the crew was not briefed and lost half their time figuring out the job (use 'brief')." % wo["id"])
        wo["hours_done"] += hours
        if wo["hours_done"] < wo["hours_total"]:
            overtime(g, comp, wo, crew, day, planned_after, ot_used)
        ids = {x["id"] for x in crew}
        for e in crew:
            # an apprentice next to their own technician learns twice as fast
            e["xp"] += 2 if e["role"] == "apprentice" and e.get("mentor") in ids else 1
            if e["xp"] >= 45 * e["skill"] and e["skill"] < 5:
                e["xp"] = 0
                e["skill"] += 1
                g.company_event(comp, c("SKILL UP", "green") + " %s reached skill level %d through experience." % (e["name"], e["skill"]))
        if wo["hours_done"] >= wo["hours_total"]:
            complete_workorder(g, comp, wo, crew, day)
        else:
            g.company_event(comp, "%s: worked %s-%s, %.1f h of work, %d%% done." % (
                wo["id"], sch.clock(h0), sch.clock(h1), hours, 100 * wo["hours_done"] / wo["hours_total"]), minor=True)


def hourly_wage(g, e):
    return e.get("wage", 0) * wage_mult(g) / data.WORK_HOURS_MONTH


def overtime(g, comp, wo, crew, day, planned_after, ot_used):
    """The job fell behind its planned time: the crew stays up to OVERTIME_MAX hours longer (paid at
    OVERTIME_RATE) so it still finishes in its slot. Returns the overtime hours worked per person."""
    from . import scheduling as sch
    behind = sch.hours_needed(g, comp, wo) - planned_after       # clock hours more than planned
    if behind <= 0 or not crew:
        return 0
    ot = min(float(behind), min(data.OVERTIME_MAX - ot_used.get(e["id"], 0) for e in crew))
    if ot <= 0:
        return 0
    done, cost = 0.0, 0.0
    for e in crew:
        r = sch.rate(comp, wo, e) * (0.5 if e.get("slacking") else 1.0)
        done += ot * r
        ot_used[e["id"]] = ot_used.get(e["id"], 0) + ot
        if not e.get("temp"):
            cost += ot * hourly_wage(g, e) * data.OVERTIME_RATE
        e["overtime"] = round(e.get("overtime", 0) + ot, 2)
    wo["hours_done"] = min(wo["hours_total"], wo["hours_done"] + done)
    wo["overtime"] = round(wo.get("overtime", 0) + ot * len(crew), 2)
    if cost:
        ledger(g, comp, -round(cost, 2), "Overtime %s: %d x %.0f h (%s)" % (wo["id"], len(crew), ot, fmt_day(day)), pl="cost")
    g.company_event(comp, c("OVERTIME", "yellow") + " %s fell behind: %s worked %.0f hour(s) overtime to stay on schedule (%s)." % (
        wo["id"], ", ".join(e["name"].split()[0] for e in crew), ot, money(cost)))
    return ot


# blockers that solve themselves (wait for them) and blockers you have to fix (the job is taken off the planning)
WAITABLE = ("materials not delivered", "vehicle not delivered yet", "rental van is booked", "no crew available",
            "tool missing or in use", "the crew or van is busy")


def deadline(wo):
    """The last start the customer accepts: one month (31 days) after the agreed start."""
    from .util import add_months
    return add_months(wanted_day(wo), 1)


def _earliest(g, comp, wo, today):
    """The first day this job can work, judging by its materials."""
    d = today
    if not wo["materials_ready"] and wo.get("po"):
        po = comp["pos"].get(wo["po"])
        if po:
            d = max(d, po["promised"] if po["promised"] >= today else today + 1)
    return d


def dispatch(g, comp, reason="", quiet=False):
    """Keep the planning valid every night: no job overlaps another of the same crew or van, and the jobs that
    are closest to (or past) their deadline - the agreed start + 31 days - go first, so a job that already
    missed its slot is never pushed further back. Jobs that still fit keep their time; others move to the first
    free time from the earliest day they can work, and the customer gets the new appointment. Only a job that
    cannot work for a reason you have to fix (no van, wrong van, no crew...) is taken off the planning as missed.
    Returns the list of changes."""
    from . import scheduling as sch, commands_rental as cr
    today = g.s["day"]
    sch.tag_tools(g, comp)
    for wo in comp["workorders"].values():
        if wo.get("resume") and (wo["status"] != "in_progress" or wo["resume"][0] < today):
            wo.pop("resume", None)
    jobs = [w for w in comp["workorders"].values()
            if (w["status"] in sch.ACTIVE and w["scheduled"] is not None)
            or (w["status"] == "planning" and w.get("bumped") and w.get("crew"))]

    def blockers(w):
        try:
            return wo_blockers(g, comp, w, today)[0]
        except Exception:
            return []

    info = {}
    for w in jobs:
        a = sch.anchor(g, w) if w["scheduled"] is not None else None
        bl = blockers(w) if (a is None or a[0] == today) else []
        fix = [b for b in bl if not any(b.startswith(x) for x in WAITABLE)]
        info[w["id"]] = (a, bl, fix)

    def keep_key(w):
        # who keeps its time when two jobs overlap: running work, then jobs missed more than once, then the
        # job that was planned first
        a, bl, fix = info[w["id"]]
        a = a or (today, 0)
        return (0 if w["status"] == "in_progress" and not bl else 1, 0 if sch.priority(w) else 1, a[0], a[1], int(w["id"][2:]))

    placed, changes, to_move = [], [], []
    cache = {}

    def sl(o):
        if o["id"] not in cache:
            cache[o["id"]] = sch.slots(g, comp, o) if o["scheduled"] is not None or o["status"] == "in_progress" else []
        return cache[o["id"]]

    def busy_for(w):
        busy = {}
        for o in placed:
            if sch._shares(w, o):
                for d, h0, h1 in sl(o):
                    busy.setdefault(d, []).append((h0, h1, ["x"], o["id"]))
        return busy

    # 1. every job that still fits keeps its time - nothing is pushed aside for another job
    for w in sorted(jobs, key=keep_key):
        a, bl, fix = info[w["id"]]
        if fix and w["status"] != "in_progress":
            if w["scheduled"] is None:
                continue                                  # still waiting for you to fix it
            if not sch._clash(sl(w), busy_for(w)):
                placed.append(w)                          # in nobody's way: it stays (tagged MISSED) until you fix it
                continue
            old = w["scheduled"]
            note_missed(w, today - 1, w.get("start_hour", 0), "%s (was planned %s)" % ("; ".join(fix), fmt_day(old)))
            w.update({"scheduled": None, "start_hour": 0, "status": "planning", "informed": False,
                      "bumped": {"day": today, "by": None, "was": old}})
            cache.pop(w["id"], None)
            changes.append("%s taken off (%s)" % (w["id"], "; ".join(fix)))
            if not quiet:
                g.company_event(comp, c("MISSED", "red") + " %s (planned %s) cannot work: %s. Fix it and plan it again." % (
                    w["id"], fmt_day(old), "; ".join(fix)))
            continue
        mine = sl(w) if w["scheduled"] is not None else []
        if mine and not bl and mine[0][0] >= _earliest(g, comp, w, today) and not sch._clash(mine, busy_for(w)):
            placed.append(w)
        else:
            to_move.append(w)

    # 2. only the jobs that really have to move go to a free gap; the job closest to its deadline chooses first
    for w in sorted(to_move, key=lambda w: (0 if sch.priority(w) else 1, deadline(w), int(w["id"][2:]))):
        a, bl, fix = info[w["id"]]
        cu = comp["customers"].get(w["customer"])
        start = _earliest(g, comp, w, today + 1 if bl else today)
        hour = 0
        if w["status"] == "scheduled" and w["scheduled"] is not None and w["scheduled"] >= start and not bl:
            start, hour = w["scheduled"], w.get("start_hour", 0)
        free = sch._free_after(g, comp, w, placed, start, hour, cache=cache)
        if not free:
            placed.append(w)
            continue
        if w["status"] == "in_progress":
            if list(free) != list(sch.anchor(g, w) or ()):
                w["resume"] = list(free)
                changes.append("%s continues %s %s" % (w["id"], fmt_day(free[0]), sch.clock(free[1])))
                cr.follow_job(g, comp, w, quiet)
        else:
            old = w["scheduled"]
            w["scheduled"], w["start_hour"] = free
            w["status"] = "scheduled"
            w["replanned"] = today
            if w.pop("bumped", None) is not None:
                w["informed"] = True                      # the customer gets the new appointment below
            changes.append("%s %s %s %s" % (w["id"], "back on the planning:" if old is None else "moved to", fmt_day(free[0]), sch.clock(free[1])))
            cr.follow_job(g, comp, w, quiet)
            if cu:
                sent(g, comp, cu["email"], "New appointment for %s" % w["id"],
                     "Dear %s,\n\nWe will be with you on %s from %s.\n\nKind regards" % (cu["contact"], fmt_day(free[0]), sch.clock(free[1])))
            if not quiet:
                late = days_too_late(free[0], wanted_day(w))
                g.company_event(comp, c("PLANNING", "yellow") + " %s %s %s %s%s%s; the customer was told." % (
                    w["id"], "planned again on" if old is None else "moved from %s to" % fmt_day(old), fmt_day(free[0]), sch.clock(free[1]),
                    " (%s)" % "; ".join(bl) if bl else "", c(" - %d day(s) past the 31 days" % late, "red") if late else ""))
        cache.pop(w["id"], None)
        placed.append(w)
    return changes


def resolve_overruns(g, comp):
    """After a working day (called once the date has moved on): vans and equipment for the planning,
    fix overlaps, then vans and equipment for the jobs that moved."""
    from . import provision
    provision.equip_all(g, comp)
    changes = dispatch(g, comp)
    if changes:
        provision.equip_all(g, comp)
    return changes


def rebalance(g, comp):
    """When a game is loaded: repair the planning (overlaps, jobs that were taken off) by the same rules."""
    changes = dispatch(g, comp, quiet=True)
    if changes:
        mail(g, comp, "Control your Company", "Planning rebalanced",
             "The planning was repaired: jobs closest to their deadline go first and nothing overlaps. %s. "
             "The customers were sent their new appointment." % "; ".join(changes))
        g.company_event(comp, c("PLANNING", "green") + " Planning repaired: %s." % "; ".join(changes))
    return changes


def complete_workorder(g, comp, wo, crew, day):
    wo["status"] = "completed"
    wo["completed"] = day
    wo["late_refunded"] = True       # judged with the agreed start date (nothing to give back later)
    if wo.get("contract"):
        wo["status"] = "closed"
        mc = comp["contracts"].get(wo["contract"])
        if mc:
            mc["missed"] = 0
        cust = comp["customers"].get(wo["customer"])
        if cust:
            cust["satisfaction"] = min(100, (cust["satisfaction"] or 70) + 3)
        g.company_event(comp, c("MAINTENANCE DONE", "green") + " %s for contract %s (covered by the monthly fee)." % (wo["id"], wo["contract"]))
        return
    skill = sum(e["skill"] for e in crew) / float(len(crew))
    sat = 58 + skill * 6 + (6 if wo["informed"] else 0) - wo["delay_days"] * 3 + wo.get("sat_adjust", 0)
    late = days_too_late(wo.get("started") or day, wanted_day(wo))
    if late:
        sat -= min(25, 5 + late // 2)
    sat = max(0, min(100, int(sat + random.randint(-6, 6))))
    wo["satisfaction"] = sat
    comp["reputation"] = max(0, min(100, comp["reputation"] + (sat - 62) / 8.0))
    cust = comp["customers"].get(wo["customer"])
    if cust:
        cust["jobs_done"] += 1
        cust["satisfaction"] = sat
        mail(g, comp, cust["name"], "Job finished (%s)" % wo["id"],
             "The %s is finished. Satisfaction: %d/100.%s Please send the invoice.\n\n%s" % (
                 data.JOBS[wo["job"]]["name"], sat, " Great work!" if sat >= 80 else "", cust["contact"]), ref=wo["id"])
    g.company_event(comp, c("COMPLETED", "green", "b") + " %s %s - satisfaction %d/100. Send the invoice with 'invoice %s'." % (
        wo["id"], data.JOBS[wo["job"]]["name"], sat, wo["id"]))
    field = data.JOBS[wo["job"]]["field"]
    has_mc = any(m["customer"] == wo["customer"] and m["field"] == field and m["status"] in ("offered", "countered", "active")
                 for m in comp["contracts"].values())
    if cust and sat >= 70 and not has_mc and random.random() < 0.3:
        cust["wants_contract"] = field
        fee = contracts.fair_fee("maint_" + field, 2)
        mail(g, comp, cust["name"], "Maintenance contract?",
             "We are very happy with the new installation. Could you offer us a %s maintenance contract? "
             "(contract offer %s %s <monthly fee> visits=2 - around %s per month seems normal)" % (
                 data.FIELDS[field]["name"], cust["id"], field, money(fee)))
    if wo.get("rfq_from"):
        b2b.remote_completed(g, comp, wo, sat)
    if wo.get("subcontract_from"):
        parent = g.s["companies"].get(wo["subcontract_from"])
        if parent:
            g.company_event(parent, "Sister company %s completed subcontracted job %s." % (comp["name"], wo["id"]))


def cancel_workorder(g, comp, wo, reason):
    wo["status"] = "cancelled"
    comp["reputation"] = max(0, comp["reputation"] - 5)
    g.company_event(comp, c("CANCELLED", "red", "b") + " %s: %s Reputation -5." % (wo["id"], reason))


# ================================================================== daily tick
def company_day(g, comp, day):
    wd = is_workday(day)
    # staff: new hires start, training finishes
    for e in list(comp["employees"].values()):
        if e["status"] == "pending" and day >= e["start_day"]:
            e["status"] = "active"
            g.company_event(comp, c("NEW HIRE", "green") + " %s (%s) started today." % (e["name"], e["role"]))
        t = e.get("training")
        if t and day >= t["end"]:
            course = t["course"]
            e["training"] = None
            e["morale"] = min(100, e["morale"] + 10)
            if course == "skill":
                e["skill"] = min(5, e["skill"] + 1)
            elif course == "office":
                e["skill"] = min(5, e["skill"] + 1)
                e["role"] = "office" if e["role"] != "technician" else e["role"]
            elif course not in e["certs"]:
                e["certs"].append(course)
            g.company_event(comp, c("TRAINING DONE", "green") + " %s completed '%s'." % (e["name"], data.COURSES[course]["name"]))
        elif t and day == t["start"]:
            g.company_event(comp, "%s started training '%s' (until %s)." % (e["name"], data.COURSES[t["course"]]["name"], fmt_day(t["end"])))
    # staff serving their notice period leave; slackers keep (or stop) slacking
    for e in list(comp["employees"].values()):
        if e.get("leaving") is not None and day >= e["leaving"]:
            remove_employee(comp, e)
            g.company_event(comp, c("LEFT", "yellow", "b") + " %s's notice period is over; they have left the company." % e["name"])
            continue
        if wd and e.get("slacking"):
            e["slacking"] -= 1
    # contracts and taxes
    contracts.maintenance_daily(g, comp, day)
    contracts.supplier_daily(g, comp, day)
    taxes.daily(g, comp, day)
    # licences
    for f, ready in list(comp["licenses"].items()):
        if day >= ready:
            del comp["licenses"][f]
            if f not in comp["fields"]:
                comp["fields"].append(f)
            g.company_event(comp, c("LICENSE GRANTED", "green", "b") + " You may now do %s work." % data.FIELDS[f]["name"])
    # deliveries
    for po in comp["pos"].values():
        if po["status"] == "ordered" and day >= po["arrival"]:
            po["status"] = "delivered"
            if po.get("pay_on_delivery") and not po.get("paid"):
                net = po["cost"]
                taxes.vat_on_purchase(comp, net)
                if po["kind"] != "vehicle":
                    book(g, comp, "cost", net)     # vehicles are depreciated yearly instead
                ledger(g, comp, -po["pay_on_delivery"], "%s %s (paid on delivery, %s)" % (po["supplier"], po["name"], po["id"]))
                po["paid"] = True
                po["paid_day"] = day
            if po["kind"] == "tool":
                comp["tools"][po["item"]] = comp["tools"].get(po["item"], 0) + po["qty"]
                g.company_event(comp, "DELIVERED %s x%d (%s)." % (data.TOOLS[po["item"]]["name"], po["qty"], po["id"]))
            elif po["kind"] == "vehicle":
                v = comp["vehicles"].get(po["vehicle"])
                if v:
                    v["status"] = "active"
                g.company_event(comp, "DELIVERED new %s %s (%s)." % (data.VEHICLES[po["item"]]["name"], po["vehicle"], po["id"]))
            elif po["kind"] == "product":
                wo = comp["workorders"].get(po.get("wo"))
                if wo and wo["status"] not in ("cancelled",):
                    wo["materials_ready"] = True
                    g.company_event(comp, "DELIVERED materials for %s (%s)." % (wo["id"], po["id"]))
                else:
                    if po["item"]:
                        comp["inventory"][po["item"]] = comp["inventory"].get(po["item"], 0) + po["qty"]
                    g.company_event(comp, "DELIVERED %s x%d to stock (%s)." % (po["name"], po["qty"], po["id"]))
    # rentals (vans and equipment)
    from . import commands_rental
    commands_rental.daily(g, comp, day)
    # the work itself
    if wd:
        process_work(g, comp, day)
    # rentals whose last day this was are collected now, after the day's work
    commands_rental.collect(g, comp, day)
    # temps: count the booked day, weekly agency bill, bookings that end
    from . import commands_temp, commands_workshop, commands_valuation
    commands_temp.daily(g, comp, day)
    commands_workshop.daily(g, comp, day)
    commands_valuation.daily(g, comp, day)
    # stock room: automatic reordering
    if wd:
        from . import commands_stock
        commands_stock.daily(g, comp, day)
    # quote responses
    calc.quotes_daily(g, comp, day)
    # candidate responses
    for cand in list(comp["candidates"].values()):
        off = cand.get("offer")
        if off and day >= off["respond"]:
            _candidate_answer(g, comp, cand, day)
    # NPC business offers
    for of in g.s["world"]["offers"].values():
        if of["status"] == "pending" and of["kind"] == "npc" and of["buyer"] == comp["id"] and day >= of["respond"]:
            g.npc_answer(of)
    # new requests and expiry
    if wd:
        generate_requests(g, comp, day)
        comp["prospects_today"] = 0
    for r in comp["requests"].values():
        if r["status"] == "open" and day > r["expires"]:
            r["status"] = "expired"
            g.company_event(comp, c("EXPIRED", "dim") + " Request %s: the customer found someone else (no quote in time)." % r["id"])
    # customers pay their invoices
    for inv in comp["invoices"].values():
        if inv["status"] == "sent" and day >= inv["pay_day"]:
            inv["status"] = "paid"
            did = g.new_id("D")
            comp["deposits"][did] = {"id": did, "invoice": inv["id"], "amount": inv["amount"], "day": day}
            g.company_event(comp, c("PAYMENT RECEIVED", "green") + " %s for %s. Book it with 'process'." % (money(inv["amount"]), inv["id"]))
        elif inv["status"] == "sent" and day == inv["due"] + 1:
            g.company_event(comp, c("OVERDUE", "yellow") + " Invoice %s is past due. Send a reminder: 'remind %s'." % (inv["id"], inv["id"]))
    # debt collection
    from . import commands_collect, commands_court
    commands_collect.daily(g, comp, day)
    commands_court.daily(g, comp, day)
    from . import commands_customer
    commands_customer.daily(g, comp, day)
    office = has_office(comp, day)
    if office and comp["deposits"]:
        total = sum(d["amount"] for d in comp["deposits"].values())
        for d in comp["deposits"].values():
            ledger(g, comp, d["amount"], "Payment %s" % d["invoice"])
        comp["deposits"] = {}
        g.company_event(comp, "Office staff booked %s of received payments." % money(total))
    # supplier bills
    for b in comp["bills"].values():
        if b["status"] != "unpaid":
            continue
        if office and day >= b["due"] - 2 and comp["cash"] >= b["amount"]:
            b["status"] = "paid"
            ledger(g, comp, -b["amount"], "Bill %s %s" % (b["id"], b["supplier"]))
            b2b.bill_paid(g, comp, b)
            g.company_event(comp, "Office staff paid bill %s (%s)." % (b["id"], money(b["amount"])))
        elif day > b["due"] and (day - b["due"]) % 7 == 0:
            fee = round(b["amount"] * 0.015, 2)
            b["amount"] = round(b["amount"] + fee, 2)
            g.company_event(comp, c("LATE FEE", "red") + " Bill %s is overdue: %s late fee added.%s" % (
                b["id"], money(fee), " Suppliers have put you on CREDIT HOLD." if day > b["due"] + 30 else ""))
    # monthly costs on the first of the month
    if date_of(day).day == 1:
        mc = monthly_costs(g, comp)
        for k, v in mc.items():
            if not v or k == "interest":
                continue     # loan installments are collected by the bank
            if k == "wages":
                # employees get their net wage now; the withheld wage tax goes to the tax office
                ledger(g, comp, -v * (1 - data.PAYROLL_TAX_RATE), "Net wages")
                taxes.book(g, comp, "cost", v)
                taxes.payroll_return(g, comp, v)
            else:
                ledger(g, comp, -v, "Monthly %s" % k, pl="cost")
        g.company_event(comp, "Monthly costs: %s (wages %s of which %s payroll tax to file, vehicles %s, rent %s, interest %s%s)." % (
            money(sum(mc.values())), money(mc["wages"]), money(mc["wages"] * data.PAYROLL_TAX_RATE), money(mc["vehicles"]),
            money(mc["rent"]), money(mc["interest"]), ", accountant %s" % money(mc["accountant"]) if mc["accountant"] else ""))
        if comp["cash"] < 0:
            interest = -comp["cash"] * (bank.base_rate(g) + 8) / 1200.0
            ledger(g, comp, -interest, "Overdraft interest", pl="cost")
            g.company_event(comp, c("OVERDRAWN", "red", "b") + " Your account is negative; overdraft interest %s." % money(interest))
    # morale and job market once a week
    if date_of(day).weekday() == 0:
        for e in list(comp["employees"].values()):
            if e["status"] != "active" or e.get("temp"):
                continue
            market = data.WAGES[e["role"]] * (0.9 + 0.08 * e["skill"]) * wage_mult(g)
            e["morale"] += 2 if e["wage"] >= market * 0.97 else -2
            if day - e.get("last_contact", -99) > 31:     # no contact for over a month
                e["morale"] -= 1
            e["morale"] = max(0, min(100, e["morale"]))
            if e["morale"] < 40:
                g.company_event(comp, c("UNHAPPY", "yellow") + " %s has low morale (%d). Call them, raise their wage (market %s) or offer training." % (
                    e["name"], e["morale"], money(market)))
            if e.get("leaving") is not None:
                if e.get("resigned") and e["morale"] >= 55:
                    e["leaving"] = None
                    e["resigned"] = False
                    mail(g, comp, e["name"], "Resignation withdrawn", "Things have improved a lot. I would like to stay after all!")
                    g.company_event(comp, c("STAYING", "green") + " %s withdrew their resignation." % e["name"])
                continue
            if e["morale"] < 25 and random.random() < 0.25:
                e["leaving"] = day + data.CONTRACT_NOTICE_DAYS
                e["resigned"] = True
                mail(g, comp, e["name"], "Resignation",
                     "I hereby resign. With my one month notice period my last day is %s. "
                     "I hardly hear from management and the pay is poor." % fmt_day(e["leaving"]))
                g.company_event(comp, c("RESIGNED", "red", "b") + " %s resigned; last day %s. Raise their morale above 55 (talk, wage, training) and they may stay." % (
                    e["name"], fmt_day(e["leaving"])))
                continue
            if not e.get("slacking") and e["role"] != "office":
                chance = 0.03 + max(0, 60 - e["morale"]) / 250.0 + (0.04 if day - e.get("last_contact", -99) > 20 else 0)
                if random.random() < chance:
                    e["slacking"] = random.randint(5, 20)
        refresh_candidates(g, comp)
    b2b.company_day(g, comp, day)
    bank.company_day(g, comp, day)    # last: may declare the company bankrupt


def remove_employee(comp, e):
    comp["employees"].pop(e["id"], None)
    for wo in comp["workorders"].values():
        if e["id"] in wo["crew"]:
            wo["crew"].remove(e["id"])


def _candidate_answer(g, comp, cand, day):
    off = cand["offer"]
    ask = cand["wage"]
    cand["offer"] = None
    if off["wage"] >= ask or (off["wage"] >= ask * 0.92 and random.random() < 0.5):
        e = dict(cand)
        e.pop("offer", None)
        e.pop("notice", None)
        e.update({"slacking": 0, "perf": [], "warnings": 0, "leaving": None})
        e["wage"] = off["wage"]
        e["status"] = "pending"
        e["start_day"] = add_workdays(day, cand.get("notice", 10))
        e["email"] = email_for(e["name"], domain_for(comp["name"]))
        e["last_contact"] = day
        comp["employees"][e["id"]] = e
        del comp["candidates"][cand["id"]]
        mail(g, comp, cand["name"], "Job offer accepted", "I accept your offer of %s per month. After my notice period I can start on %s." % (
            money(off["wage"]), fmt_day(e["start_day"])))
        g.company_event(comp, c("HIRED", "green") + " %s accepted (%s/month) and starts %s." % (cand["name"], money(off["wage"]), fmt_day(e["start_day"])))
    elif off["wage"] >= ask * 0.8:
        counter = int(ask * random.uniform(0.97, 1.03) / 10) * 10
        cand["wage"] = counter
        mail(g, comp, cand["name"], "Re: job offer", "Thank you for the offer, but I am looking for %s per month. (hire %s %d)" % (money(counter), cand["id"], counter))
        g.company_event(comp, "CANDIDATE %s wants %s per month instead." % (cand["name"], money(counter)))
    else:
        del comp["candidates"][cand["id"]]
        mail(g, comp, cand["name"], "Re: job offer", "Sorry, your offer is far below what I expect. I have accepted another job.")
        g.company_event(comp, "CANDIDATE %s refused the offer and is no longer available." % cand["name"])
