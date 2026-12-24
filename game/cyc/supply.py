"""Supplier stock and lead times. Every product supplier carries its own range
and keeps its own stock: on the shelf it delivers in a day or a few, otherwise
the product is ordered from the factory and the lead time depends on the
supplier. Specialist wholesalers carry almost everything in their fields and
deliver fast; stock goes down as installers (you, other players and the rest
of the market) buy, and is refilled after a while."""
import random

from . import data


def product_suppliers():
    return [k for k, s in data.SUPPLIERS.items() if s["sells"] == "products"]


def _spec(sup):
    return data.SUPPLY.get(sup, {"carry": 0.8, "depth": 1.0, "stock_days": 2})


def _target(m, sup):
    """Units a supplier likes to keep: more of cheap things, few of expensive ones."""
    cost = m.get("cost", 500)
    base = 40 if cost < 150 else 16 if cost < 600 else 8 if cost < 2500 else 3 if cost < 9000 else 1
    return max(1, int(round(base * _spec(sup)["depth"])))


def specialist(sup, m):
    f = data.SUPPLIERS[sup].get("fields")
    return bool(f) and data.CATEGORY_FIELD.get(m["category"]) in f


def entry(g, sup, m):
    """This supplier's stock record for a product, created on first use."""
    st = g.s["world"].setdefault("supply", {}).setdefault(sup, {})
    e = st.get(m["id"])
    if e is None:
        f = data.SUPPLIERS[sup].get("fields")
        if f and not specialist(sup, m):
            carry = False
        else:
            carry = random.random() < _spec(sup)["carry"]
        t = _target(m, sup)
        stock = random.randint(0, t) if carry else 0
        if m["status"] == "discontinued":
            # no longer made: what is left on the shelf runs out over about half a year
            gone = max(0, g.s["day"] - (m.get("discontinue_day") or 0))
            stock = int(stock * max(0.0, 1 - gone / 180.0))
            carry = carry and stock > 0
        e = {"carry": carry, "stock": stock, "target": t, "refill": None}
        st[m["id"]] = e
    return e


def factory_lead(sup, m):
    lead = m["lead"] * data.SUPPLIERS[sup]["lead"]
    if specialist(sup, m):
        lead *= 0.85
    return max(2, int(round(lead)))


def quote(g, sup, m, qty):
    """(working days, how) for qty units from this supplier, or (None, reason) when it does not sell it."""
    e = entry(g, sup, m)
    if not e["carry"]:
        return None, "not in their range"
    if m["status"] == "discontinued":
        if e["stock"] >= qty:
            return _spec(sup)["stock_days"], "last %d in stock" % e["stock"]
        return None, "discontinued, not in stock"
    if e["stock"] >= qty:
        return _spec(sup)["stock_days"], "%d in stock" % e["stock"]
    days = factory_lead(sup, m)
    if e["refill"] is not None:
        days = min(days, max(_spec(sup)["stock_days"], e["refill"] - g.s["day"] + _spec(sup)["stock_days"]))
    return days, ("%d in stock, rest on order" % e["stock"]) if e["stock"] else "out of stock"


def take(g, sup, m, qty):
    e = entry(g, sup, m)
    e["stock"] = max(0, e["stock"] - qty)
    _plan_refill(g, sup, m, e)


def _plan_refill(g, sup, m, e):
    if e["carry"] and e["refill"] is None and e["stock"] < max(1, e["target"] // 2) and m["status"] != "discontinued":
        e["refill"] = g.s["day"] + int(factory_lead(sup, m) * 1.4) + random.randint(0, 3)


def left(g, m):
    """Units of a discontinued product still on the shelves of the suppliers."""
    return sum(entry(g, sup, m)["stock"] for sup in product_suppliers() if entry(g, sup, m)["carry"])


def can_order(g, m, qty=1):
    """Active products can always be ordered; discontinued ones while a supplier still has qty on the shelf."""
    if m["status"] != "discontinued":
        return True
    return any(o["days"] is not None for o in options(g, m, qty))


def no_stock_msg(g, m):
    succ = None
    from . import world
    succ = world.successor(g, m)
    return "%s is discontinued and no supplier has it in stock any more.%s" % (
        m["name"], (" Successor: %s [%s]." % (succ["name"], succ["id"])) if succ else "")


def options(g, m, qty):
    """Every product supplier with price factor, lead time and stock for this product."""
    out = []
    for sup in product_suppliers():
        days, how = quote(g, sup, m, qty)
        e = entry(g, sup, m)
        out.append({"supplier": sup, "name": data.SUPPLIERS[sup]["name"], "days": days, "how": how,
                    "stock": e["stock"] if e["carry"] else None, "price": data.SUPPLIERS[sup]["price"]})
    return out


def best(g, m, qty, prefer=None):
    """The supplier to use when none was chosen: the standard wholesaler if it can deliver within
    two days of the fastest, otherwise the fastest one."""
    opts = [o for o in options(g, m, qty) if o["days"] is not None]
    if not opts:
        return None
    fastest = min(o["days"] for o in opts)
    prefer = prefer or data.DEFAULT_SUPPLIER["products"]
    for o in opts:
        if o["supplier"] == prefer and o["days"] <= fastest + 2:
            return o["supplier"]
    return min(opts, key=lambda o: (o["days"], o["price"]))["supplier"]


def best_days(g, m, qty):
    opts = [o["days"] for o in options(g, m, qty) if o["days"] is not None]
    return min(opts) if opts else m["lead"]


def daily(g, day):
    """Refill stock that was ordered, and let the rest of the market buy."""
    prods = g.s["world"]["products"]
    for sup, st in g.s["world"].get("supply", {}).items():
        if sup not in data.SUPPLIERS:
            continue
        for mid, e in st.items():
            m = prods.get(mid)
            if not m or not e["carry"]:
                continue
            if e["refill"] is not None and day >= e["refill"]:
                e["stock"] = max(e["stock"], e["target"])
                e["refill"] = None
            elif e["stock"] and random.random() < 0.08:
                e["stock"] = max(0, e["stock"] - random.randint(1, max(1, e["target"] // 4)))
            if m["status"] == "discontinued":
                e["refill"] = None
            else:
                _plan_refill(g, sup, m, e)
