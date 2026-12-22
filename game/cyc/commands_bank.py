"""Commands for the bank (loans, interest rates, talking to the bank),
calculations (costed quotes with a valid-until date), requests for quotation
between companies, and the country and city maps."""
from . import data, world, bank, calc, b2b, geography, company as co
from .engine import cmd, need, find, to_amount, kv_args, match_city
from .util import c, money, fmt_day, table, header, parse_day


# ======================================================================= BANK
@cmd("Bank & loans", "bank | bank talk <postpone|holiday|overdraft|restructure>")
def cmd_bank(g, pid, comp, args, rest):
    """Interest rates, your credit rating, loans and loan offers - or talk to the bank."""
    if args and args[0].lower() == "talk":
        need(len(args) >= 2, "Usage: bank talk <postpone|holiday|overdraft|restructure>")
        return bank.talk(g, comp, args[1].lower())
    b = bank.state(comp)
    ws = bank.world_state(g)
    grade, offs, limit = bank.offers(g, comp)
    out = [header("Kaldoria Commerce Bank - %s" % comp["name"]),
           "Central bank rate: %s   (history: %s)" % (
               c("%.2f%%" % ws["base"], "b"),
               ", ".join("%s %.2f%%" % (fmt_day(d)[4:], r) for d, r in ws["history"][-6:])),
           "Your credit rating: %s   Cash: %s   Overdraft limit: %s (overdraft interest %.2f%%/yr)" % (
               c(grade, "green" if grade in "AB" else "yellow" if grade == "C" else "red", "b"), money(comp["cash"]),
               money(b["overdraft"]), bank.base_rate(g) + 8)]
    if b["missed"]:
        out.append(c("Missed loan payments: %d (3 = bankruptcy petition)" % b["missed"], "red"))
    if b["hearing"] is not None:
        out.append(c("BANKRUPTCY HEARING on %s. Bring your cash above -%s, or 'bank talk postpone' (postponed %d/2)." % (
            fmt_day(b["hearing"]), money(b["overdraft"]), b["postponed"]), "red", "b"))
    elif b["warning"] is not None:
        out.append(c("WARNING since %s: you are over your overdraft limit. A hearing follows if this lasts." % fmt_day(b["warning"]), "red"))
    if b["holiday_until"] >= g.s["day"]:
        out.append("Payment holiday until %s." % fmt_day(b["holiday_until"]))
    rows = [[ln["id"], ln["type"], money(ln["original"]), money(ln["principal"]), "%.2f%%" % ln["rate"],
             money(ln["payment"]) + "/mo", ln["months_left"], ln["status"]]
            for ln in b["loans"].values() if ln["status"] == "active"]
    out.append(c("Your loans", "b"))
    out.append(table(["Loan", "Type", "Borrowed", "Owed", "Rate", "Installment", "Months left", "Status"], rows) if rows else "  none")
    out.append(c("Offers today (limit %s)" % money(limit), "b"))
    if offs:
        out.append(table(["Kind", "Term", "Rate", "Notes"], [
            [k, "%d months" % o["months"], "%.2f%%" % o["rate"],
             "follows the central bank rate" if k == "variable" else "rate fixed for the whole term, 2% fee on early repayment"]
            for k, o in offs.items()]))
        out.append("Borrow: loan <amount> [variable|fixed1|fixed3|fixed5]   Repay early: repay <LN> <amount|all>")
    else:
        out.append(c("  The bank does not lend to you with rating %s." % grade, "red"))
    out.append("Talk to the bank: bank talk postpone (bankruptcy hearing) | holiday (pause payments) | overdraft | restructure")
    return "\n".join(out)


@cmd("Bank & loans", "loan <amount> [variable|fixed1|fixed3|fixed5]", aliases=("borrow",))
def cmd_loan(g, pid, comp, args, rest):
    """Take out a business loan. Rates depend on the central bank rate, your rating and the term."""
    need(args, "Usage: loan <amount> [variable|fixed1|fixed3|fixed5]  (see 'bank' for today's rates)")
    from . import taxes
    amt = to_amount(args[0])
    need(amt >= 1000, "The minimum loan is EUR 1,000")
    kind = args[1].lower() if len(args) > 1 else "variable"
    need(kind in bank.TERMS, "Loan kinds: %s" % ", ".join(bank.TERMS))
    need(not taxes.overdue(comp, g.s["day"]), "The bank refuses: you have overdue tax debts.")
    need(bank.state(comp)["hearing"] is None, "The bank refuses: there is a bankruptcy procedure against you.")
    ln, err = bank.take_loan(g, comp, amt, kind)
    need(ln, err)
    return "Loan %s approved: %s at %.2f%% (%s), %d months, installment %s/month." % (
        ln["id"], money(amt), ln["rate"], ln["type"], ln["term"], money(ln["payment"]))


@cmd("Bank & loans", "repay <LN> <amount|all>")
def cmd_repay(g, pid, comp, args, rest):
    """Repay (part of) a loan early. Fixed-rate loans cost a 2% fee."""
    loans = {k: v for k, v in bank.state(comp)["loans"].items() if v["status"] == "active"}
    need(loans, "You have no loans.")
    if len(args) == 1 and len(loans) == 1:
        args = [list(loans)[0], args[0]]
    need(len(args) >= 2, "Usage: repay <loan> <amount|all>")
    ln = find(loans, args[0], "loan")
    amt = ln["principal"] if args[1].lower() == "all" else to_amount(args[1])
    amt = min(amt, ln["principal"])
    fee = bank.repay(g, comp, ln, amt)
    need(fee is not None, "Not enough cash")
    return "Repaid %s on %s%s. Still owed: %s." % (money(amt), ln["id"],
                                                   " (fee %s)" % money(fee) if fee else "", money(ln["principal"]))


# ======================================================================= CALCULATIONS
def _calc_row(g, comp, cl):
    req = comp["requests"][cl["request"]]
    cu = comp["customers"][req["customer"]]
    cost, price, margin = calc.totals(cl)
    st = calc.status_of(comp, cl)
    col = {"draft": "", "missed": "red", "late": "yellow", "accepted": "green", "expired": "dim", "lapsed": "dim"}.get(st, "")
    due = fmt_day(cl["due"])[4:]
    if st == "draft" and cl["due"] <= g.s["day"] + 2:
        due = c(due, "yellow")
    return [cl["id"], req["id"], cu["name"][:18], data.JOBS[req["job"]]["name"][:22], money(cost), money(price),
            "%.0f%%" % margin, due, fmt_day(cl["valid_until"])[4:], c(st, col) if col else st]


@cmd("Calculations", "calcs [all]", aliases=("calculations",))
def cmd_calcs(g, pid, comp, args, rest):
    """Your calculations: what each job costs, what you ask, and their dates."""
    show_all = args and args[0] == "all"
    rows = []
    for cl in comp["calcs"].values():
        st = calc.status_of(comp, cl)
        if not show_all and st not in ("draft", "pending", "countered", "late", "requoted"):
            continue
        rows.append(_calc_row(g, comp, cl))
    if not rows:
        return "No open calculations. Start one with 'calc new <request>' (see 'requests')."
    return (table(["Calc", "Req", "Customer", "Job", "Cost", "Price", "Margin", "Send by", "Valid until", "Status"], rows) +
            "\n'calc <CA>' to open one. 'Send by' is when the customer wants your quote; 'valid until' is how long your price holds.")


def _show(g, comp, cl):
    req = comp["requests"][cl["request"]]
    cu = comp["customers"][req["customer"]]
    job = data.JOBS[req["job"]]
    cost, price, margin = calc.totals(cl)
    st = calc.status_of(comp, cl)
    out = [header("Calculation %s - %s for %s" % (cl["id"], job["name"], cu["name"])),
           "Request %s   Status: %s%s" % (req["id"], st, "   Quote %s" % cl["quote"] if cl["quote"] else ""),
           "Customer: %s, %s (%s%s)" % (cu["street"], cu["city"], cu.get("building") or "-",
                                        ", floor %d" % cu["floor"] if cu.get("floor") else ""),
           "Dates: send by %s | start %s | valid until %s" % (fmt_day(cl["due"]), fmt_day(cl["start"]), fmt_day(cl["valid_until"]))]
    if req.get("lead"):
        out.append(c("Competitive request - other companies are quoting too.", "magenta"))
    if req.get("rfq"):
        out.append(c("Request for quotation from another company.", "magenta"))
    rows = [[i + 1, l["kind"], l["desc"][:38], "%g %s" % (l["qty"], l["unit"]), money(l["cost"]), money(l["price"]),
             money(l["qty"] * l["cost"]), money(l["qty"] * l["price"])] for i, l in enumerate(cl["lines"])]
    out.append(table(["#", "Kind", "Description", "Qty", "Cost/unit", "Price/unit", "Cost", "Price"], rows))
    out.append("Labour rate %s/h   Markup on products/materials %.0f%%   Discount %.0f%%%s" % (
        money(cl["labour_rate"]), cl["markup"], cl["discount"],
        c("   FIXED PRICE %s" % money(cl["fixed_price"]), "b") if cl["fixed_price"] else ""))
    from . import company as co
    fair = co.request_fair(g, req, calc.item_models(g, comp, cl))
    out.append("Total cost %s   Quote price %s   Margin %s   (typical market price %s)" % (
        money(cost), c(money(price), "b"), c("%.0f%%" % margin, "green" if margin >= 15 else "yellow" if margin >= 5 else "red"), money(fair)))
    if cl["status"] == "draft":
        probs = calc.checklist(g, comp, cl)
        out.append(c("Checklist", "b"))
        out.append(("  " + c("OK - ready to send: calc send %s" % cl["id"], "green")) if not probs else
                   "\n".join("  - " + c(p, "yellow") for p in probs))
        out.append("Edit: calc line %s add <desc> <qty> <cost> [price] | calc line %s del|set <#> ... | calc rate|markup|discount|price|start|valid|model %s <value>" % (
            cl["id"], cl["id"], cl["id"]))
    q = comp["quotes"].get(cl["quote"]) if cl["quote"] else None
    if q and q["status"] == "late":
        out.append(c("The customer answered after the valid-until date and wants %s. Answer by %s: calc honour|requote <price>|decline %s" % (
            money(q["price"]), fmt_day(q["late_deadline"]), cl["id"]), "yellow", "b"))
    if cl.get("wo"):
        out.append("Work order: %s" % cl["wo"])
    return "\n".join(out)


def _quote_of(comp, key):
    key = key.upper()
    if key in comp["calcs"]:
        cl = comp["calcs"][key]
        need(cl["quote"], "Calculation %s has not been sent" % key)
        return comp["quotes"][cl["quote"]]
    return find(comp["quotes"], key, "quote or calculation")


def late_answer(g, comp, action, args):
    q = _quote_of(comp, args[0])
    action = "honour" if action == "honor" else action
    if action == "requote":
        need(q["status"] == "late", "Quote %s is %s - only a late answer can be requoted" % (q["id"], q["status"]))
        need(len(args) >= 2, "Usage: calc requote <CA|Q> <new price>")
        return calc.late_action(g, comp, q, "requote", to_amount(args[1]))
    need(q["status"] == "late", "Quote %s is %s, not waiting for your answer" % (q["id"], q["status"]))
    return calc.late_action(g, comp, q, action)


@cmd("Calculations", "calc new <R> [model=M] | calc <CA> | calc <action> <CA> ...")
def cmd_calc(g, pid, comp, args, rest):
    """Build the calculation behind a quote, like planning a work order. Actions: new, line, rate, markup,
    discount, price, start, valid, model, rebuild, send, honour, requote, decline, delete."""
    need(args, "Usage: calc new <request> | calc <CA> | see 'help calc'")
    sub = args[0].lower()
    day = g.s["day"]
    if sub == "new":
        need(len(args) >= 2, "Usage: calc new <request> [model=M]")
        req = find(comp["requests"], args[1], "request")
        need(req["status"] == "open", "Request %s is %s" % (req["id"], req["status"]))
        old = next((x for x in comp["calcs"].values() if x["request"] == req["id"] and x["status"] == "draft"), None)
        need(not old, "There is already calculation %s for this request" % (old["id"] if old else ""))
        kv, _ = kv_args(args[2:])
        mid = find(g.s["world"]["products"], kv["model"], "product")["id"] if "model" in kv else None
        cl = calc.new_calc(g, comp, req, mid)
        return "Calculation %s created.\n%s" % (cl["id"], _show(g, comp, cl))
    if sub in ("honour", "honor", "requote", "decline"):
        need(len(args) >= 2, "Usage: calc %s <CA|Q>%s" % (sub, " <price>" if sub == "requote" else ""))
        return late_answer(g, comp, sub, args[1:])
    if len(args) == 1:
        return _show(g, comp, find(comp["calcs"], args[0], "calculation"))
    need(len(args) >= 2, "Usage: calc %s <CA> ..." % sub)
    cl = find(comp["calcs"], args[1], "calculation")
    vals = args[2:]
    if sub == "delete":
        need(cl["status"] == "draft", "Only draft calculations can be deleted")
        del comp["calcs"][cl["id"]]
        return "Calculation %s deleted." % cl["id"]
    need(cl["status"] == "draft", "Calculation %s was already sent (%s)" % (cl["id"], calc.status_of(comp, cl)))
    req = comp["requests"][cl["request"]]
    if sub == "send":
        need(req["status"] == "open", "Request %s is %s - too late to send" % (req["id"], req["status"]))
        probs = calc.checklist(g, comp, cl)
        hard = [p for p in probs if "banned" in p or "licensed" in p or "discontinued -" in p or "valid-until" in p]
        need(not hard, "Cannot send: " + "; ".join(hard))
        q = calc.send(g, comp, cl)
        cu = comp["customers"][req["customer"]]
        return "Quote %s sent to %s: %s excl. VAT, start %s, valid until %s.%s" % (
            q["id"], cu["name"], money(q["price"]), fmt_day(q["start"]), fmt_day(q["valid_until"]),
            c("\nWarnings: " + "; ".join(probs), "yellow") if probs else "")
    if sub == "rebuild":
        calc.rebuild(g, comp, cl)
        return _show(g, comp, cl)
    need(vals, "Usage: calc %s %s <value>" % (sub, cl["id"]))
    if sub == "line":
        op = vals[0].lower()
        if op == "add":
            need(len(vals) >= 4, 'Usage: calc line <CA> add "<description>" <qty> <cost> [price]')
            cost = to_amount(vals[3])
            price = to_amount(vals[4]) if len(vals) > 4 else round(cost * (1 + cl["markup"] / 100.0), 2)
            cl["lines"].append({"kind": "other", "desc": vals[1], "qty": float(vals[2]), "unit": "x", "cost": cost, "price": price})
        elif op in ("del", "delete", "remove"):
            need(len(vals) >= 2, "Usage: calc line <CA> del <#>")
            i = int(vals[1]) - 1
            need(0 <= i < len(cl["lines"]), "No line %s" % vals[1])
            need(cl["lines"][i]["kind"] not in ("labour", "product"), "Labour and product lines cannot be removed (change the rate or model)")
            del cl["lines"][i]
        elif op == "set":
            need(len(vals) >= 4, "Usage: calc line <CA> set <#> qty|cost|price <value>")
            i = int(vals[1]) - 1
            need(0 <= i < len(cl["lines"]), "No line %s" % vals[1])
            key = vals[2].lower()
            need(key in ("qty", "cost", "price"), "You can set qty, cost or price")
            need(not (key == "cost" and cl["lines"][i]["kind"] in ("labour", "product")), "That cost is fixed by your wages/supplier")
            cl["lines"][i][key] = float(vals[3]) if key == "qty" else to_amount(vals[3])
        else:
            raise_usage = 'Usage: calc line <CA> add|del|set ...'
            need(False, raise_usage)
    elif sub == "rate":
        cl["labour_rate"] = to_amount(vals[0])
        need(20 <= cl["labour_rate"] <= 250, "Labour rate must be between 20 and 250 per hour")
        calc.rebuild(g, comp, cl)
    elif sub == "markup":
        cl["markup"] = float(vals[0].rstrip("%"))
        need(-20 <= cl["markup"] <= 200, "Markup must be between -20% and 200%")
        calc.rebuild(g, comp, cl)
    elif sub == "discount":
        cl["discount"] = float(vals[0].rstrip("%"))
        need(0 <= cl["discount"] <= 50, "Discount must be between 0% and 50%")
    elif sub == "price":
        cl["fixed_price"] = None if vals[0].lower() in ("off", "none", "auto") else to_amount(vals[0])
    elif sub == "start":
        cl["start"] = parse_day(vals[0], day)
        need(cl["start"] >= day, "Start date is in the past")
    elif sub == "valid":
        cl["valid_until"] = parse_day(vals[0], day)
        need(cl["valid_until"] > day, "Valid-until must be in the future")
    elif sub == "model":
        m = find(g.s["world"]["products"], vals[0], "product")
        job = data.JOBS[req["job"]]
        need(job["system"] and m["category"] == job["system"], "That product does not fit this job")
        need(m["status"] != "discontinued", "%s is discontinued" % m["name"])
        cl["model"] = m["id"]
        calc.rebuild(g, comp, cl)
    else:
        need(False, "Unknown calc action '%s' (see 'help calc')" % sub)
    return _show(g, comp, cl)


# ======================================================================= RFQ
@cmd("Work orders & planning", "rfq <WO> <SUB|C> | rfq list | rfq accept|decline <RFQ>")
def cmd_rfq(g, pid, comp, args, rest):
    """Ask a contractor or another player's company to quote for one of your work orders, then subcontract it."""
    need(args, "Usage: rfq <WO> <SUB|C> | rfq list | rfq accept|decline <RFQ>")
    sub = args[0].lower()
    if sub == "list":
        rows = [[s["id"], s["name"], s["city"], ", ".join(data.FIELDS[f]["name"] for f in s["fields"]), "*" * s["quality"],
                 "%.0f%%" % (100 * s["reliability"])] for s in b2b.contractors(g).values()]
        out = [header("Contractors"), table(["Id", "Name", "City", "Fields", "Quality", "On time"], rows)]
        others = [[x["id"], x["name"], g.s["players"][x["owner"]]["name"], ", ".join(x["fields"])]
                  for x in g.s["companies"].values() if x["owner"] != comp["owner"] and x["owner"] in g.s["players"]]
        if others:
            out += [header("Other players' companies"), table(["Id", "Name", "Owner", "Fields"], others)]
        out.append("Ask for a quote: rfq <WO> <id>")
        return "\n".join(out)
    if sub in ("accept", "decline"):
        need(len(args) >= 2, "Usage: rfq %s <RFQ>" % sub)
        rq = find(comp["rfqs"], args[1], "RFQ")
        need(rq["status"] == "quoted", "RFQ %s is %s" % (rq["id"], rq["status"]))
        if sub == "decline":
            rq["status"] = "declined"
            co.sent(g, comp, rq["name"], "Re: %s" % rq["id"], "Thank you for your quote; we will not use it this time.")
            return "RFQ %s declined." % rq["id"]
        return b2b.accept_rfq(g, comp, rq)
    need(len(args) >= 2, "Usage: rfq <WO> <SUB|C>  (see 'rfq list')")
    wo = find(comp["workorders"], args[0], "work order")
    need(wo["status"] in ("planning", "scheduled"), "Work order %s is %s" % (wo["id"], wo["status"]))
    rq, err = b2b.create_rfq(g, comp, wo, args[1])
    need(rq, err)
    return "Request for quotation %s sent to %s for %s.%s" % (
        rq["id"], rq["name"], wo["id"], " Expect an answer around %s." % fmt_day(rq["respond"]) if rq["respond"] else
        " The other player decides when to answer.")


@cmd("Work orders & planning", "rfqs [all]")
def cmd_rfqs(g, pid, comp, args, rest):
    """Your requests for quotation to contractors and other companies."""
    show_all = args and args[0] == "all"
    rows = [[r["id"], r["wo"], r["name"][:24], r["status"], money(r["price"]) if r["price"] else "-",
             fmt_day(r["start"])[4:] if r["start"] is not None else "-",
             fmt_day(r["valid_until"])[4:] if r["valid_until"] is not None else "-"]
            for r in comp["rfqs"].values() if show_all or r["status"] in ("requested", "quoted", "accepted")]
    return table(["RFQ", "WO", "Company", "Status", "Price", "Start", "Valid until"], rows) if rows else "No open RFQs. 'rfq list' shows who you can ask."


# ======================================================================= MAP
@cmd("World & multiplayer", "map [city]", aliases=("country",))
def cmd_map(g, pid, comp, args, rest):
    """Map of the Republic of Kaldoria, or a city map with districts, streets and your customers."""
    if args:
        return geography.city_map(match_city(" ".join(args)), comp)
    return geography.country_map(comp, g)
