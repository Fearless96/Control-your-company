"""Getting every planned job what it needs on its days, and closing the gaps in the agenda.

- vans: a job keeps its van when that van is big enough and available on all of the job's days; otherwise
  it gets one of your own vans that is free then, or a van of the right type is rented for exactly those days.
- equipment: a tool you do not own (and that is not rented or delivered in time) is rented for the job's days.
- back to back: future jobs are moved forward into the gaps, in their order, never later than they were."""
from . import data, world
from .util import c, fmt_day, money


def _span(g, comp, wo):
    from . import scheduling as sch
    if wo["status"] not in ("scheduled", "in_progress"):
        return None
    days = [d for d, _, _ in sch.slots(g, comp, wo)]
    return (min(days), max(days)) if days else None


def _riders(comp, wo):
    from .company import own_way
    return len([e for e in wo["crew"] if e in comp["employees"] and own_way(wo, comp["employees"][e]) == "van"]) or 1


def _lez(g, comp, wo):
    cu = comp["customers"].get(wo["customer"])
    return bool(cu and world.lez_active(g) and cu["city"] in data.LEZ_CITIES)


def van_ready(comp, vid, first, last):
    """Is this van there on every day from first to last?"""
    v = comp["vehicles"].get(vid)
    if not v:
        return False
    if v.get("rental_until") is not None:
        return v.get("rental_from", v["bought"]) <= first and v["rental_until"] > last
    if v["status"] == "active":
        return True
    po = next((p for p in comp["pos"].values() if p.get("vehicle") == vid and p["status"] == "ordered"), None)
    return bool(po and po["arrival"] < first)


def van_fits(comp, wo, vid):
    v = comp["vehicles"].get(vid)
    return bool(v) and data.VEHICLES[v["type"]]["cargo"] >= data.JOBS[wo["job"]]["cargo"]


def _free_of_jobs(g, comp, wo, vid):
    from . import scheduling as sch
    return not [x for x in sch.conflicts(g, comp, wo, vehicle=vid) if x[0].startswith("van ")]


def _rent_type(g, comp, wo):
    """The cheapest van type that is big enough and has a seat for everyone who rides along
    (electric first for a job in a zero-emission city)."""
    cargo = data.JOBS[wo["job"]]["cargo"]
    seats = _riders(comp, wo)
    lez = _lez(g, comp, wo)
    types = [k for k, v in data.VEHICLES.items() if v["cargo"] >= cargo]
    return min(types, key=lambda k: (data.VEHICLES[k]["seats"] < seats, lez and not data.VEHICLES[k]["electric"],
                                     data.VEHICLES[k]["rent"]))


def _drop_rental(comp, vid, wo, day):
    v = comp["vehicles"].get(vid)
    if not v or v.get("rental_until") is None or v.get("for_wo") not in (None, wo["id"]):
        return
    if any(o is not wo and o["vehicle"] == vid and o["status"] in ("scheduled", "in_progress") for o in comp["workorders"].values()):
        return
    if v["status"] == "reserved":
        comp["vehicles"].pop(vid)
    else:
        v["rental_until"] = min(v["rental_until"], day + 1)


def vehicle(g, comp, wo, check_clash=False):
    """Make sure the job has a suitable van on all its days. Returns a description of what changed, or None."""
    from . import commands_rental as cr
    if not wo["crew"]:
        return None
    span = _span(g, comp, wo)
    if not span:
        return None
    first, last = span
    day = g.s["day"]
    vid = wo["vehicle"]
    if vid in comp["vehicles"] and van_fits(comp, wo, vid):
        v = comp["vehicles"][vid]
        if v.get("for_wo") == wo["id"] and v.get("rental_until") is not None:
            cr.follow_job(g, comp, wo, quiet=True)          # its own rental: just make the dates right
        if van_ready(comp, vid, first, last) and (not check_clash or _free_of_jobs(g, comp, wo, vid)):
            return None
    # one of your own vans that is big enough, there on those days and not on another job then
    lez = _lez(g, comp, wo)
    own = sorted([k for k, v in comp["vehicles"].items() if v.get("rental_until") is None and van_fits(comp, wo, k)
                  and van_ready(comp, k, first, last)],
                 key=lambda k: (data.VEHICLES[comp["vehicles"][k]["type"]]["seats"] < _riders(comp, wo),
                                lez and not data.VEHICLES[comp["vehicles"][k]["type"]]["electric"],
                                data.VEHICLES[comp["vehicles"][k]["type"]]["cargo"], k))
    for k in own:
        if _free_of_jobs(g, comp, wo, k):
            if vid:
                _drop_rental(comp, vid, wo, day)
            wo["vehicle"] = k
            return "%s gets your %s %s" % (wo["id"], data.VEHICLES[comp["vehicles"][k]["type"]]["name"], k)
    # rent one of the right type for exactly the job's days
    vt = _rent_type(g, comp, wo)
    if vid:
        _drop_rental(comp, vid, wo, day)
    nid = g.new_id("V")
    comp["vehicles"][nid] = {"id": nid, "type": vt, "status": "active" if first <= day else "reserved",
                             "rental_from": first, "rental_until": last + 1, "bought": day, "for_wo": wo["id"]}
    wo["vehicle"] = nid
    return "%s: rented %s %s %s - %s (%s/day)" % (wo["id"], data.VEHICLES[vt]["name"], nid, fmt_day(first), fmt_day(last),
                                                money(data.VEHICLES[vt]["rent"]))


def tools(g, comp, wo):
    """Rent the equipment the job needs that you do not own and that does not arrive in time."""
    from . import commands_rental as cr
    span = _span(g, comp, wo)
    if not span:
        return []
    first, last = span
    day = g.s["day"]
    out = []
    _, need = world.job_requirements(g, wo["job"])
    for t in need:
        if comp["tools"].get(t, 0) > 0:
            continue
        if any(p["kind"] == "tool" and p["item"] == t and p["status"] == "ordered" and p["arrival"] < first
               for p in comp["pos"].values()):
            continue                                     # bought, and delivered before the job starts
        mine = [r for r in cr.state(comp).values() if r.get("for_wo") == wo["id"] and r["tool"] == t and r["status"] in ("booked", "active")]
        if mine:
            cr.follow_job(g, comp, wo, quiet=True)
            continue
        if all(cr.tools_on(comp, d).get(t, 0) > 0 for d in range(first, last + 1)):
            continue                                     # rented anyway on those days
        rid = g.new_id("TR")
        cr.state(comp)[rid] = {"id": rid, "tool": t, "qty": 1, "start": first, "end": last, "rate": cr.tool_rent(t),
                               "status": "active" if first <= day else "booked", "booked": day, "for_wo": wo["id"]}
        out.append("%s: rented %s %s - %s (%s/day)" % (wo["id"], data.TOOLS[t]["name"], fmt_day(first), fmt_day(last), money(cr.tool_rent(t))))
    return out


def equip_all(g, comp, quiet=False, check_clash=False):
    """Vans and equipment for every planned job."""
    out = []
    for wo in sorted(comp["workorders"].values(), key=lambda w: (w["scheduled"] or 0, int(w["id"][2:]))):
        if wo["status"] not in ("scheduled", "in_progress") or (wo["scheduled"] is None and wo["status"] != "in_progress"):
            continue
        try:
            v = vehicle(g, comp, wo, check_clash)
            if v:
                out.append(v)
            out += tools(g, comp, wo)
        except Exception:
            continue
    if out and not quiet:
        g.company_event(comp, c("RENTAL", "cyan") + " Arranged for the planning: %s." % "; ".join(out))
    return out


def back_to_back(g, comp, quiet=False):
    """Close the gaps: move future jobs forward, in their order, to the first time their crew, van and tools
    are free - never before the date the customer asked for or before the materials arrive, and never later
    than they were. Customers get their new appointment. Returns the moves."""
    from . import scheduling as sch, company as co, commands_rental as cr
    today = g.s["day"]
    sch.tag_tools(g, comp)
    fixed = [w for w in comp["workorders"].values() if w["status"] == "in_progress"
             or (w["status"] == "scheduled" and w["scheduled"] is not None and w["scheduled"] <= today)]
    movable = sorted([w for w in comp["workorders"].values() if w["status"] == "scheduled" and w["scheduled"] is not None
                      and w["scheduled"] > today], key=lambda w: (w["scheduled"], w.get("start_hour", 0), int(w["id"][2:])))
    placed = list(fixed)
    moves = []
    for w in movable:
        old = (w["scheduled"], w.get("start_hour", 0))
        bound = max(today + 1, co._earliest(g, comp, w, today + 1), co.wanted_day(w) or 0)
        free = sch._free_after(g, comp, w, placed, bound) if bound <= old[0] else None
        if free and tuple(free) < old:
            w["scheduled"], w["start_hour"] = free
            w["replanned"] = today
            cr.follow_job(g, comp, w, quiet=True)
            moves.append("%s %s -> %s %s" % (w["id"], fmt_day(old[0]), fmt_day(free[0]), sch.clock(free[1])))
            cu = comp["customers"].get(w["customer"])
            if cu:
                co.sent(g, comp, cu["email"], "New appointment for %s" % w["id"],
                        "Dear %s,\n\nGood news: we can come earlier. We will be with you on %s from %s.\n\nKind regards" % (
                            cu["contact"], fmt_day(free[0]), sch.clock(free[1])))
        placed.append(w)
    if moves and not quiet:
        g.company_event(comp, c("PLANNING", "green") + " Agenda closed up, back to back: %s." % "; ".join(moves))
    return moves


def rebalance(g, comp, quiet=False):
    """The whole repair: fix overlaps, close the gaps, then arrange vans and equipment for every job."""
    from . import company as co
    fixed = co.dispatch(g, comp, quiet=True)
    moves = back_to_back(g, comp, quiet=True)
    gear = equip_all(g, comp, quiet=True, check_clash=True)
    if not quiet and (fixed or moves or gear):
        co.mail(g, comp, "Control your Company", "Agenda rebalanced",
                "Overlaps fixed: %s\n\nMoved forward (back to back): %s\n\nVans and equipment arranged: %s\n\n"
                "Customers were sent their new appointment." % (
                    "; ".join(fixed) or "none", "; ".join(moves) or "none", "; ".join(gear) or "none"))
        g.company_event(comp, c("PLANNING", "green") + " Agenda rebalanced: %d overlap(s) fixed, %d job(s) moved forward, %d rental(s)/van(s) arranged." % (
            len(fixed), len(moves), len(gear)))
    return fixed, moves, gear
