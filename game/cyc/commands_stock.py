"""The stock room (products in stock, minimum levels, reordering) and pairing
apprentices with a technician so they are planned together."""
from . import data, world
from .engine import cmd, need, find, kv_args, GameError, credit_hold, _make_po, _supplier_arg
from .util import c, money, fmt_day, table, header


# ======================================================================= stock
def state(comp):
    comp.setdefault("stock_min", {})
    comp.setdefault("stock_auto", False)
    return comp


def reserved(comp):
    """Systems that open work orders still need and have not ordered yet."""
    out = {}
    for w in comp["workorders"].values():
        if w["status"] in ("planning", "scheduled", "in_progress") and w.get("model") and not w["po"] \
                and not w["materials_ready"] and data.JOBS[w["job"]]["system"]:
            out[w["model"]] = out.get(w["model"], 0) + w["qty"]
    return out


def on_order(comp):
    """Products ordered for stock that have not arrived yet."""
    out = {}
    for p in comp["pos"].values():
        if p["kind"] == "product" and p["status"] == "ordered" and p["item"] and not p["wo"]:
            out[p["item"]] = out.get(p["item"], 0) + p["qty"]
    return out


def overview(g, comp):
    """One row per product that is in stock, on order, reserved or has a minimum level."""
    state(comp)
    res, ordd = reserved(comp), on_order(comp)
    ids = set(k for k, q in comp["inventory"].items() if q) | set(res) | set(ordd) | set(k for k, q in comp["stock_min"].items() if q)
    rows = []
    for mid in ids:
        m = g.s["world"]["products"].get(mid)
        if not m:
            continue
        have, need_, coming, mn = comp["inventory"].get(mid, 0), res.get(mid, 0), ordd.get(mid, 0), comp["stock_min"].get(mid, 0)
        short = max(0, mn + need_ - have - coming)
        price = world.product_price(g, m)
        rows.append({"id": mid, "name": m["name"], "category": m["category"], "stock": have, "reserved": need_,
                     "on_order": coming, "min": mn, "short": short, "price": round(price, 2), "value": round(price * have, 2),
                     "lead": m["lead"], "status": m["status"], "eol": m.get("discontinue_day")})
    rows.sort(key=lambda r: (r["category"], r["name"]))
    return rows


def reorder(g, comp, sup=None, only=None):
    """Order the shortfall of every product below its level. Returns the messages."""
    out = []
    for r in overview(g, comp):
        if r["short"] <= 0 or (only and r["id"] != only):
            continue
        m = g.s["world"]["products"][r["id"]]
        if r["status"] == "discontinued":
            from . import supply
            if not supply.can_order(g, m, r["short"]):
                if not only and supply.left(g, m) == 0:
                    continue                    # nothing left anywhere: nothing to report every day
                out.append(supply.no_stock_msg(g, m))
                continue
        if credit_hold(g, comp):
            out.append("The wholesaler refuses to deliver: credit hold.")
            break
        qty = min(50, r["short"])
        m = g.s["world"]["products"][r["id"]]
        try:
            po = _make_po(g, comp, "product", m["id"], qty, world.product_price(g, m) * qty, m["lead"], m["name"], bill=True, sup=sup)
        except GameError as ex:
            out.append(str(ex))
            continue
        out.append("Ordered %s x%d for stock (%s, %s), expected %s." % (m["name"], qty, po["id"], money(po["cost"]), fmt_day(po["promised"])))
    return out


def daily(g, comp, day):
    """Automatic reordering, when switched on; companies looking for discontinued products you still have."""
    state(comp)
    if comp["stock_auto"]:
        for msg in reorder(g, comp):
            g.company_event(comp, c("STOCK", "cyan") + " " + msg)
    wanted_daily(g, comp, day)


@cmd("Purchasing", "stock [min <product> <n> | order [<product> [qty]] [supplier=..] | auto on|off]", aliases=("stockroom", "warehouse"))
def cmd_stock(g, pid, comp, args, rest):
    """Your stock room: what is in stock, reserved for work orders and on order, with minimum levels."""
    state(comp)
    kv, args = kv_args(args)
    sub = args[0].lower() if args else ""
    if sub == "min":
        need(len(args) >= 3, "Usage: stock min <product> <n>   (0 removes the minimum)")
        m = find(g.s["world"]["products"], args[1], "product")
        n = int(args[2])
        need(0 <= n <= 200, "Minimum 0-200")
        if n:
            comp["stock_min"][m["id"]] = n
        else:
            comp["stock_min"].pop(m["id"], None)
        return "Minimum stock for %s: %s." % (m["name"], n or "none")
    if sub == "auto":
        need(len(args) >= 2 and args[1].lower() in ("on", "off"), "Usage: stock auto on|off")
        comp["stock_auto"] = args[1].lower() == "on"
        return "Automatic reordering is %s." % ("on: every day the shortfall is ordered from the standard wholesaler" if comp["stock_auto"] else "off")
    if sub == "order":
        sup = _supplier_arg(kv, "products")
        if len(args) >= 2:
            m = find(g.s["world"]["products"], args[1], "product")
            if len(args) >= 3:
                qty = int(args[2])
                need(1 <= qty <= 50, "Quantity 1-50")
                from . import supply
                need(supply.can_order(g, m, qty), supply.no_stock_msg(g, m))
                need(not credit_hold(g, comp), "Wholesaler refuses: credit hold")
                po = _make_po(g, comp, "product", m["id"], qty, world.product_price(g, m) * qty, m["lead"], m["name"], bill=True, sup=sup)
                return "Ordered %s x%d for stock from %s (%s), %s excl. VAT, expected %s." % (
                    m["name"], qty, po["supplier"], po["id"], money(po["cost"]), fmt_day(po["promised"]))
            msgs = reorder(g, comp, sup, only=m["id"])
            return "\n".join(msgs) or "%s is not below its level. Give a quantity: stock order %s <qty>" % (m["name"], m["id"])
        msgs = reorder(g, comp, sup)
        return "\n".join(msgs) or "Nothing is below its minimum level."
    rows = overview(g, comp)
    out = [header("Stock room")]
    if rows:
        tbl = []
        for r in rows:
            st = "ok"
            if r["status"] == "discontinued":
                st = c("discontinued", "red")
            elif r["status"] != "active":
                st = c("EOL %s" % fmt_day(r["eol"])[4:], "yellow")
            if r["short"]:
                st = c("order %d" % r["short"], "yellow")
            tbl.append([r["id"], r["name"][:32], r["stock"], r["reserved"], r["on_order"], r["min"] or "-", money(r["value"]), st])
        out.append(table(["Id", "Product", "In stock", "Reserved", "On order", "Minimum", "Value", "Status"], tbl))
        out.append("Stock value: %s" % money(sum(r["value"] for r in rows)))
    else:
        out.append("Your stock room is empty.")
    out.append("Automatic reordering: %s" % ("on" if comp["stock_auto"] else "off"))
    out.append(c("stock min <product> <n>  |  stock order [<product> [qty]] [supplier=..]  |  stock auto on|off\n"
                 "'Reserved' is what open work orders still need. Ordering materials for a work order takes systems from stock first.", "dim"))
    return "\n".join(out)


# ======================================================================= apprentices
# ======================================================================= selling stock
BUYERS = ["Kaldor Surplus Trading", "Second Life Tech", "RepairParts Kaldoria", "Discount Installer Supplies", "Tech Outlet Kaldor"]


def stock_offer(g, comp, mid):
    """What a stock buyer pays per unit today (less for end-of-life and discontinued products)."""
    m = g.s["world"]["products"][mid]
    offers = comp.setdefault("stock_offers", {})
    o = offers.get(mid)
    if o and o["day"] == g.s["day"]:
        return o
    import random
    lo, hi = {"active": (0.6, 0.8), "eol": (0.45, 0.65), "discontinued": (0.2, 0.45)}.get(m["status"], (0.5, 0.7))
    base = world.product_price(g, m)
    o = offers[mid] = {"day": g.s["day"], "unit": round(base * random.uniform(lo, hi), 2), "buyer": random.choice(BUYERS),
                       "base": base, "status": m["status"]}
    return o


# companies that need a product that is no longer made (to repair or extend an old installation)
WANTED_CHANCE = 0.12        # per discontinued product in stock, per working day
WANTED_DAYS = 5             # working days a request stays open
SEEKERS = ["Service & Repair", "Maintenance", "Installations", "Facility Services", "Technics"]


def wanted_daily(g, comp, day):
    import random
    from . import company as co
    from .util import add_workdays, business_name
    reqs = comp.setdefault("wanted", {})
    for w in reqs.values():
        if w["status"] == "open" and day > w["until"]:
            w["status"] = "expired"
    for mid, have in list(comp["inventory"].items()):
        m = g.s["world"]["products"].get(mid)
        if not m or m["status"] != "discontinued" or free_stock(comp, mid) <= 0:
            continue
        if any(w["product"] == mid and w["status"] == "open" for w in reqs.values()) or random.random() >= WANTED_CHANCE:
            continue
        qty = min(free_stock(comp, mid), random.choice([1, 1, 1, 2, 2, 3, 4]))
        # scarce parts: they pay close to, or even above, the last price it was sold for
        unit = round(m["cost"] * random.uniform(0.75, 1.3), 2)
        wid = g.new_id("WR")
        name = "%s %s" % (business_name().split()[0], random.choice(SEEKERS))
        reqs[wid] = {"id": wid, "product": mid, "name": m["name"], "qty": qty, "unit": unit, "buyer": name,
                     "city": random.choice(list(data.CITIES)), "asked": day, "until": add_workdays(day, WANTED_DAYS), "status": "open"}
        co.mail(g, comp, name, "Looking for %s" % m["name"],
                "We have to repair an installation with a %s, which is no longer made. We heard you may still have some. "
                "We would buy %d at %s each. (sellwanted %s)" % (m["name"], qty, money(unit), wid), ref=wid)
        g.company_event(comp, c("WANTED", "cyan") + " %s is looking for %d x %s (discontinued) and offers %s each. Sell with 'sellwanted %s' before %s." % (
            name, qty, m["name"], money(unit), wid, fmt_day(reqs[wid]["until"])))


@cmd("Purchasing", "wanted | sellwanted <WR> [qty]", aliases=("lookingfor",))
def cmd_wanted(g, pid, comp, args, rest):
    """Companies looking for discontinued products that you still have in stock."""
    reqs = [w for w in comp.setdefault("wanted", {}).values() if w["status"] == "open"]
    rows = [[w["id"], w["buyer"], w["name"], w["qty"], money(w["unit"]), comp["inventory"].get(w["product"], 0), fmt_day(w["until"])] for w in reqs]
    return (table(["Id", "Company", "Looking for", "Qty", "Per unit", "You have", "Until"], rows) if rows else
            "Nobody is looking for parts right now. When a product you have in stock is discontinued, companies that still need it will ask.") + \
        "\nsellwanted <id> [qty]"


@cmd("Purchasing", "sellwanted <WR> [qty]")
def cmd_sellwanted(g, pid, comp, args, rest):
    """Sell a discontinued product to a company that is looking for it."""
    need(args, "Usage: sellwanted <WR> [qty]")
    w = find(comp.setdefault("wanted", {}), args[0], "request")
    need(w["status"] == "open", "That request is %s" % w["status"])
    free = free_stock(comp, w["product"])
    need(free > 0, "You have no free %s in stock any more" % w["name"])
    qty = min(w["qty"], free)
    if len(args) > 1 and args[1].isdigit():
        qty = int(args[1])
    need(1 <= qty <= min(w["qty"], free), "They want %d and you can sell %d; sell 1 to %d" % (w["qty"], free, min(w["qty"], free)))
    from . import company as co
    total = round(w["unit"] * qty, 2)
    comp["inventory"][w["product"]] -= qty
    cu = next((x for x in comp["customers"].values() if x["name"] == w["buyer"]), None) or \
        co.add_customer(g, comp, w["buyer"], "business", w["city"], notes="Bought discontinued parts from you")
    inv = co.create_invoice(g, comp, cu["id"], total, "%d x %s (discontinued, from stock)" % (qty, w["name"]))
    w["qty"] -= qty
    w["sold"] = w.get("sold", 0) + qty
    if w["qty"] <= 0 or free - qty <= 0:
        w["status"] = "sold"
    return "Sold %d x %s to %s for %s + VAT (invoice %s). %d left in stock." % (
        qty, w["name"], w["buyer"], money(total), inv["id"], comp["inventory"][w["product"]])


def free_stock(comp, mid):
    return max(0, comp["inventory"].get(mid, 0) - reserved(comp).get(mid, 0))


@cmd("Purchasing", "sellstock <M> [qty] [accept]", aliases=("sell_stock", "dumpstock"))
def cmd_sellstock(g, pid, comp, args, rest):
    """Sell products from stock to a stock buyer (for example end-of-life systems). Without 'accept' you only see the offer."""
    need(args, "Usage: sellstock <product> [qty] [accept]")
    m = find(g.s["world"]["products"], args[0], "product")
    have = comp["inventory"].get(m["id"], 0)
    need(have > 0, "You have no %s in stock" % m["name"])
    free = free_stock(comp, m["id"])
    need(free > 0, "All %d are reserved for open work orders" % have)
    qty = free
    if len(args) > 1 and args[1].isdigit():
        qty = int(args[1])
    need(1 <= qty <= free, "You can sell 1 to %d (%d in stock, %d reserved for work orders)" % (free, have, have - free))
    o = stock_offer(g, comp, m["id"])
    total = round(o["unit"] * qty, 2)
    why = {"eol": "it is end of life", "discontinued": "it is discontinued"}.get(o["status"], "it is second hand stock")
    if not (len(args) > 1 and args[-1].lower() in ("accept", "yes", "sell")):
        seekers = [w for w in comp.get("wanted", {}).values() if w["product"] == m["id"] and w["status"] == "open"]
        return ("%s offers %s per unit for %s (new %s; less because %s): %d x = %s excl. VAT. "
                "Accept with: sellstock %s %d accept (the offer is valid today).%s" % (
                    o["buyer"], money(o["unit"]), m["name"], money(o["base"]), why, qty, money(total), m["id"], qty,
                    "".join(" %s is looking for %d and pays %s each: sellwanted %s." % (w["buyer"], w["qty"], money(w["unit"]), w["id"]) for w in seekers)))
    comp["inventory"][m["id"]] = have - qty
    from . import company as co
    taxes = co.taxes
    gross = taxes.vat_on_sale(comp, total)
    co.ledger(g, comp, gross, "Sold %d x %s from stock to %s" % (qty, m["name"], o["buyer"]))
    taxes.book(g, comp, "rev", total)
    if comp.get("stock_min", {}).get(m["id"]) and comp["inventory"][m["id"]] < comp["stock_min"][m["id"]] and m["status"] != "active":
        comp["stock_min"][m["id"]] = 0          # do not reorder what you are clearing out
    return "Sold %d x %s to %s for %s + VAT = %s. %d left in stock." % (qty, m["name"], o["buyer"], money(total), money(gross), comp["inventory"][m["id"]])


def mentees(comp, tech_id):
    return [e for e in comp["employees"].values() if e.get("mentor") == tech_id and e["role"] == "apprentice"
            and e["status"] in ("active", "pending")]


@cmd("Staff & training", "pair <apprentice> <technician>|none")
def cmd_pair(g, pid, comp, args, rest):
    """Let an apprentice work with a technician: when you plan the technician, the apprentice comes along."""
    need(len(args) >= 2, "Usage: pair <apprentice> <technician>   |   pair <apprentice> none")
    a = find(comp["employees"], args[0], "employee")
    need(a["role"] == "apprentice", "%s is not an apprentice" % a["name"])
    if args[1].lower() in ("none", "off", "-"):
        a.pop("mentor", None)
        return "%s no longer has a fixed technician." % a["name"]
    t = find(comp["employees"], args[1], "employee")
    need(t["role"] == "technician", "%s is not a technician" % t["name"])
    a["mentor"] = t["id"]
    added = []
    for w in comp["workorders"].values():
        if w["status"] in ("planning", "scheduled") and t["id"] in w["crew"] and a["id"] not in w["crew"]:
            w["crew"].append(a["id"])
            w["briefed"] = False
            added.append(w["id"])
    return "%s now works with %s. Apprentices learn twice as fast next to their own technician.%s" % (
        a["name"], t["name"], " Added to the crew of %s." % ", ".join(added) if added else "")


# ======================================================================= supplier stock
@cmd("Purchasing", "supply <M|WO> [qty]", aliases=("availability",))
def cmd_supply(g, pid, comp, args, rest):
    """Which suppliers have a product in stock, at what price and how fast they deliver."""
    from . import supply, contracts
    need(args, "Usage: supply <product|work order> [qty]")
    key = args[0].upper()
    as_json = args[-1].lower() == "json"            # for the game window
    if as_json:
        args = args[:-1]
    qty = int(args[1]) if len(args) > 1 and args[1].isdigit() else 1
    if key in comp["workorders"]:
        w = comp["workorders"][key]
        need(w["model"], "%s needs no system, only materials" % w["id"])
        key, qty = w["model"], (int(args[1]) if len(args) > 1 else w["qty"])
    m = find(g.s["world"]["products"], key, "product")
    rows = []
    for o in sorted(supply.options(g, m, qty), key=lambda o: (o["days"] is None, o["days"] or 0)):
        price = contracts.price(g, comp, o["supplier"], world.product_price(g, m)) * qty
        rows.append([o["supplier"], o["name"], "-" if o["stock"] is None else o["stock"],
                     money(price) if o["days"] is not None else "-",
                     ("%d working days" % o["days"]) if o["days"] is not None else c("cannot deliver", "dim"), o["how"]])
    best = supply.best(g, m, qty)
    if as_json:
        import json
        return json.dumps({"model": m["id"], "name": m["name"], "qty": qty, "best": best, "options": [
            dict(o, total=round(contracts.price(g, comp, o["supplier"], world.product_price(g, m)) * qty, 2)) for o in supply.options(g, m, qty)]})
    return "\n".join([header("Suppliers for %s x%d [%s]" % (m["name"], qty, m["id"])),
                      table(["Id", "Supplier", "In stock", "Price excl. VAT", "Delivery", "Note"], rows),
                      "Without supplier= the order goes to: %s" % (data.SUPPLIERS[best]["name"] if best else "nobody (not available)")])
