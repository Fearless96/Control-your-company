"""Maintenance contracts with customers and discount contracts with suppliers.
Every contract runs until someone gives notice; it then ends one month later."""
import random

from . import data
from .util import add_workdays, fmt_day, money, date_of, c


def notice_end(g):
    return g.s["day"] + data.CONTRACT_NOTICE_DAYS


# ======================================================================= maintenance
def fair_fee(job_id, visits):
    job = data.JOBS[job_id]
    return job["hours"] * data.HOURLY_MARKET_RATE * 1.35 * visits / 12.0 + 15


def offer_maintenance(g, comp, cust, field, fee, visits):
    from . import company as co
    mcid = g.new_id("MC")
    want = cust.get("wants_contract") == field
    done_field = any(w["customer"] == cust["id"] and data.JOBS[w["job"]]["field"] == field
                     for w in comp["workorders"].values() if w["status"] in ("completed", "invoiced", "paid", "closed"))
    mc = {"id": mcid, "customer": cust["id"], "field": field, "job": "maint_" + field, "fee": fee, "visits": visits,
          "status": "offered", "counter": None, "rounds": 0, "respond": add_workdays(g.s["day"], random.randint(1, 3)),
          "budget": random.uniform(0.85, 1.3) + (0.15 if want else 0), "interested": want or done_field or random.random() < 0.45,
          "start": None, "end": None, "next_visit": None, "visit_wo": None, "missed": 0, "created": g.s["day"]}
    comp["contracts"][mcid] = mc
    co.sent(g, comp, cust["email"], "Maintenance contract offer %s" % mcid,
            "We offer a %s maintenance contract: %d visit(s) per year for %s per month (excl. VAT). "
            "Either party can end it with one month notice." % (data.FIELDS[field]["name"], visits, money(fee)))
    return mc


def _answer_maintenance(g, comp, mc):
    from . import company as co
    cust = comp["customers"][mc["customer"]]
    who = "%s <%s>" % (cust["name"], cust["email"])
    if not mc["interested"]:
        mc["status"] = "refused"
        co.mail(g, comp, who, "Re: maintenance contract %s" % mc["id"], "Thanks, but we are not interested in a maintenance contract.")
        return "refused (not interested)"
    budget = fair_fee(mc["job"], mc["visits"]) * mc["budget"] * (0.9 + comp["reputation"] / 400.0)
    ratio = mc["fee"] / budget
    if ratio <= 1.0:
        mc["status"] = "active"
        mc["start"] = g.s["day"]
        mc["next_visit"] = add_workdays(g.s["day"], random.randint(10, 40))
        co.mail(g, comp, who, "Re: maintenance contract %s - accepted" % mc["id"],
                "We accept the maintenance contract at %s per month. First visit expected around %s." % (money(mc["fee"]), fmt_day(mc["next_visit"])))
        return "accepted"
    if ratio <= 1.25 and mc["rounds"] < 3:
        mc["status"] = "countered"
        mc["counter"] = round(min(mc["fee"] * 0.95, budget * random.uniform(0.9, 1.0)))
        co.mail(g, comp, who, "Re: maintenance contract %s - counter offer" % mc["id"],
                "We like the idea, but would pay %s per month. (contract accept %s / contract counter %s <fee> / contract withdraw %s)" % (
                    money(mc["counter"]), mc["id"], mc["id"], mc["id"]))
        return "counter offer %s/month" % money(mc["counter"])
    mc["status"] = "refused"
    co.mail(g, comp, who, "Re: maintenance contract %s" % mc["id"], "%s per month is too much for us." % money(mc["fee"]))
    return "refused (too expensive)"


def terminate(g, comp, contract, by_customer=False, reason=""):
    contract["status"] = "terminating"
    contract["end"] = notice_end(g)
    return contract["end"]


def maintenance_daily(g, comp, day):
    from . import company as co
    for mc in comp["contracts"].values():
        if mc["status"] in ("offered",) and day >= mc["respond"]:
            g.company_event(comp, "CONTRACT %s: %s." % (mc["id"], _answer_maintenance(g, comp, mc)))
            continue
        if mc["status"] not in ("active", "terminating"):
            continue
        cust = comp["customers"].get(mc["customer"])
        if mc["status"] == "terminating" and day >= mc["end"]:
            mc["status"] = "ended"
            g.company_event(comp, "CONTRACT %s with %s has ended." % (mc["id"], cust["name"] if cust else "?"))
            continue
        # monthly invoice
        if date_of(day).day == 1 and mc["start"] is not None and mc["start"] < day:
            co.create_invoice(g, comp, mc["customer"], mc["fee"], text="Maintenance contract %s" % mc["id"], contract=mc["id"])
            g.company_event(comp, "Invoiced %s for maintenance contract %s." % (money(mc["fee"]), mc["id"]), minor=True)
        # visits
        wo = comp["workorders"].get(mc["visit_wo"]) if mc["visit_wo"] else None
        if wo and wo["status"] in ("closed", "cancelled"):
            mc["visit_wo"] = None
            wo = None
        from . import commands_customer as cc
        if cc.hold_daily(g, comp, mc, day):
            pass                                  # visits on hold until the customer pays
        elif not wo and mc["status"] == "active" and day >= mc["next_visit"]:
            wo = co.create_workorder(g, comp, mc["customer"], mc["job"], None, 1, 0, add_workdays(day, 10))
            wo["contract"] = mc["id"]
            wo["materials_ready"] = True
            mc["visit_wo"] = wo["id"]
            mc["visit_due"] = day
            mc["next_visit"] = day + int(365 / mc["visits"])
            g.company_event(comp, c("MAINTENANCE DUE", "cyan") + " %s at %s: work order %s created. Plan it within 2 weeks." % (
                mc["id"], cust["name"] if cust else "?", wo["id"]))
            owed = cc.debts(g, comp, mc["customer"])
            if owed:
                g.company_event(comp, c("UNPAID", "yellow") + " %s still owes you %s (%s). You may refuse this visit until they pay: 'contract refuse %s'." % (
                    cust["name"] if cust else "?", money(sum(i["amount"] for i in owed)), ", ".join(i["id"] for i in owed), mc["id"]))
        elif wo and day - mc.get("visit_due", day) in (30, 60):
            mc["missed"] += 1
            co.mail(g, comp, cust["name"], "Maintenance overdue (%s)" % mc["id"],
                    "Our maintenance visit is long overdue. We pay for this contract every month!")
            comp["reputation"] = max(0, comp["reputation"] - 1)
            g.company_event(comp, c("COMPLAINT", "red") + " %s: maintenance visit %s is %d days overdue." % (mc["id"], wo["id"], day - mc["visit_due"]))
            if mc["missed"] >= 2 and mc["status"] == "active":
                end = terminate(g, comp, mc, by_customer=True)
                co.mail(g, comp, cust["name"], "Termination of maintenance contract %s" % mc["id"],
                        "Because you keep missing visits we terminate the contract per %s (one month notice)." % fmt_day(end))
                g.company_event(comp, c("CONTRACT TERMINATED", "red") + " by %s, ends %s." % (cust["name"], fmt_day(end)))
        # customers occasionally end contracts themselves
        if mc["status"] == "active" and date_of(day).day == 15:
            sat = cust.get("satisfaction") if cust else None
            if random.random() < 0.01 or (sat is not None and sat < 45 and random.random() < 0.2):
                end = terminate(g, comp, mc, by_customer=True)
                co.mail(g, comp, cust["name"], "Termination of maintenance contract %s" % mc["id"],
                        "We have decided to end our maintenance contract. With one month notice it ends on %s." % fmt_day(end))
                g.company_event(comp, c("CONTRACT TERMINATED", "yellow") + " %s gave notice on %s; it ends %s." % (cust["name"], mc["id"], fmt_day(end)))


# ======================================================================= suppliers
def supplier_key(name):
    k = name.lower()
    if k in data.SUPPLIERS:
        return k
    for key, s in data.SUPPLIERS.items():
        if s["name"].lower().startswith(k):
            return key
    return None


def active_supplier_contract(comp, sup):
    for sc in comp["supplier_contracts"].values():
        if sc["supplier"] == sup and sc["status"] in ("active", "terminating"):
            return sc
    return None


def discount(comp, sup):
    sc = active_supplier_contract(comp, sup)
    return sc["discount"] if sc else 0.0


def spend(comp, sup, days, today):
    return sum(a for d, s, a in comp["purchase_log"] if s == sup and today - d <= days)


def log_purchase(g, comp, sup, net):
    comp["purchase_log"].append([g.s["day"], sup, round(net, 2)])
    if len(comp["purchase_log"]) > 400:
        cutoff = g.s["day"] - 120
        comp["purchase_log"] = [x for x in comp["purchase_log"] if x[0] >= cutoff]


def price(g, comp, sup, base):
    s = data.SUPPLIERS[sup]
    p = base * s["price"] * (1 - discount(comp, sup) / 100.0)
    if len(g.group(comp)) >= 3:
        p *= 0.95
    return round(p, 2)


def lead(sup, base):
    return max(1, int(round(base * data.SUPPLIERS[sup]["lead"])))


def request_contract(g, comp, sup, disc):
    scid = g.new_id("SC")
    comp["supplier_contracts"][scid] = {"id": scid, "supplier": sup, "discount": disc, "status": "requested",
                                        "min_spend": 0, "respond": add_workdays(g.s["day"], random.randint(1, 3)),
                                        "start": None, "end": None, "counter": None, "shortfalls": 0}
    return comp["supplier_contracts"][scid]


def min_spend_for(sup, disc):
    return int(disc * data.SUPPLIERS[sup]["scale"] / 75.0 / 10) * 10


def allowed_discount(g, comp, sup):
    """The best discount a supplier gives you now: more when you buy more and have a good name."""
    s = data.SUPPLIERS[sup]
    vol = spend(comp, sup, 90, g.s["day"])
    allowed = s["max_disc"] * min(1.0, 0.35 + vol / float(s["scale"])) * (0.8 + comp["reputation"] / 250.0)
    return min(s["max_disc"], round(allowed * 2) / 2.0), vol


def request_renegotiation(g, comp, sc, disc):
    sc["reneg"] = {"discount": disc, "status": "requested", "asked": g.s["day"],
                   "respond": add_workdays(g.s["day"], random.randint(1, 3)), "counter": None}
    return sc["reneg"]


def _set_discount(sc, disc):
    sc["discount"] = disc
    sc["min_spend"] = min_spend_for(sc["supplier"], disc)
    sc["shortfalls"] = 0


def _answer_renegotiation(g, comp, sc):
    from . import company as co
    s = data.SUPPLIERS[sc["supplier"]]
    r = sc["reneg"]
    allowed, vol = allowed_discount(g, comp, sc["supplier"])
    subj = "Re: new discount for contract %s" % sc["id"]
    if r["discount"] <= sc["discount"]:          # asking for less is always fine: a lower minimum
        _set_discount(sc, r["discount"])
        sc.pop("reneg")
        co.mail(g, comp, s["name"], subj, "Fine: from now on %.1f%% discount with a minimum purchase of %s per month." % (sc["discount"], money(sc["min_spend"])))
        return "agreed at %.1f%% (minimum now %s per month)" % (sc["discount"], money(sc["min_spend"]))
    if co.credit_hold(g, comp) or sc.get("shortfalls"):
        sc.pop("reneg")
        why = "you have overdue bills" if co.credit_hold(g, comp) else "you did not reach the agreed minimum last month"
        co.mail(g, comp, s["name"], subj, "We will not raise your discount while %s. Your %.1f%% stays." % (why, sc["discount"]))
        return "refused (%s); %.1f%% stays" % (why, sc["discount"])
    if r["discount"] <= allowed:
        _set_discount(sc, r["discount"])
        sc.pop("reneg")
        co.mail(g, comp, s["name"], subj, "Agreed: %.1f%% discount from now on, with a minimum purchase of %s per month." % (sc["discount"], money(sc["min_spend"])))
        return "agreed at %.1f%% (minimum now %s per month)" % (sc["discount"], money(sc["min_spend"]))
    if allowed > sc["discount"]:
        r["status"] = "countered"
        r["counter"] = allowed
        co.mail(g, comp, s["name"], subj, "%.1f%% is too much. Based on what you buy from us (%s in the last 90 days) we can go to %.1f%% "
                "with a minimum of %s per month. (supplier accept %s / supplier decline %s)" % (
                    r["discount"], money(vol), allowed, money(min_spend_for(sc["supplier"], allowed)), sc["id"], sc["id"]))
        return "counter proposal %.1f%%" % allowed
    sc.pop("reneg")
    co.mail(g, comp, s["name"], subj, "Sorry, we cannot give more than your current %.1f%%. Buy more from us first (%s in the last 90 days)." % (sc["discount"], money(vol)))
    return "refused; %.1f%% stays" % sc["discount"]


def _answer_supplier(g, comp, sc):
    from . import company as co
    s = data.SUPPLIERS[sc["supplier"]]
    allowed, vol = allowed_discount(g, comp, sc["supplier"])
    if co.credit_hold(g, comp):
        sc["status"] = "refused"
        co.mail(g, comp, s["name"], "Re: contract request %s" % sc["id"], "We do not sign contracts with customers who have overdue bills.")
        return "refused (overdue bills)"
    if sc["discount"] <= allowed:
        sc["status"] = "active"
        sc["start"] = g.s["day"]
        sc["min_spend"] = min_spend_for(sc["supplier"], sc["discount"])
        co.mail(g, comp, s["name"], "Re: contract request %s - agreed" % sc["id"],
                "Agreed: %.1f%% discount on everything you buy from us, with a minimum purchase of %s per month "
                "(below that we charge 15%% of the shortfall). One month notice for both sides." % (sc["discount"], money(sc["min_spend"])))
        return "agreed at %.1f%%" % sc["discount"]
    if sc["discount"] <= allowed * 1.6 and allowed >= 1:
        sc["status"] = "countered"
        sc["counter"] = allowed
        co.mail(g, comp, s["name"], "Re: contract request %s - counter proposal" % sc["id"],
                "Based on what you buy from us (%s in the last 90 days) we can offer %.1f%% with a minimum of %s per month. "
                "(supplier accept %s)" % (money(vol), allowed, money(min_spend_for(sc["supplier"], allowed)), sc["id"]))
        return "counter proposal %.1f%%" % allowed
    sc["status"] = "refused"
    co.mail(g, comp, s["name"], "Re: contract request %s" % sc["id"],
            "Sorry, %.1f%% is not possible. Buy more from us first (%s in the last 90 days)." % (sc["discount"], money(vol)))
    return "refused"


def supplier_daily(g, comp, day):
    from . import company as co
    for sc in comp["supplier_contracts"].values():
        s = data.SUPPLIERS[sc["supplier"]]
        if sc["status"] == "requested" and day >= sc["respond"]:
            g.company_event(comp, "SUPPLIER CONTRACT %s with %s: %s." % (sc["id"], s["name"], _answer_supplier(g, comp, sc)))
            continue
        r = sc.get("reneg")
        if r and sc["status"] != "active":
            sc.pop("reneg")
        elif r and r["status"] == "requested" and day >= r["respond"]:
            g.company_event(comp, "NEW DISCOUNT %s with %s: %s." % (sc["id"], s["name"], _answer_renegotiation(g, comp, sc)))
        if sc["status"] == "terminating" and day >= sc["end"]:
            sc["status"] = "ended"
            g.company_event(comp, "Supplier contract %s with %s has ended." % (sc["id"], s["name"]))
            continue
        if sc["status"] in ("active", "terminating") and date_of(day).day == 1 and sc["start"] is not None and day - sc["start"] >= 28:
            month = spend(comp, sc["supplier"], 31, day)      # what you bought in the last month (31 days)
            if month < sc["min_spend"]:
                fee = round((sc["min_spend"] - month) * 0.15, 2)
                bid = g.new_id("B")
                comp["bills"][bid] = {"id": bid, "po": sc["id"], "supplier": s["name"], "amount": fee, "due": day + 14, "status": "unpaid"}
                co.book(g, comp, "cost", fee)
                sc["shortfalls"] += 1
                g.company_event(comp, c("SHORTFALL", "yellow") + " You bought %s from %s last month (minimum %s): shortfall fee %s." % (
                    money(month), s["name"], money(sc["min_spend"]), money(fee)))
                if sc["shortfalls"] >= 3 and sc["status"] == "active":
                    terminate(g, comp, sc)
                    co.mail(g, comp, s["name"], "Termination of contract %s" % sc["id"],
                            "You keep missing the agreed minimum. We terminate the contract with one month notice, per %s." % fmt_day(sc["end"]))
            else:
                sc["shortfalls"] = 0
