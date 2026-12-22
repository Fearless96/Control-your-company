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
        if r["status"] == "discontinued":
            out.append("%s is discontinued and cannot be ordered any more." % r["name"])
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
    """Automatic reordering, when switched on."""
    state(comp)
    if comp["stock_auto"]:
        for msg in reorder(g, comp):
            g.company_event(comp, c("STOCK", "cyan") + " " + msg)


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
                need(m["status"] != "discontinued", "That product is discontinued")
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
