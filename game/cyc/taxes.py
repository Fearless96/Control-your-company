"""Taxes: VAT (quarterly), payroll tax (monthly) and corporate income tax
(yearly). Returns have to be filed and paid on time. Late filing means a
fine, then an estimated assessment; late payment means penalties, interest
and finally the tax office collects the money from your bank account."""
import datetime
import random

from . import data
from .util import date_of, fmt_day, money, c, START_DATE


def state(comp):
    t = comp.setdefault("tax", {})
    t.setdefault("vat_out", 0.0)
    t.setdefault("vat_in", 0.0)
    t.setdefault("pl", {})
    t.setdefault("loss_cf", 0.0)
    t.setdefault("returns", {})
    t.setdefault("bills", {})
    t.setdefault("accountant", False)
    t.setdefault("late_count", 0)
    return t


def book(g, comp, kind, amount):
    """Record revenue ('rev') or a deductible cost ('cost') for the profit and loss account."""
    year = str(date_of(g.s["day"]).year)
    pl = state(comp)["pl"].setdefault(year, {"rev": 0.0, "cost": 0.0})
    pl[kind] += round(abs(amount), 2)


def vat_on_sale(comp, net):
    state(comp)["vat_out"] += net * data.VAT_RATE
    return round(net * (1 + data.VAT_RATE), 2)


def vat_on_purchase(comp, net):
    state(comp)["vat_in"] += net * data.VAT_RATE
    return round(net * (1 + data.VAT_RATE), 2)


def _day_of(d):
    return (d - START_DATE).days


def month_end(day):
    d = date_of(day)
    nxt = datetime.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return _day_of(nxt) - 1


def _new_return(g, comp, kind, label, amount, deadline):
    rid = g.new_id("TX")
    state(comp)["returns"][rid] = {"id": rid, "kind": kind, "label": label, "amount": round(amount, 2),
                                   "deadline": deadline, "status": "open", "fined": False, "bill": None,
                                   "created": g.s["day"]}
    return state(comp)["returns"][rid]


def _new_bill(g, comp, text, amount, due, ret=None):
    bid = g.new_id("TB")
    state(comp)["bills"][bid] = {"id": bid, "text": text, "amount": round(amount, 2), "due": due,
                                 "status": "unpaid", "return": ret, "penalized": False, "last_interest": due}
    return state(comp)["bills"][bid]


def payroll_return(g, comp, wages):
    d = date_of(g.s["day"])
    _new_return(g, comp, "payroll", "Payroll tax %s" % d.strftime("%B %Y"), wages * data.PAYROLL_TAX_RATE, month_end(g.s["day"]))


def cit_amount(profit):
    if profit <= 0:
        return 0.0
    low = min(profit, data.CIT_BRACKET)
    return low * data.CIT_LOW + max(0, profit - data.CIT_BRACKET) * data.CIT_HIGH


def file_return(g, comp, ret):
    """File a return: the amount becomes a tax bill (or a refund)."""
    from . import company as co
    t = state(comp)
    day = g.s["day"]
    was_estimated = ret["status"] == "estimated"
    ret["status"] = "filed"
    ret["filed"] = day
    if was_estimated and ret["bill"] in t["bills"]:
        b = t["bills"][ret["bill"]]
        if b["status"] == "unpaid":
            b["amount"] = round(ret["amount"], 2)
            if b["amount"] <= 0:
                b["status"] = "paid"
            return "Return %s filed late; the estimated assessment was corrected to %s." % (ret["id"], money(ret["amount"]))
        return "Return %s filed; the estimate was already paid." % ret["id"]
    if ret["amount"] < 0:
        co.ledger(g, comp, -ret["amount"], "VAT refund %s" % ret["label"])
        return "Return %s filed: you get a refund of %s." % (ret["id"], money(-ret["amount"]))
    if ret["amount"] == 0:
        return "Return %s filed: nothing to pay." % ret["id"]
    b = _new_bill(g, comp, ret["label"], ret["amount"], max(ret["deadline"], day + 14), ret["id"])
    ret["bill"] = b["id"]
    return "Return %s filed: pay %s before %s (tax pay %s)." % (ret["id"], money(b["amount"]), fmt_day(b["due"]), b["id"])


def pay_bill(g, comp, b):
    from . import company as co
    if b["status"] != "unpaid":
        return False
    if comp["cash"] < b["amount"]:
        return False
    b["status"] = "paid"
    co.ledger(g, comp, -b["amount"], "Tax: %s" % b["text"])
    return True


def overdue(comp, day):
    return [b for b in state(comp)["bills"].values() if b["status"] == "unpaid" and day > b["due"]]


def liabilities(comp):
    t = state(comp)
    owed = sum(b["amount"] for b in t["bills"].values() if b["status"] == "unpaid")
    owed += sum(max(0, r["amount"]) for r in t["returns"].values() if r["status"] == "open")
    owed += max(0, t["vat_out"] - t["vat_in"])
    return owed


def daily(g, comp, day):
    from . import company as co
    t = state(comp)
    d = date_of(day)
    # new periods
    if d.day == 1 and d.month in (1, 4, 7, 10) and day > 0:
        q = (d.month - 2) // 3 % 4 + 1
        year = d.year if d.month != 1 else d.year - 1
        _new_return(g, comp, "vat", "VAT Q%d %d" % (q, year), t["vat_out"] - t["vat_in"], month_end(day))
        t["vat_out"] = t["vat_in"] = 0.0
        g.company_event(comp, c("TAX", "magenta") + " VAT return for Q%d %d is ready. File it before %s ('taxes')." % (q, year, fmt_day(month_end(day))))
    if d.month == 12 and d.day == 31:
        dep = sum(data.VEHICLES[v["type"]]["price"] * 0.2 for v in comp["vehicles"].values()
                  if v["status"] == "active" and not v.get("rental_until"))
        if dep:
            book(g, comp, "cost", dep)
    if d.month == 1 and d.day == 1 and day > 0:
        year = str(d.year - 1)
        pl = t["pl"].get(year, {"rev": 0.0, "cost": 0.0})
        taxable = pl["rev"] - pl["cost"] - t["loss_cf"]
        t["loss_cf"] = max(0.0, -taxable)
        deadline = _day_of(datetime.date(d.year, 6, 1))
        _new_return(g, comp, "cit", "Corporate income tax %s" % year, cit_amount(taxable), deadline)
        g.company_event(comp, c("TAX", "magenta") + " Corporate income tax return %s: profit %s. File before %s." % (
            year, money(pl["rev"] - pl["cost"]), fmt_day(deadline)))
        if t["late_count"] >= 2 and random.random() < 0.35:
            fine = round(1000 + 0.02 * pl["rev"], -1)
            b = _new_bill(g, comp, "Tax audit fine", fine, day + 30)
            t["late_count"] = 0
            co.mail(g, comp, "Tax Office", "Tax audit result",
                    "Because of your repeated late filings we audited your books. We impose a fine of %s (pay before %s, %s)." % (money(fine), fmt_day(b["due"]), b["id"]))
            g.company_event(comp, c("TAX AUDIT", "red", "b") + " The tax office audited you: fine %s." % money(fine))
    # an accountant or office staff file and pay automatically
    helper = t["accountant"] or co.has_office(comp, day)
    for r in t["returns"].values():
        if r["status"] == "open" and helper and day >= r["deadline"] - 10:
            g.company_event(comp, ("Your accountant" if t["accountant"] else "Office staff") + " filed: " + file_return(g, comp, r))
    for b in t["bills"].values():
        if b["status"] == "unpaid" and helper and day >= b["due"] - 3 and pay_bill(g, comp, b):
            g.company_event(comp, "Tax bill %s (%s) paid: %s." % (b["id"], b["text"], money(b["amount"])))
    # consequences of late filing
    for r in t["returns"].values():
        if r["status"] == "open" and day > r["deadline"] and not r["fined"]:
            r["fined"] = True
            t["late_count"] += 1
            fine = data.TAX_FINES[r["kind"]]
            b = _new_bill(g, comp, "Late filing fine %s" % r["label"], fine, day + 14)
            co.mail(g, comp, "Tax Office", "Late filing: %s" % r["label"],
                    "You did not file '%s' before %s. Fine: %s (%s). File immediately, or we will estimate the tax ourselves." % (
                        r["label"], fmt_day(r["deadline"]), money(fine), b["id"]))
            g.company_event(comp, c("TAX FINE", "red", "b") + " %s not filed on time: fine %s." % (r["label"], money(fine)))
        elif r["status"] == "open" and day > r["deadline"] + 30:
            r["status"] = "estimated"
            est = max(500.0, max(0, r["amount"]) * 1.3)
            b = _new_bill(g, comp, "Estimated assessment %s" % r["label"], est, day + 14, r["id"])
            r["bill"] = b["id"]
            co.mail(g, comp, "Tax Office", "Estimated assessment: %s" % r["label"],
                    "You still have not filed. We estimated the tax at %s, due %s. Filing the real return corrects it." % (money(est), fmt_day(b["due"])))
            g.company_event(comp, c("TAX ASSESSMENT", "red", "b") + " The tax office estimated %s at %s." % (r["label"], money(est)))
    # consequences of late payment
    for b in t["bills"].values():
        if b["status"] != "unpaid" or day <= b["due"]:
            continue
        if not b["penalized"]:
            b["penalized"] = True
            pen = round(b["amount"] * 0.05, 2)
            b["amount"] += pen
            co.mail(g, comp, "Tax Office", "Payment overdue %s" % b["id"],
                    "%s was due %s. A 5%% penalty (%s) was added. Pay now to avoid enforcement." % (b["text"], fmt_day(b["due"]), money(pen)))
            g.company_event(comp, c("TAX OVERDUE", "red") + " %s not paid on time: 5%% penalty." % b["text"])
        elif day - b["last_interest"] >= 31:        # 1% interest per month (31 days)
            b["last_interest"] = day
            b["amount"] = round(b["amount"] * 1.01, 2)
        if day > b["due"] + 30:
            amount = b["amount"] + 250
            b["status"] = "collected"
            co.ledger(g, comp, -amount, "Tax enforcement %s" % b["text"])
            comp["reputation"] = max(0, comp["reputation"] - 3)
            co.mail(g, comp, "Tax Office - Collections", "Enforcement %s" % b["id"],
                    "We have collected %s (including EUR 250 costs) directly from your bank account." % money(amount))
            g.company_event(comp, c("BAILIFF", "red", "b") + " The tax office seized %s from your account. Word gets around: reputation -3." % money(amount))
