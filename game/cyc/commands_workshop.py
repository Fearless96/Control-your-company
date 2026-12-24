"""Your own workshop: design a system of your own, build it from parts and sell
it wholesale (retail) to other companies.

* design <category> [basic|standard|premium] [name]: development costs money
  and takes a few weeks.
* build <D> <qty>: you buy the parts now; your workshop needs a few days per
  batch, depending on how much work a unit is.
* retail <D> <price>: offer it to other installation companies and shops at a
  price per unit. The cheaper and better it is compared with the brands they
  normally buy, and the better your reputation, the more they order. Each
  order is shipped from your stock and invoiced to the buyer."""
import math
import random

from . import data, b2b
from . import company as co
from .engine import cmd, need, find, to_amount
from .util import c, money, fmt_day, add_workdays, table, header, business_name, is_workday

# quality: share of the market price the parts cost, how much buyers like it, development cost factor
QUALITY = {"basic": (0.42, 0.85, 0.8), "standard": (0.52, 1.0, 1.0), "premium": (0.66, 1.2, 1.4)}
RETAILERS = ["Installer Supplies", "Tech Wholesale", "DIY Megastore", "Build & Fix", "Pro Installer Depot", "Home Tech Shop"]


def state(comp):
    return comp.setdefault("workshop", {"designs": {}, "sales": []})


def market_price(g, cat):
    """What installers normally pay for a system of this category."""
    from . import world
    prices = [world.product_price(g, m) for m in g.s["world"]["products"].values() if m["category"] == cat and m["status"] != "discontinued"]
    return round(sum(prices) / len(prices)) if prices else data.CATEGORIES[cat]["cost"]


def can_design(comp):
    """Categories you may build: systems of the fields you hold a license for."""
    return sorted(cat for cat, f in data.CATEGORY_FIELD.items() if f in comp["fields"] and cat in data.CATEGORIES)


def dev_cost(g, cat, quality):
    return int(max(1500, market_price(g, cat) * 6 * QUALITY[quality][2]) / 10) * 10


def unit_hours(g, cat):
    return round(min(12, max(1, market_price(g, cat) / 450.0)), 1)


def _technicians(comp):
    return [e for e in comp["employees"].values() if e["status"] == "active" and e["role"] in ("technician", "apprentice")]


def daily(g, comp, day):
    ws = state(comp)
    for d in ws["designs"].values():
        if d["status"] == "developing" and day >= d["ready"]:
            d["status"] = "ready"
            g.company_event(comp, c("DESIGN READY", "green") + " %s (%s) is developed. Build it with 'build %s <qty>', sell it with 'retail %s <price>'." % (
                d["name"], d["id"], d["id"], d["id"]))
        for b in list(d["batches"]):
            if day >= b["done"]:
                d["batches"].remove(b)
                d["stock"] += b["qty"]
                g.company_event(comp, c("BUILT", "green") + " %d x %s are ready in your workshop (%d in stock)." % (b["qty"], d["name"], d["stock"]))
    if is_workday(day):
        for d in ws["designs"].values():
            if d["status"] == "ready" and d.get("price") and d["stock"] > 0:
                _maybe_order(g, comp, d)


def demand_chance(g, comp, d):
    ratio = d["price"] / (d["market"] * QUALITY[d["quality"]][1])
    rep = 0.6 + comp["reputation"] / 125.0
    return max(0.0, min(0.85, 0.45 * (1.6 - ratio) * rep)), ratio


def _maybe_order(g, comp, d):
    chance, ratio = demand_chance(g, comp, d)
    if random.random() >= chance:
        return
    big = random.random() < 0.3
    qty = random.randint(1, max(1, int((8 if big else 3) * max(0.3, 1.7 - ratio))))
    qty = min(qty, d["stock"])
    if random.random() < 0.5 and b2b.contractors(g):
        sub = random.choice(list(b2b.contractors(g).values()))
        name, city = sub["name"], sub["city"]
    else:
        name, city = "%s %s" % (business_name().split()[0], random.choice(RETAILERS)), random.choice(list(data.CITIES))
    cu = next((x for x in comp["customers"].values() if x["name"] == name), None) or \
        co.add_customer(g, comp, name, "business", city, notes="Buys your own systems wholesale")
    d["stock"] -= qty
    net = round(d["price"] * qty, 2)
    d["sold"] += qty
    d["revenue"] = round(d["revenue"] + net, 2)
    inv = co.create_invoice(g, comp, cu["id"], net, "%d x %s" % (qty, d["name"]))
    ws = state(comp)
    ws["sales"].append({"day": g.s["day"], "design": d["id"], "name": d["name"], "qty": qty, "price": d["price"], "buyer": name, "invoice": inv["id"]})
    del ws["sales"][:-100]
    co.mail(g, comp, name, "Order: %d x %s" % (qty, d["name"]), "Please send us %d x %s at %s each. (Shipped from your stock and invoiced as %s.)" % (
        qty, d["name"], money(d["price"]), inv["id"]))
    g.company_event(comp, c("WHOLESALE ORDER", "green") + " %s bought %d x %s for %s (%s). %d left in stock." % (
        name, qty, d["name"], money(net), inv["id"], d["stock"]))


def overview(g, comp):
    ws = state(comp)
    rows = []
    for d in ws["designs"].values():
        chance = demand_chance(g, comp, d)[0] if d.get("price") else 0
        rows.append(dict(d, _market=market_price(g, d["category"]), _chance=round(chance, 2),
                         _building=sum(b["qty"] for b in d["batches"])))
    return rows


@cmd("Workshop", "workshop", aliases=("designs",))
def cmd_workshop(g, pid, comp, args, rest):
    """Your own systems: designs, stock in the workshop and wholesale sales."""
    ws = state(comp)
    out = [header("Workshop - your own systems")]
    if ws["designs"]:
        out.append(table(["Id", "System", "Quality", "Status", "Parts/unit", "Stock", "Building", "Retail price", "Market price", "Sold"],
                         [[d["id"], d["name"], d["quality"], d["status"] if d["status"] != "developing" else "ready %s" % fmt_day(d["ready"]),
                           money(d["parts"]), d["stock"], d["_building"] or "-", money(d["price"]) if d.get("price") else "not offered",
                           money(d["_market"]), d["sold"]] for d in overview(g, comp)]))
    else:
        out.append("No designs yet.")
    out.append("design <category> [basic|standard|premium] [name]  |  build <D> <qty>  |  retail <D> <price>|off\nYou can design: " +
               ", ".join("%s (%s)" % (k, money(dev_cost(g, k, "standard"))) for k in can_design(comp)[:12]) + (" ..." if len(can_design(comp)) > 12 else ""))
    return "\n".join(out)


@cmd("Workshop", "design <category> [basic|standard|premium] [name]")
def cmd_design(g, pid, comp, args, rest):
    """Develop a system of your own (costs money and takes a few weeks)."""
    need(args, "Usage: design <category> [basic|standard|premium] [name]. See 'workshop' for categories.")
    cat = args[0].lower()
    need(cat in data.CATEGORIES, "Unknown category (see 'workshop')")
    need(cat in can_design(comp), "You need the license for %s to build %s." % (
        data.FIELDS.get(data.CATEGORY_FIELD.get(cat), {}).get("name", "that field"), data.CATEGORIES[cat]["name"]))
    quality = args[1].lower() if len(args) > 1 and args[1].lower() in QUALITY else "standard"
    words = args[2:] if len(args) > 1 and args[1].lower() in QUALITY else args[1:]
    ws = state(comp)
    n = sum(1 for d in ws["designs"].values() if d["category"] == cat) + 1
    name = " ".join(words) or "%s %s-%d" % (comp["name"].split()[0], data.CAT_CODE.get(cat, cat[:2].upper()), n)
    cost = dev_cost(g, cat, quality)
    need(comp["cash"] >= cost, "Developing it costs %s; you do not have that much cash." % money(cost))
    mkt = market_price(g, cat)
    did = g.new_id("D")
    days = random.randint(8, 15) + (4 if quality == "premium" else 0)
    ws["designs"][did] = {"id": did, "category": cat, "name": name[:40], "quality": quality, "market": mkt,
                          "parts": round(mkt * QUALITY[quality][0], 2), "hours": unit_hours(g, cat), "status": "developing",
                          "started": g.s["day"], "ready": add_workdays(g.s["day"], days), "stock": 0, "batches": [],
                          "price": None, "sold": 0, "revenue": 0.0, "dev_cost": cost}
    co.ledger(g, comp, -cost, "Development of %s (%s)" % (name, did), pl="cost")
    d = ws["designs"][did]
    return ("Development of %s (%s %s) started for %s; ready on %s. Parts will cost about %s per unit (installers pay about %s for a "
            "comparable system), building one takes about %s hour(s).") % (
        d["name"], quality, data.CATEGORIES[cat]["name"], money(cost), fmt_day(d["ready"]), money(d["parts"]), money(mkt), d["hours"])


@cmd("Workshop", "build <D> <qty>", aliases=("produce",))
def cmd_build(g, pid, comp, args, rest):
    """Build units of your own design in the workshop. You pay the parts now."""
    need(len(args) >= 2, "Usage: build <D> <qty>")
    d = find(state(comp)["designs"], args[0], "design")
    need(d["status"] == "ready", "%s is still being developed (ready %s)" % (d["name"], fmt_day(d["ready"])))
    try:
        qty = int(args[1])
    except ValueError:
        qty = 0
    need(1 <= qty <= 200, "Build 1 to 200 units at a time")
    techs = _technicians(comp)
    need(techs, "You need a technician or apprentice to build systems")
    cost = round(d["parts"] * qty, 2)
    need(comp["cash"] >= cost, "The parts cost %s; not enough cash." % money(cost))
    days = max(1, int(math.ceil(qty * d["hours"] / (8.0 * min(3, len(techs))))))
    done = add_workdays(g.s["day"], days)
    d["batches"].append({"qty": qty, "done": done, "ordered": g.s["day"]})
    co.ledger(g, comp, -cost, "Parts for %d x %s" % (qty, d["name"]), pl="cost")
    return "Building %d x %s: parts %s, ready on %s (%d working day(s)). Cost price %s per unit." % (
        qty, d["name"], money(cost), fmt_day(done), days, money(d["parts"]))


@cmd("Workshop", "retail <D> <price>|off", aliases=("wholesale",))
def cmd_retail(g, pid, comp, args, rest):
    """Offer your own system to other companies at a price per unit (excl. VAT)."""
    need(len(args) >= 2, "Usage: retail <D> <price per unit>  |  retail <D> off")
    d = find(state(comp)["designs"], args[0], "design")
    if args[1].lower() in ("off", "stop", "0"):
        d["price"] = None
        return "%s is no longer offered to other companies." % d["name"]
    price = to_amount(args[1])
    need(price and price > 0, "Give a price per unit, e.g. retail %s %d" % (d["id"], d["market"]))
    d["price"] = round(price, 2)
    d["market"] = market_price(g, d["category"])
    chance, ratio = demand_chance(g, comp, d)
    margin = (price - d["parts"]) / price * 100
    mood = "very interested" if chance > 0.4 else "interested" if chance > 0.2 else "hardly interested" if chance > 0 else "not interested at that price"
    return "%s is offered at %s per unit (comparable brands %s, your parts %s, margin %.0f%%). Buyers are %s.%s" % (
        d["name"], money(price), money(d["market"]), money(d["parts"]), margin, mood,
        "" if d["stock"] or d["batches"] else " Build some first: 'build %s <qty>'." % d["id"])
