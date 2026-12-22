"""Taking an unpaid invoice to court. Once an invoice is more than 25 days past
its due date (also after the debt collector could not recover it all) you can
start a court case. The judge rules that the customer has to pay the claim plus
the court fee and the statutory interest, and you discuss with the customer
how much they pay per week. If you cannot agree, the judge decides. Missed
payments are followed up. When the customer keeps missing payments you can
have their goods seized and pick and sell them yourself (each sells for 10%
below to 10% above its average price), or let the bailiff collect the rest."""
import math
import random

from . import company as co
from .engine import cmd, need, find, to_amount
from .util import c, money, fmt_day, add_workdays

COURT = "District Court of Kaldoria"
BAILIFF = "Bailiff office Kaldor"
OVERDUE_DAYS = 25           # days past the due date before you can go to court
INTEREST_YEAR = 0.08        # statutory interest per year on the overdue amount
MAX_ROUNDS = 3              # counter offers the customer makes before it is up to the judge
JUDGE_FEE = 50.0            # when the judge has to set the weekly amount
BAILIFF_SHARE = 0.15        # of what the bailiff collects
OPEN = ("sent", "partly paid", "written off")
SEIZE_FEE = 95.0            # the bailiff's visit to list the customer's goods
DEFAULT_WAIT = 10           # days you have to choose after two missed payments, then the bailiff acts

# what a bailiff can find: kind -> (chance business, chance consumer, [names business], [names consumer], (low, high) average price)
GOODS = {
    "vehicle":   (0.85, 0.6, ["Company van", "Delivery van", "Pickup truck", "Company car"], ["Family car", "Hatchback", "Motorbike", "Scooter"], (1500, 16000)),
    "stock":     (0.85, 0.3, ["Warehouse stock", "Shop stock", "Stock of tools and parts", "Stock of building materials"], ["Tools and bikes in the garage"], (150, 4500)),
    "coffee":    (0.75, 0.6, ["Office coffee machine", "Bean-to-cup coffee machine"], ["Espresso machine", "Coffee machine"], (60, 1400)),
    "cash":      (0.8, 0.7, ["Cash box"], ["Cash in the house"], (20, 2500)),
    "valuables": (0.35, 0.5, ["Painting in the office", "Collection of watches"], ["Gold watch", "Jewellery", "Painting", "Coin collection"], (150, 4000)),
    "tv":        (0.45, 0.85, ["Screen in the meeting room"], ["Large TV", "OLED TV", "Smart TV"], (120, 1600)),
    "stereo":    (0.3, 0.6, ["Sound system"], ["Stereo set", "Hi-fi system", "Speaker set"], (80, 1100)),
}
GOOD_LABEL = {"vehicle": "Vehicle", "stock": "Stock", "coffee": "Coffee machine", "cash": "Cash", "valuables": "Valuables", "tv": "TV", "stereo": "Stereo"}


def court_fee(claim):
    return 125.0 if claim <= 2500 else 300.0 if claim <= 12500 else 600.0


def outstanding(inv):
    """What the customer still owes on the invoice."""
    if inv["status"] == "sent":
        return round(inv["amount"], 2)
    if inv["status"] in ("partly paid", "written off"):
        res = (inv.get("collector") or {}).get("result") or {}
        return round(res.get("written_off", inv["amount"] if inv["status"] == "written off" else 0), 2)
    return 0.0


def why_not(g, inv):
    """Reasons the invoice cannot go to court yet (empty when it can)."""
    if inv.get("court"):
        return ["it is already at court"]
    if inv["status"] == "collector":
        return ["it is with the debt collector; wait for their result"]
    if inv["status"] not in OPEN or outstanding(inv) <= 0:
        return ["the invoice is %s" % inv["status"]]
    late = g.s["day"] - inv["due"]
    if late <= OVERDUE_DAYS:
        return ["the invoice must be more than %d days overdue (now %d)" % (OVERDUE_DAYS, max(0, late))]
    return []


def _cap(cu, total):
    """The most this customer can pay per week (hidden from the player)."""
    weeks = random.randint(3, 8) if cu.get("type") == "business" else random.randint(8, 20)
    return max(20, int(math.ceil(total / weeks / 5.0) * 5))


def _event(g, comp, inv, tag, colour, text, mail=True, sender=COURT):
    if mail:
        co.mail(g, comp, sender, "Court case %s: %s" % (inv["id"], tag.lower()), text, ref=inv["id"])
    g.company_event(comp, "%s %s: %s" % (c(tag, colour), inv["id"], text))


def _pay(g, comp, inv, amount, text):
    k = inv["court"]
    amount = round(min(amount, k["total"] - k["paid"]), 2)
    if amount <= 0:
        return 0
    k["paid"] = round(k["paid"] + amount, 2)
    co.ledger(g, comp, amount, text)
    if k["paid"] >= k["total"] - 0.005:
        k["status"] = "done"
        inv["status"] = "paid"
        cu = comp["customers"].get(inv["customer"], {"name": "The customer"})
        _event(g, comp, inv, "PAID OFF", "green", "%s has paid the full %s the court ordered. The case is closed." % (cu["name"], money(k["total"])))
    return amount


def _start_plan(g, comp, inv, weekly, how):
    k = inv["court"]
    day = g.s["day"]
    k.update(status="plan", weekly=float(weekly), plan_start=day, next_pay=day + 7, missed=0)
    weeks = int(math.ceil((k["total"] - k["paid"]) / weekly))
    cu = comp["customers"].get(inv["customer"], {"name": "the customer"})
    _event(g, comp, inv, "PAYMENT PLAN", "cyan", "%s %s pays %s per week, about %d week(s), first payment %s." % (
        how, cu["name"], money(weekly), weeks, fmt_day(k["next_pay"])))


def daily(g, comp, day):
    for inv in comp["invoices"].values():
        k = inv.get("court")
        if not k:
            if inv["status"] == "sent" and day == inv["due"] + OVERDUE_DAYS + 1:
                g.company_event(comp, c("UNPAID", "red") + " Invoice %s is %d days overdue. You can take it to court: 'court %s'." % (inv["id"], day - inv["due"], inv["id"]))
            continue
        cu = comp["customers"].get(inv["customer"], {"name": "The customer"})
        if k["status"] == "filed" and day >= k["settle_day"] and k.get("settles"):
            k["paid"] = k["total"]
            k["status"] = "done"
            inv["status"] = "paid"
            co.ledger(g, comp, k["total"], "%s paid %s after the summons (claim + court fee)" % (cu["name"], inv["id"]))
            _event(g, comp, inv, "SETTLED", "green", "%s did not want to go to court and paid %s: the claim and your court fee." % (cu["name"], money(k["total"])), sender=cu["name"])
        elif k["status"] == "filed" and day >= k["hearing"]:
            k["status"] = "judgment"
            k["cap"] = _cap(cu, k["total"])
            k["offer"] = max(10, int(round(k["cap"] * random.uniform(0.35, 0.6) / 5.0) * 5))
            k["rounds"] = 0
            _event(g, comp, inv, "JUDGMENT", "green",
                   "The judge ruled in your favour: %s has to pay %s (claim %s + court fee %s + interest %s). They cannot pay it at once and offer %s per week. "
                   "Discuss the weekly amount: 'court %s ask <amount>', or 'court %s accept'." % (
                       cu["name"], money(k["total"]), money(k["claim"]), money(k["fee"]), money(k["interest"]), money(k["offer"]), inv["id"], inv["id"]))
        elif k["status"] == "plan" and day >= k["next_pay"]:
            k["next_pay"] = day + 7
            if random.random() < k.get("miss_chance", 0.06):
                k["missed"] += 1
                if k["missed"] >= 2:
                    k["status"] = "default"
                    k["default_day"] = day
                    _event(g, comp, inv, "PAYMENTS STOPPED", "red",
                           "%s missed two payments and still owes %s. Have their goods seized and sell them yourself ('court %s seize', bailiff visit %s), "
                           "or let the bailiff collect the rest ('court %s bailiff', %d%% fee). If you do nothing the bailiff acts on %s." % (
                               cu["name"], money(k["total"] - k["paid"]), inv["id"], money(SEIZE_FEE), inv["id"], round(BAILIFF_SHARE * 100),
                               fmt_day(day + DEFAULT_WAIT)))
                else:
                    _event(g, comp, inv, "MISSED PAYMENT", "yellow", "%s missed this week's payment of %s. You can already have their goods seized and sell them ('court %s seize'); "
                           "after another missed payment you have to choose." % (cu["name"], money(k["weekly"]), inv["id"]), mail=False)
                continue
            k["missed"] = 0
            got = _pay(g, comp, inv, k["weekly"], "Court payment plan %s (%s)" % (inv["id"], cu["name"]))
            if k["status"] == "plan" and got:
                g.company_event(comp, c("COURT PAYMENT", "green") + " %s from %s for %s (%s of %s paid)." % (
                    money(got), cu["name"], inv["id"], money(k["paid"]), money(k["total"])), minor=True)


        elif k["status"] == "default" and day >= k.get("default_day", day) + DEFAULT_WAIT:
            _bailiff(g, comp, inv, cu)


def _find_goods(cu):
    biz = cu.get("type") == "business"
    goods = []
    for kind, (pb, pc, nb, nc, (lo, hi)) in GOODS.items():
        if random.random() >= (pb if biz else pc):
            continue
        n = random.randint(1, 2) if kind == "vehicle" and biz else 1
        for _ in range(n):
            name = random.choice(nb if biz else nc)
            if kind == "vehicle":
                lo2, hi2 = ((5000, 16000) if biz else (300, 1500) if name in ("Scooter", "Motorbike") else (1500, 9000))
            elif kind == "stock" and not biz:
                lo2, hi2 = 150, 900
            elif kind == "cash" and not biz:
                lo2, hi2 = 20, 600
            else:
                lo2, hi2 = lo, hi
            avg = random.uniform(lo2, hi2)
            avg = round(avg) if kind == "cash" else int(round(avg / 10.0) * 10)
            goods.append({"kind": kind, "name": name, "avg": avg, "sold": None})
    if len(goods) < 2:                       # there is always something
        goods.append({"kind": "tv" if not biz else "coffee", "name": "TV" if not biz else "Coffee machine",
                      "avg": random.choice((180, 250, 320, 400)), "sold": None})
    goods.sort(key=lambda x: -x["avg"])
    for n, x in enumerate(goods):
        x["n"] = n + 1
    return goods


def _seize(g, comp, inv, cu):
    k = inv["court"]
    co.ledger(g, comp, -SEIZE_FEE, "%s visit, seizure %s" % (BAILIFF, inv["id"]), pl="cost")
    k["goods"] = _find_goods(cu)
    k["back_to"] = "plan"
    k["status"] = "seizure"
    k["seized"] = g.s["day"]
    return k["goods"]


def goods_text(inv):
    k = inv["court"]
    from .util import table
    rows = [[x["n"], GOOD_LABEL[x["kind"]], x["name"], money(x["avg"]) if x["kind"] != "cash" else money(x["avg"]) + " (cash)",
             ("sold for %s" % money(x["sold"])) if x["sold"] is not None else "-"] for x in k["goods"]]
    return table(["#", "Kind", "Item", "Average price", "Sold"], rows)


def _sell(g, comp, inv, cu, items):
    k = inv["court"]
    out = []
    for x in items:
        owed = round(k["total"] - k["paid"], 2)
        if owed <= 0:
            break
        got = x["avg"] if x["kind"] == "cash" else round(x["avg"] * random.uniform(0.9, 1.1), 2)
        x["sold"] = got
        used = _pay(g, comp, inv, got, "Sold seized %s of %s (%s)" % (x["name"].lower(), cu["name"], inv["id"]))
        extra = round(got - used, 2)
        what = "collected" if x["kind"] == "cash" else "sold for"
        out.append("%s %s %s (average %s)%s." % (x["name"], what, money(got), money(x["avg"]),
                                                  "; %s more than they owed goes back to them" % money(extra) if extra > 0.004 else ""))
    left = [x for x in k["goods"] if x["sold"] is None]
    if k["status"] == "done":
        out.append("Everything is paid now. %s gets the remaining goods back. The case is closed." % cu["name"])
    elif not left:
        out.append(_end_seizure(g, comp, inv, cu))
    else:
        out.append("Still owed: %s." % money(k["total"] - k["paid"]))
    return "\n".join(out)


def _end_seizure(g, comp, inv, cu):
    k = inv["court"]
    owed = round(k["total"] - k["paid"], 2)
    k.update(status="plan", missed=0, next_pay=g.s["day"] + 7)
    if not k.get("weekly"):
        k["weekly"] = max(20.0, k.get("cap", 50))
    return "The seizure is over; %s still owes %s and the payment plan of %s per week starts again on %s." % (
        cu["name"], money(owed), money(k["weekly"]), fmt_day(k["next_pay"]))


def _bailiff(g, comp, inv, cu):
    k = inv["court"]
    rest = round(k["total"] - k["paid"], 2)
    if random.random() < 0.7:
        fee = round(rest * BAILIFF_SHARE, 2)
        _pay(g, comp, inv, rest, "%s seized %s for %s" % (BAILIFF, money(rest), inv["id"]))
        co.ledger(g, comp, -fee, "%s fee %s" % (BAILIFF, inv["id"]), pl="cost")
        k["status"] = "done"
        inv["status"] = "paid"
        _event(g, comp, inv, "BAILIFF", "yellow", "%s missed two payments, so the bailiff seized %s. Their fee is %s." % (cu["name"], money(rest), money(fee)), sender=BAILIFF)
    else:
        k["status"] = "done"
        k["written_off"] = rest
        inv["status"] = "written off"
        co.book(g, comp, "cost", rest)
        _event(g, comp, inv, "WRITTEN OFF", "red", "%s missed two payments and the bailiff found nothing to seize. The remaining %s is written off." % (cu["name"], money(rest)), sender=BAILIFF)


def status_text(g, inv):
    k = inv["court"]
    if k["status"] == "filed":
        return "At court since %s, hearing %s. Claim %s, total with fee and interest %s." % (fmt_day(k["filed"]), fmt_day(k["hearing"]), money(k["claim"]), money(k["total"]))
    if k["status"] == "judgment":
        return "Judgment: the customer has to pay %s. They offer %s per week ('court %s ask <amount>', 'court %s accept'%s)." % (
            money(k["total"]), money(k["offer"]), inv["id"], inv["id"], ", 'court %s judge'" % inv["id"] if k["rounds"] >= 1 else "")
    if k["status"] == "plan":
        return "Payment plan: %s per week, %s of %s paid, next payment %s.%s" % (money(k["weekly"]), money(k["paid"]), money(k["total"]), fmt_day(k["next_pay"]),
                                                                              (" They missed a payment: you can have their goods seized ('court %s seize')." % inv["id"]) if k.get("missed") else "")
    if k["status"] == "default":
        return "The customer stopped paying; %s still owed. Choose: 'court %s seize' (sell their goods yourself) or 'court %s bailiff'." % (
            money(k["total"] - k["paid"]), inv["id"], inv["id"])
    if k["status"] == "seizure":
        return "Seized goods - %s still owed. Sell with 'court %s sell <#|all>', stop with 'court %s stop'.\n%s" % (
            money(k["total"] - k["paid"]), inv["id"], inv["id"], goods_text(inv))
    return "Closed: %s of %s paid." % (money(k["paid"]), money(k["total"]))


@cmd("Finance", "court <INV> | court <INV> ask <per week> | accept | judge | seize | sell <#|all> | stop | bailiff", aliases=("sue",))
def cmd_court(g, pid, comp, args, rest):
    """Take an unpaid invoice to court (more than 25 days overdue) and agree how much the customer pays per week."""
    need(args, "Usage: court <invoice>  |  court <invoice> ask <amount per week>  |  court <invoice> accept  |  court <invoice> judge")
    inv = find(comp["invoices"], args[0], "invoice")
    k = inv.get("court")
    sub = args[1].lower() if len(args) > 1 else ""
    day = g.s["day"]
    cu = comp["customers"].get(inv["customer"], {"name": "the customer"})
    if not sub:
        if k:
            return status_text(g, inv)
        reasons = why_not(g, inv)
        need(not reasons, "You cannot go to court yet: %s." % "; ".join(reasons))
        claim = outstanding(inv)
        fee = court_fee(claim)
        interest = round(claim * INTEREST_YEAR * max(0, day - inv["due"]) / 365.0, 2)
        stubborn = inv.get("ignores", 0) >= 99 or inv["status"] != "sent"
        inv["court"] = k = {"status": "filed", "filed": day, "hearing": add_workdays(day, random.randint(10, 16)),
                            "claim": claim, "fee": fee, "interest": interest, "total": round(claim + fee + interest, 2),
                            "paid": 0.0, "prev_status": inv["status"],
                            "settles": not stubborn and random.random() < 0.3,
                            "miss_chance": 0.12 if stubborn else 0.05}
        k["settle_day"] = add_workdays(day, random.randint(2, 6))
        inv["status"] = "court"
        co.ledger(g, comp, -fee, "%s court fee %s" % (COURT, inv["id"]), pl="cost")
        if cu.get("email"):
            cu["satisfaction"] = max(0, (cu.get("satisfaction") or 60) - 40)
            cu["bad_payer"] = True
            co.sent(g, comp, cu["email"], "Summons: invoice %s" % inv["id"],
                    "You have not paid %s for invoice %s (due %s). We have taken the claim to the %s. The hearing is on %s." % (
                        money(claim), inv["id"], fmt_day(inv["due"]), COURT, fmt_day(k["hearing"])))
        return "%s taken to court: claim %s + court fee %s + interest %s = %s. The hearing is on %s; you will get the judgment by mail." % (
            inv["id"], money(claim), money(fee), money(interest), money(k["total"]), fmt_day(k["hearing"]))
    need(k, "%s is not at court. Start with 'court %s'." % (inv["id"], inv["id"]))
    if sub in ("ask", "propose", "offer"):
        need(k["status"] == "judgment", "There is nothing to discuss: %s" % status_text(g, inv))
        need(len(args) > 2, "Usage: court %s ask <amount per week>" % inv["id"])
        ask = to_amount(args[2])
        need(ask and ask > 0, "Give an amount per week, e.g. court %s ask 150" % inv["id"])
        if ask <= k["offer"]:
            _start_plan(g, comp, inv, k["offer"], "Agreed:")
            return "That is no more than they offered: agreed at %s per week." % money(k["offer"])
        if ask <= k["cap"]:
            _start_plan(g, comp, inv, ask, "Agreed:")
            return "%s agrees to pay %s per week." % (cu["name"], money(ask))
        k["rounds"] += 1
        if k["rounds"] >= MAX_ROUNDS:
            k["offer"] = k["cap"] if random.random() < 0.5 else max(k["offer"], k["cap"] - 5)
            return ("%s cannot pay %s per week. Their last offer is %s per week. Accept it ('court %s accept') or let the judge decide "
                    "('court %s judge', fee %s)." % (cu["name"], money(ask), money(k["offer"]), inv["id"], inv["id"], money(JUDGE_FEE)))
        k["offer"] = max(k["offer"] + 5, int(round((k["offer"] + (k["cap"] - k["offer"]) * random.uniform(0.4, 0.7)) / 5.0) * 5))
        k["offer"] = min(k["offer"], k["cap"])
        return "%s says %s per week is too much. They offer %s per week now. (%d of %d rounds)" % (
            cu["name"], money(ask), money(k["offer"]), k["rounds"], MAX_ROUNDS)
    if sub == "accept":
        need(k["status"] == "judgment", status_text(g, inv))
        _start_plan(g, comp, inv, k["offer"], "Agreed:")
        return "Agreed: %s pays %s per week." % (cu["name"], money(k["offer"]))
    if sub == "judge":
        need(k["status"] == "judgment", status_text(g, inv))
        weekly = max(k["offer"], int(round(k["cap"] * random.uniform(0.8, 0.95) / 5.0) * 5))
        co.ledger(g, comp, -JUDGE_FEE, "%s ruling payment plan %s" % (COURT, inv["id"]), pl="cost")
        _start_plan(g, comp, inv, weekly, "The judge decided:")
        return "The judge set the payment plan at %s per week (fee %s)." % (money(weekly), money(JUDGE_FEE))
    if sub in ("seize", "goods", "attach"):
        if k["status"] == "seizure":
            return status_text(g, inv)
        need(k["status"] == "default" or (k["status"] == "plan" and k.get("missed")),
             "You can only have goods seized when the customer does not keep to the payment plan. %s" % status_text(g, inv))
        goods = _seize(g, comp, inv, cu)
        _event(g, comp, inv, "SEIZURE", "yellow", "The bailiff listed %d item(s) at %s. Sell them yourself to get your money back." % (len(goods), cu["name"]), sender=BAILIFF)
        return ("The bailiff (visit %s) seized these goods of %s. You see the average price; a sale brings 10%% less to 10%% more. %s still owed.\n%s\n"
                "Sell: court %s sell <#> (or several: 1,3 / all). Stop: court %s stop.") % (
            money(SEIZE_FEE), cu["name"], money(k["total"] - k["paid"]), goods_text(inv), inv["id"], inv["id"])
    if sub == "sell":
        need(k["status"] == "seizure", "Nothing is seized. %s" % status_text(g, inv))
        need(len(args) > 2, "Usage: court %s sell <#|all>" % inv["id"])
        left = [x for x in k["goods"] if x["sold"] is None]
        need(left, "Everything is sold already.")
        if args[2].lower() == "all":
            pick = left
        else:
            nums = [int(n) for n in args[2].replace(";", ",").split(",") if n.strip().isdigit()]
            pick = [x for x in left if x["n"] in nums]
            need(pick, "No unsold item with that number. %s" % ", ".join("%d %s" % (x["n"], x["name"]) for x in left))
        return _sell(g, comp, inv, cu, pick)
    if sub in ("stop", "release"):
        need(k["status"] == "seizure", "Nothing is seized.")
        return "The unsold goods go back to %s. %s" % (cu["name"], _end_seizure(g, comp, inv, cu))
    if sub == "bailiff":
        need(k["status"] in ("default", "seizure"), "The bailiff only acts when the customer stopped paying.")
        _bailiff(g, comp, inv, cu)
        return status_text(g, inv)
    need(False, "Unknown: use ask <amount>, accept, judge, seize, sell, stop or bailiff")


@cmd("Finance", "courtcases", aliases=("cases",))
def cmd_courtcases(g, pid, comp, args, rest):
    """Your court cases about unpaid invoices."""
    from .util import table, header
    rows = []
    for inv in comp["invoices"].values():
        k = inv.get("court")
        if k:
            rows.append([inv["id"], comp["customers"].get(inv["customer"], {"name": "?"})["name"][:22], money(k["total"]), money(k["paid"]),
                         money(k["weekly"]) + "/wk" if k.get("weekly") else "-", k["status"]])
    return "\n".join([header("Court cases"), table(["Invoice", "Customer", "Total", "Paid", "Plan", "Status"], rows) if rows else "No court cases."])
