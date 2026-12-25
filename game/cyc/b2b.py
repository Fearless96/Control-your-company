"""Companies asking companies for quotes.

* Competitive requests: a customer asks several companies (other players and
  outside competitors) for a quote and picks the best one.
* Requests for quotation (RFQ): you ask an outside contractor or another
  player's company to quote for one of your work orders, and subcontract it.
  Contractors also ask you to quote for their jobs."""
import math
import random

from . import data, world
from .util import add_workdays, fmt_day, money, c, business_name, person_name, email_for, domain_for

CONTRACTOR_WORDS = ["Installations", "Technics", "Services", "Contracting", "Engineering", "& Sons"]


def contractors(g):
    w = g.s["world"]
    if not w.get("contractors"):
        w["contractors"] = {}
        for _ in range(9):
            sid = g.new_id("SUB")
            fields = random.sample(list(data.FIELDS), random.randint(2, 4))
            w["contractors"][sid] = {"id": sid, "name": "%s %s" % (business_name().split()[0], random.choice(CONTRACTOR_WORDS)),
                                     "fields": fields, "quality": random.randint(2, 5), "price": random.uniform(0.95, 1.3),
                                     "reliability": random.uniform(0.6, 0.95), "city": random.choice(list(data.CITIES))}
    w.setdefault("leads", {})
    return w["contractors"]


# ================================================================== competitive requests
def maybe_competitive(g, comp, req):
    from . import company as co
    cust = comp["customers"][req["customer"]]
    if random.random() > (0.35 if cust["type"] == "business" else 0.12):
        return
    field = data.JOBS[req["job"]]["field"]
    rivals = [x for x in g.s["companies"].values() if x["owner"] != comp["owner"] and field in x["fields"]]
    random.shuffle(rivals)
    lid = g.new_id("L")
    lead = {"id": lid, "requests": {comp["id"]: req["id"]}, "deadline": add_workdays(req["expires"], 1),
            "npc": round(co.request_fair(g, req) * random.uniform(0.88, 1.2)),
            "status": "open", "customer": cust["name"], "job": req["job"]}
    contractors(g)
    g.s["world"]["leads"][lid] = lead
    req["lead"] = lid
    for other in rivals[:2]:
        cu = co.add_customer(g, other, cust["name"], cust["type"], cust["city"], contact=cust["contact"], email=cust["email"],
                             tel=cust["phone"], addr=cust["street"], building=cust.get("building"), floor=cust.get("floor", 0))
        r2 = co.new_request(g, other, cu["id"], req["job"], source="competitive request", model_id=req["model"], qty=req["qty"],
                            extras=req.get("extras") or [], wish=req.get("wish") or False)
        r2.update({"desired": req["desired"], "budget": req["budget"], "expires": req["expires"], "qty": req["qty"], "lead": lid})
        lead["requests"][other["id"]] = r2["id"]
        g.company_event(other, c("COMPETITIVE", "magenta") + " %s asks several companies to quote (%s). Lowest good offer wins on %s." % (
            cust["name"], r2["id"], fmt_day(lead["deadline"])))
    g.company_event(comp, c("COMPETITIVE", "magenta") + " %s also asks other companies to quote for %s (%s). Decision on %s." % (
        cust["name"], data.JOBS[req["job"]]["name"], req["id"], fmt_day(lead["deadline"])))


def _resolve_lead(g, lead, day):
    from . import company as co
    lead["status"] = "closed"
    entries = []
    for cid, rid in lead["requests"].items():
        comp = g.s["companies"].get(cid)
        req = comp and comp["requests"].get(rid)
        if not req:
            continue
        qs = [q for q in comp["quotes"].values() if q["request"] == rid and q["status"] == "pending"]
        if not qs:
            continue
        q = qs[-1]
        if q.get("valid_until") is not None and q["valid_until"] < day:
            q["status"] = "expired"
            co.mail(g, comp, lead["customer"], "Re: quote %s" % q["id"], "When we decided, your offer had already expired (valid until %s), so we could not consider it." % fmt_day(q["valid_until"]))
            req["status"] = "lost"
            continue
        if q["price"] > co.customer_budget(g, comp, req):
            entries.append((99, comp, req, q))
            continue
        entries.append((q["price"] / (0.9 + comp["reputation"] / 400.0), comp, req, q))
    npc_score = lead["npc"] / (0.9 + 55 / 400.0)
    entries.sort(key=lambda e: e[0])
    winner = entries[0] if entries and entries[0][0] < npc_score else None
    for score, comp, req, q in entries:
        if winner and q is winner[3]:
            wo = co.accept_quote(g, comp, q)
            co.mail(g, comp, lead["customer"], "Re: quote %s - you won!" % q["id"], "After comparing several offers we choose yours at %s." % money(q["price"]))
            g.company_event(comp, c("WON", "green", "b") + " %s chose your offer %s over the competition. Work order %s." % (lead["customer"], q["id"], wo["id"]))
        else:
            q["status"] = "refused"
            req["status"] = "lost"
            co.mail(g, comp, lead["customer"], "Re: quote %s" % q["id"], "Thank you. We compared several offers and chose another company.")
            g.company_event(comp, "LOST competitive request %s: %s chose another company." % (req["id"], lead["customer"]))


def world_day(g, day):
    contractors(g)
    for lead in list(g.s["world"]["leads"].values()):
        if lead["status"] == "open" and day >= lead["deadline"]:
            _resolve_lead(g, lead, day)


def contractor_customer(g, comp):
    """A contractor asks you to quote for part of their job."""
    from . import company as co
    sub = random.choice(list(contractors(g).values()))
    for cu in comp["customers"].values():
        if cu["name"] == sub["name"]:
            return cu
    return co.add_customer(g, comp, sub["name"], "business", sub["city"], notes="Contractor - asks you to subcontract")


# ================================================================== RFQs
def create_rfq(g, comp, wo, key):
    from . import company as co
    key = key.upper()
    day = g.s["day"]
    job = data.JOBS[wo["job"]]
    rid = g.new_id("RFQ")
    subs = contractors(g)
    if key in subs:
        sub = subs[key]
        if job["field"] not in sub["fields"]:
            return None, "%s does not do %s work." % (sub["name"], data.FIELDS[job["field"]]["name"])
        rfq = {"id": rid, "wo": wo["id"], "target": key, "kind": "npc", "name": sub["name"], "status": "requested",
               "price": None, "start": None, "valid_until": None, "respond": add_workdays(day, random.randint(1, 3)), "remote": None}
    elif key in g.s["companies"]:
        target = g.s["companies"][key]
        if target["owner"] == comp["owner"]:
            return None, "That is your own company - use 'subcontract' instead."
        if job["field"] not in target["fields"]:
            return None, "%s is not licensed for %s work." % (target["name"], data.FIELDS[job["field"]]["name"])
        owner = g.s["players"][comp["owner"]]["name"]
        cu = next((x for x in target["customers"].values() if x.get("company") == comp["id"]), None)
        if not cu:
            cu = co.add_customer(g, target, comp["name"], "business", comp["hq"], contact=owner,
                                 email=email_for(owner, domain_for(comp["name"])), notes="Company of player %s" % owner)
            cu["company"] = comp["id"]
        req = co.new_request(g, target, cu["id"], wo["job"], source="RFQ from %s" % comp["name"], model_id=wo["model"])
        req.update({"desired": wo["promised"], "qty": wo["qty"], "rfq": [comp["id"], rid], "expires": add_workdays(day, 8)})
        rfq = {"id": rid, "wo": wo["id"], "target": key, "kind": "player", "name": target["name"], "status": "requested",
               "price": None, "start": None, "valid_until": None, "respond": None, "remote": [key, req["id"]]}
        g.out(target["owner"], c("REQUEST FOR QUOTATION: %s asks %s to quote for %s (request %s). Use 'estimate'/'calc new' and 'quote' as usual." % (
            comp["name"], target["name"], job["name"], req["id"]), "magenta", "b"))
    else:
        return None, "Unknown contractor or company '%s' (see 'rfq list')." % key
    comp["rfqs"][rid] = rfq
    return rfq, None


def rfq_quoted(g, target, req, q):
    from . import company as co
    requester = g.s["companies"].get(req["rfq"][0])
    rfq = requester and requester["rfqs"].get(req["rfq"][1])
    if not rfq:
        return
    rfq.update({"status": "quoted", "price": q["price"], "start": q["start"], "valid_until": q.get("valid_until"), "quote": q["id"]})
    co.mail(g, requester, target["name"], "Quote for your request %s" % rfq["id"],
            "We can do work order %s for %s excl. VAT, start %s, valid until %s. (rfq accept %s / rfq decline %s)" % (
                rfq["wo"], money(q["price"]), fmt_day(q["start"]), fmt_day(q.get("valid_until")), rfq["id"], rfq["id"]))
    g.out(requester["owner"], c("%s quoted %s for your request %s. 'rfq accept %s' or 'rfq decline %s'." % (
        target["name"], money(q["price"]), rfq["id"], rfq["id"], rfq["id"]), "magenta"))


def accept_rfq(g, comp, rfq):
    from . import company as co
    day = g.s["day"]
    wo = comp["workorders"].get(rfq["wo"])
    if not wo or wo["status"] not in ("planning", "scheduled"):
        return "Work order %s can no longer be subcontracted." % rfq["wo"]
    if rfq["valid_until"] is not None and day > rfq["valid_until"]:
        if rfq["kind"] == "player":
            return "That quote expired on %s. Ask again with 'rfq %s %s'." % (fmt_day(rfq["valid_until"]), wo["id"], rfq["target"])
        if random.random() < 0.5:
            rfq["price"] = round(rfq["price"] * random.uniform(1.05, 1.12), -1)
            rfq["valid_until"] = add_workdays(day, 5)
            co.mail(g, comp, rfq["name"], "Re: %s" % rfq["id"], "Our quote expired. Our new price is %s, valid until %s." % (money(rfq["price"]), fmt_day(rfq["valid_until"])))
            return "%s's quote had expired; they now ask %s (valid until %s). Accept again if you agree." % (rfq["name"], money(rfq["price"]), fmt_day(rfq["valid_until"]))
    rfq["status"] = "accepted"
    wo["status"] = "subcontracted"
    wo["crew"], wo["vehicle"] = [], None
    if rfq["kind"] == "npc":
        sub = contractors(g)[rfq["target"]]
        job = data.JOBS[wo["job"]]
        days = math.ceil(wo["hours_total"] / (8.0 * job["crew"] * 0.9))
        delay = 0 if random.random() < sub["reliability"] else random.randint(2, 10)
        wo["sub"] = {"by": sub["name"], "kind": "npc", "done": add_workdays(max(day, rfq["start"]), days + delay),
                     "quality": sub["quality"], "price": rfq["price"]}
        co.mail(g, comp, sub["name"], "Order confirmation %s" % rfq["id"], "We will carry out %s starting %s." % (wo["id"], fmt_day(rfq["start"])))
        for other in comp["rfqs"].values():
            if other["wo"] == wo["id"] and other is not rfq and other["status"] in ("requested", "quoted"):
                other["status"] = "declined"
        return "Subcontracted %s to %s for %s. They expect to finish around %s; their invoice follows." % (wo["id"], sub["name"], money(rfq["price"]), fmt_day(rfq["start"]))
    target = g.s["companies"].get(rfq["target"])
    if not target:
        return "That company no longer exists."
    q = target["quotes"].get(rfq["quote"])
    if not q or q["status"] != "pending":
        return "That quote is no longer open."
    twv = co.accept_quote(g, target, q)
    wo["sub"] = {"by": target["name"], "kind": "player", "remote": [target["id"], twv["id"]], "price": q["price"]}
    g.company_event(target, c("RFQ WON", "green", "b") + " %s accepted your quote %s. Work order %s." % (comp["name"], q["id"], twv["id"]))
    g.out(target["owner"], c("%s accepted your quote %s - work order %s." % (comp["name"], q["id"], twv["id"]), "green"))
    return "Subcontracted %s to %s for %s. When they finish, your work order is completed and they invoice you." % (wo["id"], target["name"], money(q["price"]))


def _rfq_done(g, comp, rfq, day):
    """Why an RFQ can go from the list, or None while it still matters."""
    wo = comp["workorders"].get(rfq["wo"])
    st = rfq["status"]
    if st in ("declined", "refused", "expired"):
        return st
    if st == "accepted":
        # fulfilled: the subcontractor finished (or the job was closed); kept while the work is still running
        return "fulfilled" if not wo or wo["status"] != "subcontracted" else None
    if not wo or wo["status"] not in ("planning", "scheduled"):
        return "work order %s" % (wo["status"] if wo else "gone")
    if st == "quoted" and rfq.get("valid_until") is not None and day > rfq["valid_until"]:
        return "quote expired %s" % fmt_day(rfq["valid_until"])
    if st == "requested" and rfq["kind"] == "player" and rfq.get("remote"):
        target = g.s["companies"].get(rfq["remote"][0])
        req = target and target["requests"].get(rfq["remote"][1])
        if not req or req["status"] != "open":
            q = target and next((x for x in target["quotes"].values() if x.get("request") == rfq["remote"][1]), None)
            if not q or q["status"] != "pending":
                return "no answer"
    return None


def clean_rfqs(g, comp, day=None, quiet=False):
    """Remove requests for quotation that are past their date or already fulfilled. Returns the removed ids."""
    day = g.s["day"] if day is None else day
    gone = []
    for rid, rfq in list(comp["rfqs"].items()):
        why = _rfq_done(g, comp, rfq, day)
        if why:
            comp["rfqs"].pop(rid)
            gone.append("%s (%s)" % (rid, why))
    if gone and not quiet:
        g.company_event(comp, c("RFQ", "dim") + " Removed from the list: %s." % ", ".join(gone))
    return gone


def company_day(g, comp, day):
    from . import company as co, taxes
    contractors(g)
    for rfq in comp["rfqs"].values():
        if rfq["kind"] != "npc":
            continue
        if rfq["status"] == "requested" and day >= rfq["respond"]:
            wo = comp["workorders"].get(rfq["wo"])
            sub = contractors(g)[rfq["target"]]
            if not wo or random.random() < 0.15:
                rfq["status"] = "refused"
                co.mail(g, comp, sub["name"], "Re: %s" % rfq["id"], "Sorry, we are fully booked and cannot quote.")
                g.company_event(comp, "RFQ %s: %s is fully booked." % (rfq["id"], sub["name"]))
                continue
            job = data.JOBS[wo["job"]]
            fair = world.fair_price(g, wo["job"], wo["model"], wo["qty"]) * wo["hours_total"] / float(job["hours"])
            m = g.s["world"]["products"].get(wo["model"]) if wo["model"] else None
            rfq.update({"status": "quoted", "price": round(fair * sub["price"] * random.uniform(0.95, 1.15), -1),
                        "start": add_workdays(day, (m["lead"] if m else 2) + random.randint(2, 8)), "valid_until": add_workdays(day, 10)})
            co.mail(g, comp, sub["name"], "Quote for %s" % rfq["id"],
                    "We can do %s for %s excl. VAT (products included), start %s. Valid until %s. (rfq accept %s)" % (
                        wo["id"], money(rfq["price"]), fmt_day(rfq["start"]), fmt_day(rfq["valid_until"]), rfq["id"]))
            g.company_event(comp, "RFQ %s: %s quotes %s for %s (valid until %s)." % (rfq["id"], sub["name"], money(rfq["price"]), wo["id"], fmt_day(rfq["valid_until"])))
        elif rfq["status"] == "quoted" and day > rfq["valid_until"] + 15:
            rfq["status"] = "expired"
    for wo in list(comp["workorders"].values()):
        sub = wo.get("sub")
        if wo["status"] == "subcontracted" and sub and sub["kind"] == "npc" and day >= sub["done"]:
            wo["informed"] = True
            co.complete_workorder(g, comp, wo, [{"skill": sub["quality"]}], day)
            net = sub["price"]
            bid = g.new_id("B")
            comp["bills"][bid] = {"id": bid, "po": wo["id"], "supplier": sub["by"], "amount": taxes.vat_on_purchase(comp, net),
                                  "due": day + 30, "status": "unpaid"}
            co.book(g, comp, "cost", net)
            g.company_event(comp, "%s finished subcontracted %s and sent their invoice (%s)." % (sub["by"], wo["id"], bid))
    clean_rfqs(g, comp, day)


def remote_completed(g, target, twv, sat):
    from . import company as co
    requester = g.s["companies"].get(twv["rfq_from"][0])
    rfq = requester and requester["rfqs"].get(twv["rfq_from"][1])
    if not rfq:
        return
    wo = requester["workorders"].get(rfq["wo"])
    if wo and wo["status"] == "subcontracted":
        wo["informed"] = True
        co.complete_workorder(g, requester, wo, [{"skill": max(1, min(5, (sat - 58) / 6.0))}], g.s["day"])
        g.company_event(requester, "%s finished your subcontracted job %s." % (target["name"], wo["id"]))


def invoice_company(g, target, inv, requester_id, net):
    from . import company as co, taxes
    requester = g.s["companies"].get(requester_id)
    if not requester:
        return
    inv["pay_day"] = 10 ** 9           # paid when the other company pays its bill
    bid = g.new_id("B")
    requester["bills"][bid] = {"id": bid, "po": inv["wo"], "supplier": target["name"], "amount": taxes.vat_on_purchase(requester, net),
                               "due": inv["due"], "status": "unpaid", "remote_invoice": [target["id"], inv["id"]]}
    co.book(g, requester, "cost", net)
    g.company_event(requester, "Invoice from %s for subcontracted work: bill %s (%s)." % (target["name"], bid, money(requester["bills"][bid]["amount"])))
    g.out(requester["owner"], c("%s sent you an invoice: bill %s." % (target["name"], bid), "yellow"))


def bill_paid(g, comp, b):
    link = b.get("remote_invoice")
    if not link:
        return
    target = g.s["companies"].get(link[0])
    inv = target and target["invoices"].get(link[1])
    if inv and inv["status"] == "sent":
        inv["status"] = "paid"
        did = g.new_id("D")
        target["deposits"][did] = {"id": did, "invoice": inv["id"], "amount": inv["amount"], "day": g.s["day"]}
        g.company_event(target, c("PAYMENT RECEIVED", "green") + " %s paid invoice %s (%s)." % (comp["name"], inv["id"], money(inv["amount"])))
