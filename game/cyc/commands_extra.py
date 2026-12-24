"""Commands for maintenance contracts, supplier contracts, taxes and managing
staff performance (slacking)."""
import random

from . import data, contracts, taxes, company as co
from .engine import cmd, need, find, to_amount, kv_args, GameError
from .util import c, money, fmt_day, table, header, add_workdays, date_of


# ======================================================================= maintenance contracts
@cmd("Contracts & suppliers", "contracts [all]")
def cmd_contracts(g, pid, comp, args, rest):
    """Maintenance contracts with customers, and your supplier contracts."""
    show_all = args and args[0] == "all"
    rows = []
    for mc in comp["contracts"].values():
        if not show_all and mc["status"] in ("ended", "refused", "withdrawn"):
            continue
        cu = comp["customers"].get(mc["customer"], {"name": "?"})
        st = mc["status"]
        if st == "countered":
            st += " %s" % money(mc["counter"])
        if st == "terminating":
            st += " (ends %s)" % fmt_day(mc["end"])[4:]
        if mc.get("hold"):
            st += " - ON HOLD (unpaid)"
        rows.append([mc["id"], cu["name"][:22], data.FIELDS[mc["field"]]["name"], money(mc["fee"]) + "/mo", mc["visits"],
                     fmt_day(mc["next_visit"])[4:] if mc["next_visit"] is not None and mc["status"] == "active" else "-", st])
    out = [header("Maintenance contracts"),
           table(["Id", "Customer", "Field", "Fee", "Visits/yr", "Next visit", "Status"], rows) if rows else "None yet. Offer one: contract offer <customer> <field> <monthly fee> [visits=2]"]
    sc_rows = [[sc["id"], data.SUPPLIERS[sc["supplier"]]["name"], "%.1f%%" % sc["discount"], money(sc["min_spend"]) + "/mo",
                sc["status"] + (" (ends %s)" % fmt_day(sc["end"])[4:] if sc["status"] == "terminating" else "")
                + (" %.1f%%" % sc["counter"] if sc["status"] == "countered" else "")]
               for sc in comp["supplier_contracts"].values() if show_all or sc["status"] not in ("ended", "refused")]
    out += [header("Supplier contracts"), table(["Id", "Supplier", "Discount", "Minimum", "Status"], sc_rows) if sc_rows else "None. See 'suppliers'."]
    out.append(c("All contracts end one month after notice is given.", "dim"))
    return "\n".join(out)


@cmd("Contracts & suppliers", "contract offer|accept|counter|withdraw|end|refuse|resume|<MC> ...")
def cmd_contract(g, pid, comp, args, rest):
    """Maintenance contracts: contract offer <CU> <field> <fee/month> [visits=2]; contract accept|counter|withdraw|end <MC>;
    contract refuse <MC> (no maintenance while the customer has unpaid invoices); contract resume <MC>."""
    need(args, "Usage: contract offer <customer> <field> <monthly fee> [visits=2] | contract <MC>")
    sub = args[0].lower()
    if sub in ("refuse", "hold", "resume"):
        from . import commands_customer as cc
        need(len(args) >= 2, "Usage: contract %s <MC>" % sub)
        mc = find(comp["contracts"], args[1], "contract")
        if sub == "resume":
            need(mc.get("hold"), "Maintenance for %s is not on hold" % mc["id"])
            cc.resume_visits(g, comp, mc, by_player=True)
            return "Maintenance for %s resumes.%s" % (mc["id"], " The held visit is planned today." if mc["next_visit"] == g.s["day"] else "")
        return cc.refuse_visit(g, comp, mc)
    if sub == "offer":
        kv, pos = kv_args(args[1:])
        need(len(pos) >= 3, "Usage: contract offer <customer> <field> <monthly fee> [visits=2]")
        cu = find(comp["customers"], pos[0], "customer")
        field = pos[1].lower()
        need(field in data.FIELDS, "Unknown field. Fields: %s" % ", ".join(data.FIELDS))
        need(field in comp["fields"], "You are not licensed for %s work" % data.FIELDS[field]["name"])
        need(not any(m["customer"] == cu["id"] and m["field"] == field and m["status"] in ("offered", "countered", "active", "terminating")
                     for m in comp["contracts"].values()), "There already is a %s contract (offer) with %s" % (field, cu["name"]))
        fee = to_amount(pos[2])
        visits = int(kv.get("visits", 2))
        need(1 <= visits <= 12, "Visits per year: 1-12")
        mc = contracts.offer_maintenance(g, comp, cu, field, fee, visits)
        return "Contract offer %s sent to %s: %s/month excl. VAT, %d visit(s) per year (typical fee about %s). Answer by %s." % (
            mc["id"], cu["name"], money(fee), visits, money(contracts.fair_fee(mc["job"], visits)), fmt_day(mc["respond"]))
    if sub in ("accept", "counter", "withdraw", "end", "terminate"):
        need(len(args) >= 2, "Usage: contract %s <MC>" % sub)
        mc = find(comp["contracts"], args[1], "contract")
        cu = comp["customers"][mc["customer"]]
        if sub == "accept":
            need(mc["status"] == "countered", "No counter offer on %s" % mc["id"])
            mc["fee"] = mc["counter"]
            mc["interested"] = True
            mc["budget"] = 99
            mc["status"] = "offered"
            mc["respond"] = g.s["day"]
            contracts._answer_maintenance(g, comp, mc)
            return "Contract %s agreed at %s/month. First visit around %s." % (mc["id"], money(mc["fee"]), fmt_day(mc["next_visit"]))
        if sub == "counter":
            need(mc["status"] == "countered", "No counter offer on %s" % mc["id"])
            need(len(args) >= 3, "Usage: contract counter <MC> <fee>")
            mc["fee"] = to_amount(args[2])
            mc["rounds"] += 1
            mc["status"] = "offered"
            mc["respond"] = add_workdays(g.s["day"], random.randint(1, 2))
            return "New proposal of %s/month sent to %s." % (money(mc["fee"]), cu["name"])
        if sub == "withdraw":
            need(mc["status"] in ("offered", "countered"), "Only open offers can be withdrawn")
            mc["status"] = "withdrawn"
            return "Offer %s withdrawn." % mc["id"]
        need(mc["status"] == "active", "Only active contracts can be terminated")
        end = contracts.terminate(g, comp, mc)
        co.sent(g, comp, cu["email"], "Termination of maintenance contract %s" % mc["id"],
                "We terminate the maintenance contract with one month notice. It ends on %s." % fmt_day(end))
        return "Notice given: contract %s with %s ends on %s. Visits and invoices continue until then." % (mc["id"], cu["name"], fmt_day(end))
    mc = find(comp["contracts"], args[0], "contract")
    cu = comp["customers"][mc["customer"]]
    return "\n".join([header("Maintenance contract %s" % mc["id"]),
                      "Customer: %s (%s, %s)" % (cu["name"], cu["contact"], cu["email"]),
                      "Field: %s   Fee: %s/month excl. VAT   Visits per year: %d" % (data.FIELDS[mc["field"]]["name"], money(mc["fee"]), mc["visits"]),
                      "Status: %s   Started: %s   Ends: %s" % (mc["status"], fmt_day(mc["start"]), fmt_day(mc["end"])),
                      "Next visit: %s   Current visit work order: %s   Missed visits: %d" % (fmt_day(mc["next_visit"]), mc["visit_wo"] or "-", mc["missed"])]
                     + (["ON HOLD since %s: no maintenance until %s is paid ('contract resume %s' to lift it)." % (
                         fmt_day(mc["hold"]["since"]), ", ".join(mc["hold"]["invoices"]), mc["id"])] if mc.get("hold") else []))


# ======================================================================= suppliers
@cmd("Contracts & suppliers", "suppliers")
def cmd_suppliers(g, pid, comp, args, rest):
    """Suppliers, their prices and delivery speed, and what you bought from them."""
    rows = []
    for k, s in data.SUPPLIERS.items():
        sc = contracts.active_supplier_contract(comp, k)
        sp = data.SUPPLY.get(k)
        sells = s["sells"] + ((" (" + ", ".join(data.FIELDS[f]["name"] for f in s["fields"]) + ")") if s.get("fields") else "")
        speed = ("%dd from stock, factory x%.2f" % (sp["stock_days"], s["lead"])) if sp else "x%.2f" % s["lead"]
        rows.append([k, s["name"], sells, "%+d%%" % round((s["price"] - 1) * 100), speed,
                     "%d%%" % round(s["late"] * 100), "%d%%" % s["max_disc"], money(contracts.spend(comp, k, 90, g.s["day"])),
                     ("%.1f%% (%s)" % (sc["discount"], sc["id"])) if sc else "-"])
    return table(["Id", "Supplier", "Sells", "Price", "Lead time", "Late", "Best deal", "Bought 90d", "Your contract"], rows) + \
        "\nEvery supplier keeps its own stock: see who has a product on the shelf with 'supply <M>'." + \
        "\nOrder from a specific supplier: order <WO> supplier=quickparts | buy product <M> 2 supplier=budgetbulk" + \
        "\nWithout supplier= the standard wholesaler is used, or the fastest one when it is much slower." + \
        "\nNegotiate a discount: supplier contract <id> <discount %>"


@cmd("Contracts & suppliers", "supplier contract|renegotiate|accept|decline|end <id> ...")
def cmd_supplier(g, pid, comp, args, rest):
    """Discount contracts: supplier contract <supplier> <discount%>; supplier renegotiate <SC> <discount%>; supplier accept|decline|end <SC>."""
    need(len(args) >= 2, "Usage: supplier contract <supplier> <discount %> | supplier renegotiate <SC> <discount %> | supplier accept <SC> | supplier end <SC>")
    sub = args[0].lower()
    if sub == "contract":
        need(len(args) >= 3, "Usage: supplier contract <supplier> <discount %>")
        sup = contracts.supplier_key(args[1])
        need(sup, "Unknown supplier (see 'suppliers')")
        need(not contracts.active_supplier_contract(comp, sup), "You already have a contract with %s" % data.SUPPLIERS[sup]["name"])
        need(not any(x["supplier"] == sup and x["status"] in ("requested", "countered") for x in comp["supplier_contracts"].values()),
             "A request to this supplier is still open")
        try:
            disc = float(args[2].rstrip("%"))
        except ValueError:
            raise GameError("Discount must be a number, e.g. 5")
        need(0.5 <= disc <= 30, "Ask for a discount between 0.5 and 30%")
        sc = contracts.request_contract(g, comp, sup, disc)
        co.sent(g, comp, data.SUPPLIERS[sup]["name"], "Contract request %s" % sc["id"], "We would like a framework contract with %.1f%% discount." % disc)
        return "Request %s sent to %s for %.1f%% discount. They answer by %s. Expect a minimum monthly purchase of about %s." % (
            sc["id"], data.SUPPLIERS[sup]["name"], disc, fmt_day(sc["respond"]), money(contracts.min_spend_for(sup, disc)))
    if sub in ("renegotiate", "reneg", "rediscount"):
        need(len(args) >= 3, "Usage: supplier renegotiate <SC|supplier> <discount %>")
        sc = comp["supplier_contracts"].get(args[1].upper())
        if not sc:
            sup = contracts.supplier_key(args[1])
            sc = contracts.active_supplier_contract(comp, sup) if sup else None
        need(sc, "No supplier contract %s" % args[1])
        s = data.SUPPLIERS[sc["supplier"]]
        need(sc["status"] == "active", "You can only renegotiate an active contract (this one is %s)" % sc["status"])
        need(not sc.get("reneg"), "You already asked %s for a new discount; wait for their answer" % s["name"])
        try:
            disc = float(args[2].rstrip("%"))
        except ValueError:
            raise GameError("Discount must be a number, e.g. 7.5")
        need(0.5 <= disc <= 30, "Ask for a discount between 0.5 and 30%")
        need(abs(disc - sc["discount"]) >= 0.25, "You already have %.1f%%" % sc["discount"])
        r = contracts.request_renegotiation(g, comp, sc, disc)
        co.sent(g, comp, s["name"], "New discount for contract %s" % sc["id"],
                "We would like to change the discount in our contract from %.1f%% to %.1f%%." % (sc["discount"], disc))
        return "Asked %s to change the discount from %.1f%% to %.1f%% (minimum would be about %s per month). They answer by %s; until then %.1f%% stays." % (
            s["name"], sc["discount"], disc, money(contracts.min_spend_for(sc["supplier"], disc)), fmt_day(r["respond"]), sc["discount"])
    sc = find(comp["supplier_contracts"], args[1], "supplier contract")
    s = data.SUPPLIERS[sc["supplier"]]
    r = sc.get("reneg")
    if sub == "accept" and r and r["status"] == "countered":
        contracts._set_discount(sc, r["counter"])
        sc.pop("reneg")
        return "Contract %s with %s now gives %.1f%% discount, minimum %s per month." % (sc["id"], s["name"], sc["discount"], money(sc["min_spend"]))
    if sub == "decline" and r and r["status"] == "countered":
        sc.pop("reneg")
        return "You keep your current %.1f%% with %s." % (sc["discount"], s["name"])
    if sub == "accept":
        need(sc["status"] == "countered", "No counter proposal on %s" % sc["id"])
        sc["discount"] = sc["counter"]
        sc["status"] = "active"
        sc["start"] = g.s["day"]
        sc["min_spend"] = contracts.min_spend_for(sc["supplier"], sc["discount"])
        return "Contract %s with %s active: %.1f%% discount, minimum %s per month." % (sc["id"], s["name"], sc["discount"], money(sc["min_spend"]))
    if sub in ("end", "terminate"):
        need(sc["status"] == "active", "Only active contracts can be terminated")
        end = contracts.terminate(g, comp, sc)
        co.sent(g, comp, s["name"], "Termination %s" % sc["id"], "We terminate our contract with one month notice, per %s." % fmt_day(end))
        return "Notice given: the contract with %s ends on %s (discount and minimum apply until then)." % (s["name"], fmt_day(end))
    if sub == "decline":
        need(sc["status"] == "countered", "Nothing to decline")
        sc["status"] = "refused"
        return "Proposal declined."
    raise GameError("Usage: supplier contract|accept|decline|end ...")


# ======================================================================= taxes
@cmd("Taxes", "taxes", aliases=("tax_overview",))
def cmd_taxes(g, pid, comp, args, rest):
    """Tax returns to file, tax bills to pay, and this year's profit."""
    t = taxes.state(comp)
    day = g.s["day"]
    year = str(date_of(day).year)
    pl = t["pl"].get(year, {"rev": 0, "cost": 0})
    out = [header("Taxes - %s" % comp["name"]),
           "VAT this quarter so far: charged %s, paid on purchases %s -> %s %s" % (
               money(t["vat_out"]), money(t["vat_in"]), "to pay" if t["vat_out"] >= t["vat_in"] else "refund",
               money(abs(t["vat_out"] - t["vat_in"]))),
           "Profit %s so far: revenue %s - costs %s = %s (corporate tax estimate %s)" % (
               year, money(pl["rev"]), money(pl["cost"]), money(pl["rev"] - pl["cost"]),
               money(taxes.cit_amount(pl["rev"] - pl["cost"] - t["loss_cf"]))),
           "Accountant: %s" % ("YES - files and pays everything on time (%s/month)" % money(data.ACCOUNTANT_FEE) if t["accountant"]
                               else "no ('accountant on' for %s/month; office staff also handle taxes)" % money(data.ACCOUNTANT_FEE))]
    rows = [[r["id"], r["label"], money(r["amount"]) if r["amount"] >= 0 else "refund " + money(-r["amount"]),
             c(fmt_day(r["deadline"])[4:], "red") if day > r["deadline"] else fmt_day(r["deadline"])[4:], r["status"]]
            for r in t["returns"].values() if r["status"] in ("open", "estimated")]
    out += [c("Returns to file", "b"), table(["Id", "Return", "Amount", "File before", "Status"], rows) if rows else "  none"]
    rows = [[b["id"], b["text"], money(b["amount"]), c(fmt_day(b["due"])[4:], "red") if day > b["due"] else fmt_day(b["due"])[4:]]
            for b in t["bills"].values() if b["status"] == "unpaid"]
    out += [c("Tax bills to pay", "b"), table(["Id", "For", "Amount", "Due"], rows) if rows else "  none"]
    out.append(c("tax file <TX|all>, tax pay <TB|all>. Late filing: fines and estimated assessments. "
                 "Late payment: penalties, interest and finally the tax office seizes money from your account.", "dim"))
    return "\n".join(out)


@cmd("Taxes", "tax file|pay <id|all>")
def cmd_tax(g, pid, comp, args, rest):
    """File tax returns or pay tax bills."""
    need(len(args) >= 2 and args[0].lower() in ("file", "pay"), "Usage: tax file <TX|all> | tax pay <TB|all>")
    t = taxes.state(comp)
    if args[0].lower() == "file":
        if args[1].lower() == "all":
            rets = [r for r in t["returns"].values() if r["status"] in ("open", "estimated")]
        else:
            rets = [find(t["returns"], args[1], "tax return")]
        need(rets, "No returns to file")
        out = []
        for r in rets:
            need(r["status"] in ("open", "estimated"), "%s is already filed" % r["id"])
            out.append(taxes.file_return(g, comp, r))
        return "\n".join(out)
    bills = [b for b in t["bills"].values() if b["status"] == "unpaid"] if args[1].lower() == "all" else [find(t["bills"], args[1], "tax bill")]
    need(bills, "No tax bills to pay")
    paid = 0
    for b in sorted(bills, key=lambda b: b["due"]):
        if taxes.pay_bill(g, comp, b):
            paid += b["amount"]
    need(paid, "Nothing paid - not enough cash?")
    return "Paid %s to the tax office." % money(paid)


@cmd("Taxes", "accountant on|off")
def cmd_accountant(g, pid, comp, args, rest):
    """Hire an accountant who files and pays all tax returns on time."""
    need(args and args[0].lower() in ("on", "off"), "Usage: accountant on|off")
    taxes.state(comp)["accountant"] = args[0].lower() == "on"
    return "Accountant %s." % ("hired: returns are filed and paid on time (%s/month)" % money(data.ACCOUNTANT_FEE)
                               if args[0].lower() == "on" else "contract ended")


# ======================================================================= staff performance
@cmd("Staff & training", "review <E>", aliases=("performance",))
def cmd_review(g, pid, comp, args, rest):
    """Performance review: how much an employee really produced compared to the plan."""
    need(args, "Usage: review <employee>")
    e = find(comp["employees"], args[0], "employee")
    perf = e.get("perf", [])[-10:]
    lines = [header("Performance review: %s (%s)" % (e["name"], e["role"])),
             "Skill %d   Morale %d   Warnings %d   Last spoke to you: %s" % (
                 e["skill"], e["morale"], e.get("warnings", 0),
                 fmt_day(e["last_contact"]) if e.get("last_contact", -99) >= 0 else "never")]
    if not perf:
        lines.append("No work days on record yet.")
        return "\n".join(lines)
    exp = sum(p[1] for p in perf)
    real = sum(p[2] for p in perf)
    pct = 100 * real / exp if exp else 100
    lines.append("Last %d work days: %.1f of %.1f expected hours = %d%%" % (len(perf), real, exp, pct))
    lines.append("  " + " ".join("%s:%d%%" % (fmt_day(p[0])[4:9], 100 * p[2] / p[1] if p[1] else 100) for p in perf))
    if pct < 75:
        lines.append(c("Clearly underperforming. Talk to them: 'talk %s motivate' or 'talk %s warn'." % (e["id"], e["id"]), "red"))
    elif pct < 92:
        lines.append(c("A bit below expectations.", "yellow"))
    else:
        lines.append(c("Doing their job well. A 'talk %s praise' would be appreciated." % e["id"], "green"))
    return "\n".join(lines)


@cmd("Staff & training", "talk <E> motivate|warn|praise")
def cmd_talk(g, pid, comp, args, rest):
    """Have a conversation with an employee about their work."""
    need(len(args) >= 2 and args[1].lower() in ("motivate", "warn", "praise"), "Usage: talk <employee> motivate|warn|praise")
    e = find(comp["employees"], args[0], "employee")
    need(e["status"] == "active", "%s has not started yet" % e["name"])
    kind = args[1].lower()
    day = g.s["day"]
    need(e.get("last_talk", -99) != day, "You already talked to %s today" % e["name"])
    e["last_talk"] = day
    e["last_contact"] = day
    slacking = bool(e.get("slacking"))
    if kind == "motivate":
        e["morale"] = min(100, e["morale"] + 3)
        if slacking and random.random() < 0.6:
            e["slacking"] = 0
            return "%s: 'You're right, I've been taking it easy lately. I'll pick up the pace.'" % e["name"]
        if slacking:
            return "%s: 'Sure, boss.' (They don't sound very convinced.)" % e["name"]
        return "%s: 'Thanks, good to hear what you expect. I'm on it!'" % e["name"]
    if kind == "warn":
        co.sent(g, comp, e["name"], "Official warning", "This is an official warning about your work performance.")
        if slacking:
            e["warnings"] = e.get("warnings", 0) + 1
            e["morale"] = max(0, e["morale"] - 8)
            if random.random() < 0.9:
                e["slacking"] = 0
            extra = " After 3 warnings you may dismiss them immediately ('fire %s now')." % e["id"] if e["warnings"] >= 3 else ""
            return "Official warning %d given to %s. They know they were caught.%s" % (e["warnings"], e["name"], extra)
        e["morale"] = max(0, e["morale"] - 15)
        return "%s: 'A warning? I've been working hard!' The warning was unfair and is not recorded; morale dropped a lot." % e["name"]
    if slacking:
        e["slacking"] += 3
        e["morale"] = min(100, e["morale"] + 2)
        return "%s: 'Thanks!' (Praising someone who is slacking off only encourages them.)" % e["name"]
    e["morale"] = min(100, e["morale"] + (5 if day - e.get("last_praise", -99) > 10 else 1))
    e["last_praise"] = day
    return "%s: 'Thank you, that means a lot!'" % e["name"]


@cmd("Staff & training", "visit <WO>", aliases=("spotcheck",))
def cmd_visit(g, pid, comp, args, rest):
    """Visit a job site unannounced to see how the crew is doing (2 per day)."""
    need(args, "Usage: visit <work order>")
    w = find(comp["workorders"], args[0], "work order")
    need(w["status"] == "in_progress", "Nobody is working on %s right now" % w["id"])
    day = g.s["day"]
    if comp.get("visit_day") != day:
        comp["visit_day"] = day
        comp["visits_today"] = 0
    need(comp["visits_today"] < 2, "You already visited two sites today")
    comp["visits_today"] += 1
    crew = [comp["employees"][x] for x in w["crew"] if x in comp["employees"]]
    found = []
    for e in crew:
        e["last_contact"] = day
        if e.get("slacking") and random.random() < 0.75:
            found.append(e)
            e["morale"] = max(0, e["morale"] - 3)
            if random.random() < 0.5:
                e["slacking"] = 0
    if not found:
        for e in crew:
            e["morale"] = min(100, e["morale"] + 1)
        return "You visit %s: the crew (%s) is hard at work. They appreciate you showing interest." % (w["id"], ", ".join(e["name"] for e in crew) or "nobody")
    return "You visit %s unannounced and find %s %s. Consider 'talk <employee> warn'." % (
        w["id"], " and ".join(e["name"] for e in found),
        random.choice(["on a very long coffee break", "scrolling on their phone in the van", "nowhere to be seen", "chatting instead of working"]))
