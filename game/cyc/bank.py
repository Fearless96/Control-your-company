"""The bank: a central bank rate that moves over time, business loans with a
fixed or variable rate, credit ratings, overdraft, insolvency and bankruptcy -
and conversations with the bank to buy time."""
import random

from . import data
from .util import c, money, fmt_day, date_of, add_workdays

TERMS = {"variable": (60, 1.5), "fixed1": (12, 1.8), "fixed3": (36, 2.3), "fixed5": (60, 2.8)}
PREMIUM = {"A": 0.5, "B": 1.5, "C": 3.0, "D": 5.0, "E": None}


# ------------------------------------------------------------------ world rate
def world_state(g):
    b = g.s["world"].setdefault("bank", {})
    b.setdefault("base", 3.0)
    b.setdefault("history", [[g.s["day"], 3.0]])
    return b


def base_rate(g):
    return world_state(g)["base"]


def world_day(g, day):
    """The central bank meets every six weeks."""
    b = world_state(g)
    if day > 0 and day % 42 == 0:
        from . import world
        crisis = "energy_crisis" in world.active_regs(g)
        moves = [-0.5, -0.25, 0, 0, 0.25, 0.5] + ([0.5, 0.75] if crisis else [])
        if b["base"] > 6:
            moves += [-0.5, -0.25]
        if b["base"] < 1.5:
            moves += [0.25, 0.5]
        move = random.choice(moves)
        new = round(min(9.0, max(0.25, b["base"] + move)), 2)
        if new != b["base"]:
            b["base"] = new
            b["history"].append([day, new])
            del b["history"][:-30]
            g.news(c("INTEREST RATES", "magenta", "b") + " The central bank %s its rate to %.2f%%. Variable-rate loans follow; fixed loans keep their rate." % (
                "raises" if move > 0 else "cuts", new), important=True)
            for comp in g.s["companies"].values():
                for ln in state(comp)["loans"].values():
                    if ln["status"] == "active" and ln["type"] == "variable":
                        ln["rate"] = round(new + ln["margin"], 2)
                        ln["payment"] = annuity(ln["principal"], ln["rate"], max(1, ln["months_left"]))


# ------------------------------------------------------------------ company state
def state(comp):
    b = comp.setdefault("bank", {})
    b.setdefault("loans", {})
    b.setdefault("overdraft", 10000)
    b.setdefault("missed", 0)
    b.setdefault("warning", None)
    b.setdefault("hearing", None)
    b.setdefault("postponed", 0)
    b.setdefault("holiday_until", -1)
    b.setdefault("holiday_year", None)
    b.setdefault("talks", {})
    if comp.get("loan") and not b["loans"]:      # migrate the old single loan
        b["loans"]["LN0"] = {"id": "LN0", "type": "variable", "original": comp["loan"], "principal": comp["loan"],
                             "rate": 4.5, "margin": 1.5, "months_left": 60, "payment": annuity(comp["loan"], 4.5, 60),
                             "start": 0, "status": "active", "term": 60}
    return b


def debt(comp):
    return sum(ln["principal"] for ln in state(comp)["loans"].values() if ln["status"] == "active")


def sync(comp):
    comp["loan"] = round(debt(comp), 2)


def annuity(principal, rate, months):
    r = rate / 100.0 / 12
    if r == 0:
        return round(principal / months, 2)
    return round(principal * r / (1 - (1 + r) ** -months), 2)


def rating(g, comp):
    from . import company as co, taxes
    score = 45 + comp["reputation"] * 0.35
    val = co.valuation(g, comp)
    d = debt(comp)
    if val > 0:
        score -= min(30, 30 * d / max(val, 1))
    else:
        score -= 30
    if comp["cash"] < 0:
        score -= 10
    if taxes.overdue(comp, g.s["day"]):
        score -= 15
    b = state(comp)
    score -= 12 * b["missed"]
    if b["hearing"] is not None:
        score -= 20
    score = max(0, min(100, score))
    return "A" if score >= 75 else "B" if score >= 60 else "C" if score >= 45 else "D" if score >= 30 else "E"


def offers(g, comp):
    from . import company as co
    grade = rating(g, comp)
    prem = PREMIUM[grade]
    out = {}
    if prem is None:
        return grade, out, 0
    limit = max(0, round((25000 + co.valuation(g, comp) * 0.45) * {"A": 1.3, "B": 1.0, "C": 0.7, "D": 0.4}[grade] - debt(comp), -3))
    for k, (months, term_prem) in TERMS.items():
        out[k] = {"months": months, "rate": round(base_rate(g) + prem + term_prem, 2)}
    return grade, out, limit


def take_loan(g, comp, amount, kind):
    from . import company as co
    grade, offs, limit = offers(g, comp)
    if not offs:
        return None, "The bank does not lend to companies with rating E."
    if amount > limit:
        return None, "The bank refuses: with rating %s your limit is %s." % (grade, money(limit))
    o = offs[kind]
    lid = g.new_id("LN")
    state(comp)["loans"][lid] = {"id": lid, "type": "variable" if kind == "variable" else "fixed", "original": amount,
                                 "principal": amount, "rate": o["rate"], "margin": round(o["rate"] - base_rate(g), 2),
                                 "months_left": o["months"], "term": o["months"], "payment": annuity(amount, o["rate"], o["months"]),
                                 "start": g.s["day"], "status": "active"}
    co.ledger(g, comp, amount, "Business loan %s" % lid)
    sync(comp)
    return state(comp)["loans"][lid], None


def repay(g, comp, ln, amount):
    from . import company as co
    amount = min(amount, ln["principal"])
    fee = round(amount * 0.02, 2) if ln["type"] == "fixed" else 0.0
    if comp["cash"] < amount + fee:
        return None
    co.ledger(g, comp, -amount, "Repayment %s" % ln["id"])
    if fee:
        co.ledger(g, comp, -fee, "Early repayment fee %s" % ln["id"], pl="cost")
    ln["principal"] = round(ln["principal"] - amount, 2)
    if ln["principal"] <= 0.01:
        ln["status"] = "paid"
    else:
        ln["payment"] = annuity(ln["principal"], ln["rate"], max(1, ln["months_left"]))
    sync(comp)
    return fee


def insolvent(comp):
    b = state(comp)
    return comp["cash"] < -b["overdraft"] or b["missed"] >= 3


# ------------------------------------------------------------------ daily
def company_day(g, comp, day):
    from . import company as co
    b = state(comp)
    d = date_of(day)
    if d.day == 1 and day > 0:
        holiday = day <= b["holiday_until"]
        for ln in b["loans"].values():
            if ln["status"] != "active":
                continue
            interest = round(ln["principal"] * ln["rate"] / 100.0 / 12, 2)
            if holiday:
                ln["principal"] = round(ln["principal"] + interest, 2)
                continue
            pay = min(ln["payment"], ln["principal"] + interest)
            if comp["cash"] - pay < -b["overdraft"]:
                b["missed"] += 1
                ln["principal"] = round(ln["principal"] + interest + 50, 2)
                co.mail(g, comp, "Kaldoria Commerce Bank", "Missed loan payment %s" % ln["id"],
                        "We could not collect your installment of %s. A EUR 50 fee was added. Missed payments: %d. "
                        "After 3 missed payments we will ask the court to declare you bankrupt. Call us: 'bank talk'." % (money(pay), b["missed"]))
                g.company_event(comp, c("MISSED PAYMENT", "red", "b") + " Loan %s installment %s could not be paid (%d missed)." % (ln["id"], money(pay), b["missed"]))
                continue
            co.ledger(g, comp, -pay, "Loan installment %s" % ln["id"])
            co.book(g, comp, "cost", interest)
            ln["principal"] = round(ln["principal"] + interest - pay, 2)
            ln["months_left"] -= 1
            if ln["principal"] <= 0.01 or ln["months_left"] <= 0:
                ln["status"] = "paid"
                g.company_event(comp, c("LOAN REPAID", "green") + " Loan %s is fully repaid." % ln["id"])
        sync(comp)
    # insolvency procedure
    if not insolvent(comp):
        if b["warning"] is not None or b["hearing"] is not None:
            if b["hearing"] is not None:
                co.mail(g, comp, "District Court", "Bankruptcy petition withdrawn", "Your finances are back within limits. The bank has withdrawn its petition.")
                g.company_event(comp, c("SAVED", "green", "b") + " The bankruptcy petition was withdrawn.")
            b["warning"] = None
            b["hearing"] = None
            b["postponed"] = 0
        return
    if b["warning"] is None and b["hearing"] is None:
        b["warning"] = day
        co.mail(g, comp, "Kaldoria Commerce Bank", "Your account is over its limit",
                "Your balance is %s while your overdraft limit is %s. Restore it within 20 days, or we will file for "
                "your bankruptcy. You can call us to discuss options: 'bank talk'." % (money(comp["cash"]), money(b["overdraft"])))
        g.company_event(comp, c("BANK WARNING", "red", "b") + " Over your overdraft limit. Fix it within 20 days ('bank', 'bank talk').")
    elif b["hearing"] is None and (b["missed"] >= 3 or day >= b["warning"] + 20):
        b["hearing"] = add_workdays(day, 15)
        co.mail(g, comp, "District Court", "Bankruptcy hearing",
                "The bank has petitioned for the bankruptcy of %s. The hearing is on %s. If your finances are not in order by then, "
                "the court will declare the company bankrupt." % (comp["name"], fmt_day(b["hearing"])))
        g.company_event(comp, c("BANKRUPTCY PETITION", "red", "b") + " Court hearing on %s. Talk to the bank: 'bank talk postpone'." % fmt_day(b["hearing"]))
        g.news(c("COURT", "red") + " A bankruptcy petition was filed against %s." % comp["name"], important=True)
    elif b["hearing"] is not None and day >= b["hearing"]:
        bankrupt(g, comp)


def bankrupt(g, comp):
    from . import company as co
    owner = comp["owner"]
    p = g.s["players"][owner]
    g.news(c("BANKRUPT", "red", "b") + " %s (%s) has been declared bankrupt. A trustee sells off its assets." % (comp["name"], p["name"]), important=True)
    if comp["id"] in p["companies"]:
        p["companies"].remove(comp["id"])
    del g.s["companies"][comp["id"]]
    for of in g.s["world"]["offers"].values():
        if of["status"] in ("pending", "countered") and comp["id"] in (of["buyer"], of["target"]):
            of["status"] = "declined"
    if not p["companies"]:
        field = next((f for f in comp["fields"] if f in data.ROOT_FIELDS), "electrical")
        new = co.new_company(g, owner, "%s Fresh Start" % p["name"], field, comp["hq"], cash=10000)
        new["reputation"] = 30
        p["companies"].append(new["id"])
        g.out(owner, c("%s went bankrupt. With your last savings you start again: %s (EUR 10,000, reputation 30)." % (comp["name"], new["name"]), "red", "b"))
    else:
        g.out(owner, c("%s went bankrupt and is gone. You still run your other companies." % comp["name"], "red", "b"))
    p["active"] = p["companies"][0]


# ------------------------------------------------------------------ talks
def talk(g, comp, topic):
    """Ask the bank for help. Returns the bank's answer."""
    from . import company as co
    b = state(comp)
    day = g.s["day"]
    last = b["talks"].get(topic, -99)
    if day - last < 10:
        return "The bank: 'We discussed this on %s. Come back later.'" % fmt_day(last)
    b["talks"][topic] = day
    grade = rating(g, comp)
    receivables = sum(i["amount"] for i in comp["invoices"].values() if i["status"] == "sent")
    open_work = sum(w["price"] for w in comp["workorders"].values() if w["status"] in ("planning", "scheduled", "in_progress"))
    prospects = receivables + open_work * 0.6 + sum(d["amount"] for d in comp["deposits"].values())
    shortfall = max(0, -comp["cash"] - b["overdraft"])
    cover = prospects / max(1, shortfall) if shortfall else 3
    base = {"A": 0.9, "B": 0.75, "C": 0.55, "D": 0.35, "E": 0.15}[grade] + min(0.3, 0.1 * cover)
    if topic == "postpone":
        if b["hearing"] is None:
            return "The bank: 'There is no bankruptcy procedure to postpone. Good!'"
        if b["postponed"] >= 2:
            return "The bank: 'We already postponed twice. The court will decide.'"
        if random.random() < base - 0.2 * b["postponed"]:
            b["postponed"] += 1
            b["hearing"] = add_workdays(b["hearing"], 20)
            co.ledger(g, comp, -500, "Bank fee: postponement")
            co.mail(g, comp, "Kaldoria Commerce Bank", "Hearing postponed", "We asked the court to postpone the hearing to %s." % fmt_day(b["hearing"]))
            return "The bank agrees to give you more time (fee EUR 500): the hearing moves to %s. Use the time well." % fmt_day(b["hearing"])
        return "The bank: 'Your outstanding invoices and open work (%s) do not convince us. We will not postpone.'" % money(prospects)
    if topic == "holiday":
        if not debt(comp):
            return "The bank: 'You have no loans.'"
        if b["holiday_year"] == date_of(day).year:
            return "The bank: 'You already had a payment holiday this year.'"
        if random.random() < base + 0.1:
            b["holiday_year"] = date_of(day).year
            b["holiday_until"] = day + 92
            fee = round(debt(comp) * 0.01, 2)
            co.ledger(g, comp, -fee, "Bank fee: payment holiday", pl="cost")
            return "Approved: no loan installments until %s (fee %s). Interest is added to the loan." % (fmt_day(b["holiday_until"]), money(fee))
        return "The bank: 'We cannot offer a payment holiday at the moment.'"
    if topic == "overdraft":
        if grade in ("D", "E") or random.random() > base:
            return "The bank: 'With rating %s we will not raise your overdraft.'" % grade
        b["overdraft"] += 10000
        co.ledger(g, comp, -250, "Bank fee: overdraft increase", pl="cost")
        return "Your overdraft limit is raised to %s (fee EUR 250)." % money(b["overdraft"])
    if topic == "restructure":
        if comp["cash"] >= 0 and b["missed"] == 0:
            return "The bank: 'There is nothing to restructure.'"
        if grade == "E" and random.random() > 0.25:
            return "The bank: 'We do not believe in a restructuring for your company.'"
        if random.random() > base:
            return "The bank: 'We are not convinced. Bring in money first - sell assets, collect invoices.'"
        amount = round(max(0, -comp["cash"]) + 5000, -2)
        lid = g.new_id("LN")
        rate = round(base_rate(g) + 6.0, 2)
        b["loans"][lid] = {"id": lid, "type": "fixed", "original": amount, "principal": amount, "rate": rate,
                           "margin": 6.0, "months_left": 60, "term": 60, "payment": annuity(amount, rate, 60),
                           "start": day, "status": "active"}
        co.ledger(g, comp, amount, "Restructuring loan %s" % lid)
        b["missed"] = 0
        sync(comp)
        return "Restructuring approved: your negative balance is converted into loan %s of %s at %.2f%% over 5 years. Missed payments are cleared." % (lid, money(amount), rate)
    return "Topics: postpone (the bankruptcy hearing), holiday (pause loan payments), overdraft (raise the limit), restructure (turn debt into a long loan)."
