"""Planning by the hour. A working day has 8 hours (08:00-16:00). A work order
takes a number of clock hours with its crew and fills the crew's days from its
start time on; nobody (and no van) can be planned on two jobs at the same time."""
import math

from . import data
from .util import is_workday, fmt_day

HOURS = 8          # working hours per day
DAY_START = 8      # 08:00
ACTIVE = ("scheduled", "in_progress")


def clock(h):
    return "%02d:00" % (DAY_START + h)


def parse_time(text):
    """'10:00', '10', '10.30' -> hour offset 0..7 (whole hours)."""
    t = text.strip().lower().replace(".", ":")
    try:
        hh = int(t.split(":")[0])
    except ValueError:
        raise ValueError("Unknown time '%s'. Use 08:00 to 15:00" % text)
    need_ok = DAY_START <= hh < DAY_START + HOURS
    if not need_ok:
        raise ValueError("Work starts between %s and %s" % (clock(0), clock(HOURS - 1)))
    return hh - DAY_START


def _crew(comp, wo, crew_ids=None):
    ids = wo["crew"] if crew_ids is None else crew_ids
    return [comp["employees"][e] for e in ids if e in comp["employees"] and comp["employees"][e]["role"] != "office"]


def people(comp, wo, crew_ids=None):
    """Number of people on the job (the job's usual crew size while nobody is assigned)."""
    return len(_crew(comp, wo, crew_ids)) or max(1, data.JOBS[wo["job"]]["crew"])


def rate(comp, wo, e):
    """Work hours this person really delivers per clock hour on this job (notice period, public transport).
    Slacking is left out: it is temporary, and planned jobs would otherwise keep growing into each other."""
    r = 0.85 if e.get("leaving") is not None else 1.0
    from . import company as co
    if co.own_way(wo, e) == "public":
        r *= co.public_transport_factor(comp, wo)
    return r


def hours_needed(g, comp, wo, crew_ids=None):
    """Clock hours the rest of the job takes: the work hours divided by what the crew really delivers per hour."""
    left = max(0.0, wo["hours_total"] - wo["hours_done"])
    if left <= 0:
        return 0
    crew = _crew(comp, wo, crew_ids)
    per_hour = sum(rate(comp, wo, e) for e in crew) if crew else float(max(1, data.JOBS[wo["job"]]["crew"]))
    return max(1, int(math.ceil(left / max(0.3, per_hour) - 1e-9)))


def anchor(g, wo, start=None, hour=None):
    """(day, hour) where the remaining work starts."""
    today = g.s["day"]
    if start is not None:
        return start, (hour or 0)
    if wo["scheduled"] is None:
        return None
    res = wo.get("resume")
    if wo["status"] == "in_progress" and res and res[0] >= today:
        return res[0], res[1]                     # pushed back after a job that ran over
    if wo["status"] == "in_progress" or wo["scheduled"] < today:
        return today, 0 if wo["scheduled"] < today else wo.get("start_hour", 0)
    return wo["scheduled"], wo.get("start_hour", 0)


def _walk(day, h, left):
    out = []
    guard = 0
    while left > 0 and guard < 400:
        guard += 1
        if is_workday(day) and h < HOURS:
            take = min(HOURS - h, left)
            out.append((day, h, h + take))
            left -= take
        day += 1
        h = 0
    return out


def slots(g, comp, wo, crew_ids=None, start=None, hour=None):
    """[(day, from_hour, to_hour)] the work order occupies, from its start until done."""
    a = anchor(g, wo, start, hour)
    if a is None:
        return []
    return _walk(a[0], a[1], hours_needed(g, comp, wo, crew_ids))


def end_day(g, comp, wo):
    s = slots(g, comp, wo)
    return s[-1][0] if s else None


def _busy(g, comp, wo, crew_ids, vehicle):
    """Times the crew members and the van are planned on other work orders: day -> [(from, to, who, WO)]."""
    out = {}
    tag_tools(g, comp)
    from . import data as _d
    for other in comp["workorders"].values():
        if other["id"] == wo["id"] or other["status"] not in ACTIVE or other["scheduled"] is None:
            continue
        who = [comp["employees"][e]["name"] for e in crew_ids if e in other["crew"]]
        if vehicle and other["vehicle"] == vehicle:
            who.append("van %s" % vehicle)          # one van can do several jobs a day, one after another
        for t in set(wo.get("_one_tools", ())) & set(other.get("_one_tools", ())):
            who.append("the %s (you have one)" % _d.TOOLS[t]["name"])
        if not who:
            continue
        for d, h0, h1 in slots(g, comp, other):
            out.setdefault(d, []).append((h0, h1, who, other["id"]))
    return out


def _clash(mine, busy):
    out = []
    for d, h0, h1 in mine:
        for x0, x1, who, wid in busy.get(d, ()):
            if h0 < x1 and x0 < h1:
                out += [(w, wid, d, max(h0, x0), min(h1, x1)) for w in who]
    return out


def conflicts(g, comp, wo, crew_ids=None, vehicle=None, start=None, hour=None):
    """Clashes with other planned work orders: [(who, other WO id, day, from, to)]."""
    crew_ids = list(wo["crew"] if crew_ids is None else crew_ids)
    vehicle = wo["vehicle"] if vehicle is None else vehicle
    mine = slots(g, comp, wo, crew_ids, start, hour)
    if not mine:
        return []
    return _clash(mine, _busy(g, comp, wo, crew_ids, vehicle))


def describe(conf):
    return "; ".join("%s is already planned on %s on %s %s-%s" % (who, wid, fmt_day(d), clock(h0), clock(h1))
                     for who, wid, d, h0, h1 in conf[:3])


def first_free(g, comp, wo, crew_ids=None, vehicle=None, from_day=None, from_hour=0):
    """Earliest (day, hour) from which the whole job fits without clashes."""
    crew_ids = list(wo["crew"] if crew_ids is None else crew_ids)
    vehicle = wo["vehicle"] if vehicle is None else vehicle
    busy = _busy(g, comp, wo, crew_ids, vehicle)
    n = hours_needed(g, comp, wo, crew_ids) or 1
    day = max(g.s["day"], from_day if from_day is not None else g.s["day"])
    h = from_hour
    for _ in range(250):
        if is_workday(day):
            taken = busy.get(day, ())
            while h < HOURS:
                if not any(x0 <= h < x1 for x0, x1, _w, _i in taken) and not _clash(_walk(day, h, n), busy):
                    return day, h
                h += 1
        day += 1
        h = 0
    return None


def tag_tools(g, comp):
    """Mark on each open job the tools it needs that the company has only one of: two such jobs cannot
    work at the same time, just like two jobs of one crew or one van."""
    from . import world, commands_rental
    have = commands_rental.tools_any(comp)
    need = {}
    for w in comp["workorders"].values():
        if w["status"] not in ("planning", "scheduled", "in_progress"):
            w.pop("_one_tools", None)
            continue
        if w["job"] not in need:
            try:
                need[w["job"]] = [t for t in world.job_requirements(g, w["job"])[1] if have.get(t, 0) <= 1]
            except Exception:
                need[w["job"]] = []
        if need[w["job"]]:
            w["_one_tools"] = need[w["job"]]
        else:
            w.pop("_one_tools", None)


def _shares(a, b):
    return bool(set(a["crew"]) & set(b["crew"])) or bool(a["vehicle"] and a["vehicle"] == b["vehicle"]) or \
        bool(set(a.get("_one_tools", ())) & set(b.get("_one_tools", ())))


def priority(wo):
    """Older jobs that were already missed more than once get priority to be finished."""
    return len(wo.get("missed", [])) >= 2


def blocked_today(g, comp, wo):
    """A job that cannot work today (materials, van, crew...) does not push other jobs out of the way."""
    a = anchor(g, wo)
    if not a or a[0] != g.s["day"]:
        return False
    from . import company as co
    try:
        return bool(co.wo_blockers(g, comp, wo, g.s["day"])[0])
    except Exception:
        return False


def _order(g, wo, comp=None):
    """Who keeps their place when jobs overlap:
    1. older jobs that were missed more than once and are planned again (they get priority to be finished),
    2. jobs that have started,
    3. jobs on their planned date,
    4. last: jobs that cannot work today, and jobs whose start passed without starting (those were missed)."""
    today = g.s["day"]
    a = anchor(g, wo) or (today, 0)
    started = wo["status"] == "in_progress"
    passed = wo["status"] == "scheduled" and wo["scheduled"] < today
    stuck = comp is not None and blocked_today(g, comp, wo)
    if stuck or passed:
        group = 3                 # it cannot work today, or its start passed: it does not take other jobs' time
    elif priority(wo):
        group = 0
    elif started:
        group = 1
    else:
        group = 2
    first = wo.get("created", wo.get("promised", 0)) if group == 0 else wo.get("started", wo["scheduled"]) if started else a[0]
    return (group, first, a[1], int(wo["id"][2:]))


def _free_after(g, comp, wo, placed, from_day, from_hour=0, cache=None):
    """First (day, hour) from which wo fits next to the placed jobs."""
    busy = {}
    for o in placed:
        if _shares(wo, o):
            for d, h0, h1 in (cache[o["id"]] if cache and o["id"] in cache else slots(g, comp, o)):
                busy.setdefault(d, []).append((h0, h1, ["x"], o["id"]))
    n = hours_needed(g, comp, wo) or 1
    day, h = from_day, from_hour
    for _ in range(400):
        if is_workday(day):
            taken = busy.get(day, ())
            while h < HOURS:
                if not any(x0 <= h < x1 for x0, x1, _w, _i in taken) and not _clash(_walk(day, h, n), busy):
                    return day, h
                h += 1
        day += 1
        h = 0
    return None


def overlaps(g, comp):
    """Go through the planning in order; yields (job, the earlier job it overlaps with, placed jobs so far)."""
    tag_tools(g, comp)
    jobs = sorted([w for w in comp["workorders"].values() if w["status"] in ACTIVE and w["scheduled"] is not None],
                  key=lambda w: _order(g, w, comp))
    placed = []
    cache = {}
    for w in jobs:
        mine = cache[w["id"]] = slots(g, comp, w)
        hit = None
        for o in placed:
            if _shares(w, o):
                theirs = {}
                for d, h0, h1 in cache[o["id"]]:
                    theirs.setdefault(d, []).append((h0, h1, ["x"], o["id"]))
                if _clash(mine, theirs):
                    hit = o
                    break
        yield w, hit, placed
        cache[w["id"]] = slots(g, comp, w)      # it may have been moved (or taken off the planning)
        placed.append(w)


def materials_day(comp, wo):
    """Day the materials are expected (None when nothing is needed or not ordered)."""
    if wo["materials_ready"]:
        return None
    po = comp["pos"].get(wo["po"]) if wo["po"] else None
    return po["promised"] if po else None
