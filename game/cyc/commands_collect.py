"""Debt collection: customers who ignore payment reminders can be handed to a
debt collector once the invoice is more than 7 days overdue and at least 3
reminders went unanswered."""
import random

from . import company as co
from .engine import cmd, need, find
from .util import c, money, fmt_day, add_workdays

COLLECTOR = "Kaldor Incasso"
OVERDUE_DAYS = 7          # days past the due date
MIN_REMINDERS = 3         # reminders the customer ignored
REACT_DAYS = 2            # time a customer gets to react to the last reminder
FILE_FEE = 45.0           # paid when the case is handed over
COMMISSION = 0.10         # of what the collector recovers (no cure, no pay)


def payment_behaviour():
    """How many reminders a customer ignores: most none, some a few, a few never pay by themselves."""
    r = random.random()
    if r < 0.07:
        return 99
    if r < 0.20:
        return random.randint(1, 3)
    return 0


def ignored(inv, day):
    """Reminders the customer has had time to react to and did not."""
    days = inv.get("reminder_days") or []
    if not days and inv.get("reminders"):
        days = [inv.get("due", day)] * inv["reminders"]          # older saves
    return len([d for d in days if day - d >= REACT_DAYS])


def why_not(g, inv):
    """Reasons a debt collector cannot be sent yet (empty when it can)."""
    day = g.s["day"]
    out = []
    if inv["status"] != "sent":
        return ["the invoice is %s" % inv["status"]]
    late = day - inv["due"]
    if late <= OVERDUE_DAYS:
        out.append("the invoice must be more than %d days overdue (now %d)" % (OVERDUE_DAYS, max(0, late)))
    ig = ignored(inv, day)
    if ig < MIN_REMINDERS:
        out.append("the customer must have ignored %d reminders (now %d; give them %d days after each one)" % (MIN_REMINDERS, ig, REACT_DAYS))
    return out


def daily(g, comp, day):
    for inv in comp["invoices"].values():
        if inv["status"] == "sent" and not inv.get("collect_hint") and not why_not(g, inv):
            inv["collect_hint"] = True
            g.company_event(comp, c("UNPAID", "red") + " Invoice %s is %d days overdue and %d reminders were ignored. Send the debt collector: 'collect %s'." % (
                inv["id"], day - inv["due"], ignored(inv, day), inv["id"]))
        col = inv.get("collector")
        if inv["status"] != "collector" or not col or day < col["outcome_day"]:
            continue
        cu = comp["customers"].get(inv["customer"], {"name": "the customer"})
        share = {"paid": 1.0, "partial": 0.5, "none": 0.0}[col["outcome"]]
        got = round(inv["amount"] * share, 2)
        fee = round(got * COMMISSION, 2)
        if got:
            co.ledger(g, comp, got - fee, "%s: %s collected (%s commission)" % (COLLECTOR, inv["id"], money(fee)))
            co.book(g, comp, "cost", fee)
        lost = inv["amount"] - got
        if lost > 0:
            co.book(g, comp, "cost", lost / (inv["amount"] / inv["net"]) if inv.get("net") else lost)   # bad debt
        inv["status"] = {"paid": "paid", "partial": "partly paid", "none": "written off"}[col["outcome"]]
        col["result"] = {"collected": got, "commission": fee, "written_off": round(lost, 2), "day": day}
        if col["outcome"] == "paid":
            text = "%s paid the full %s after our letters. We transferred %s to you (minus our %d%% commission)." % (
                cu["name"], money(inv["amount"]), money(got - fee), COMMISSION * 100)
            ev = c("COLLECTED", "green")
        elif col["outcome"] == "partial":
            text = "%s could only pay part of the debt: %s of %s. We transferred %s to you; the rest (%s) cannot be recovered and is written off." % (
                cu["name"], money(got), money(inv["amount"]), money(got - fee), money(lost))
            ev = c("PARTLY COLLECTED", "yellow")
        else:
            text = "We could not recover anything from %s: they have no money. The invoice of %s is written off as a bad debt. No cure, no pay: you owe us nothing more." % (
                cu["name"], money(inv["amount"]))
            ev = c("WRITTEN OFF", "red")
        co.mail(g, comp, COLLECTOR, "Debt collection %s: %s" % (inv["id"], inv["status"]), text, ref=inv["id"])
        g.company_event(comp, "%s %s: %s" % (ev, inv["id"], text))


@cmd("Finance", "collect <INV>", aliases=("debtcollector", "incasso"))
def cmd_collect(g, pid, comp, args, rest):
    """Hand an unpaid invoice to the debt collector (more than 7 days overdue and 3 reminders ignored)."""
    need(args, "Usage: collect <invoice>")
    inv = find(comp["invoices"], args[0], "invoice")
    if inv["status"] == "collector":
        col = inv["collector"]
        return "%s is with %s since %s; expect news around %s." % (inv["id"], COLLECTOR, fmt_day(col["start"]), fmt_day(col["outcome_day"]))
    reasons = why_not(g, inv)
    need(not reasons, "You cannot send the debt collector yet: %s." % "; ".join(reasons))
    day = g.s["day"]
    stubborn = inv.get("ignores", 0)
    if stubborn >= 99:
        outcome = random.choices(["paid", "partial", "none"], [60, 22, 18])[0]
    else:
        outcome = random.choices(["paid", "partial"], [92, 8])[0]
    inv["status"] = "collector"
    inv["collector"] = {"start": day, "outcome_day": add_workdays(day, random.randint(5, 18)), "outcome": outcome}
    co.ledger(g, comp, -FILE_FEE, "%s file fee %s" % (COLLECTOR, inv["id"]), pl="cost")
    cu = comp["customers"].get(inv["customer"])
    if cu:
        cu["satisfaction"] = max(0, (cu.get("satisfaction") or 60) - 30)
        cu["bad_payer"] = True
        co.sent(g, comp, cu["email"], "Final notice invoice %s" % inv["id"],
                "You have not paid invoice %s of %s (due %s) despite %d reminders. We have handed the claim to %s, who will contact you." % (
                    inv["id"], money(inv["amount"]), fmt_day(inv["due"]), inv["reminders"], COLLECTOR))
    return "%s handed to %s (file fee %s). They keep %d%% of what they recover; expect news around %s." % (
        inv["id"], COLLECTOR, money(FILE_FEE), COMMISSION * 100, fmt_day(inv["collector"]["outcome_day"]))
