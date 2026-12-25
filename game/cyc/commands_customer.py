"""Customer contact: customers who ask to move a planned job to another day or
time slot, phoning customers who have not paid, and holding maintenance visits
for contract customers who still owe you money."""
import random

from . import company as co
from . import data
from .engine import cmd, need, find, parse_day, _open_wo, _set_schedule, _date_complaint, GameError
from .util import c, money, fmt_day, add_workdays, is_workday

RESCHEDULE_CHANCE = 0.012      # per planned work order per working day
ACCEPT_BONUS = 3               # satisfaction when you agree to the new date
DECLINE_PENALTY = 5            # ... when you say no
IGNORE_PENALTY = 8             # ... when you never answer

DATE_REASONS = ["we will be away on holiday that week", "we have family visiting that day",
                "there is a hospital appointment on that day", "our office is closed that day for a staff outing",
                "the tenant cannot be there that day", "our building manager is not available that day"]
LATE_REASONS = ["I have to take the children to school in the morning", "I work night shifts and sleep in the morning",
                "the caretaker only opens the building at noon"]
EARLY_REASONS = ["I have to leave at lunchtime", "we have an appointment in the afternoon",
                 "the shop opens in the afternoon and the work must be done before"]


def _clock(h):
    from . import scheduling as sch
    return sch.clock(h)


# ======================================================================= reschedule requests
def open_request(w):
    r = w.get("resched")
    return r if r and r.get("status") == "open" else None


def _ask(g, comp, w, day):
    from . import scheduling as sch
    cu = comp["customers"].get(w["customer"])
    if not cu:
        return
    h = w.get("start_hour", 0)
    if random.random() < 0.55:
        kind = "date"
        nd = add_workdays(w["scheduled"], random.randint(1, 7))
        nh = h if random.random() < 0.7 else random.randint(0, sch.HOURS - 4)
        why = random.choice(DATE_REASONS)
        text = "Unfortunately %s. Could you come on %s at %s instead?" % (why, fmt_day(nd), _clock(nh))
    else:
        kind = "time"
        nd = w["scheduled"]
        if h < 3:
            nh, why = random.randint(3, 5), random.choice(LATE_REASONS)
            text = "On that day %s. Could your team come later, at %s?" % (why, _clock(nh))
        else:
            nh, why = random.randint(0, 1), random.choice(EARLY_REASONS)
            text = "On that day %s. Could your team come earlier, at %s?" % (why, _clock(nh))
    w["resched"] = {"status": "open", "kind": kind, "day": nd, "hour": nh, "why": why, "asked": day,
                    "old_day": w["scheduled"], "old_hour": h}
    co.mail(g, comp, cu["name"], "Other %s for %s?" % ("date" if kind == "date" else "time", w["id"]),
            "You planned the %s on %s at %s. %s\n\n%s" % (data.JOBS[w["job"]]["name"], fmt_day(w["scheduled"]), _clock(h), text, cu["contact"]),
            ref=w["id"])
    swap = swap_candidates(g, comp, w)
    g.company_event(comp, c("CUSTOMER REQUEST", "cyan") + " %s asks to move %s to %s %s. Answer with 'reschedule %s accept' or 'reschedule %s decline'.%s" % (
        cu["name"], w["id"], fmt_day(nd), _clock(nh), w["id"], w["id"],
        " %s is planned then and takes as long: you can swap the two ('reschedule %s swap')." % (swap[0]["id"], w["id"]) if swap else ""))


# ----------------------------------------------------------------------- swapping two time slots
def total_hours(g, comp, w, start=None, hour=None):
    from . import scheduling as sch
    return sum(h1 - h0 for _, h0, h1 in sch.slots(g, comp, w, start=start, hour=hour))


def swap_candidates(g, comp, w):
    """Work orders planned exactly on the date and time the customer asks for that take as long: they can trade places."""
    r = open_request(w)
    if not r or w["scheduled"] is None:
        return []
    mine = total_hours(g, comp, w)
    out = []
    for o in comp["workorders"].values():
        if o["id"] == w["id"] or o["status"] != "scheduled" or o["scheduled"] != r["day"] or o.get("start_hour", 0) != r["hour"]:
            continue
        if total_hours(g, comp, o) == mine:
            out.append(o)
    return out


def _try_swap(g, comp, w, o, d1, h1, d2, h2, swap_crew):
    from . import scheduling as sch
    if swap_crew:
        w["crew"], o["crew"] = o["crew"], w["crew"]
        w["vehicle"], o["vehicle"] = o["vehicle"], w["vehicle"]
    w["scheduled"], w["start_hour"] = d2, h2
    o["scheduled"], o["start_hour"] = d1, h1
    conf = sch.conflicts(g, comp, w) + sch.conflicts(g, comp, o)
    if conf:
        w["scheduled"], w["start_hour"] = d1, h1
        o["scheduled"], o["start_hour"] = d2, h2
        if swap_crew:
            w["crew"], o["crew"] = o["crew"], w["crew"]
            w["vehicle"], o["vehicle"] = o["vehicle"], w["vehicle"]
    return conf


def swap(g, comp, w, o):
    """Exchange the time slots of two planned work orders, then inform both customers and both crews."""
    from . import scheduling as sch
    d1, h1 = w["scheduled"], w.get("start_hour", 0)
    d2, h2 = o["scheduled"], o.get("start_hour", 0)
    need(o["status"] == "scheduled", "%s is not planned (it is %s)" % (o["id"], o["status"]))
    need(d2 >= g.s["day"] and d1 >= g.s["day"], "One of the dates is in the past")
    need(total_hours(g, comp, w, d2, h2) == total_hours(g, comp, o, d1, h1),
         "%s and %s do not take the same amount of time, so they cannot simply trade places" % (w["id"], o["id"]))
    conf = _try_swap(g, comp, w, o, d1, h1, d2, h2, False)
    crew_swapped = False
    if conf and data.JOBS[w["job"]]["field"] == data.JOBS[o["job"]]["field"]:
        # each crew stays in its own time slot and does the other job instead
        conf2 = _try_swap(g, comp, w, o, d1, h1, d2, h2, True)
        crew_swapped = not conf2
        conf = conf2
    if conf:
        raise GameError("Cannot swap %s and %s: %s." % (w["id"], o["id"], sch.describe(conf)))
    r = open_request(w)
    if r:
        w["agreed"] = d2
        r["status"] = "accepted"
        _sat(w, ACCEPT_BONUS)
    ro = open_request(o)
    if ro:
        ro["status"] = "countered"
    _date_complaint(g, comp, o, d1)
    from . import commands_rental
    for x in (w, o):
        commands_rental.follow_job(g, comp, x)
    for x in (w, o):
        if x.get("missed"):
            x["replanned"] = g.s["day"]
        x["swapped_with"] = (o if x is w else w)["id"]
    out = []
    for x, (d, h), extra in ((w, (d2, h2), "as you asked"), (o, (d1, h1), "because another customer needed your time slot")):
        cu = comp["customers"].get(x["customer"])
        if cu:
            co.sent(g, comp, cu["email"], "New appointment for %s" % x["id"],
                    "Dear %s, our team will now come on %s at %s for the %s (%s). We hope that suits you." % (
                        cu["contact"], fmt_day(d), _clock(h), data.JOBS[x["job"]]["name"], extra))
            x["informed"] = True
        for eid in x["crew"]:
            emp = comp["employees"].get(eid)
            if emp and cu:
                emp["last_contact"] = g.s["day"]
                co.sent(g, comp, emp["name"], "Change of plan: %s" % x["id"],
                        "%s at %s, %s is now on %s at %s. Vehicle %s. Contact %s %s." % (
                            data.JOBS[x["job"]]["name"], cu["street"], cu["city"], fmt_day(d), _clock(h), x["vehicle"] or "-", cu["contact"], cu["phone"]))
        x["briefed"] = bool(x["crew"])
        out.append("%s (%s) is now on %s %s" % (x["id"], cu["name"] if cu else "?", fmt_day(d), _clock(h)))
    return "Swapped: %s.%s Both customers and crews have been informed." % (
        "; ".join(out), " The crews stay in their own time slot and swap jobs." if crew_swapped else "")


def _sat(w, n):
    w["sat_adjust"] = w.get("sat_adjust", 0) + n


def reschedule_daily(g, comp, day):
    for w in comp["workorders"].values():
        r = open_request(w)
        if r:
            if w["status"] != "scheduled" or w["scheduled"] is None or day + 1 >= w["scheduled"]:
                r["status"] = "ignored"
                _sat(w, -IGNORE_PENALTY)
                g.company_event(comp, c("NO ANSWER", "yellow") + " You never answered the customer's request to move %s. They are not happy." % w["id"])
            continue
        if not is_workday(day) or w["status"] != "scheduled" or w["scheduled"] is None or w.get("resched"):
            continue
        if w["scheduled"] < add_workdays(day, 2):
            continue
        if random.random() < RESCHEDULE_CHANCE:
            _ask(g, comp, w, day)


@cmd("Work orders & planning", "reschedule <WO> accept|decline|swap [WO]|<date> [HH:MM]")
def cmd_reschedule(g, pid, comp, args, rest):
    """Answer a customer who asked for another date or time: accept, decline, or offer another date and time."""
    need(args, "Usage: reschedule <WO> accept | decline | <date> [HH:MM]")
    w = _open_wo(comp, args[0])
    r = open_request(w)
    need(r, "%s has no open request from the customer to move it" % w["id"])
    need(len(args) >= 2, "The customer asks for %s %s. Usage: reschedule %s accept | decline | <date> [HH:MM]" % (
        fmt_day(r["day"]), _clock(r["hour"]), w["id"]))
    cu = comp["customers"][w["customer"]]
    what = args[1].lower()
    if what in ("swap", "exchange", "switch"):
        cands = swap_candidates(g, comp, w)
        if len(args) > 2:
            o = _open_wo(comp, args[2])
            need(o["scheduled"] == r["day"] and o.get("start_hour", 0) == r["hour"],
                 "%s is not planned on %s %s, the time the customer asks for" % (o["id"], fmt_day(r["day"]), _clock(r["hour"])))
        else:
            need(cands, "No work order is planned on %s %s that takes as long as %s, so there is nothing to swap with." % (
                fmt_day(r["day"]), _clock(r["hour"]), w["id"]))
            o = cands[0]
        return swap(g, comp, w, o)
    if what in ("decline", "no", "refuse"):
        r["status"] = "declined"
        _sat(w, -DECLINE_PENALTY)
        co.sent(g, comp, cu["email"], "Re: other date for %s" % w["id"],
                "Dear %s, unfortunately we cannot move the job. Our team will come as planned on %s at %s." % (
                    cu["contact"], fmt_day(w["scheduled"]), _clock(w.get("start_hour", 0))))
        return "You told %s the job stays on %s %s. They are a bit disappointed." % (cu["name"], fmt_day(w["scheduled"]), _clock(w.get("start_hour", 0)))
    if what in ("accept", "yes", "ok"):
        d, h, bonus = r["day"], r["hour"], ACCEPT_BONUS
    else:
        from . import scheduling as sch
        d = parse_day(args[1], g.s["day"])
        h = sch.parse_time(args[2]) if len(args) > 2 else r["hour"]
        bonus = 0 if (d, h) != (r["day"], r["hour"]) else ACCEPT_BONUS
    try:
        msg = _set_schedule(g, comp, w, d, h)      # raises when the crew or van is busy then (and settles the request)
    except GameError as e:
        cands = swap_candidates(g, comp, w) if (d, h) == (r["day"], r["hour"]) else []
        if cands:
            raise GameError("%s %s is planned then and takes as long: swap the two with 'reschedule %s swap'." % (str(e), cands[0]["id"], w["id"]))
        raise
    if r["status"] == "open":                       # same date and time as already planned
        r["status"] = "accepted"
        _sat(w, ACCEPT_BONUS)
    bonus = r["status"] == "accepted"
    w["informed"] = True
    co.sent(g, comp, cu["email"], "Re: other date for %s" % w["id"],
            "Dear %s, no problem. Our team will now come on %s at %s." % (cu["contact"], fmt_day(d), _clock(h)))
    msg = msg.replace(" Don't forget 'notify %s' and 'brief %s'." % (w["id"], w["id"]), " Don't forget 'brief %s'." % w["id"])
    return "%s confirmed to %s. %s" % ("New date" if bonus else "Your other proposal", cu["name"], msg)


def schedule_changed(w, d, h):
    """Called when the player re-plans a work order some other way."""
    r = open_request(w)
    if r and (d, h) == (r["day"], r["hour"]):
        w["agreed"] = d                  # the customer's own new date
        r["status"] = "accepted"
        _sat(w, ACCEPT_BONUS)
    elif r:
        r["status"] = "countered"


# ======================================================================= calling about payment
def overdue(comp, cust_id, day):
    return [i for i in comp["invoices"].values() if i["customer"] == cust_id and i["status"] == "sent" and day > i["due"]]


def payment_call(g, comp, inv):
    day = g.s["day"]
    cu = comp["customers"][inv["customer"]]
    need(inv["status"] in ("sent",), {"paid": "Invoice %s is already paid." % inv["id"],
                                      "collector": "%s is with the debt collector; they deal with the customer now." % inv["id"],
                                      "court": "%s is in court; the payments go through the court now." % inv["id"]}.get(
        inv["status"], "Invoice %s is %s." % (inv["id"], inv["status"])))
    need(day > inv["due"], "Invoice %s is not overdue yet (due %s)." % (inv["id"], fmt_day(inv["due"])))
    calls = inv.setdefault("call_days", [])
    need(not calls or calls[-1] != day, "You already called %s about %s today. Try again tomorrow." % (cu["name"], inv["id"]))
    calls.append(day)
    # a phone call counts as a (strong) reminder
    inv["reminders"] = inv.get("reminders", 0) + 1
    inv.setdefault("reminder_days", []).append(day)
    who = "%s (%s)" % (cu["contact"], cu["name"])
    stubborn = inv.get("ignores", 0)
    if random.random() < 0.15:
        return "Nobody answers at %s. You left a voicemail about %s (%s)." % (cu["phone"], inv["id"], money(inv["amount"]))
    if stubborn >= 99:
        p_promise, p_keep = min(0.5, 0.2 + 0.1 * len(calls)), 0.6
    elif stubborn and inv["reminders"] <= stubborn:
        p_promise, p_keep = 0.7, 0.85
    else:
        p_promise, p_keep = 0.9, 0.95
    roll = random.random()
    if roll < p_promise:
        when = add_workdays(day, random.randint(1, 4))
        inv["promise"] = when
        if random.random() < p_keep:
            inv["pay_day"] = min(inv["pay_day"], when)
            if stubborn >= 99:
                inv["ignores"] = 0
        return "%s: 'Oh, sorry, that slipped through. I will pay %s on %s.' (counts as a reminder)" % (who, money(inv["amount"]), fmt_day(when))
    if roll < p_promise + 0.15 and stubborn < 99:
        when = add_workdays(day, random.randint(8, 15))
        inv["promise"] = when
        inv["pay_day"] = min(inv["pay_day"], when)
        return "%s: 'Money is tight at the moment. Can we pay %s on %s?' (counts as a reminder)" % (who, money(inv["amount"]), fmt_day(when))
    answer = random.choice(["'We are not happy with the work, so we are not paying yet.'", "'I will look into it.' ...and hangs up.",
                            "'I have no money for that right now.'", "'Send it again, I never got an invoice.'"])
    from . import commands_collect
    hint = " The debt collector is possible now ('collect %s')." % inv["id"] if not commands_collect.why_not(g, inv) else ""
    return "%s: %s%s" % (who, answer, hint)


def promise_daily(g, comp, day):
    for inv in comp["invoices"].values():
        p = inv.get("promise")
        if p is not None and day == p + 1:
            inv["promise"] = None
            if inv["status"] == "sent":
                cu = comp["customers"].get(inv["customer"], {"name": "?"})
                g.company_event(comp, c("BROKEN PROMISE", "red") + " %s promised to pay %s by %s but did not. Call again, remind or send the debt collector." % (
                    cu["name"], inv["id"], fmt_day(p)))


@cmd("Finance", "paycall <INV|CU>", aliases=("callpay",))
def cmd_paycall(g, pid, comp, args, rest):
    """Phone a customer about an overdue invoice and ask them to pay (counts as a reminder, once a day)."""
    need(args, "Usage: paycall <invoice|customer>")
    key = args[0].upper()
    if key in comp["customers"]:
        late = overdue(comp, key, g.s["day"])
        need(late, "%s has no overdue invoices." % comp["customers"][key]["name"])
        out = [payment_call(g, comp, i) for i in sorted(late, key=lambda i: i["due"])[:1]]
        if len(late) > 1:
            out.append("They have %d overdue invoices: %s." % (len(late), ", ".join(i["id"] for i in late)))
        return "\n".join(out)
    return payment_call(g, comp, find(comp["invoices"], key, "invoice"))


# ======================================================================= maintenance on hold
def debts(g, comp, cust_id):
    """Invoices of this customer that are overdue and not paid."""
    day = g.s["day"]
    return [i for i in comp["invoices"].values() if i["customer"] == cust_id
            and ((i["status"] == "sent" and day > i["due"]) or i["status"] in ("collector", "court"))]


def refuse_visit(g, comp, mc):
    need(mc["status"] in ("active", "terminating"), "Contract %s is %s" % (mc["id"], mc["status"]))
    need(not mc.get("hold"), "Maintenance for %s is already on hold" % mc["id"])
    cu = comp["customers"][mc["customer"]]
    owed = debts(g, comp, cu["id"])
    need(owed, "%s has no overdue invoices. You can only refuse maintenance to customers who owe you money." % cu["name"])
    wo = comp["workorders"].get(mc.get("visit_wo")) if mc.get("visit_wo") else None
    note = ""
    if wo and wo["status"] not in ("closed", "cancelled", "completed"):
        need(wo["status"] != "in_progress", "The visit %s has already started" % wo["id"])
        wo["status"] = "cancelled"
        wo["held"] = True
        mc["visit_wo"] = None
        note = " Visit %s is cancelled." % wo["id"]
    mc["hold"] = {"since": g.s["day"], "invoices": [i["id"] for i in owed], "pending": bool(wo) or g.s["day"] >= (mc["next_visit"] or 0)}
    mc["missed"] = 0
    total = sum(i["amount"] for i in owed)
    co.sent(g, comp, cu["email"], "Maintenance %s on hold" % mc["id"],
            "Dear %s, you still have unpaid invoices (%s, together %s). We will carry out the maintenance under contract %s again as soon as they are paid." % (
                cu["contact"], ", ".join(i["id"] for i in owed), money(total), mc["id"]))
    return "Maintenance for %s (%s) is on hold until %s is paid (%s).%s" % (mc["id"], cu["name"], ", ".join(i["id"] for i in owed), money(total), note)


def resume_visits(g, comp, mc, by_player=False):
    h = mc.pop("hold", None)
    if h and h.get("pending"):
        mc["next_visit"] = g.s["day"]          # the held visit is created today
    return h


def hold_daily(g, comp, mc, day):
    """True while the contract's visits are on hold (no visits, no complaints)."""
    h = mc.get("hold")
    if not h:
        return False
    if debts(g, comp, mc["customer"]):
        if day >= (mc["next_visit"] or day + 1):
            h["pending"] = True
            mc["next_visit"] = day + int(365 / mc["visits"])
        return True
    resume_visits(g, comp, mc)
    cu = comp["customers"].get(mc["customer"], {"name": "?"})
    g.company_event(comp, c("PAID", "green") + " %s has paid what they owed. Maintenance under %s resumes." % (cu["name"], mc["id"]))
    return False


def daily(g, comp, day):
    reschedule_daily(g, comp, day)
    promise_daily(g, comp, day)
