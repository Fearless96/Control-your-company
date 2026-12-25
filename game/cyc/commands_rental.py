"""Renting vans and equipment for a period: book it between two dates and it is
delivered on the first day and collected after the last day."""
from . import data
from .engine import cmd, need, find, GameError
from .util import c, money, fmt_day, table, header, parse_day

MAX_DAYS = 180


def tool_rent(tid):
    """Rent per day for a piece of equipment."""
    return max(12, int(round(data.TOOLS[tid]["price"] * 0.025)))


def state(comp):
    return comp.setdefault("tool_rentals", {})


def tools_on(comp, day):
    """Tools you can use on a day: owned plus rented for that day."""
    out = dict((k, q) for k, q in comp["tools"].items() if q)
    for r in state(comp).values():
        if r["status"] in ("booked", "active") and r["start"] <= day <= r["end"]:
            out[r["tool"]] = out.get(r["tool"], 0) + r.get("qty", 1)
    return out


def tools_any(comp):
    """Tools owned or rented now or later (for the warnings while planning)."""
    out = dict((k, q) for k, q in comp["tools"].items() if q)
    for r in state(comp).values():
        if r["status"] in ("booked", "active"):
            out[r["tool"]] = out.get(r["tool"], 0) + r.get("qty", 1)
    return out


def _period(g, args):
    """<days> (from today) or <from> <to>. Returns (start, end) as inclusive days."""
    today = g.s["day"]
    try:
        if len(args) == 1:
            n = int(args[0])
            need(1 <= n <= MAX_DAYS, "Rent 1-%d days" % MAX_DAYS)
            return today, today + n - 1
        start, end = parse_day(args[0], today), parse_day(args[1], today)
    except ValueError as e:
        raise GameError(str(e))
    need(start >= today, "The start date is in the past")
    need(end >= start, "The end date is before the start date")
    need(end - start + 1 <= MAX_DAYS, "You can rent for at most %d days at a time" % MAX_DAYS)
    return start, end


def daily(g, comp, day):
    """Deliver and charge rentals (before the day's work). Collecting is collect(), after the work."""
    for vid, v in list(comp["vehicles"].items()):
        if v.get("rental_until") is None:
            continue
        if day >= v["rental_until"]:        # should already be gone (older saves)
            _return_van(g, comp, vid)
            continue
        if v["status"] == "active" and day >= v.get("rental_from", 0):
            comp_ledger(g, comp, -data.VEHICLES[v["type"]]["rent"], "Rental %s" % vid)
        if v["status"] == "reserved" and day + 1 >= v.get("rental_from", day):    # delivered for the next day
            v["status"] = "active"
            g.company_event(comp, c("RENTAL", "cyan") + " %s %s was delivered (until %s)." % (data.VEHICLES[v["type"]]["name"], vid, fmt_day(v["rental_until"] - 1)))
    for r in state(comp).values():
        if r["status"] == "active" and day >= r["start"]:
            comp_ledger(g, comp, -r["rate"] * r.get("qty", 1), "Equipment rental %s" % r["id"])
        if r["status"] == "booked" and day + 1 >= r["start"]:     # delivered for the next day
            r["status"] = "active"
            g.company_event(comp, c("RENTAL", "cyan") + " %s (%s) was delivered (until %s)." % (data.TOOLS[r["tool"]]["name"], r["id"], fmt_day(r["end"])))


def collect(g, comp, day):
    """At the end of a rental's last day (after the work): the van leaves the fleet, the equipment goes back."""
    for vid, v in list(comp["vehicles"].items()):
        if v.get("rental_until") is not None and v["status"] == "active" and day >= v["rental_until"] - 1:
            _return_van(g, comp, vid)
    for r in state(comp).values():
        if r["status"] == "active" and day >= r["end"]:
            r["status"] = "ended"
            g.company_event(comp, "Rented %s (%s) was collected." % (data.TOOLS[r["tool"]]["name"], r["id"]))


def _return_van(g, comp, vid):
    v = comp["vehicles"].pop(vid)
    g.company_event(comp, "Rental %s %s was collected at the end of its last day." % (data.VEHICLES[v["type"]]["name"], vid))
    for wo in comp["workorders"].values():
        if wo["vehicle"] == vid:
            wo["vehicle"] = None


def comp_ledger(g, comp, amount, text):
    from . import company as co
    co.ledger(g, comp, amount, text, pl="cost")


@cmd("Purchasing", "rent <vehicle-type> <days> | rent <vehicle-type> <from> <to> [for=WO] | rent tool <id> <from> <to> [for=WO] | rent cancel <id>")
def cmd_rent(g, pid, comp, args, rest):
    """Rent a van or equipment: for N days from today, or between two dates (DD-MM-YYYY, +N, mon..fri).
    for=WO.. books it for that work order: it is listed as that work order's, and a van goes on the job."""
    from .engine import kv_args
    usage = ("Usage: rent <vehicle-type> <days>  |  rent <vehicle-type> <from> <to>  [for=WO..]\n"
             "       rent tool <tool> <days>  |  rent tool <tool> <from> <to>  [for=WO..]  |  rent cancel <V../TR..>")
    kv, args = kv_args(args)
    need(args, usage)
    day = g.s["day"]
    wo = None
    if kv.get("for"):
        from .engine import _open_wo
        wo = _open_wo(comp, kv["for"])
    if args[0].lower() == "cancel":
        need(len(args) >= 2, usage)
        key = args[1].upper()
        if key in comp["vehicles"]:
            v = comp["vehicles"][key]
            need(v.get("rental_until") is not None, "%s is not a rental" % key)
            if v["status"] == "reserved":
                del comp["vehicles"][key]
                for wo in comp["workorders"].values():
                    if wo["vehicle"] == key:
                        wo["vehicle"] = None
                return "Booking of %s cancelled, free of charge." % key
            v["rental_until"] = day + 1        # today is the last day
            return "%s will be collected at the end of today." % key
        r = find(state(comp), key, "rental")
        need(r["status"] in ("booked", "active"), "That rental has already ended")
        if r["status"] == "booked":
            r["status"] = "cancelled"
            return "Booking %s cancelled, free of charge." % r["id"]
        r["end"] = day
        return "%s will be collected at the end of today." % data.TOOLS[r["tool"]]["name"]
    if args[0].lower() in ("tool", "equipment"):
        need(len(args) >= 3, usage)
        tid = args[1]
        need(tid in data.TOOLS, "Unknown tool (see 'shop tools')")
        start, end = _period(g, args[2:4])
        rid = g.new_id("TR")
        rate = tool_rent(tid)
        state(comp)[rid] = {"id": rid, "tool": tid, "qty": 1, "start": start, "end": end, "rate": rate,
                            "status": "booked", "booked": day, "for_wo": wo["id"] if wo else None}
        days = end - start + 1
        if start <= day:
            state(comp)[rid]["status"] = "active"
        return "Rented %s (%s)%s from %s to %s: %s/day, about %s in total." % (
            data.TOOLS[tid]["name"], rid, " for " + wo["id"] if wo else "", fmt_day(start), fmt_day(end), money(rate), money(rate * days))
    vt = args[0]
    need(vt in data.VEHICLES, "Unknown vehicle type (see 'shop vehicles')")
    need(len(args) >= 2, usage)
    start, end = _period(g, args[1:3])
    vid = g.new_id("V")
    spec = data.VEHICLES[vt]
    comp["vehicles"][vid] = {"id": vid, "type": vt, "status": "active" if start <= day else "reserved",
                             "rental_from": start, "rental_until": end + 1, "bought": day,
                             "for_wo": wo["id"] if wo else None}
    days = end - start + 1
    msg = "Rented %s as %s from %s to %s (%s/day, about %s in total). %s" % (
        spec["name"], vid, fmt_day(start), fmt_day(end), money(spec["rent"]), money(spec["rent"] * days),
        "Available now." if start <= day else "It is delivered on the first day; you can already plan it on work orders.")
    if wo:
        wo["vehicle"] = vid      # rented for this job: it goes on it
        msg += " Planned on %s." % wo["id"]
    return msg


def _job_span(g, comp, wo):
    """First and last day the job works, by its planning."""
    from . import scheduling as sch
    if wo["status"] not in ("scheduled", "in_progress") or (wo["scheduled"] is None and wo["status"] != "in_progress"):
        return None
    days = [d for d, _, _ in sch.slots(g, comp, wo)]
    return (min(days), max(days)) if days else None


def _vans_for(comp, wo):
    """Rented vans that belong to this job: booked for it, or a rental van that only this job uses."""
    out = []
    for vid, v in comp["vehicles"].items():
        if v.get("rental_until") is None:
            continue
        if v.get("for_wo") == wo["id"]:
            out.append(vid)
        elif v.get("for_wo") is None and wo["vehicle"] == vid and not any(
                o is not wo and o["vehicle"] == vid and o["status"] in ("scheduled", "in_progress") for o in comp["workorders"].values()):
            out.append(vid)
    return out


def follow_job(g, comp, wo, quiet=False):
    """The job was moved: move what was rented for it along, so it is there on the new days.
    A booking that has not been delivered moves to the new dates; a rental that is already running is
    extended (or shortened) to the new last day, or - when the job now starts later - collected at the end
    of today and booked again for the new dates. Returns a list of what changed."""
    vans = _vans_for(comp, wo)
    if not vans and not any(r.get("for_wo") == wo["id"] and r["status"] in ("booked", "active") for r in state(comp).values()):
        return []                                         # nothing rented for this job
    span = _job_span(g, comp, wo)
    if not span:
        return []
    first, last = span
    day = g.s["day"]
    out = []
    for vid in vans:
        v = comp["vehicles"][vid]
        name = data.VEHICLES[v["type"]]["name"]
        if v["status"] == "reserved":
            if (v.get("rental_from"), v["rental_until"]) != (first, last + 1):
                v["rental_from"], v["rental_until"] = first, last + 1
                out.append("%s %s now %s - %s" % (name, vid, fmt_day(first), fmt_day(last)))
        elif first > day + 1:
            v["rental_until"] = min(v["rental_until"], day + 1)          # collected at the end of today
            nid = g.new_id("V")
            comp["vehicles"][nid] = {"id": nid, "type": v["type"], "status": "reserved", "rental_from": first,
                                     "rental_until": last + 1, "bought": day, "for_wo": wo["id"]}
            wo["vehicle"] = nid
            out.append("%s %s collected today, %s booked %s - %s" % (name, vid, nid, fmt_day(first), fmt_day(last)))
        else:
            until = max(day + 1, last + 1)
            if v["rental_until"] != until:
                v["rental_until"] = until
                out.append("%s %s now until %s" % (name, vid, fmt_day(last)))
    for r in list(state(comp).values()):
        if r.get("for_wo") != wo["id"] or r["status"] not in ("booked", "active"):
            continue
        name = data.TOOLS[r["tool"]]["name"]
        if r["status"] == "booked":
            if (r["start"], r["end"]) != (first, last):
                r["start"], r["end"] = first, last
                out.append("%s now %s - %s" % (name, fmt_day(first), fmt_day(last)))
        elif first > day + 1:
            r["end"] = min(r["end"], day)
            nid = g.new_id("TR")
            state(comp)[nid] = dict(r, id=nid, start=first, end=last, status="booked", booked=day)
            out.append("%s collected today, booked again %s - %s" % (name, fmt_day(first), fmt_day(last)))
        elif r["end"] != max(day, last):
            r["end"] = max(day, last)
            out.append("%s now until %s" % (name, fmt_day(r["end"])))
    if out and not quiet:
        g.company_event(comp, c("RENTAL", "cyan") + " Moved with %s: %s." % (wo["id"], "; ".join(out)))
    return out


def cancel_for_wo(g, comp, wo):
    """Cancel what was rented for a work order: bookings that have not started are cancelled free of charge,
    running rentals are collected at the end of today. Returns what was cancelled."""
    day = g.s["day"]
    out = []
    for vid, v in list(comp["vehicles"].items()):
        if v.get("for_wo") == wo["id"] and v.get("rental_until") is not None:
            if v["status"] == "reserved":
                comp["vehicles"].pop(vid)
                out.append("%s booking cancelled (free)" % vid)
            else:
                v["rental_until"] = min(v["rental_until"], day + 1)
                out.append("%s collected at the end of today" % vid)
            for w in comp["workorders"].values():
                if w["vehicle"] == vid:
                    w["vehicle"] = None
    for r in state(comp).values():
        if r.get("for_wo") == wo["id"]:
            if r["status"] == "booked":
                r["status"] = "cancelled"
                out.append("%s booking cancelled (free)" % data.TOOLS[r["tool"]]["name"])
            elif r["status"] == "active":
                r["end"] = min(r["end"], day)
                out.append("%s collected at the end of today" % data.TOOLS[r["tool"]]["name"])
    return out


@cmd("Work orders & planning", "unplan <WO>", aliases=("unschedule",))
def cmd_unplan(g, pid, comp, args, rest):
    """Take a work order off the planning (back to 'To plan'). What was rented for it is cancelled."""
    from .engine import _open_wo
    from . import company as co
    need(args, "Usage: unplan <WO>")
    w = _open_wo(comp, args[0])
    need(w["status"] != "in_progress", "Work on %s has already started; it cannot go back to 'To plan'." % w["id"])
    need(w["scheduled"] is not None or w.get("bumped"), "%s is not planned" % w["id"])
    was = w["scheduled"]
    w.update({"scheduled": None, "start_hour": 0, "status": "planning", "informed": False, "briefed": False})
    for k in ("bumped", "resume"):
        w.pop(k, None)
    w["replanned"] = g.s["day"]
    cancelled = cancel_for_wo(g, comp, w)
    cu = comp["customers"].get(w["customer"])
    if cu and was is not None:
        co.sent(g, comp, cu["email"], "Appointment %s" % w["id"],
                "Dear %s,\n\nWe have to change the appointment of %s. We will let you know the new date soon." % (cu["contact"], fmt_day(was)))
    return "%s is back on 'To plan'.%s%s" % (
        w["id"], (" Was planned %s; the customer was told a new date follows." % fmt_day(was)) if was is not None else "",
        (" Rentals: %s." % "; ".join(cancelled)) if cancelled else "")


@cmd("Purchasing", "rentals")
def cmd_rentals(g, pid, comp, args, rest):
    """Your rented vans and equipment."""
    rows = []
    for v in comp["vehicles"].values():
        if v.get("rental_until") is not None:
            rows.append([v["id"], data.VEHICLES[v["type"]]["name"], fmt_day(v.get("rental_from", v["bought"])), fmt_day(v["rental_until"] - 1),
                         money(data.VEHICLES[v["type"]]["rent"]) + "/day", v.get("for_wo") or "-", "booked" if v["status"] == "reserved" else "rented"])
    for r in state(comp).values():
        if r["status"] in ("booked", "active"):
            rows.append([r["id"], data.TOOLS[r["tool"]]["name"], fmt_day(r["start"]), fmt_day(r["end"]), money(r["rate"]) + "/day",
                         r.get("for_wo") or "-", "booked" if r["status"] == "booked" else "rented"])
    out = [header("Rentals"), table(["Id", "What", "From", "To", "Rent", "For", "Status"], rows) if rows else "Nothing rented."]
    out.append(c("rent <vehicle-type> <from> <to>  |  rent tool <tool> <from> <to>  |  rent cancel <id> (free before the first day)", "dim"))
    return "\n".join(out)
