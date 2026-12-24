"""Valuation of a company you want to buy. A valuation firm looks at the
assets, debts, staff, customers and reputation and tells you what the company
is really worth, compared with the asking price. Businesses for sale can hide
debts and have worn vans or few loyal customers: you only find out through a
valuation, or after you bought them."""
import random

from . import data
from . import company as co
from .engine import cmd, need, find
from .util import c, money, fmt_day, add_workdays, table, header

FIRM = "Kaldor Valuation & Advisory"


def fee(value):
    return int(min(2500, max(450, 350 + value * 0.004)) / 5) * 5


def hidden(g, biz):
    """Facts about a business for sale that the market list does not show."""
    h = biz.get("hidden")
    if h is None:
        h = biz["hidden"] = {
            "debts": 0 if random.random() < 0.55 else int(random.uniform(2000, 30000) / 100) * 100,
            "customers": random.randint(2, 16),
            "condition": {vid: random.choice(["good", "good", "fair", "worn"]) for vid in biz.get("vehicles", {})},
            "order_book": int(random.uniform(0, 40000) / 100) * 100,
        }
    return h


COND = {"good": 0.65, "fair": 0.5, "worn": 0.3}


def assess_business(g, biz):
    h = hidden(g, biz)
    items = []
    items.append(("Cash in the company", biz["cash"]))
    veh = sum(data.VEHICLES[v["type"]]["price"] * COND[h["condition"].get(vid, "fair")] for vid, v in biz["vehicles"].items())
    items.append(("Vehicles (%s)" % ", ".join("%s %s" % (data.VEHICLES[v["type"]]["name"], h["condition"].get(vid, "fair"))
                                            for vid, v in biz["vehicles"].items()), veh))
    items.append(("Tools and equipment", sum(data.TOOLS[t]["price"] * q * 0.5 for t, q in biz["tools"].items())))
    items.append(("Staff (%s)" % ", ".join("%s skill %d" % (e["role"], e["skill"]) for e in biz["employees"].values()),
                  sum(3000 + 2000 * e["skill"] for e in biz["employees"].values())))
    items.append(("Licenses (%s)" % ", ".join(data.FIELDS[f]["name"] for f in biz["fields"]), sum(data.FIELDS[f]["license"] for f in biz["fields"])))
    items.append(("Reputation %d (goodwill)" % biz["reputation"], biz["reputation"] * 900))
    items.append(("%d loyal customers" % h["customers"], h["customers"] * 1500))
    items.append(("Order book %s" % money(h["order_book"]), h["order_book"] * 0.15))
    if h["debts"]:
        items.append(("Unpaid bills to suppliers (not in the advert!)", -h["debts"]))
    return items, biz["asking"]


def assess_company(g, comp):
    items = [("Cash", comp["cash"]), ("Loans", -comp["loan"])]
    items.append(("Receivables", sum(i["amount"] for i in comp["invoices"].values() if i["status"] != "paid")
                  + sum(d["amount"] for d in comp["deposits"].values())))
    from . import taxes
    items.append(("Unpaid bills and taxes", -sum(b["amount"] for b in comp["bills"].values() if b["status"] == "unpaid") - taxes.liabilities(comp)))
    items.append(("Maintenance contracts", sum(mc["fee"] * 12 for mc in comp["contracts"].values() if mc["status"] == "active")))
    items.append(("Vehicles", sum(data.VEHICLES[v["type"]]["price"] * 0.65 for v in comp["vehicles"].values()
                                  if v["status"] == "active" and not v.get("rental_until"))))
    items.append(("Tools", sum(data.TOOLS[t]["price"] * q * 0.5 for t, q in comp["tools"].items())))
    items.append(("Stock", sum(g.s["world"]["products"][m]["cost"] * q * 0.8 for m, q in comp["inventory"].items() if m in g.s["world"]["products"])))
    items.append(("Staff (%d)" % sum(1 for e in comp["employees"].values() if not e.get("temp")),
                  sum(3000 + 2000 * e["skill"] + 500 * len(e["certs"]) for e in comp["employees"].values() if e["status"] == "active" and not e.get("temp"))))
    items.append(("Reputation %d (goodwill)" % comp["reputation"], comp["reputation"] * 900))
    items.append(("Licenses", sum(data.FIELDS[f]["license"] for f in comp["fields"])))
    items.append(("Open work", sum(w["price"] * 0.15 for w in comp["workorders"].values() if w["status"] in ("planning", "scheduled", "in_progress"))))
    return items, None


def _target(g, key):
    key = key.upper()
    if key in g.s["world"]["market"]:
        return "biz", g.s["world"]["market"][key]
    return "company", find(g.s["companies"], key, "business or company")


def report_text(v):
    r = v["report"]
    lines = [header("Valuation %s: %s" % (v["id"], v["name"])), "By %s, %s." % (FIRM, fmt_day(v["ready"]))]
    lines.append(table(["Item", "Value"], [[k, money(x)] for k, x in r["items"]]))
    lines.append("Fair value: %s (range %s - %s)." % (money(r["fair"]), money(r["low"]), money(r["high"])))
    lines.append(r["advice"])
    return "\n".join(lines)


def _make_report(g, comp, v):
    kind, target = ("biz", g.s["world"]["market"].get(v["target"])) if v["kind"] == "biz" else ("company", g.s["companies"].get(v["target"]))
    if not target:
        v["status"] = "void"
        co.mail(g, comp, FIRM, "Valuation %s cancelled" % v["id"], "%s is no longer for sale or no longer exists. We do not charge the remaining work." % v["name"])
        return
    items, asking = assess_business(g, target) if kind == "biz" else assess_company(g, target)
    fair = max(0, round(sum(x for _, x in items) / 100) * 100)
    spread = 0.06 if kind == "biz" else 0.1          # the books of another player are not fully open
    low, high = round(fair * (1 - spread) / 100) * 100, round(fair * (1 + spread) / 100) * 100
    if asking:
        diff = (asking - fair) / float(fair or 1) * 100
        advice = ("The asking price of %s is %.0f%% %s the fair value. " % (money(asking), abs(diff), "above" if diff > 0 else "below") +
                  ("A reasonable offer is between %s and %s." % (money(low), money(fair)) if diff > 5 else "That is a good price; do not wait too long."))
        h = hidden(g, target)
        if h["debts"]:
            advice += " Watch out: the company has %s in unpaid bills that you take over when you buy it." % money(h["debts"])
    else:
        advice = "This is an estimate from outside; make an offer to see the full books ('inspect')."
    v["report"] = {"items": [[k, round(x, 2)] for k, x in items], "fair": fair, "low": low, "high": high, "asking": asking, "advice": advice}
    v["status"] = "ready"
    co.mail(g, comp, FIRM, "Valuation report %s: %s" % (v["id"], v["name"]), report_text(v).replace("\x01", "").replace("\x02", "").replace("\x03", ""), ref=v["id"])
    g.company_event(comp, c("VALUATION", "cyan") + " The valuation of %s is ready: fair value %s%s. ('valuation %s')" % (
        v["name"], money(fair), " (asking %s)" % money(asking) if asking else "", v["id"]))


def daily(g, comp, day):
    for v in comp.get("valuations", {}).values():
        if v["status"] == "pending" and day >= v["ready"]:
            _make_report(g, comp, v)


@cmd("Group & acquisitions", "valuation <BIZ|C|VAL>", aliases=("valuate", "appraise"))
def cmd_valuation(g, pid, comp, args, rest):
    """Have a company you want to buy valued (fee), or read a valuation report."""
    vals = comp.setdefault("valuations", {})
    if not args:
        rows = [[v["id"], v["name"], fmt_day(v["ordered"]), v["status"] if v["status"] != "pending" else "ready %s" % fmt_day(v["ready"]),
                 money(v["report"]["fair"]) if v.get("report") else "-", money(v["report"]["asking"]) if v.get("report") and v["report"]["asking"] else "-"]
                for v in vals.values()]
        return (table(["Id", "Company", "Ordered", "Status", "Fair value", "Asking"], rows) if rows else "No valuations yet.") + \
            "\nvaluation <business or company id> to order one from %s." % FIRM
    if args[0].upper() in vals:
        v = vals[args[0].upper()]
        need(v["status"] == "ready", "The report on %s is expected on %s." % (v["name"], fmt_day(v["ready"])) if v["status"] == "pending" else "This valuation was cancelled.")
        return report_text(v)
    kind, target = _target(g, args[0])
    if kind == "company" and target["owner"] == pid:
        return "That is your own company. Its estimated value is %s." % money(co.valuation(g, target))
    need(not any(v["target"] == target["id"] and v["status"] == "pending" for v in vals.values()), "A valuation of %s is already under way." % target["name"])
    est = target["asking"] if kind == "biz" else co.valuation(g, target)
    cost = fee(est)
    need(comp["cash"] >= cost, "The valuation costs %s; not enough cash." % money(cost))
    vid = g.new_id("VAL")
    vals[vid] = {"id": vid, "kind": kind, "target": target["id"], "name": target["name"], "ordered": g.s["day"],
                 "ready": add_workdays(g.s["day"], random.randint(2, 4)), "fee": cost, "status": "pending"}
    co.ledger(g, comp, -cost, "%s valuation of %s" % (FIRM, target["name"]), pl="cost")
    return "%s will value %s for %s. You get the report by mail on %s." % (FIRM, target["name"], money(cost), fmt_day(vals[vid]["ready"]))
