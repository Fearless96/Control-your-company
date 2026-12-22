"""Calculations: the costing behind every quote, handled like work orders.
A calculation has lines (labour, travel, products, materials, site costs,
extras), a start date, a date by which the customer wants it, and a
valid-until date. Customers sometimes answer after the price has expired and
still want it - then you decide to honour, requote or decline."""
import math
import random

from . import data, world, contracts, geography
from .util import add_workdays, fmt_day, money, c

LABOUR_COST = 32       # internal cost per labour hour
LABOUR_RATE = 65       # default selling rate per labour hour
TRAVEL_COST = 0.35     # per km


def _fit_model(g, job, mid):
    """A product to quote for this job: the wished one, its successor if discontinued, or the newest."""
    if not job["system"]:
        return None
    model = g.s["world"]["products"].get(mid) if mid else None
    if not model or model["status"] == "discontinued":
        model = world.successor(g, model) if model else world.newest_model(g, job["system"])
    return model["id"] if model else None


def item_models(g, comp, calc):
    """Model per item of the request (main job first)."""
    from . import company as co
    req = comp["requests"][calc["request"]]
    items = co.request_items(req)
    extra = list(calc.get("extra_models") or [])
    out = [calc["model"]]
    for k, it in enumerate(items[1:]):
        mid = extra[k] if k < len(extra) else None
        out.append(mid or _fit_model(g, data.JOBS[it["job"]], it["model"]))
    return out


def lead_days(g, comp, calc):
    from . import company as co, supply
    req = comp["requests"][calc["request"]]
    lead = 2
    for it, mid in zip(co.request_items(req), item_models(g, comp, calc)):
        m = g.s["world"]["products"].get(mid) if mid else None
        if m:
            lead = max(lead, supply.best_days(g, m, it["qty"]))
    return lead


def new_calc(g, comp, req, model_id=None):
    from . import company as co
    job = data.JOBS[req["job"]]
    day = g.s["day"]
    mid = _fit_model(g, job, model_id or req.get("model"))
    cid = g.new_id("CA")
    calc = {"id": cid, "request": req["id"], "status": "draft", "lines": [], "labour_rate": LABOUR_RATE,
            "markup": 25.0, "discount": 0.0, "fixed_price": None, "model": mid,
            "qty": req["qty"], "start": None, "valid_until": add_workdays(day, 15), "due": req["expires"],
            "quote": None, "wo": None, "created": day, "sent": None,
            "extra_models": [_fit_model(g, data.JOBS[it["job"]], it["model"]) for it in co.request_items(req)[1:]]}
    comp["calcs"][cid] = calc
    rebuild(g, comp, calc)
    calc["start"] = max(req["desired"], add_workdays(day, lead_days(g, comp, calc) + 3))
    return calc


def rebuild(g, comp, calc):
    """(Re)create the standard lines from the job(s); extra lines you added are kept."""
    from . import company as co
    req = comp["requests"][calc["request"]]
    cust = comp["customers"][req["customer"]]
    extras = [l for l in calc["lines"] if l["kind"] == "other"]
    items = co.request_items(req)
    items[0]["qty"] = calc.get("qty") or items[0]["qty"]
    models = item_models(g, comp, calc)
    combined = len(items) > 1
    dist = world.distance(comp["hq"], cust["city"])
    lines = []
    days = 0
    for it, mid in zip(items, models):
        job = data.JOBS[it["job"]]
        hours = data.job_hours(it["job"], it["qty"])
        days += hours / (8.0 * job["crew"])
        pre = (job["name"] + ": ") if combined else ""
        lines.append({"kind": "labour", "desc": "%sLabour, %d person(s)" % (pre, job["crew"]), "qty": hours, "unit": "h",
                      "cost": LABOUR_COST, "price": calc["labour_rate"]})
        if job["system"] and mid:
            m = g.s["world"]["products"][mid]
            cost = contracts.price(g, comp, data.DEFAULT_SUPPLIER["products"], world.product_price(g, m))
            lines.append({"kind": "product", "desc": "%s [%s]" % (m["name"], m["id"]), "qty": it["qty"], "unit": "pcs",
                          "cost": cost, "price": round(cost * (1 + calc["markup"] / 100.0), 2)})
        mat = data.job_materials(it["job"], it["qty"])
        if mat:
            lines.append({"kind": "materials", "desc": "%sInstallation materials" % pre, "qty": 1, "unit": "set",
                          "cost": mat, "price": round(mat * (1 + calc["markup"] / 100.0), 2)})
    days = max(1, math.ceil(days))
    lines.insert(1, {"kind": "travel", "desc": "Travel %d km x2, %s" % (dist, cust["city"]), "qty": days, "unit": "trip",
                     "cost": round(dist * 2 * TRAVEL_COST, 2), "price": round(dist * 2 * TRAVEL_COST, 2)})
    lost = geography.site_hours_lost(cust)
    if lost:
        lines.append({"kind": "site", "desc": "Site access (%s%s)" % ("city centre parking" if cust.get("centre") else "",
                                                                   ", floor %d" % cust["floor"] if cust.get("building") == "apartment" and cust.get("floor") else ""),
                      "qty": days, "unit": "day", "cost": 15 + lost * LABOUR_COST, "price": 25 + lost * calc["labour_rate"]})
    calc["lines"] = lines + extras


def totals(calc):
    cost = sum(l["qty"] * l["cost"] for l in calc["lines"])
    price = sum(l["qty"] * l["price"] for l in calc["lines"]) * (1 - calc["discount"] / 100.0)
    if calc["fixed_price"]:
        price = calc["fixed_price"]
    margin = (price - cost) / price * 100 if price else 0
    return round(cost, 2), round(price, 2), margin


def checklist(g, comp, calc):
    """Return (ok, problems) like the work order planning checklist."""
    req = comp["requests"][calc["request"]]
    job = data.JOBS[req["job"]]
    day = g.s["day"]
    probs = []
    cost, price, margin = totals(calc)
    if margin < 5:
        probs.append("margin is only %.0f%%" % margin)
    from . import company as co
    lead = lead_days(g, comp, calc)
    for mid in item_models(g, comp, calc):
        m = g.s["world"]["products"].get(mid) if mid else None
        if m and m["status"] == "discontinued":
            probs.append("%s is discontinued - choose another model" % m["name"])
        elif m and m["status"] == "eol" and m["discontinue_day"] < calc["start"]:
            probs.append("%s is discontinued on %s, before the start date" % (m["name"], fmt_day(m["discontinue_day"])))
    if calc["start"] < add_workdays(day, lead):
        probs.append("start %s is before the products can arrive (%d working days)" % (fmt_day(calc["start"]), lead))
    if calc["valid_until"] <= day:
        probs.append("valid-until date has passed")
    if req["status"] != "open" and calc["status"] == "draft":
        probs.append("request is %s" % req["status"])
    for it in co.request_items(req):
        j = data.JOBS[it["job"]]
        if world.job_banned(g, it["job"]):
            probs.append("%s is banned by regulation" % j["name"])
        if j["field"] not in comp["fields"]:
            probs.append("you are not licensed for %s (%s)" % (data.FIELDS[j["field"]]["name"], j["name"]))
    return probs


def status_of(comp, calc):
    q = comp["quotes"].get(calc["quote"]) if calc["quote"] else None
    if calc["status"] == "draft":
        req = comp["requests"].get(calc["request"])
        return "missed" if req and req["status"] == "expired" else "draft"
    return q["status"] if q else calc["status"]


def make_quote(g, comp, req, price, start, model_id, valid_until, calc_id=None, extra_models=None):
    """Send a quote to the customer. Returns the quote."""
    from . import company as co
    day = g.s["day"]
    qid = g.new_id("Q")
    slow = random.random() < 0.25 and not req.get("lead")
    respond = add_workdays(day, random.randint(1, 3))
    if slow:
        respond = valid_until + random.randint(3, 20)      # this customer takes their time
    q = {"id": qid, "request": req["id"], "price": price, "start": start, "model": model_id, "status": "pending",
         "rounds": 0, "counter": None, "created": day, "respond": respond, "valid_until": valid_until, "calc": calc_id}
    items = co.request_items(req)
    if len(items) > 1:
        q["models"] = list(extra_models or [it["model"] for it in items[1:]])
    comp["quotes"][qid] = q
    req["status"] = "quoted"
    cu = comp["customers"][req["customer"]]
    job = data.JOBS[req["job"]]
    models = [model_id] + list(q.get("models") or [])
    what = "\n".join("  - " + co.item_text(g, dict(it, model=mid)) for it, mid in zip(items, models))
    co.sent(g, comp, cu["email"], "Quote %s for %s" % (qid, job["name"] + (" + %d more" % (len(items) - 1) if len(items) > 1 else "")),
            "Dear %s,\n\nFor:\n%s\nwe quote %s excl. VAT in total, start %s. This offer is valid until %s.\n\n%s" % (
                cu["contact"], what, money(price), fmt_day(start), fmt_day(valid_until), comp["name"]))
    if req.get("rfq"):
        from . import b2b
        b2b.rfq_quoted(g, comp, req, q)
    return q


def send(g, comp, calc):
    req = comp["requests"][calc["request"]]
    cost, price, margin = totals(calc)
    q = make_quote(g, comp, req, round(price, -1) or price, calc["start"], calc["model"], calc["valid_until"], calc["id"],
                   extra_models=item_models(g, comp, calc)[1:])
    calc["status"] = "sent"
    calc["quote"] = q["id"]
    calc["sent"] = g.s["day"]
    return q


def quotes_daily(g, comp, day):
    """Customer answers, expired quotes and customers who come back late."""
    from . import company as co
    for q in comp["quotes"].values():
        req = comp["requests"].get(q["request"])
        if not req or req.get("lead") or req.get("rfq"):
            continue        # competitive requests and company RFQs are decided elsewhere
        vu = q.get("valid_until")
        cust = comp["customers"][req["customer"]]
        if q["status"] == "pending" and vu is not None and day > vu and q["respond"] > vu:
            q["status"] = "expired"
            g.company_event(comp, c("QUOTE EXPIRED", "dim") + " %s for %s passed its valid-until date (%s) without an answer." % (
                q["id"], cust["name"], fmt_day(vu)), minor=True)
        elif q["status"] == "pending" and day >= q["respond"]:
            g.company_event(comp, "QUOTE %s %s." % (q["id"], co.evaluate_quote(g, comp, q, day)))
        elif q["status"] == "expired" and day >= q["respond"]:
            if co.quote_ratio(g, comp, q) <= 1.05:
                q["status"] = "late"
                q["late_deadline"] = add_workdays(day, 5)
                co.mail(g, comp, "%s <%s>" % (cust["name"], cust["email"]), "Re: quote %s - is this price still valid?" % q["id"],
                        "We know your offer expired on %s, but we would like to go ahead at %s. Can you still do it for that price?\n"
                        "(calc honour %s / calc requote %s <price> / calc decline %s)\n\n%s" % (
                            fmt_day(vu), money(q["price"]), q.get("calc") or q["id"], q.get("calc") or q["id"],
                            q.get("calc") or q["id"], cust["contact"]), ref=q["id"])
                g.company_event(comp, c("LATE ANSWER", "yellow", "b") + " %s wants quote %s at the expired price %s. Answer by %s." % (
                    cust["name"], q["id"], money(q["price"]), fmt_day(q["late_deadline"])))
            else:
                q["status"] = "lapsed"
                req["status"] = "lost"
        elif q["status"] == "late" and day > q["late_deadline"]:
            q["status"] = "lapsed"
            req["status"] = "lost"
            comp["reputation"] = max(0, comp["reputation"] - 0.5)
            g.company_event(comp, "%s gave up on quote %s: you never answered their question about the price." % (cust["name"], q["id"]))
        elif q["status"] == "requoted" and day >= q["respond"]:
            old = q["late_price"]
            if q["price"] <= old or (q["price"] <= old * 1.08 and random.random() < 0.5):
                co.accept_quote(g, comp, q)
                g.company_event(comp, "QUOTE %s: %s accepted your new price %s." % (q["id"], cust["name"], money(q["price"])))
            else:
                q["status"] = "refused"
                req["status"] = "lost"
                co.mail(g, comp, cust["name"], "Re: quote %s" % q["id"], "We wanted your original price of %s. We'll look elsewhere." % money(old))
                g.company_event(comp, "QUOTE %s: %s refused the new price; they wanted %s." % (q["id"], cust["name"], money(old)))


def late_action(g, comp, q, action, price=None):
    from . import company as co
    req = comp["requests"][q["request"]]
    cust = comp["customers"][req["customer"]]
    if action == "honour":
        wo = co.accept_quote(g, comp, q)
        co.sent(g, comp, cust["email"], "Re: quote %s" % q["id"], "Of course - we honour our price of %s." % money(q["price"]))
        comp["reputation"] = min(100, comp["reputation"] + 0.5)
        return "You honour the old price of %s. Work order %s created (start %s)." % (money(q["price"]), ", ".join(wo.get("bundle") or [wo["id"]]), fmt_day(wo["promised"]))
    if action == "requote":
        q["late_price"] = q["price"]
        q["price"] = price
        q["status"] = "requoted"
        q["respond"] = add_workdays(g.s["day"], random.randint(1, 2))
        co.sent(g, comp, cust["email"], "Re: quote %s" % q["id"], "Prices have changed; we can do it for %s." % money(price))
        return "New price %s sent to %s (they wanted %s)." % (money(price), cust["name"], money(q["late_price"]))
    q["status"] = "declined"
    req["status"] = "lost"
    co.sent(g, comp, cust["email"], "Re: quote %s" % q["id"], "Sorry, our offer has expired and we cannot do it for that price anymore.")
    return "You declined. %s was informed." % cust["name"]
