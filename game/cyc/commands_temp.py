"""Temporary staff from an employment agency. Temps start the next working day,
work like your own staff (you plan them on work orders) and leave by
themselves when the booked period is over. The agency charges an hourly rate
(more than a wage, but no notice period, holidays or payroll tax) and sends a
bill every Friday for the days booked that week."""
import random

from . import data
from . import company as co
from .engine import cmd, need, find
from .util import c, money, fmt_day, add_workdays, table, header, is_workday, date_of, email_for, domain_for

AGENCY = "FlexForce Staffing Kaldoria"
MARKUP = 1.6               # agency rate compared with a wage per hour
HOURS_MONTH = 21.7 * 8
MAX_DAYS = 60


def rate_for(role, skill):
    return round(data.WAGES[role] * (0.9 + 0.08 * skill) / HOURS_MONTH * MARKUP, 2)


def pool(g, comp):
    """The agency's people who are available (new ones every Monday)."""
    p = comp.get("temp_pool")
    if p is None or (date_of(g.s["day"]).weekday() == 0 and comp.get("temp_pool_day") != g.s["day"]):
        p = comp["temp_pool"] = {}
        comp["temp_pool_day"] = g.s["day"]
        certs = [data.FIELDS[f]["cert"] for f in comp["fields"]] or ["cert_electrical"]
        for _ in range(random.randint(4, 6)):
            role = random.choice(["technician", "technician", "technician", "apprentice", "office"])
            skill = random.randint(1, 4) if role == "technician" else random.randint(1, 2)
            e = co.make_employee(g, role, skill, random.sample(certs, min(len(certs), random.randint(1, 2))) if role == "technician" else [])
            e["rate"] = rate_for(role, skill)
            p[e["id"]] = e
    return p


def temps(comp):
    return [e for e in comp["employees"].values() if e.get("temp")]


def _bill(g, comp, e, final=False):
    t = e["temp"]
    days = t["days_unbilled"]
    if not days:
        return
    net = round(days * 8 * t["rate"], 2)
    t["days_unbilled"] = 0
    t["billed"] = round(t.get("billed", 0) + net, 2)
    bid = g.new_id("B")
    from . import taxes
    gross = taxes.vat_on_purchase(comp, net)
    comp["bills"][bid] = {"id": bid, "po": "TEMP-" + e["id"], "supplier": AGENCY, "amount": gross, "due": g.s["day"] + 14, "status": "unpaid"}
    co.book(g, comp, "cost", net)
    g.company_event(comp, "%s bill %s: %d day(s) of %s at %s/hour = %s + VAT%s." % (
        AGENCY, bid, days, e["name"], money(t["rate"]), money(net), " (final)" if final else ""), minor=not final)


def daily(g, comp, day):
    """Called after the day's work: count the booked day, send the weekly bill, end finished bookings."""
    for e in temps(comp):
        t = e["temp"]
        if is_workday(day) and t["start"] <= day <= t["until"]:
            t["days_unbilled"] += 1
            t["days_worked"] = t.get("days_worked", 0) + 1
        if day >= t["until"]:
            _bill(g, comp, e, final=True)
            co.remove_employee(comp, e)
            g.company_event(comp, c("TEMP LEFT", "yellow") + " %s's booking via %s ended today." % (e["name"], AGENCY))
        elif date_of(day).weekday() == 4:
            _bill(g, comp, e)


def _show_pool(g, comp):
    rows = [[e["id"], e["name"], e["role"], e["skill"], ", ".join(x.replace("cert_", "") for x in e["certs"]) or "-",
             money(e["rate"]) + "/h", money(e["rate"] * 8) + "/day"] for e in pool(g, comp).values()]
    return table(["Id", "Name", "Role", "Skill", "Certificates", "Rate", "Per day"], rows) if rows else "Nobody available this week."


@cmd("Staff & training", "temps | hiretemp <T> <working days> | endtemp <E> | extendtemp <E> <days>", aliases=("agency",))
def cmd_temps(g, pid, comp, args, rest):
    """Temporary staff from an employment agency: available people and your current temps."""
    out = [header("%s - available now" % AGENCY), _show_pool(g, comp)]
    mine = temps(comp)
    if mine:
        out.append(header("Your temps"))
        out.append(table(["Id", "Name", "Role", "Rate", "From", "Until", "Worked"],
                         [[e["id"], e["name"], e["role"], money(e["temp"]["rate"]) + "/h", fmt_day(e["temp"]["start"]), fmt_day(e["temp"]["until"]),
                           "%d day(s)" % e["temp"].get("days_worked", 0)] for e in mine]))
    out.append("hiretemp <id> <working days, 1-%d>  |  endtemp <E>  |  extendtemp <E> <days>. They start the next working day; "
               "the agency bills every Friday. No notice period, no payroll tax." % MAX_DAYS)
    return "\n".join(out)


@cmd("Staff & training", "hiretemp <T> <working days>")
def cmd_hiretemp(g, pid, comp, args, rest):
    """Book someone from the employment agency for a number of working days."""
    need(len(args) >= 2, "Usage: hiretemp <T> <working days>  (see 'temps')")
    e = find(pool(g, comp), args[0], "agency worker")
    try:
        days = int(args[1])
    except ValueError:
        days = 0
    need(1 <= days <= MAX_DAYS, "Book 1 to %d working days" % MAX_DAYS)
    start = add_workdays(g.s["day"], 1)
    until = add_workdays(start, days - 1)
    del comp["temp_pool"][e["id"]]
    rate = e.pop("rate")
    e.update({"status": "pending", "start_day": start, "wage": round(rate * HOURS_MONTH), "last_contact": g.s["day"],
              "email": email_for(e["name"], domain_for(AGENCY)), "morale": 70,
              "temp": {"agency": AGENCY, "rate": rate, "start": start, "until": until, "days_unbilled": 0, "days_worked": 0}})
    comp["employees"][e["id"]] = e
    co.sent(g, comp, AGENCY, "Booking %s" % e["name"], "Please send %s (%s) from %s to %s." % (e["name"], e["role"], fmt_day(start), fmt_day(until)))
    return "%s (%s, skill %d) works for you from %s until %s (%d working days) at %s/hour, about %s in total + VAT. Plan them like your own staff (%s)." % (
        e["name"], e["role"], e["skill"], fmt_day(start), fmt_day(until), days, money(rate), money(rate * 8 * days), e["id"])


@cmd("Staff & training", "endtemp <E>")
def cmd_endtemp(g, pid, comp, args, rest):
    """End a temp's booking early: they leave after today."""
    need(args, "Usage: endtemp <E>")
    e = find(comp["employees"], args[0], "employee")
    need(e.get("temp"), "%s is not a temp. Use 'fire' for your own staff." % e["name"])
    if e["status"] == "pending":
        co.remove_employee(comp, e)
        return "Booking of %s cancelled before they started." % e["name"]
    e["temp"]["until"] = g.s["day"]
    return "%s leaves after today; the agency sends the last bill." % e["name"]


@cmd("Staff & training", "extendtemp <E> <working days>")
def cmd_extendtemp(g, pid, comp, args, rest):
    """Book a temp for more working days."""
    need(len(args) >= 2, "Usage: extendtemp <E> <working days>")
    e = find(comp["employees"], args[0], "employee")
    need(e.get("temp"), "%s is not a temp" % e["name"])
    try:
        days = int(args[1])
    except ValueError:
        days = 0
    need(1 <= days <= MAX_DAYS, "Extend by 1 to %d working days" % MAX_DAYS)
    e["temp"]["until"] = add_workdays(max(e["temp"]["until"], g.s["day"]), days)
    return "%s now stays until %s." % (e["name"], fmt_day(e["temp"]["until"]))
