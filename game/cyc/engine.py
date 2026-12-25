"""Game engine: holds the full game state and executes text commands for a
player. The same engine runs single player and the multiplayer host."""
import math
import random
import shlex

from . import data, world, company as co, contracts, taxes, bank, b2b, calc, VERSION
from .util import (c, money, fmt_day, table, header, bar, add_workdays, next_monday,
                   parse_day, is_workday, date_of, person_name, business_name, strip, add_months, days_too_late)

COMMANDS = {}
ALIASES = {}
CATEGORY_ORDER = ["Basics", "Mail & contacts", "Customers", "Requests & quotes", "Calculations", "Work orders & planning",
                  "Purchasing", "Staff & training", "Contracts & suppliers", "Technical fields", "Finance", "Bank & loans", "Taxes",
                  "Workshop", "Group & acquisitions",
                  "World & multiplayer"]


class GameError(Exception):
    pass


def need(cond, msg):
    if not cond:
        raise GameError(msg)


def cmd(category, usage, aliases=(), no_company=False):
    def deco(fn):
        name = fn.__name__[4:]
        fn.category, fn.usage, fn.no_company = category, usage, no_company
        COMMANDS[name] = fn
        for a in aliases:
            ALIASES[a] = name
        return fn
    return deco


CERT_SHORT = {"cert_electrical": "ELEC", "cert_plumbing": "PLMB", "cert_networking": "NET", "cert_solar": "SOLAR",
              "cert_battery": "BATT", "cert_ev": "EV", "cert_hvac": "HVAC", "cert_heatpump": "HP",
              "cert_security": "SEC", "cert_smarthome": "SMART", "cert_fgas": "FGAS", "cert_height": "HEIGHT"}


def kv_args(args):
    out, rest = {}, []
    for a in args:
        if "=" in a:
            k, v = a.split("=", 1)
            out[k.lower()] = v
        else:
            rest.append(a)
    return out, rest


def to_amount(text):
    t = text.lower().replace(",", "").replace("eur", "").strip()
    mult = 1
    if t.endswith("k"):
        mult, t = 1000, t[:-1]
    try:
        v = float(t) * mult
    except ValueError:
        raise GameError("'%s' is not an amount" % text)
    need(v > 0, "Amount must be positive")
    return round(v, 2)


def find(coll, key, what):
    k = key.upper()
    if k in coll:
        return coll[k]
    raise GameError("No %s '%s' found" % (what, key))


def match_city(name):
    for city in data.CITIES:
        if city.lower() == name.lower().replace("_", " "):
            return city
    raise GameError("Unknown city '%s'. Cities: %s" % (name, ", ".join(sorted(data.CITIES))))


class Game:
    def __init__(self, state=None, mode="single"):
        self.s = state or {"version": VERSION, "day": 0, "seq": {}, "players": {}, "companies": {},
                           "world": {}, "mode": mode}
        self.outq = []
        self.connected = set()
        self.on_save = None
        self.important = False
        world.init_world(self)
        for comp in self.s["companies"].values():
            co.ensure(comp)
            co.revoke_invalid_complaints(self, comp)
            co.rebalance(self, comp)
            if not comp.get("agenda_rebalanced"):
                comp["agenda_rebalanced"] = True          # once: close the gaps and arrange vans and equipment
                from . import provision
                provision.rebalance(self, comp)
            from . import b2b
            b2b.clean_rfqs(self, comp, quiet=True)

    # -------------------------------------------------------------- basics
    def new_id(self, prefix):
        n = self.s["seq"].get(prefix, 0) + 1
        self.s["seq"][prefix] = n
        return "%s%d" % (prefix, n)

    def out(self, pid, text):
        self.outq.append((pid, text))

    def drain(self):
        q, self.outq = self.outq, []
        return q

    def news(self, text, important=False):
        if important:
            self.important = True
        self.s["world"]["news"].append({"day": self.s["day"], "text": text})
        del self.s["world"]["news"][:-300]
        self.out(None, c("[NEWS %s] " % fmt_day(self.s["day"]), "cyan") + text)

    def company_event(self, comp, text, minor=False):
        comp["events"].append({"day": self.s["day"], "text": text, "minor": minor})
        if not minor:
            self.important = True

    def take_events(self, comp):
        out = "\n".join(e["text"] for e in comp["events"])
        comp["events"] = []
        return out

    def group(self, comp):
        return [x for x in self.s["companies"].values() if x["owner"] == comp["owner"]]

    def active(self, pid):
        p = self.s["players"].get(pid)
        if not p or not p["companies"]:
            return None
        if p["active"] not in p["companies"]:
            p["active"] = p["companies"][0]
        return self.s["companies"].get(p["active"])

    def add_player(self, name):
        pid = name.strip().lower()
        if pid not in self.s["players"]:
            self.s["players"][pid] = {"name": name.strip(), "companies": [], "active": None, "ready": False}
        return pid

    def create_company_for(self, pid, name, field, city, cash=50000):
        need(name.strip(), "Company name is required")
        need(field in data.ROOT_FIELDS, "Start in one of: %s" % ", ".join(data.ROOT_FIELDS))
        city = match_city(city)
        comp = co.new_company(self, pid, name.strip(), field, city, cash=cash)
        p = self.s["players"][pid]
        p["companies"].append(comp["id"])
        p["active"] = comp["id"]
        self.news("%s founded %s in %s (%s)." % (p["name"], comp["name"], city, data.FIELDS[field]["name"]))
        return comp

    # -------------------------------------------------------------- execution
    def execute(self, pid, line):
        line = line.strip()
        if not line:
            return ""
        try:
            args = shlex.split(line)
        except ValueError:
            args = line.split()
        name = args[0].lower()
        name = ALIASES.get(name, name)
        fn = COMMANDS.get(name)
        if not fn:
            return c("Unknown command '%s'. Type 'help'." % args[0], "red")
        comp = self.active(pid)
        if comp is None and not fn.no_company:
            return "You do not have a company yet. Create one: newcompany <name> | <field> | <city>\n" \
                   "Fields: electrical, plumbing, networking. Cities: %s" % ", ".join(sorted(data.CITIES))
        rest = line.split(None, 1)[1] if " " in line else ""
        try:
            return fn(self, pid, comp, args[1:], rest) or ""
        except GameError as e:
            return c(str(e), "red")
        except ValueError as e:
            return c("Invalid input: %s. Type 'help %s'." % (e, name), "red")

    def ready_status(self):
        pl = [p for pid, p in self.s["players"].items() if pid in self.connected and p["companies"]]
        return [p["name"] for p in pl if not p["ready"]]

    def _tick(self):
        """Simulate one day (and the weekend after a Friday)."""
        s = self.s
        while True:
            d = s["day"]
            for comp in list(s["companies"].values()):
                co.company_day(self, comp, d)
            world.world_day(self, d)
            s["day"] = d + 1
            if is_workday(s["day"]):
                break
        # only now, on the new day, can we see which jobs run into each other
        for comp in list(s["companies"].values()):
            co.resolve_overruns(self, comp)

    def _report(self, first):
        s = self.s
        multi = s["day"] - first > 3
        for pid, p in s["players"].items():
            p["ready"] = False
            parts = []
            for cid in p["companies"]:
                comp = s["companies"].get(cid)
                if not comp or not comp["events"]:
                    continue
                evs = comp["events"]
                if multi:
                    minor = [e for e in evs if e["minor"]]
                    evs = [e for e in evs if not e["minor"]]
                lines = [("  %s  " % c(fmt_day(e["day"])[4:], "dim") if multi else "  ") + e["text"] for e in evs]
                if multi and minor:
                    lines.append(c("  (+%d routine progress updates)" % len(minor), "dim"))
                parts.append(c("-- %s --" % comp["name"], "b") + "\n" + "\n".join(lines))
            unread = sum(1 for cid in p["companies"] for m in s["companies"][cid]["inbox"] if not m["read"])
            text = header("Report %s -> now %s" % (fmt_day(first), fmt_day(s["day"])))
            text += "\n" + ("\n".join(parts) if parts else "  Quiet.")
            if unread:
                text += "\n  " + c("%d unread e-mail(s) - type 'inbox'." % unread, "yellow")
            self.out(pid, text)
        for comp in s["companies"].values():
            comp["events"] = []
        if self.on_save:
            self.on_save()

    def advance(self, days=1):
        """Advance a number of working days and send one combined report."""
        first = self.s["day"]
        for _ in range(days):
            self._tick()
        self._report(first)

    def jump(self, max_days=30, until=None):
        """Fast-forward until something needs attention (or a date is reached)."""
        first = self.s["day"]
        for _ in range(max_days if until is None else 400):
            self.important = False
            self._tick()
            if until is not None:
                if self.s["day"] >= until:
                    break
            elif self.important:
                break
        self._report(first)
        return self.s["day"] - first

    def try_advance(self):
        """Multiplayer: advance when every connected player is ready."""
        players = [p for pid, p in self.s["players"].items() if pid in self.connected and p["companies"]]
        if not players or not all(p["ready"] for p in players):
            return False
        if all(p["ready"] == "jump" for p in players):
            self.jump()
        else:
            self.advance()
        return True

    # -------------------------------------------------------------- offers
    def npc_answer(self, of):
        buyer = self.s["companies"].get(of["buyer"])
        biz = self.s["world"]["market"].get(of["target"])
        if not buyer or not biz:
            of["status"] = "declined"
            return
        ratio = of["price"] / float(biz["asking"])
        if ratio >= 0.97:
            self._buy_npc(buyer, biz, of["price"], of)
        elif ratio >= 0.8:
            of["status"] = "countered"
            of["counter"] = int(biz["asking"] * random.uniform(0.9, 0.98) / 1000) * 1000
            co.mail(self, buyer, "Owner of %s" % biz["name"], "Re: your offer %s" % of["id"],
                    "Thanks for your offer of %s. I would sell for %s. (accept %s / counter %s <price> / decline %s)" % (
                        money(of["price"]), money(of["counter"]), of["id"], of["id"], of["id"]))
            self.company_event(buyer, "OFFER %s: owner of %s counters with %s." % (of["id"], biz["name"], money(of["counter"])))
        else:
            of["status"] = "declined"
            co.mail(self, buyer, "Owner of %s" % biz["name"], "Re: your offer %s" % of["id"],
                    "Your offer of %s is an insult to what I built. Not interested." % money(of["price"]))
            self.company_event(buyer, "OFFER %s for %s was refused." % (of["id"], biz["name"]))

    def _buy_npc(self, buyer, biz, price, of):
        if buyer["cash"] < price:
            of["status"] = "failed"
            self.company_event(buyer, c("DEAL FAILED", "red") + " Not enough cash to buy %s." % biz["name"])
            return
        co.ledger(self, buyer, -price, "Acquisition %s" % biz["name"])
        del self.s["world"]["market"][biz["id"]]
        new = co.company_from_market(self, buyer["owner"], biz)
        new["parent"] = buyer["id"]
        self.s["players"][buyer["owner"]]["companies"].append(new["id"])
        of["status"] = "accepted"
        self.company_event(buyer, c("ACQUIRED", "green", "b") + " You bought %s (%s). Use 'switch %s' to manage it." % (new["name"], new["id"], new["id"]))
        self.news(c("ACQUISITION", "magenta", "b") + " %s bought %s for %s." % (buyer["name"], biz["name"], money(price)))

    def _transfer_company(self, of, price):
        target = self.s["companies"][of["target"]]
        buyer = self.s["companies"][of["buyer"]]
        need(buyer["cash"] >= price, "%s does not have %s in cash" % (buyer["name"], money(price)))
        seller_pid = target["owner"]
        seller = self.s["players"][seller_pid]
        co.ledger(self, buyer, -price, "Acquisition %s" % target["name"])
        seller["companies"].remove(target["id"])
        if seller["companies"]:
            receiver = self.s["companies"][seller["companies"][0]]
            co.ledger(self, receiver, price, "Sale of %s" % target["name"])
        else:
            field = next((f for f in target["fields"] if f in data.ROOT_FIELDS), "electrical")
            receiver = co.new_company(self, seller_pid, "%s Ventures" % seller["name"], field, target["hq"], cash=price)
            seller["companies"].append(receiver["id"])
        seller["active"] = seller["companies"][0]
        target["owner"] = buyer["owner"]
        target["parent"] = buyer["id"]
        self.s["players"][buyer["owner"]]["companies"].append(target["id"])
        of["status"] = "accepted"
        for o in self.s["world"]["offers"].values():
            if o["target"] == target["id"] and o["status"] in ("pending", "countered"):
                o["status"] = "declined"
        self.news(c("ACQUISITION", "magenta", "b") + " %s (%s) bought %s from %s for %s!" % (
            buyer["name"], self.s["players"][buyer["owner"]]["name"], target["name"], seller["name"], money(price)))
        self.out(seller_pid, c("You sold %s for %s. The money went to %s." % (target["name"], money(price), receiver["name"]), "green"))
        self.out(buyer["owner"], c("You now own %s. Use 'switch %s'." % (target["name"], target["id"]), "green"))


# ======================================================================= BASICS
@cmd("Basics", "help [command|category]", aliases=("?", "h"), no_company=True)
def cmd_help(g, pid, comp, args, rest):
    if args:
        q = args[0].lower()
        q = ALIASES.get(q, q)
        if q in COMMANDS:
            fn = COMMANDS[q]
            return "%s\n  %s" % (c(fn.usage, "b"), (fn.__doc__ or "").strip())
        cats = [cat for cat in CATEGORY_ORDER if cat.lower().startswith(q)]
        if cats:
            return "\n".join(_help_cat(cats[0]))
        return "No help for '%s'" % args[0]
    out = [header("Control your Company - commands"),
           "Type 'help <command>' for details, 'guide' for a walkthrough. IDs are case-insensitive."]
    for cat in CATEGORY_ORDER:
        out += _help_cat(cat)
    return "\n".join(out)


def _help_cat(cat):
    out = [c(cat, "yellow", "b")]
    for name, fn in sorted(COMMANDS.items()):
        if fn.category == cat:
            out.append("  %-42s %s" % (fn.usage, (fn.__doc__ or "").strip().split("\n")[0]))
    return out


@cmd("Basics", "guide", no_company=True)
def cmd_guide(g, pid, comp, args, rest):
    """Quick walkthrough of how to run your company."""
    return "\n".join([
        header("How to run your company"),
        "1. Read your mail ('inbox', 'read <id>'). Customers send quote requests (R...).",
        "2. 'estimate R1' shows labour, product cost, lead time and a fair price.",
        "3. 'quote R1 3500 start=+12' sends a quote. Customers accept, haggle or refuse.",
        "   Counter offers: 'quote accept Q1', 'quote counter Q1 3300' or 'quote withdraw Q1'.",
        "   Not interested? 'refuse R1'.",
        "4. An accepted quote becomes a work order (WO...). Plan it:",
        "   'order WO1' (materials, real delivery times!), 'assign WO1 E1 E2', 'vehicle WO1 V1',",
        "   'schedule WO1 +10', 'notify WO1' (tell the customer), 'brief WO1' (tell the crew).",
        "   'plan WO1' shows a checklist, 'calendar' the next two weeks.",
        "5. 'end' finishes the day. Work happens, deliveries arrive, customers reply.",
        "6. Done? 'invoice WO1'. Payments arrive later: 'payments', 'process'. Pay suppliers: 'bills', 'pay all'.",
        "7. Grow: 'jobmarket'/'hire', 'courses'/'train', 'shop', 'fields'/'unlock' new branches,",
        "   'market'/'offer' to buy businesses, 'found' a sister company, 'tenders' for public work.",
        "8. Watch 'news' and 'regs': regulations and products change over time.",
        "   Suppliers mail you a year before a product is discontinued.",
        "9. Recurring income: 'contract offer' maintenance contracts. Save money: 'suppliers' and",
        "   'supplier contract' for discounts. All contracts end one month after notice.",
        "10. Taxes: VAT every quarter, payroll tax every month, corporate tax every year.",
        "   'taxes', 'tax file all', 'tax pay all' - or 'accountant on'. Being late costs fines.",
        "11. Staff can slack off: watch for LOW OUTPUT, use 'review', 'visit' and 'talk'.",
        "   Dismissal ('fire') and resignations take one month notice.",
        "12. Short on time? 'jump' skips to the next moment that needs you, 'jump +10' or 'wait 5'.",
        "13. Calculations: 'calc new R1' builds a costed quote (labour, travel, products, site costs).",
        "   Change lines, rate, markup, start and valid-until date, then 'calc send CA1'. 'calcs' lists them.",
        "   Customers sometimes answer after your price expired and still want it:",
        "   'calc honour CA1', 'calc requote CA1 <price>' or 'calc decline CA1'.",
        "14. Some customers ask several companies (COMPETITIVE): the lowest good offer wins.",
        "   Ask contractors or other players to quote for your work: 'rfq list', 'rfq WO1 SUB1', 'rfq accept RFQ1'.",
        "15. The bank: 'bank' shows the central bank rate, your rating and loan offers.",
        "   'loan 20000 fixed3' (fixed or variable rate), 'repay LN1 all'. Over your overdraft limit too long",
        "   means a bankruptcy hearing - 'bank talk postpone|holiday|overdraft|restructure' may save you.",
        "16. 'map' shows the Republic of Kaldoria; 'map Port Avelin' a city with districts and streets.",
        "   Apartments on high floors and city-centre parking cost extra time on site.",
    ])


@cmd("Basics", "status", aliases=("dash", "dashboard", "s"))
def cmd_status(g, pid, comp, args, rest):
    """Dashboard of your active company."""
    day = g.s["day"]
    wos = comp["workorders"].values()
    cnt = lambda st: sum(1 for w in wos if w["status"] == st)
    lines = [header("%s  [%s]  %s" % (comp["name"], comp["id"], fmt_day(day))),
             "Cash %s   Loans %s   Reputation %s %d   HQ %s" % (
                 c(money(comp["cash"]), "green" if comp["cash"] >= 0 else "red"), money(comp["loan"]),
                 bar(comp["reputation"]), comp["reputation"], comp["hq"]),
             "Fields: %s" % ", ".join(data.FIELDS[f]["name"] for f in comp["fields"]),
             "Staff %d   Vehicles %d   Customers %d" % (
                 len(comp["employees"]), len(comp["vehicles"]), len(comp["customers"])),
             "Requests open %d   Quotes waiting %d   Counter offers %d" % (
                 sum(1 for r in comp["requests"].values() if r["status"] == "open"),
                 sum(1 for q in comp["quotes"].values() if q["status"] == "pending"),
                 sum(1 for q in comp["quotes"].values() if q["status"] == "countered")),
             "Work orders: planning %d, scheduled %d, in progress %d, to invoice %d" % (
                 cnt("planning"), cnt("scheduled"), cnt("in_progress"), cnt("completed"))]
    alerts = []
    unread = sum(1 for m in comp["inbox"] if not m["read"])
    if unread:
        alerts.append("%d unread e-mail(s)" % unread)
    if comp["deposits"]:
        alerts.append("%d payment(s) to process" % len(comp["deposits"]))
    due = [b for b in comp["bills"].values() if b["status"] == "unpaid" and b["due"] <= day + 5]
    if due:
        alerts.append("%d supplier bill(s) due soon/overdue" % len(due))
    for w in wos:
        if w["status"] in ("scheduled", "in_progress") and w["scheduled"] is not None and w["scheduled"] <= day + 3:
            bl, _, _ = co.wo_blockers(g, comp, w, max(day, w["scheduled"]))
            if bl:
                alerts.append("%s problem: %s" % (w["id"], bl[0]))
        if w["status"] == "planning" and min(w["promised"], add_months(co.wanted_day(w), 1)) <= day + 10:
            alerts.append("%s not scheduled yet (promised %s)" % (w["id"], fmt_day(w["promised"])))
    if credit_hold(g, comp):
        alerts.append("CREDIT HOLD - pay overdue bills")
    t = taxes.state(comp)
    for r in t["returns"].values():
        if r["status"] == "open" and r["deadline"] <= day + 14:
            alerts.append("Tax return %s (%s) must be filed by %s" % (r["id"], r["label"], fmt_day(r["deadline"])))
    for b in t["bills"].values():
        if b["status"] == "unpaid" and b["due"] <= day + 7:
            alerts.append("Tax bill %s %s due %s" % (b["id"], money(b["amount"]), fmt_day(b["due"])))
    for mc in comp["contracts"].values():
        if mc["status"] == "countered":
            alerts.append("Maintenance contract %s: customer counter offer" % mc["id"])
    from . import commands_customer as ccu
    for w in comp["workorders"].values():
        r = ccu.open_request(w)
        if r:
            alerts.append("%s: customer asks for %s %s - 'reschedule %s accept|decline'" % (w["id"], fmt_day(r["day"]), ccu._clock(r["hour"]), w["id"]))
    for q in comp["quotes"].values():
        if q["status"] == "late":
            alerts.append("Quote %s: customer wants the expired price - honour/requote/decline by %s" % (q["id"], fmt_day(q["late_deadline"])))
    for rq in comp["rfqs"].values():
        if rq["status"] == "quoted":
            alerts.append("RFQ %s: %s quoted %s - 'rfq accept %s'" % (rq["id"], rq["name"], money(rq["price"]), rq["id"]))
    bk = bank.state(comp)
    if bk["hearing"] is not None:
        alerts.insert(0, c("BANKRUPTCY HEARING on %s - get cash in or 'bank talk postpone'" % fmt_day(bk["hearing"]), "red", "b"))
    elif bk["warning"] is not None:
        alerts.insert(0, c("Bank warning: you are over your overdraft limit - see 'bank'", "red"))
    for cl in comp["calcs"].values():
        if cl["status"] == "draft" and comp["requests"][cl["request"]]["status"] == "open" and cl["due"] <= day + 2:
            alerts.append("Calculation %s must be sent by %s" % (cl["id"], fmt_day(cl["due"])))
    for e in comp["employees"].values():
        if e.get("leaving") is not None:
            alerts.append("%s leaves on %s%s" % (e["name"], fmt_day(e["leaving"]), " (resigned)" if e.get("resigned") else ""))
    lines.append("Maintenance contracts: %d active (%s/month)" % (
        sum(1 for m in comp["contracts"].values() if m["status"] in ("active", "terminating")),
        money(sum(m["fee"] for m in comp["contracts"].values() if m["status"] in ("active", "terminating")))))
    if alerts:
        lines.append(c("Attention:", "yellow", "b"))
        lines += ["  - " + a for a in alerts[:12]]
    if g.s["mode"] == "multi":
        waiting = g.ready_status()
        lines.append(c("Waiting for to end the day: %s" % (", ".join(waiting) or "nobody"), "dim"))
    return "\n".join(lines)


def credit_hold(g, comp):
    return co.credit_hold(g, comp)


@cmd("Basics", "time", no_company=True)
def cmd_time(g, pid, comp, args, rest):
    """Show the current date."""
    return "Today is %s (day %d)." % (fmt_day(g.s["day"]), g.s["day"])


@cmd("Basics", "end", aliases=("next", "e", "endday"))
def cmd_end(g, pid, comp, args, rest):
    """Finish your day. In multiplayer the day advances when everybody is ready."""
    if g.s["mode"] == "single":
        g.advance()
        return ""
    g.s["players"][pid]["ready"] = True
    if g.try_advance():
        return ""
    waiting = g.ready_status()
    g.out(None, c("%s is ready to end the day. Waiting for: %s" % (g.s["players"][pid]["name"], ", ".join(waiting)), "dim"))
    return "You are ready. Waiting for: %s ('unready' to keep working)" % ", ".join(waiting)


@cmd("Basics", "jump [date|+N]", aliases=("skip", "ff", "fastforward"))
def cmd_jump(g, pid, comp, args, rest):
    """Speed up time: skip ahead to the next moment that needs you, or to a date."""
    if args:
        until = parse_day(args[0], g.s["day"])
        need(until > g.s["day"], "Pick a date in the future")
        need(g.s["mode"] == "single", "In multiplayer use 'jump' without a date (everyone votes).")
        g.jump(until=until)
        return ""
    if g.s["mode"] == "single":
        n = g.jump()
        return c("(jumped %d day(s))" % n, "dim")
    g.s["players"][pid]["ready"] = "jump"
    if g.try_advance():
        return ""
    waiting = g.ready_status()
    g.out(None, c("%s wants to jump ahead. Waiting for: %s (the jump happens when everyone typed 'jump')" % (
        g.s["players"][pid]["name"], ", ".join(waiting)), "dim"))
    return "You voted to jump ahead. Waiting for: %s" % ", ".join(waiting)


@cmd("Basics", "unready")
def cmd_unready(g, pid, comp, args, rest):
    """Take back your 'end' in multiplayer."""
    g.s["players"][pid]["ready"] = False
    return "You are no longer ready."


@cmd("Basics", "wait <days>")
def cmd_wait(g, pid, comp, args, rest):
    """Single player: let several working days pass at once, with one combined report."""
    need(g.s["mode"] == "single", "In multiplayer use 'end' or 'jump' (everyone has to agree).")
    n = int(args[0]) if args else 1
    need(1 <= n <= 60, "Wait between 1 and 60 days")
    g.advance(n)
    return ""


@cmd("Basics", "newcompany <name> | <field> | <city>", no_company=True)
def cmd_newcompany(g, pid, comp, args, rest):
    """Start your first company (only when you have none)."""
    need(comp is None, "You already have a company. Use 'found' to start a sister company.")
    parts = [p.strip() for p in rest.split("|")]
    need(len(parts) == 3, "Usage: newcompany <name> | <field> | <city>")
    new = g.create_company_for(pid, parts[0], parts[1].lower(), parts[2])
    return "Welcome to %s! Type 'guide' to get started." % new["name"]


# ======================================================================= MAIL
@cmd("Mail & contacts", "inbox [all]", aliases=("mail",))
def cmd_inbox(g, pid, comp, args, rest):
    """List your e-mail. Unread mail is marked with *."""
    mails = comp["inbox"] if args and args[0] == "all" else [m for m in comp["inbox"] if not m["read"]] or comp["inbox"][-10:]
    rows = [[("*" if not m["read"] else " ") + m["id"], fmt_day(m["day"])[4:], m["from"][:30], m["subject"]] for m in mails[-40:]]
    return table(["ID", "Date", "From", "Subject"], rows) if rows else "Your inbox is empty."


@cmd("Mail & contacts", "read <mail-id|all>")
def cmd_read(g, pid, comp, args, rest):
    """Read an e-mail ('read all' marks everything read)."""
    need(args, "Usage: read <mail-id>")
    if args[0].lower() == "all":
        for m in comp["inbox"]:
            m["read"] = True
        return "All mail marked as read."
    m = next((m for m in comp["inbox"] if m["id"] == args[0].upper()), None)
    need(m, "No mail %s" % args[0])
    m["read"] = True
    return "%s\nFrom: %s\nDate: %s\n\n%s" % (c(m["subject"], "b"), m["from"], fmt_day(m["day"]), m["body"])


@cmd("Mail & contacts", "outbox")
def cmd_outbox(g, pid, comp, args, rest):
    """E-mails and messages you sent."""
    rows = [[m["id"], fmt_day(m["day"])[4:], m["to"][:30], m["subject"]] for m in comp["outbox"][-25:]]
    return table(["ID", "Date", "To", "Subject"], rows) if rows else "Nothing sent yet."


@cmd("Mail & contacts", "email <CU|E|staff> <template|text...>")
def cmd_email(g, pid, comp, args, rest):
    """E-mail a customer or staff. Customer templates: schedule <WO>, followup <Q>, reminder <INV>, promo, thanks <WO>, or free text."""
    need(len(args) >= 2, "Usage: email <customer|employee|staff> <template or text>")
    to = args[0].upper()
    text = rest.split(None, 1)[1] if len(rest.split(None, 1)) > 1 else ""
    if to == "STAFF" or to in comp["employees"]:
        return _message_staff(g, comp, to, text)
    cust = find(comp["customers"], to, "customer")
    t = args[1].lower()
    if t == "schedule":
        need(len(args) > 2, "email <CU> schedule <WO>")
        return cmd_notify(g, pid, comp, [args[2]], "")
    if t == "followup":
        need(len(args) > 2, "email <CU> followup <Q>")
        q = find(comp["quotes"], args[2], "quote")
        need(q["status"] == "pending", "Only pending quotes can be followed up")
        need(not q.get("followed_up"), "You already followed up on this quote")
        q["followed_up"] = True
        co.sent(g, comp, cust["email"], "Following up on quote %s" % q["id"], "Do you have any questions about our quote?")
        return "Follow-up sent. Customers appreciate attention (slightly better chance)."
    if t in ("reminder", "remind"):
        need(len(args) > 2, "email <CU> reminder <INV>")
        return cmd_remind(g, pid, comp, [args[2]], "")
    if t == "promo":
        need(g.s["day"] - cust.get("last_promo", -99) >= 20, "You mailed this customer a promotion recently")
        cust["last_promo"] = g.s["day"]
        co.sent(g, comp, cust["email"], "Our services", "Did you know we also do %s?" % ", ".join(data.FIELDS[f]["name"] for f in comp["fields"]))
        if random.random() < 0.2:
            jid = co._pick_job(comp, cust["type"], g, comp["fields"])
            if jid:
                r = co.new_request(g, comp, cust["id"], jid, source="promo mail")
                return "Promotion sent. %s replied with a request: %s!" % (cust["name"], r["id"])
        return "Promotion sent to %s." % cust["name"]
    if t == "thanks":
        need(len(args) > 2, "email <CU> thanks <WO>")
        wo = find(comp["workorders"], args[2], "work order")
        need(wo["status"] in ("completed", "invoiced", "paid") and not wo.get("thanked"), "Nothing to thank for (or already done)")
        wo["thanked"] = True
        comp["reputation"] = min(100, comp["reputation"] + 0.5)
        co.sent(g, comp, cust["email"], "Thank you", "Thank you for choosing %s!" % comp["name"])
        return "Thank-you mail sent. Reputation +0.5."
    co.sent(g, comp, cust["email"], text[:40], text)
    return "E-mail sent to %s <%s>." % (cust["contact"], cust["email"])


def _message_staff(g, comp, to, text):
    need(text, "Write a message")
    targets = [e for e in comp["employees"].values() if e["status"] == "active"] if to == "STAFF" else [comp["employees"][to]]
    for e in targets:
        if g.s["day"] - e.get("last_contact", -99) >= 3:
            e["morale"] = min(100, e["morale"] + 2)
        e["last_contact"] = g.s["day"]
        co.sent(g, comp, e["name"], "Message", text)
    return "Message sent to %s." % (", ".join(e["name"] for e in targets) or "nobody")


@cmd("Mail & contacts", "msg <E|staff> <text>", aliases=("message",))
def cmd_msg(g, pid, comp, args, rest):
    """Send a message to a worker or all staff (keeps morale up)."""
    need(len(args) >= 2, "Usage: msg <employee|staff> <text>")
    to = args[0].upper()
    need(to == "STAFF" or to in comp["employees"], "No employee %s" % args[0])
    return _message_staff(g, comp, to, rest.split(None, 1)[1])


@cmd("Mail & contacts", "call <CU|E|INV>", aliases=("phone",))
def cmd_call(g, pid, comp, args, rest):
    """Phone a customer (feedback on quotes, repeat work, or payment when they owe you), an employee (status, morale) or call about an overdue invoice."""
    need(args, "Usage: call <customer|employee|invoice>")
    key = args[0].upper()
    day = g.s["day"]
    from . import commands_customer
    if key in comp["invoices"]:
        return commands_customer.payment_call(g, comp, comp["invoices"][key])
    if key in comp["customers"] and commands_customer.overdue(comp, key, day):
        return COMMANDS["paycall"](g, pid, comp, [key], key)
    if key in comp["employees"]:
        e = comp["employees"][key]
        if day - e.get("last_contact", -99) >= 5:
            e["morale"] = min(100, e["morale"] + 3)
        e["last_contact"] = day
        jobs = [w for w in comp["workorders"].values() if key in w["crew"] and w["status"] in ("scheduled", "in_progress", "planning")]
        t = e.get("training")
        mood = "great" if e["morale"] > 75 else "fine" if e["morale"] > 50 else "not happy" if e["morale"] > 30 else "fed up"
        msg = "%s: 'I'm feeling %s.%s%s'" % (e["name"], mood,
                                          (" Assigned to %s." % ", ".join(w["id"] for w in jobs)) if jobs else " I have no jobs planned.",
                                          (" Training %s until %s." % (data.COURSES[t["course"]]["name"], fmt_day(t["end"]))) if t else "")
        if e["status"] == "pending":
            msg = "%s: 'Looking forward to starting on %s!'" % (e["name"], fmt_day(e["start_day"]))
        elif e.get("slacking") and random.random() < 0.3:
            msg += " ...they sound distracted. Something seems off - maybe check their work ('review %s')." % e["id"]
        return msg
    cust = find(comp["customers"], key, "customer or employee")
    quotes = [q for q in comp["quotes"].values() if comp["requests"][q["request"]]["customer"] == cust["id"]
              and q["status"] in ("pending", "countered")]
    if quotes:
        q = quotes[0]
        req = comp["requests"][q["request"]]
        ratio = q["price"] / co.customer_budget(g, comp, req)
        q["followed_up"] = True
        if ratio <= 0.9:
            hint = "Your price looks good to us, we will decide soon."
        elif ratio <= 1.0:
            hint = "It is about what we expected."
        elif ratio <= 1.12:
            hint = "Honestly, it is a bit above our budget."
        else:
            hint = "That price is far more than we had in mind."
        if days_too_late(q["start"], req["desired"]):
            hint += " And the start date is more than a month after the date we asked for; that is too long for us."
        return "%s (%s) about %s: '%s'" % (cust["contact"], cust["name"], q["id"], hint)
    need(day - cust["last_call"] >= 10, "You called %s recently. Give them some time." % cust["name"])
    cust["last_call"] = day
    chance = 0.15 + 0.1 * min(cust["jobs_done"], 3) + (0.1 if (cust["satisfaction"] or 0) > 75 else 0)
    if random.random() < chance:
        jid = co._pick_job(comp, cust["type"], g, comp["fields"])
        if jid:
            r = co.new_request(g, comp, cust["id"], jid, source="phone call")
            return "%s: 'Good that you called! We actually need a %s.' New request %s." % (cust["contact"], data.JOBS[jid]["name"], r["id"])
    return "%s: 'Nothing at the moment, but thanks for calling.'" % cust["contact"]


# ======================================================================= CUSTOMERS
def customer_matches(cu, text):
    """Search on customer number (CU12 or 12), name, city, street, contact, e-mail or phone."""
    t = text.strip().lower()
    if not t:
        return True
    num = t[2:] if t.startswith("cu") and t[2:].isdigit() else t
    if num.isdigit():
        return cu["id"].lower() == "cu" + num
    return t in " ".join(str(cu.get(k) or "") for k in ("id", "name", "city", "street", "contact", "email", "phone")).lower()


@cmd("Customers", "customers [search]")
def cmd_customers(g, pid, comp, args, rest):
    """List customers; search on customer number (CU12 or 12), name, city, street, contact or phone."""
    text = rest
    rows = [[cu["id"], cu["name"][:24], cu["type"][:4], cu["city"], cu["contact"][:18], cu["email"], cu["phone"], cu["jobs_done"]]
            for cu in comp["customers"].values() if customer_matches(cu, text)]
    if not rows:
        return "No customer matches '%s'." % text
    return table(["ID", "Name", "Type", "City", "Contact", "E-mail", "Phone", "Jobs"], rows)


@cmd("Customers", "customer <CU> | customer add|edit ...")
def cmd_customer(g, pid, comp, args, rest):
    """Show a customer, or: customer add name="..." type=consumer|business city=... [street= building=house|apartment|office|industrial floor= contact= email= phone= notes=]; customer edit <CU> key=value"""
    need(args, "Usage: customer <id> | customer add ... | customer edit <id> ...")
    if args[0].lower() == "add":
        kv, _ = kv_args(args[1:])
        need("name" in kv and "city" in kv, 'Usage: customer add name="Jan de Vries" type=consumer city=Brightwater street="Mill Lane 4" contact="Jan" email=jan@mail.nl phone=06-12345678')
        ctype = kv.get("type", "consumer").lower()
        need(ctype in ("consumer", "business"), "type must be consumer or business")
        cu = co.add_customer(g, comp, kv["name"], ctype, match_city(kv["city"]), contact=kv.get("contact"),
                             email=kv.get("email"), tel=kv.get("phone"), addr=kv.get("street"), notes=kv.get("notes", ""),
                             building=kv.get("building"), floor=int(kv.get("floor", 0)))
        return "Customer %s created: %s, %s, %s." % (cu["id"], cu["name"], cu["street"], cu["city"])
    if args[0].lower() == "edit":
        need(len(args) >= 3, "Usage: customer edit <CU> key=value ...")
        cu = find(comp["customers"], args[1], "customer")
        kv, _ = kv_args(args[2:])
        for k, v in kv.items():
            need(k in ("name", "contact", "email", "phone", "street", "city", "notes", "type"), "Cannot edit '%s'" % k)
            cu[k] = match_city(v) if k == "city" else v
        return "Customer %s updated." % cu["id"]
    cu = find(comp["customers"], args[0], "customer")
    lines = [header("%s (%s)" % (cu["name"], cu["id"])),
             "Type: %s   Contact: %s" % (cu["type"], cu["contact"]),
             "Address: %s, %s (%d km from HQ)" % (cu["street"], cu["city"], world.distance(comp["hq"], cu["city"])),
             "Building: %s%s   District: %s%s" % (cu.get("building") or "-", ", floor %d" % cu["floor"] if cu.get("floor") else "",
                                                cu.get("district") or "-", "  (city centre: parking takes time)" if cu.get("centre") else ""),
             "E-mail: %s   Phone: %s" % (cu["email"], cu["phone"]),
             "Jobs done: %d   Last satisfaction: %s   Notes: %s" % (cu["jobs_done"], cu["satisfaction"] if cu["satisfaction"] is not None else "-", cu["notes"] or "-")]
    reqs = [r for r in comp["requests"].values() if r["customer"] == cu["id"]]
    if reqs:
        lines.append("Requests: " + ", ".join("%s %s (%s)" % (r["id"], data.JOBS[r["job"]]["name"], r["status"]) for r in reqs[-8:]))
    return "\n".join(lines)


@cmd("Customers", "prospect [city]")
def cmd_prospect(g, pid, comp, args, rest):
    """Cold-call businesses for new work (3 per day)."""
    need(comp["prospects_today"] < 3, "You made enough cold calls today. Try again tomorrow.")
    comp["prospects_today"] += 1
    city = match_city(args[0]) if args else None
    if random.random() < 0.22 + comp["reputation"] / 500.0:
        cu = co.random_customer(g, comp, "business", city)
        jid = co._pick_job(comp, "business", g, comp["fields"])
        if jid:
            r = co.new_request(g, comp, cu["id"], jid, source="prospecting")
            return "Success! %s (%s) wants a quote for %s. New customer %s, request %s." % (cu["name"], cu["city"], data.JOBS[jid]["name"], cu["id"], r["id"])
    return random.choice(["'We already have a regular installer.'", "'Call back next quarter.'", "'Not interested, thanks.'",
                          "Voicemail. Nobody called back.", "'Send us a brochure.' (that never leads anywhere)"])


@cmd("Customers", "advertise <amount>")
def cmd_advertise(g, pid, comp, args, rest):
    """Run an advertising campaign: more incoming requests (EUR 150 per day)."""
    need(args, "Usage: advertise <amount>")
    amt = to_amount(args[0])
    need(amt >= 300, "Minimum campaign is EUR 300")
    need(comp["cash"] >= amt, "Not enough cash")
    days = int(amt / 150)
    comp["advert_until"] = max(comp["advert_until"], g.s["day"]) + days
    co.ledger(g, comp, -amt, "Advertising", pl="cost")
    return "Campaign running until %s." % fmt_day(comp["advert_until"])


# ======================================================================= REQUESTS & QUOTES
@cmd("Requests & quotes", "requests [all]", aliases=("reqs",))
def cmd_requests(g, pid, comp, args, rest):
    """List quote requests."""
    show_all = args and args[0] == "all"
    rows = []
    for r in comp["requests"].values():
        if not show_all and r["status"] != "open":
            continue
        cu = comp["customers"][r["customer"]]
        m = g.s["world"]["products"].get(r["model"]) if r["model"] else None
        kind = c("competitive", "magenta") if r.get("lead") else c("RFQ", "magenta") if r.get("rfq") else ""
        more = len(r.get("extras") or [])
        rows.append([r["id"], cu["name"][:20], cu["city"], data.JOBS[r["job"]]["name"][:26] + (c(" +%d" % more, "cyan") if more else ""), (m["name"] if m else "-"),
                     fmt_day(r["desired"])[4:], fmt_day(r["expires"])[4:], r["status"], kind])
    return table(["ID", "Customer", "City", "Job", "Wished system", "Wants start", "Quote before", "Status", ""], rows) if rows else "No open requests. Try 'prospect', 'advertise' or calling customers."


@cmd("Requests & quotes", "request <R> | request add <CU> <job> [model]")
def cmd_request(g, pid, comp, args, rest):
    """Show a request, or register one yourself (e.g. after a phone call)."""
    need(args, "Usage: request <id>")
    if args[0].lower() == "add":
        need(len(args) >= 3, "Usage: request add <customer> <job-id> [model]   (see 'jobs')")
        cu = find(comp["customers"], args[1], "customer")
        need(args[2] in data.JOBS, "Unknown job '%s' (see 'jobs')" % args[2])
        model = find(g.s["world"]["products"], args[3], "product")["id"] if len(args) > 3 else None
        r = co.new_request(g, comp, cu["id"], args[2], source="manual", model_id=model)
        return "Request %s registered for %s." % (r["id"], cu["name"])
    return cmd_estimate(g, pid, comp, args, rest)


@cmd("Requests & quotes", "refuse <R> [reason]")
def cmd_refuse(g, pid, comp, args, rest):
    """Politely decline a request."""
    need(args, "Usage: refuse <request> [reason]")
    r = find(comp["requests"], args[0], "request")
    need(r["status"] == "open", "Request is not open")
    r["status"] = "refused"
    cu = comp["customers"][r["customer"]]
    reason = " ".join(args[1:]) or "we cannot take on this job at the moment"
    co.sent(g, comp, cu["email"], "Re: request %s" % r["id"], "Unfortunately %s. Kind regards, %s" % (reason, comp["name"]))
    return "Request %s declined; %s was informed." % (r["id"], cu["name"])


@cmd("Requests & quotes", "estimate <R> [model]", aliases=("est",))
def cmd_estimate(g, pid, comp, args, rest):
    """Cost breakdown, lead time and requirement check for a request."""
    need(args, "Usage: estimate <request> [model]")
    r = find(comp["requests"], args[0], "request")
    job = data.JOBS[r["job"]]
    cu = comp["customers"][r["customer"]]
    model = g.s["world"]["products"].get(args[1].upper()) if len(args) > 1 else g.s["world"]["products"].get(r["model"])
    if job["system"] and not model:
        model = world.newest_model(g, job["system"])
    day = g.s["day"]
    dist = world.distance(comp["hq"], cu["city"])
    lines = [header("Request %s - %s" % (r["id"], job["name"])),
             "Customer: %s (%s), %s, %s - %d km" % (cu["name"], cu["type"], cu["street"], cu["city"], dist),
             "Contact: %s, %s, %s" % (cu["contact"], cu["email"], cu["phone"]),
             "Wants start around %s; quote before %s; status %s; source %s" % (fmt_day(r["desired"]), fmt_day(r["expires"]), r["status"], r["source"]),
             "Labour: %d h, minimum crew %d, vehicle cargo class %d" % (data.job_hours(r["job"], r["qty"]), job["crew"], job["cargo"])]
    if cu.get("building"):
        lines.insert(2, "Site: %s%s, %s district%s" % (cu["building"], " (floor %d)" % cu["floor"] if cu.get("floor") else "",
                                                       cu.get("district", "?"), ", city centre (parking!)" if cu.get("centre") else ""))
    if r.get("lead"):
        ld = g.s["world"]["leads"].get(r["lead"])
        lines.append(c("COMPETITIVE: the customer also asked other companies. Decision on %s - lowest good offer wins." % (
            fmt_day(ld["deadline"]) if ld else "?"), "magenta"))
    if r.get("rfq"):
        lines.append(c("RFQ: another company asks you to quote as subcontractor. They decide when you quote.", "magenta"))
    from . import supply
    items = co.request_items(r)
    if len(items) > 1:
        lines.append(c("COMBINED ORDER: %d jobs in one quote (one total price)." % len(items), "cyan"))
    if r.get("note"):
        lines.append("Customer note: %s" % r["note"])
    prod = mat = labour_cost = 0
    hours_all, days_all, lead = 0, 0.0, 2
    models = [model["id"] if model else None] + [None] * (len(items) - 1)
    for k, it in enumerate(items):
        j = data.JOBS[it["job"]]
        m = model if k == 0 else (g.s["world"]["products"].get(it["model"]) if it["model"] else None)
        if k and j["system"] and (not m or m["status"] == "discontinued"):
            m = world.successor(g, m) if m else world.newest_model(g, j["system"])
        models[k] = m["id"] if m else None
        h = data.job_hours(it["job"], it["qty"])
        hours_all += h
        days_all += h / (8.0 * j["crew"])
        mt = data.job_materials(it["job"], it["qty"])
        mat += mt
        labour_cost += h * 32
        if len(items) > 1:
            lines.append(c("%d. %s" % (k + 1, co.item_text(g, dict(it, model=None))), "b") + " - %d h, crew %d, cargo %d" % (h, j["crew"], j["cargo"]))
        elif j.get("qty_range"):
            lines.append("Size: %s" % co.item_text(g, dict(it, model=None)))
        if j["system"] and m:
            status = m["status"]
            if status == "eol":
                status = c("end of life, discontinued %s" % fmt_day(m["discontinue_day"]), "yellow")
            elif status == "discontinued":
                status = c("DISCONTINUED - offer the successor", "red")
            pp = world.product_price(g, m) * it["qty"]
            prod += pp
            days = supply.best_days(g, m, it["qty"])
            lead = max(lead, days)
            stock = comp["inventory"].get(m["id"], 0)
            lines.append("  System: %s [%s] x%d = %s, delivery from %d working days (%s)%s" % (
                m["name"], m["id"], it["qty"], money(pp), days, status, ", %d in your stock" % stock if stock else ""))
            succ = world.successor(g, m)
            if succ and succ["id"] != m["id"]:
                lines.append("  Newer alternative: %s [%s] %s" % (succ["name"], succ["id"], money(world.product_price(g, succ))))
    lines.append("Materials: %s" % money(mat))
    travel = math.ceil(days_all) * dist * 2 * 0.35
    cost = prod + mat + labour_cost + travel
    fair = co.request_fair(g, r, models)
    lines.append("Your cost (labour %d h %s, travel %s): %s" % (hours_all, money(labour_cost), money(travel), c(money(cost), "b")))
    lines.append("Typical market price: %s (customers vary; reputation and subsidies matter)" % c(money(fair), "b"))
    earliest = add_workdays(day, lead + 1)
    lines.append("Earliest realistic start: %s" % fmt_day(earliest))
    have_c = set()
    for e in comp["employees"].values():
        have_c |= set(e["certs"])
    from . import commands_rental
    have_t = commands_rental.tools_any(comp)
    probs = []
    for it in items:
        j = data.JOBS[it["job"]]
        certs, tools = world.job_requirements(g, it["job"])
        pre = (j["name"] + ": ") if len(items) > 1 else ""
        if j["field"] not in comp["fields"]:
            probs.append("%sno %s license" % (pre, data.FIELDS[j["field"]]["name"]))
        probs += ["%snobody has '%s'" % (pre, data.COURSES[x]["name"]) for x in certs if x not in have_c]
        probs += ["%smissing tool '%s'" % (pre, data.TOOLS[t]["name"]) for t in tools if not have_t.get(t)]
        if not any(data.VEHICLES[v["type"]]["cargo"] >= j["cargo"] for v in comp["vehicles"].values()):
            probs.append("%sno vehicle with cargo class %d" % (pre, j["cargo"]))
        if world.job_banned(g, it["job"]):
            probs.append("%sthis job is BANNED by regulation" % pre)
    probs = list(dict.fromkeys(probs))
    lines.append(("Requirements: " + c("OK", "green")) if not probs else c("Requirements missing: " + "; ".join(probs), "yellow"))
    lines.append("Quote it: quote %s <price> start=<date> [valid=<date>] [model=<id>]  - or build a calculation: calc new %s" % (r["id"], r["id"]))
    return "\n".join(lines)


@cmd("Requests & quotes", "quote <R> <price> [start=+N] [model=M] | quote accept|counter|withdraw <Q>")
def cmd_quote(g, pid, comp, args, rest):
    """Send a quote, or react to a counter offer."""
    need(args, "Usage: quote <request> <price> [start=+10] [model=M12]")
    sub = args[0].lower()
    day = g.s["day"]
    if sub in ("honour", "honor", "requote", "decline"):
        need(len(args) >= 2, "Usage: quote %s <quote> [price]" % sub)
        from .commands_bank import late_answer
        return late_answer(g, comp, sub, args[1:])
    if sub in ("accept", "counter", "withdraw"):
        need(len(args) >= 2, "Usage: quote %s <quote> ..." % sub)
        q = find(comp["quotes"], args[1], "quote")
        req = comp["requests"][q["request"]]
        cu = comp["customers"][req["customer"]]
        if sub == "accept":
            need(q["status"] == "countered", "There is no counter offer on %s" % q["id"])
            wo = co.accept_quote(g, comp, q, q["counter"])
            co.sent(g, comp, cu["email"], "Re: quote %s" % q["id"], "We accept your offer of %s." % money(q["price"]))
            return "Deal at %s. Work order %s created - plan it with 'plan %s'." % (money(q["price"]), ", ".join(wo.get("bundle") or [wo["id"]]), wo["id"])
        if sub == "counter":
            need(q["status"] == "countered", "There is no counter offer on %s" % q["id"])
            need(len(args) >= 3, "Usage: quote counter <quote> <price>")
            price = to_amount(args[2])
            q["price"] = price
            q["rounds"] += 1
            q["status"] = "pending"
            q["respond"] = add_workdays(day, random.randint(1, 2))
            co.sent(g, comp, cu["email"], "Re: quote %s" % q["id"], "We can meet you at %s." % money(price))
            return "Counter offer of %s sent. They will answer by %s." % (money(price), fmt_day(q["respond"]))
        need(q["status"] in ("pending", "countered"), "Quote is already %s" % q["status"])
        q["status"] = "withdrawn"
        req["status"] = "lost"
        co.sent(g, comp, cu["email"], "Re: quote %s" % q["id"], "We have to withdraw our quote. Sorry.")
        return "Quote %s withdrawn." % q["id"]
    need(len(args) >= 2, "Usage: quote <request> <price> [start=+10] [model=M12]")
    r = find(comp["requests"], args[0], "request")
    need(r["status"] == "open", "Request %s is %s" % (r["id"], r["status"]))
    for it in co.request_items(r):
        need(not world.job_banned(g, it["job"]), "%s is banned by a regulation. Refuse the request." % data.JOBS[it["job"]]["name"])
    kv, pos = kv_args(args[1:])
    price = to_amount(pos[0])
    job = data.JOBS[r["job"]]
    model_id = None
    lead = 2
    if job["system"]:
        model = find(g.s["world"]["products"], kv["model"], "product") if "model" in kv else g.s["world"]["products"].get(r["model"]) or world.newest_model(g, job["system"])
        need(model and model["category"] == job["system"], "That product does not fit this job (needs %s)" % data.CATEGORIES[job["system"]]["name"])
        if model["status"] == "discontinued":
            succ = world.successor(g, model)
            raise GameError("%s is discontinued. Quote a successor, e.g. model=%s (%s)" % (model["name"], succ["id"], succ["name"]))
        model_id = model["id"]
    start = parse_day(kv.get("start", pos[1] if len(pos) > 1 else "+%d" % (lead + 3)), day)
    need(start >= day, "Start date is in the past")
    cl = next((x for x in comp["calcs"].values() if x["request"] == r["id"] and x["status"] == "draft"), None)
    if not cl:
        cl = calc.new_calc(g, comp, r, model_id)
    cl["model"] = model_id
    calc.rebuild(g, comp, cl)
    lead = calc.lead_days(g, comp, cl)
    if "start" not in kv and len(pos) < 2:
        start = max(start, add_workdays(day, lead + 3))
    cl["fixed_price"] = price
    cl["start"] = start
    if "valid" in kv:
        cl["valid_until"] = parse_day(kv["valid"], day)
        need(cl["valid_until"] > day, "valid-until must be in the future")
    q = calc.send(g, comp, cl)
    cu = comp["customers"][r["customer"]]
    warn = ""
    if start < add_workdays(day, lead):
        warn = c("\nWarning: the products take %d working days to arrive - you may not make that start date." % lead, "yellow")
    return "Quote %s sent to %s (%s): %s excl. VAT, start %s, valid until %s (calculation %s).%s" % (
        q["id"], cu["name"], cu["email"], money(q["price"]), fmt_day(start), fmt_day(q["valid_until"]), cl["id"], warn)


@cmd("Requests & quotes", "quotes [all]")
def cmd_quotes(g, pid, comp, args, rest):
    """List your quotes."""
    show_all = args and args[0] == "all"
    rows = []
    for q in comp["quotes"].values():
        if not show_all and q["status"] not in ("pending", "countered", "late", "requoted"):
            continue
        r = comp["requests"][q["request"]]
        cu = comp["customers"][r["customer"]]
        st = q["status"] + (" %s" % money(q["counter"]) if q["status"] == "countered" else "")
        if q["status"] == "late":
            st = c("LATE - answer by %s" % fmt_day(q["late_deadline"])[4:], "yellow")
        vu = fmt_day(q["valid_until"])[4:] if q.get("valid_until") is not None else "-"
        rows.append([q["id"], r["id"], cu["name"][:20], data.JOBS[r["job"]]["name"], money(q["price"]), fmt_day(q["start"])[4:], vu, st])
    return table(["ID", "Req", "Customer", "Job", "Price", "Start", "Valid until", "Status"], rows) if rows else "No open quotes."


@cmd("Requests & quotes", "jobs")
def cmd_jobs(g, pid, comp, args, rest):
    """Catalogue of job types and what they need."""
    rows = []
    for jid, j in data.JOBS.items():
        mark = c("yes", "green") if j["field"] in comp["fields"] else c("no", "dim")
        rows.append([jid, j["name"], data.FIELDS[j["field"]]["name"], mark, j["hours"], j["crew"], j["cargo"],
                     data.CATEGORIES[j["system"]]["name"] if j["system"] else "-",
                     ", ".join(data.TOOLS[t]["name"].split()[0] for t in j["tools"])])
    return table(["Job id", "Name", "Field", "You", "Hours", "Crew", "Cargo", "System", "Tools"], rows)


# ======================================================================= WORK ORDERS
@cmd("Work orders & planning", "wo [all] | wo <WO>", aliases=("workorders", "orders_work"))
def cmd_wo(g, pid, comp, args, rest):
    """List work orders, or show one (same as 'plan')."""
    if args and args[0].lower() != "all":
        return cmd_plan(g, pid, comp, args, rest)
    show_all = args and args[0] == "all"
    rows = []
    for w in comp["workorders"].values():
        if not show_all and w["status"] in ("paid", "cancelled", "closed"):
            continue
        cu = comp["customers"].get(w["customer"], {"name": "?"})
        prog = "%d%%" % (100 * w["hours_done"] / w["hours_total"]) if w["hours_total"] else "-"
        mo = co.missed_open(w, g.s["day"]) if w["status"] in ("scheduled", "in_progress") else []
        rows.append([w["id"], cu["name"][:20], data.JOBS[w["job"]]["name"], money(w["price"]), w["status"] + (c(" MISSED x%d" % len(mo), "red") if mo else ""),
                     fmt_day(w["scheduled"])[4:] if w["scheduled"] is not None else "-", ",".join(w["crew"]) or "-",
                     w["vehicle"] or "-", "yes" if w["materials_ready"] else ("ordered" if w["po"] else "no"), prog, _late_note(w)])
    return table(["WO", "Customer", "Job", "Price", "Status", "Date", "Crew", "Veh", "Materials", "Done", "Problems"], rows) if rows else "No work orders."


def _late_note(w):
    """'+Nd past 31 days' when an open work order is planned more than a month (31 days) after the agreed start."""
    if w["status"] not in ("planning", "scheduled", "in_progress") or w["scheduled"] is None:
        return ""
    late = days_too_late(w["scheduled"], co.wanted_day(w))
    return c("+%dd past 31 days" % late, "red") if late else ""


@cmd("Work orders & planning", "plan <WO>")
def cmd_plan(g, pid, comp, args, rest):
    """Planning checklist for an installation."""
    need(args, "Usage: plan <work order>")
    w = find(comp["workorders"], args[0], "work order")
    job = data.JOBS[w["job"]]
    cu = comp["customers"].get(w["customer"])
    day = g.s["day"]
    model = g.s["world"]["products"].get(w["model"]) if w["model"] else None
    ok = lambda b: c("[x]", "green") if b else c("[ ]", "red")
    po = comp["pos"].get(w["po"]) if w["po"] else None
    lines = [header("Work order %s - %s (%s)" % (w["id"], job["name"], w["status"])),
             "Customer: %s, %s, %s (%s, %s)" % (cu["name"], cu["street"], cu["city"], cu["contact"], cu["phone"]),
             "Price %s   Promised start %s   Labour %.0f/%d h done" % (money(w["price"]), fmt_day(w["promised"]), w["hours_done"], w["hours_total"]),
             "System: %s%s" % ("%s x%d [%s, %s]" % (model["name"], w["qty"], model["id"], model["status"]) if model else "none",
                               "" if not model or model["status"] != "discontinued" or w["materials_ready"] or w["po"] else c("  DISCONTINUED: use 'model %s <new>'" % w["id"], "red")),
             "%s Materials %s" % (ok(w["materials_ready"]), "delivered" if w["materials_ready"] else
                                   ("ordered, expected %s" % fmt_day(po["promised"]) if po else "not ordered -> 'order %s'" % w["id"])),
             "%s Crew: %s (needs %d)" % (ok(len(w["crew"]) >= job["crew"]), ", ".join(
                 "%s %s(%s)" % (e, comp["employees"][e]["name"], comp["employees"][e]["role"][:4]) for e in w["crew"] if e in comp["employees"]) or "none -> 'assign'", job["crew"]),
             "%s Vehicle: %s (needs cargo %d)" % (ok(bool(w["vehicle"])), w["vehicle"] and "%s %s" % (w["vehicle"], data.VEHICLES[comp["vehicles"][w["vehicle"]]["type"]]["name"]) or "none -> 'vehicle'", job["cargo"]),
             "%s Scheduled: %s" % (ok(w["scheduled"] is not None), fmt_day(w["scheduled"]) if w["scheduled"] is not None else "not scheduled -> 'schedule'"),
             "%s Customer informed of date ('notify')" % ok(w["informed"]),
             "%s Crew briefed ('brief')" % ok(w["briefed"])]
    certs, tools = world.job_requirements(g, w["job"])
    lines.append("Needs certificates: %s" % ", ".join(data.COURSES[x]["name"] for x in certs))
    from . import commands_rental
    have_t = commands_rental.tools_any(comp)
    lines.append("Needs tools: %s" % ", ".join("%s%s" % (data.TOOLS[t]["name"], "" if have_t.get(t) else c(" (MISSING - buy or 'rent tool')", "red")) for t in sorted(tools)))
    if w["status"] in ("planning", "scheduled", "in_progress"):
        check_day = max(day, w["scheduled"] if w["scheduled"] is not None else day)
        bl, crew, _ = co.wo_blockers(g, comp, w, check_day)
        if w["materials_ready"] is False and po and po["promised"] <= check_day:
            bl = [b for b in bl if not b.startswith("materials")]
        from . import scheduling as sch
        if w["crew"]:
            hn = sch.hours_needed(g, comp, w)
            lines.append("Estimated duration with this crew: %d working hours (%.1f days of 8 hours)" % (hn, hn / 8.0))
        sl = sch.slots(g, comp, w)
        if sl:
            lines.append("Planned: %s %s until %s %s" % (fmt_day(sl[0][0]), sch.clock(sl[0][1]), fmt_day(sl[-1][0]), sch.clock(sl[-1][2])))
        lines.append(c("Ready to go!", "green", "b") if not bl else c("Problems on %s: %s" % (fmt_day(check_day), "; ".join(bl)), "yellow"))
    if w["delay_days"]:
        lines.append("Delay days so far: %d" % w["delay_days"])
    for m in w.get("missed", [])[-5:]:
        lines.append(c("MISSED %s %02d:00: %s" % (fmt_day(m["day"]), 8 + m["hour"], m["why"]), "red"))
    return "\n".join(lines)


def _open_wo(comp, key):
    w = find(comp["workorders"], key, "work order")
    need(w["status"] in ("planning", "scheduled", "in_progress"), "%s is %s" % (w["id"], w["status"]))
    return w


@cmd("Work orders & planning", "assign <WO> <E> [E...]")
def cmd_assign(g, pid, comp, args, rest):
    """Assign a crew to a work order. 'assign WO1 E1 E2' replaces the crew, 'assign WO1 +E3' adds to it.
    Apprentices paired with a technician ('pair') come along automatically, unless you add 'solo'."""
    need(len(args) >= 2, "Usage: assign <WO> <E1> [E2 ...]   |   assign <WO> +<E>  (add)   [solo]")
    w = _open_wo(comp, args[0])
    words = [x for a in args[1:] for x in a.split(",") if x]
    solo = any(x.lower() == "solo" for x in words)
    words = [x for x in words if x.lower() != "solo"]
    add = all(x.startswith("+") for x in words)
    ids = []
    for x in words:
        emp = find(comp["employees"], x.lstrip("+").upper(), "employee")
        need(emp["role"] != "office", "%s is office staff and does not install" % emp["name"])
        if emp["id"] not in ids:
            ids.append(emp["id"])
    crew = list(w["crew"]) + [e for e in ids if e not in w["crew"]] if add else ids
    came = []
    if not solo:
        from . import commands_stock
        for eid in list(crew):
            if comp["employees"][eid]["role"] == "technician":
                for a in commands_stock.mentees(comp, eid):
                    if a["id"] not in crew:
                        crew.append(a["id"])
                        came.append(a["name"])
    from . import scheduling as sch
    if w["scheduled"] is not None:
        # nobody can be planned on two jobs at once: drop clashing apprentices, refuse the rest
        for name in list(came):
            a = next(x for x in crew if comp["employees"][x]["name"] == name)
            if sch.conflicts(g, comp, w, [x for x in crew if x != a] + [a]) and not sch.conflicts(g, comp, w, [x for x in crew if x != a]):
                crew.remove(a)
                came.remove(name)
        conf = sch.conflicts(g, comp, w, crew)
        need(not conf, "Cannot assign: %s. Plan %s at another time ('schedule %s first')." % (sch.describe(conf), w["id"], w["id"]))
    w["crew"] = crew
    w["briefed"] = False
    return "Crew of %s: %s.%s Remember to 'brief %s'." % (
        w["id"], ", ".join(comp["employees"][e]["name"] for e in crew),
        " %s comes along as apprentice." % " and ".join(came) if came else "", w["id"])


@cmd("Work orders & planning", "travel <WO> <E> van|public|own", aliases=("transport",))
def cmd_travel(g, pid, comp, args, rest):
    """Let an apprentice go to the job by public transport or with their own transport, so they need no seat
    in the van. That way 3 people can work on a site with a 2-seat van. Public transport costs a ticket and some
    working time (it is slower); own transport costs a mileage allowance."""
    need(len(args) >= 2, "Usage: travel <WO> <E> van|public|own")
    w = _open_wo(comp, args[0])
    emp = find(comp["employees"], args[1].upper(), "employee")
    need(emp["id"] in w["crew"], "%s is not on the crew of %s" % (emp["name"], w["id"]))
    need(emp["role"] == "apprentice", "Only apprentices can travel on their own; technicians drive the van with the tools.")
    mode = args[2].lower() if len(args) > 2 else "public"
    mode = {"pt": "public", "train": "public", "bus": "public", "car": "own", "scooter": "own", "bike": "own"}.get(mode, mode)
    need(mode in data.TRAVEL_MODES, "Choose van, public or own")
    tr = w.setdefault("travel", {})
    if mode == "van":
        tr.pop(emp["id"], None)
    else:
        tr[emp["id"]] = mode
    w["briefed"] = False
    veh = comp["vehicles"].get(w["vehicle"]) if w["vehicle"] else None
    seats = data.VEHICLES[veh["type"]]["seats"] if veh else None
    riders = [e for e in w["crew"] if co.own_way(w, comp["employees"][e]) == "van"]
    msg = "%s goes to %s %s." % (emp["name"], w["id"], data.TRAVEL_MODES[mode])
    if mode != "van":
        msg += " That costs %s per day%s." % (money(co.travel_cost(comp, w, mode)),
                                              ", and public transport is slower, so about %d%% of the day is worked" % round(100 * co.public_transport_factor(comp, w)) if mode == "public" else "")
    if seats is not None:
        msg += " In the van: %d of %d seats." % (len(riders), seats)
        if len(riders) > seats:
            msg += c(" Still too many for the van: send another apprentice on their own or use a bigger van.", "yellow")
    return msg + " Remember to 'brief %s'." % w["id"]


@cmd("Work orders & planning", "unassign <WO> [E]")
def cmd_unassign(g, pid, comp, args, rest):
    """Remove one or all crew from a work order."""
    need(args, "Usage: unassign <WO> [E]")
    w = _open_wo(comp, args[0])
    if len(args) > 1:
        need(args[1].upper() in w["crew"], "Not on this crew")
        w["crew"].remove(args[1].upper())
    else:
        w["crew"] = []
    return "Crew of %s: %s" % (w["id"], ", ".join(w["crew"]) or "none")


@cmd("Work orders & planning", "vehicle <WO> <V>")
def cmd_vehicle(g, pid, comp, args, rest):
    """Assign a vehicle to a work order."""
    need(len(args) >= 2, "Usage: vehicle <WO> <V>")
    w = _open_wo(comp, args[0])
    v = find(comp["vehicles"], args[1], "vehicle")
    spec = data.VEHICLES[v["type"]]
    from . import scheduling as sch
    conf = [x for x in sch.conflicts(g, comp, w, vehicle=v["id"]) if x[0].startswith("van ")]
    need(not conf, "Cannot use %s: %s." % (v["id"], sch.describe(conf)))
    w["vehicle"] = v["id"]
    msg = "%s will use %s (%s)." % (w["id"], v["id"], spec["name"])
    if spec["cargo"] < data.JOBS[w["job"]]["cargo"]:
        msg += c(" Warning: too small for this job!", "yellow")
    if v["status"] != "active":
        msg += c(" Note: vehicle not delivered yet.", "yellow")
    return msg


@cmd("Work orders & planning", "rebalance")
def cmd_rebalance(g, pid, comp, args, rest):
    """Rebalance the agenda: fix overlaps, move jobs forward back to back, and rent the vans and
    equipment the planned jobs need on their days."""
    from . import provision
    fixed, moves, gear = provision.rebalance(g, comp, quiet=True)
    out = [header("Agenda rebalanced")]
    out.append("Overlaps fixed: %s" % ("; ".join(fixed) or "none"))
    out.append("Moved forward: %s" % ("; ".join(moves) or "none - the agenda was already back to back"))
    out.append("Vans and equipment: %s" % ("; ".join(gear) or "everything was already arranged"))
    if moves:
        out.append(c("The customers were sent their new appointment.", "dim"))
    return "\n".join(out)


@cmd("Work orders & planning", "schedule <WO> <date> [HH:MM] | schedule <WO> first")
def cmd_schedule(g, pid, comp, args, rest):
    """Plan the start (+N working days, DD-MM-YYYY, tomorrow, mon..fri) and time (08:00-15:00).
    'first' picks the first time the crew and van are free (not before the materials arrive)."""
    from . import scheduling as sch
    need(len(args) >= 2, "Usage: schedule <WO> <+N | DD-MM-YYYY | tomorrow | mon..fri> [HH:MM]   |   schedule <WO> first")
    w = _open_wo(comp, args[0])
    need(w["status"] != "in_progress", "Work has already started")
    if args[1].lower() in ("first", "free", "auto"):
        frm = sch.materials_day(comp, w)
        found = sch.first_free(g, comp, w, from_day=max(g.s["day"], frm if frm is not None else g.s["day"]))
        need(found, "No free time found in the next months for this crew and van")
        d, h = found
    else:
        d = parse_day(args[1], g.s["day"])
        h = sch.parse_time(args[2]) if len(args) > 2 else w.get("start_hour", 0)
    return _set_schedule(g, comp, w, d, h)


def _set_schedule(g, comp, w, d, h):
    from . import scheduling as sch
    need(d >= g.s["day"], "That date is in the past")
    need(is_workday(d), "%s is a weekend day" % fmt_day(d))
    conf = sch.conflicts(g, comp, w, start=d, hour=h)
    if conf:
        free = sch.first_free(g, comp, w, from_day=d)
        raise GameError("Cannot plan %s on %s %s: %s.%s" % (
            w["id"], fmt_day(d), sch.clock(h), sch.describe(conf),
            " First free time: %s %s ('schedule %s first')." % (fmt_day(free[0]), sch.clock(free[1]), w["id"]) if free else ""))
    changed = w["scheduled"] != d or w.get("start_hour", 0) != h
    if changed:
        from . import commands_customer
        commands_customer.schedule_changed(w, d, h)
    late = _date_complaint(g, comp, w, d) if changed else days_too_late(d, co.wanted_day(w))
    if changed and w.get("missed"):
        w["replanned"] = g.s["day"]          # the missed days are dealt with
    w["scheduled"] = d
    w["start_hour"] = h
    w["status"] = "scheduled"
    w.pop("bumped", None)
    w.pop("resume", None)
    if changed:
        w["informed"] = False
        w["briefed"] = False
        from . import commands_rental, provision
        moved = commands_rental.follow_job(g, comp, w, quiet=True)
        try:
            v = provision.vehicle(g, comp, w)
            moved += ([v] if v else []) + provision.tools(g, comp, w)
        except Exception:
            pass
        if moved:
            return _schedule_message(g, comp, w, d, h, late) + "\nArranged: %s." % "; ".join(moved)
    return _schedule_message(g, comp, w, d, h, late)


def _date_complaint(g, comp, w, d):
    """A customer complains when you plan more than a month after the date they asked for. Returns the days too late."""
    late = days_too_late(d, co.wanted_day(w))
    if not late and (w.get("date_complained") is not None or w.get("date_complaints")):
        co.revoke_date_complaints(g, comp, w, new_day=d)     # moved back within the month: the complaint is taken back
    if late and w.get("date_complained") != d:
        # more than a month after the agreed start: they complain
        w["date_complained"] = d
        w["date_complaints"] = w.get("date_complaints", 0) + 1
        w["sat_adjust"] = w.get("sat_adjust", 0) - 5
        cu = comp["customers"].get(w["customer"])
        if cu:
            co.mail(g, comp, cu["name"], "Complaint about the date of %s" % w["id"],
                    "You planned our job on %s, but the agreed start was %s. Up to a month (31 days) later we could accept, but this is %d day(s) more. "
                    "Please plan it sooner.\n\n%s" % (fmt_day(d), fmt_day(co.wanted_day(w)), late, cu["contact"]), ref=w["id"])
            g.company_event(comp, c("COMPLAINT", "yellow") + " %s complains: %s is planned %s, more than a month (31 days) after the agreed start (%s)." % (
                cu["name"], w["id"], fmt_day(d), fmt_day(co.wanted_day(w))))
    return late


def _schedule_message(g, comp, w, d, h, late):
    from . import scheduling as sch
    sl = sch.slots(g, comp, w)
    msg = "%s scheduled %s %s until %s %s (%d working hours)." % (
        w["id"], fmt_day(d), sch.clock(h), fmt_day(sl[-1][0]) if sl else "?", sch.clock(sl[-1][2]) if sl else "", sum(x[2] - x[1] for x in sl))
    po = comp["pos"].get(w["po"]) if w["po"] else None
    job = data.JOBS[w["job"]]
    if not w["materials_ready"] and (job["system"] or job["materials"]):
        if not po:
            msg += c(" Materials are not ordered yet!", "yellow")
        elif po["promised"] > d:
            msg += c(" Materials are only expected %s!" % fmt_day(po["promised"]), "yellow")
    if late:
        msg += c(" That is %d day(s) more than a month (31 days) after the agreed start (%s): the customer complains and will be less happy." % (
            late, fmt_day(co.wanted_day(w))), "yellow")
    elif d > co.wanted_day(w):
        msg += c(" %d day(s) after the agreed start (%s), within a month (31 days), which the customer accepts." % (
            d - co.wanted_day(w), fmt_day(co.wanted_day(w))), "dim")
    return msg + " Don't forget 'notify %s' and 'brief %s'." % (w["id"], w["id"])


@cmd("Work orders & planning", "book <WO> <date> [HH:MM] [crew=E1,E2] [vehicle=V|auto]")
def cmd_book(g, pid, comp, args, rest):
    """Plan a work order in one go: crew, van, date and time. Nothing changes if anything clashes."""
    from . import scheduling as sch, commands_stock
    kv, args = kv_args(args)
    need(len(args) >= 2, "Usage: book <WO> <date> [HH:MM] [crew=E1,E2] [vehicle=V]")
    w = _open_wo(comp, args[0])
    need(w["status"] != "in_progress", "Work has already started; change the crew with 'assign'")
    d = parse_day(args[1], g.s["day"])
    h = sch.parse_time(args[2]) if len(args) > 2 else 0
    crew = list(w["crew"])
    if "crew" in kv:
        crew = []
        for x in kv["crew"].split(","):
            if x:
                emp = find(comp["employees"], x.upper(), "employee")
                need(emp["role"] != "office", "%s is office staff and does not install" % emp["name"])
                if emp["id"] not in crew:
                    crew.append(emp["id"])
        for eid in list(crew):
            if comp["employees"][eid]["role"] == "technician":
                for a in commands_stock.mentees(comp, eid):
                    if a["id"] not in crew and not sch.conflicts(g, comp, w, crew + [a["id"]], kv.get("vehicle"), d, h):
                        crew.append(a["id"])
    veh = w["vehicle"]
    if kv.get("vehicle", "").lower() == "auto":
        # the smallest van that fits and is free at that time (one van can do several jobs a day)
        cargo = data.JOBS[w["job"]]["cargo"]
        vans = sorted(comp["vehicles"].values(), key=lambda v: (data.VEHICLES[v["type"]]["cargo"] < cargo, data.VEHICLES[v["type"]]["cargo"], v["id"]))
        veh = next((v["id"] for v in vans if not [x for x in sch.conflicts(g, comp, w, crew, v["id"], d, h) if x[0].startswith("van ")]),
                   vans[0]["id"] if vans else None)
    elif "vehicle" in kv:
        veh = find(comp["vehicles"], kv["vehicle"].upper(), "vehicle")["id"]
    need(d >= g.s["day"], "That date is in the past")
    need(is_workday(d), "%s is a weekend day" % fmt_day(d))
    conf = sch.conflicts(g, comp, w, crew, veh, d, h)
    if conf:
        old = (w["crew"], w["vehicle"])
        w["crew"], w["vehicle"] = crew, veh
        free = sch.first_free(g, comp, w, from_day=d)
        w["crew"], w["vehicle"] = old
        raise GameError("Cannot plan %s on %s %s: %s.%s" % (
            w["id"], fmt_day(d), sch.clock(h), sch.describe(conf),
            " First free time: %s %s." % (fmt_day(free[0]), sch.clock(free[1])) if free else ""))
    if crew != w["crew"]:
        w["crew"] = crew
        w["briefed"] = False
    w["vehicle"] = veh
    out = _set_schedule(g, comp, w, d, h)
    if crew:
        out = "Crew: %s%s. " % (", ".join(comp["employees"][e]["name"] for e in crew),
                                (", van %s" % veh) if veh else "") + out
    return out


@cmd("Work orders & planning", "brief <WO>")
def cmd_brief(g, pid, comp, args, rest):
    """Send the work instructions to the assigned crew."""
    need(args, "Usage: brief <WO>")
    w = _open_wo(comp, args[0])
    need(w["crew"], "Assign a crew first")
    cu = comp["customers"][w["customer"]]
    for e in w["crew"]:
        emp = comp["employees"].get(e)
        if emp:
            emp["last_contact"] = g.s["day"]
            co.sent(g, comp, emp["name"], "Work instructions %s" % w["id"],
                    "%s at %s, %s on %s. Vehicle %s. Contact %s %s." % (data.JOBS[w["job"]]["name"], cu["street"], cu["city"],
                                                                     fmt_day(w["scheduled"]), w["vehicle"] or "-", cu["contact"], cu["phone"]))
    w["briefed"] = True
    return "Crew briefed for %s." % w["id"]


@cmd("Work orders & planning", "notify <WO>")
def cmd_notify(g, pid, comp, args, rest):
    """E-mail the customer the installation date."""
    need(args, "Usage: notify <WO>")
    w = _open_wo(comp, args[0])
    need(w["scheduled"] is not None, "Schedule the work order first")
    cu = comp["customers"][w["customer"]]
    co.sent(g, comp, cu["email"], "Installation date %s" % w["id"],
            "Dear %s, our team will arrive on %s for the %s." % (cu["contact"], fmt_day(w["scheduled"]), data.JOBS[w["job"]]["name"]))
    w["informed"] = True
    return "%s informed by e-mail (%s) that you come on %s." % (cu["name"], cu["email"], fmt_day(w["scheduled"]))


@cmd("Work orders & planning", "order <WO>")
def cmd_order(g, pid, comp, args, rest):
    """Order the system and materials for a work order from the wholesaler."""
    need(args, "Usage: order <WO> [supplier=quickparts]")
    kv, args = kv_args(args)
    need(args, "Usage: order <WO> [supplier=quickparts]")
    sup = _supplier_arg(kv, "products")
    w = _open_wo(comp, args[0])
    need(not w["materials_ready"] and not w["po"], "Materials are already %s" % ("delivered" if w["materials_ready"] else "ordered"))
    need(not credit_hold(g, comp), "The wholesaler refuses: you have bills more than 30 days overdue (credit hold).")
    job = data.JOBS[w["job"]]
    day = g.s["day"]
    cost = data.job_materials(w["job"], w["qty"])
    lead = 2
    item, name, from_stock = None, "Materials pack", False
    if job["system"]:
        m = g.s["world"]["products"][w["model"]]
        if comp["inventory"].get(m["id"], 0) >= w["qty"]:
            comp["inventory"][m["id"]] -= w["qty"]
            from_stock = True
        else:
            from . import supply
            if not supply.can_order(g, m, w["qty"]):
                succ = world.successor(g, m)
                raise GameError("%s is discontinued and no supplier has %d in stock any more. Switch the work order to e.g. %s with 'model %s %s' (and let the customer know)." % (
                    m["name"], w["qty"], succ["name"], w["id"], succ["id"]))
            item = m["id"]
            name = "%s x%d + materials" % (m["name"], w["qty"])
            cost += world.product_price(g, m) * w["qty"]
            lead = max(lead, m["lead"])
    po = _make_po(g, comp, "product", item, w["qty"] if item else 1, cost, lead, name, wo=w["id"], bill=True, sup=sup)
    w["po"] = po["id"]
    return "Ordered %s from %s (%s) - %s excl. VAT, expected %s. Invoice due 30 days after delivery.%s" % (
        name, po["supplier"], po["id"], money(po["cost"]), fmt_day(po["promised"]), " System taken from stock." if from_stock else "")


def _make_po(g, comp, kind, item, qty, net, lead, name, wo=None, bill=False, vehicle=None, sup=None):
    """Place a purchase order. Net prices are before contract discount and VAT."""
    sells = {"product": "products", "tool": "tools", "vehicle": "vehicles"}[kind]
    from . import supply
    m = g.s["world"]["products"].get(item) if kind == "product" and item else None
    if m and not sup:
        sup = supply.best(g, m, qty)
        need(sup, "No supplier can deliver %s at the moment." % m["name"])
    sup = sup or data.DEFAULT_SUPPLIER[sells]
    spec = data.SUPPLIERS[sup]
    if m:
        days, how = supply.quote(g, sup, m, qty)
        if days is None:
            alt = [o for o in supply.options(g, m, qty) if o["days"] is not None]
            raise GameError("%s cannot deliver %s (%s).%s" % (spec["name"], m["name"], how, (
                " Try: " + ", ".join("supplier=%s (%d days, %s)" % (o["supplier"], o["days"], o["how"]) for o in alt)) if alt else ""))
        lead = max(lead if not item else 0, days)
        supply.take(g, sup, m, qty)
    else:
        lead = contracts.lead(sup, lead)
    net = contracts.price(g, comp, sup, net)
    day = g.s["day"]
    promised = add_workdays(day, lead)
    arrival = promised
    if lead > 3 and random.random() < spec["late"]:
        arrival = add_workdays(promised, random.randint(2, 8))   # supplier delays happen
    poid = g.new_id("PO")
    po = {"id": poid, "kind": kind, "item": item, "qty": qty, "cost": round(net, 2), "ordered": day,
          "promised": promised, "arrival": arrival, "status": "ordered", "wo": wo, "name": name,
          "supplier": spec["name"], "vehicle": vehicle}
    comp["pos"][poid] = po
    contracts.log_purchase(g, comp, sup, net)
    if kind in ("tool", "vehicle"):
        # equipment and vehicles are paid when they are delivered, not when you order them
        po["pay_on_delivery"] = round(net * (1 + data.VAT_RATE), 2)
        po["paid"] = False
        return po
    gross = taxes.vat_on_purchase(comp, net)
    if kind != "vehicle":
        co.book(g, comp, "cost", net)     # vehicles are depreciated yearly instead
    if bill:
        bid = g.new_id("B")
        comp["bills"][bid] = {"id": bid, "po": poid, "supplier": spec["name"], "amount": gross,
                              "due": arrival + 30, "status": "unpaid"}
    else:
        co.ledger(g, comp, -gross, "%s %s" % (spec["name"], name))
    return po


def _supplier_arg(kv, sells):
    if "supplier" not in kv:
        return None if sells == "products" else data.DEFAULT_SUPPLIER[sells]     # products: the best one is chosen
    sup = contracts.supplier_key(kv["supplier"])
    need(sup and data.SUPPLIERS[sup]["sells"] == sells, "Unknown supplier for %s. See 'suppliers'." % sells)
    return sup


@cmd("Work orders & planning", "model <WO> <M>")
def cmd_model(g, pid, comp, args, rest):
    """Switch the system of a work order (e.g. when a model is discontinued). The customer is informed."""
    need(len(args) >= 2, "Usage: model <WO> <product>")
    w = _open_wo(comp, args[0])
    need(not w["po"] and not w["materials_ready"], "Materials are already ordered")
    m = find(g.s["world"]["products"], args[1], "product")
    need(m["category"] == data.JOBS[w["job"]]["system"], "That product does not fit this job")
    from . import supply
    need(supply.can_order(g, m, w["qty"]) or comp["inventory"].get(m["id"], 0) >= w["qty"], supply.no_stock_msg(g, m))
    w["model"] = m["id"]
    cu = comp["customers"][w["customer"]]
    co.sent(g, comp, cu["email"], "Change of system %s" % w["id"], "We will install a %s instead, same price." % m["name"])
    return "%s will use %s. %s was informed." % (w["id"], m["name"], cu["name"])


@cmd("Work orders & planning", "cancel <WO>")
def cmd_cancel(g, pid, comp, args, rest):
    """Cancel a work order (reputation -5)."""
    need(args, "Usage: cancel <WO>")
    w = _open_wo(comp, args[0])
    co.cancel_workorder(g, comp, w, "Cancelled by you.")
    return g.take_events(comp)


@cmd("Work orders & planning", "calendar [days]", aliases=("cal",))
def cmd_calendar(g, pid, comp, args, rest):
    """Planning calendar for the coming working days (8 working hours a day, 08:00-16:00)."""
    n = int(args[0]) if args else 10
    day = g.s["day"]
    days = []
    d = day
    while len(days) < n:
        if is_workday(d):
            days.append(d)
        d += 1
    from . import scheduling as sch
    plan = {x: [] for x in days}
    for w in comp["workorders"].values():
        if w["status"] not in ("scheduled", "in_progress") or w["scheduled"] is None:
            continue
        for d, h0, h1 in sch.slots(g, comp, w):
            if d in plan:
                plan[d].append((w, h0, h1))
    lines = [header("Calendar")]
    for x in days:
        items = []
        for w, h0, h1 in sorted(plan[x], key=lambda t: t[1]):
            crew = ",".join(w["crew"]) or c("no crew", "red")
            veh = w["vehicle"] or c("no van", "red")
            items.append("%s %s-%s[%s|%s]" % (w["id"], sch.clock(h0)[:2], sch.clock(h1)[:2], crew, veh))
        train = [e["id"] for e in comp["employees"].values() if e.get("training") and e["training"]["start"] <= x <= e["training"]["end"]]
        deliveries = [p["id"] for p in comp["pos"].values() if p["status"] == "ordered" and p["promised"] == x]
        extra = ""
        if train:
            extra += c("  training: " + ",".join(train), "dim")
        if deliveries:
            extra += c("  deliveries: " + ",".join(deliveries), "dim")
        lines.append("%s  %s%s" % (fmt_day(x), " ".join(items) or c("free", "dim"), extra))
    return "\n".join(lines)


@cmd("Work orders & planning", "subcontract <WO> <C>")
def cmd_subcontract(g, pid, comp, args, rest):
    """Hand a work order to one of your sister companies."""
    need(len(args) >= 2, "Usage: subcontract <WO> <company>")
    w = _open_wo(comp, args[0])
    sister = find(g.s["companies"], args[1], "company")
    need(sister["owner"] == comp["owner"] and sister["id"] != comp["id"], "You can only subcontract to your own sister companies")
    need(data.JOBS[w["job"]]["field"] in sister["fields"], "%s is not licensed for this work" % sister["name"])
    need(not w["po"] or w["materials_ready"], "Wait until the ordered materials are delivered")
    cu = comp["customers"][w["customer"]]
    new_cu = dict(cu)
    new_cu["id"] = g.new_id("CU")
    sister["customers"][new_cu["id"]] = new_cu
    del comp["workorders"][w["id"]]
    w.update({"customer": new_cu["id"], "crew": [], "vehicle": None, "briefed": False, "subcontract_from": comp["id"]})
    if w["status"] == "scheduled":
        w["status"] = "planning"
        w["scheduled"] = None
    sister["workorders"][w["id"]] = w
    g.company_event(sister, "Received subcontracted job %s from %s." % (w["id"], comp["name"]))
    return "%s handed to %s. They invoice the customer." % (w["id"], sister["name"])


@cmd("Work orders & planning", "invoice <WO>")
def cmd_invoice(g, pid, comp, args, rest):
    """Send the invoice for a completed job."""
    need(args, "Usage: invoice <WO>")
    w = find(comp["workorders"], args[0], "work order")
    need(not w.get("contract"), "Maintenance visits are covered by the monthly contract invoice")
    need(w["status"] == "completed", "Only completed jobs can be invoiced (status: %s)" % w["status"])
    inv = co.create_invoice(g, comp, w["customer"], w["price"], "%s %s" % (data.JOBS[w["job"]]["name"], w["id"]), wo=w["id"])
    w["status"] = "invoiced"
    w["invoice"] = inv["id"]
    if (w["satisfaction"] or 60) < 40:
        inv["pay_day"] += random.randint(15, 45)
    cu = comp["customers"][w["customer"]]
    return "Invoice %s sent to %s: %s + VAT = %s, due %s." % (inv["id"], cu["email"], money(w["price"]), money(inv["amount"]), fmt_day(inv["due"]))


# ======================================================================= PURCHASING
@cmd("Purchasing", "shop tools|vehicles|products [category]")
def cmd_shop(g, pid, comp, args, rest):
    """Catalogues with prices and real delivery times."""
    what = args[0].lower() if args else ""
    if what.startswith("tool"):
        rows = [[k, t["name"], money(t["price"]), "%d days" % t["days"], comp["tools"].get(k, 0)] for k, t in data.TOOLS.items()]
        return table(["Id", "Tool", "Price", "Delivery", "You own"], rows) + "\nbuy tool <id> [qty]"
    if what.startswith("veh"):
        vm = world.reg_effect(g, "vehicle")
        rows = [[k, v["name"], money(v["price"]), "%d days" % v["days"], v["seats"], v["cargo"], "yes" if v["electric"] else "no",
                 money(v["monthly"] * (1 if v["electric"] else vm)) + "/mo", money(v["rent"]) + "/day"] for k, v in data.VEHICLES.items()]
        return table(["Id", "Vehicle", "Price", "Delivery", "Seats", "Cargo", "Electric", "Running cost", "Rent"], rows) + \
            "\nbuy vehicle <id>   |   rent <id> <days> (available today)"
    if what.startswith("prod") or what.startswith("sys"):
        cat = args[1].lower() if len(args) > 1 else None
        need(cat is None or cat in data.CATEGORIES, "Categories: %s" % ", ".join(data.CATEGORIES))
        rows = []
        from . import supply
        for m in sorted(g.s["world"]["products"].values(), key=lambda m: (m["category"], m["brand"], m["gen"])):
            if (cat and m["category"] != cat) or (m["status"] == "discontinued" and not supply.left(g, m)):
                continue
            st = "active" if m["status"] == "active" else \
                c("discontinued, last %d at suppliers" % supply.left(g, m), "red") if m["status"] == "discontinued" else \
                c("EOL %s" % fmt_day(m["discontinue_day"])[4:], "yellow")
            rows.append([m["id"], m["name"], data.CATEGORIES[m["category"]]["name"], money(world.product_price(g, m)),
                         "%d days" % m["lead"], st, comp["inventory"].get(m["id"], 0)])
        return table(["Id", "Model", "Category", "Price", "Lead", "Status", "Stock"], rows) + "\nbuy product <id> [qty]  (stock)  |  categories: " + ", ".join(data.CATEGORIES)
    return "Usage: shop tools | shop vehicles | shop products [category]"


@cmd("Purchasing", "buy tool|vehicle|product <id> [qty]")
def cmd_buy(g, pid, comp, args, rest):
    """Buy equipment, tools, vehicles or products for stock."""
    kv, args = kv_args(args)
    need(len(args) >= 2, "Usage: buy tool <id> [qty] | buy vehicle <id> | buy product <id> [qty] [supplier=..]")
    kind, key = args[0].lower(), args[1]
    qty = int(args[2]) if len(args) > 2 else 1
    need(1 <= qty <= 50, "Quantity 1-50")
    if kind == "tool":
        need(key in data.TOOLS, "Unknown tool (see 'shop tools')")
        t = data.TOOLS[key]
        sup = _supplier_arg(kv, "tools")
        cost = contracts.price(g, comp, sup, t["price"] * qty) * (1 + data.VAT_RATE)
        need(comp["cash"] >= cost, "Not enough cash (%s incl. VAT needed)" % money(cost))
        po = _make_po(g, comp, "tool", key, qty, t["price"] * qty, t["days"], t["name"], sup=sup)
        return "Ordered %s x%d for %s + VAT (%s). Delivery %s; you pay %s when it is delivered." % (
            t["name"], qty, money(po["cost"]), po["id"], fmt_day(po["promised"]), money(po["pay_on_delivery"]))
    if kind == "vehicle":
        need(key in data.VEHICLES, "Unknown vehicle (see 'shop vehicles')")
        v = data.VEHICLES[key]
        sup = _supplier_arg(kv, "vehicles")
        cost = contracts.price(g, comp, sup, v["price"]) * (1 + data.VAT_RATE)
        need(comp["cash"] >= cost, "Not enough cash (%s incl. VAT needed). Consider 'rent' or a 'loan'." % money(cost))
        vid = g.new_id("V")
        comp["vehicles"][vid] = {"id": vid, "type": key, "status": "ordered", "rental_until": None, "bought": g.s["day"]}
        po = _make_po(g, comp, "vehicle", key, 1, v["price"], v["days"], v["name"], vehicle=vid, sup=sup)
        return "Ordered %s as %s for %s + VAT. Delivery %s; you pay %s when it is delivered." % (
            v["name"], vid, money(po["cost"]), fmt_day(po["promised"]), money(po["pay_on_delivery"]))
    if kind == "product":
        m = find(g.s["world"]["products"], key, "product")
        from . import supply
        need(supply.can_order(g, m, qty), supply.no_stock_msg(g, m))
        need(not credit_hold(g, comp), "Wholesaler refuses: credit hold")
        sup = _supplier_arg(kv, "products")
        po = _make_po(g, comp, "product", m["id"], qty, world.product_price(g, m) * qty, m["lead"], m["name"], bill=True, sup=sup)
        return "Ordered %s x%d for stock from %s (%s), %s excl. VAT, expected %s." % (m["name"], qty, po["supplier"], po["id"], money(po["cost"]), fmt_day(po["promised"]))
    return "Usage: buy tool|vehicle|product <id> [qty]"


@cmd("Purchasing", "sell vehicle <V> | sell tool <id>")
def cmd_sell(g, pid, comp, args, rest):
    """Sell a vehicle or a tool second hand."""
    need(len(args) >= 2, "Usage: sell vehicle <V> | sell tool <id>")
    if args[0] == "vehicle":
        v = find(comp["vehicles"], args[1], "vehicle")
        need(v["status"] == "active" and not v.get("rental_until"), "You can only sell owned, delivered vehicles")
        age = (g.s["day"] - v["bought"]) / 365.0
        price = data.VEHICLES[v["type"]]["price"] * max(0.3, 0.75 - 0.1 * age)
        del comp["vehicles"][v["id"]]
        for w in comp["workorders"].values():
            if w["vehicle"] == v["id"]:
                w["vehicle"] = None
        co.ledger(g, comp, price, "Sold vehicle %s" % v["id"], pl="rev")
        return "Sold %s for %s." % (v["id"], money(price))
    need(comp["tools"].get(args[1], 0) > 0, "You don't own that tool")
    comp["tools"][args[1]] -= 1
    price = data.TOOLS[args[1]]["price"] * 0.4
    co.ledger(g, comp, price, "Sold tool")
    return "Sold %s for %s." % (data.TOOLS[args[1]]["name"], money(price))


@cmd("Purchasing", "purchases [all]", aliases=("pos", "deliveries"))
def cmd_purchases(g, pid, comp, args, rest):
    """Purchase orders and expected deliveries."""
    show_all = args and args[0] == "all"
    rows = [[p["id"], p["name"][:34], p["qty"], money(p["cost"]), fmt_day(p["ordered"])[4:], fmt_day(p["promised"])[4:], p["status"], p["wo"] or "stock"]
            for p in comp["pos"].values() if show_all or p["status"] == "ordered"]
    return table(["PO", "Item", "Qty", "Cost", "Ordered", "Expected", "Status", "For"], rows) if rows else "No open purchase orders."


@cmd("Purchasing", "assets", aliases=("inventory", "tools", "vehicles"))
def cmd_assets(g, pid, comp, args, rest):
    """Your tools, vehicles and stock."""
    out = [header("Tools")]
    out.append(", ".join("%s x%d" % (data.TOOLS[t]["name"], q) for t, q in comp["tools"].items() if q) or "none")
    out.append(header("Vehicles"))
    rows = []
    for v in comp["vehicles"].values():
        spec = data.VEHICLES[v["type"]]
        st = v["status"] if not v.get("rental_until") else ("booked %s - %s" if v["status"] == "reserved" else "rented %s - %s") % (
            fmt_day(v.get("rental_from", v["bought"]))[4:], fmt_day(v["rental_until"] - 1)[4:])
        rows.append([v["id"], spec["name"], spec["seats"], spec["cargo"], "yes" if spec["electric"] else "no", st])
    out.append(table(["Id", "Type", "Seats", "Cargo", "Electric", "Status"], rows) if rows else "none")
    out.append(header("Stock"))
    out.append(", ".join("%s [%s] x%d" % (g.s["world"]["products"][m]["name"], m, q) for m, q in comp["inventory"].items() if q) or "empty")
    return "\n".join(out)


# ======================================================================= STAFF
@cmd("Staff & training", "staff", aliases=("employees", "team"))
def cmd_staff(g, pid, comp, args, rest):
    """Your employees."""
    rows = []
    day = g.s["day"]
    for e in comp["employees"].values():
        st = e["status"]
        if st == "pending":
            st = "starts %s" % fmt_day(e["start_day"])[4:]
        elif e.get("training"):
            t = e["training"]
            st = ("training until %s" if t["start"] <= day else "training from %s") % fmt_day(t["end"] if t["start"] <= day else t["start"])[4:]
        if e.get("leaving") is not None:
            st = c("leaving %s" % fmt_day(e["leaving"])[4:], "yellow")
        if e.get("mentor") in comp["employees"]:
            st += " (with %s)" % comp["employees"][e["mentor"]]["name"]
        if e.get("warnings"):
            st += c(" (%d warning%s)" % (e["warnings"], "s" if e["warnings"] > 1 else ""), "red")
        rows.append([e["id"], e["name"], e["role"], e["skill"], " ".join(CERT_SHORT.get(x, x) for x in e["certs"]) or "-",
                     money(e["wage"]), "%d" % e["morale"], st])
    return table(["Id", "Name", "Role", "Skill", "Certificates", "Wage/mo", "Morale", "Status"], rows)


@cmd("Staff & training", "jobmarket", aliases=("candidates",))
def cmd_jobmarket(g, pid, comp, args, rest):
    """Candidates looking for a job (refreshed every Monday)."""
    rows = [[e["id"], e["name"], e["role"], e["skill"], " ".join(CERT_SHORT.get(x, x) for x in e["certs"]) or "-",
             money(e["wage"]), "%d days" % e["notice"], "offer pending" if e.get("offer") else ""] for e in comp["candidates"].values()]
    return (table(["Id", "Name", "Role", "Skill", "Certificates", "Asks/mo", "Notice", ""], rows) if rows else "No candidates this week.") + \
        "\nhire <id> [monthly wage]   |   vacancy (post a job ad for more candidates)"


@cmd("Staff & training", "hire <candidate> [wage]")
def cmd_hire(g, pid, comp, args, rest):
    """Make a job offer. Candidates accept, negotiate or refuse."""
    need(args, "Usage: hire <candidate> [monthly wage]")
    cand = find(comp["candidates"], args[0], "candidate")
    wage = to_amount(args[1]) if len(args) > 1 else cand["wage"]
    cand["offer"] = {"wage": int(wage), "respond": add_workdays(g.s["day"], random.randint(1, 2))}
    co.sent(g, comp, cand["name"], "Job offer", "We offer you a position as %s for %s per month." % (cand["role"], money(wage)))
    return "Offer sent to %s (%s/month). They will answer by %s." % (cand["name"], money(wage), fmt_day(cand["offer"]["respond"]))


@cmd("Staff & training", "vacancy")
def cmd_vacancy(g, pid, comp, args, rest):
    """Post a job advertisement (EUR 600): more candidates for two weeks."""
    need(comp["cash"] >= 600, "Not enough cash")
    co.ledger(g, comp, -600, "Job advertisement", pl="cost")
    comp["vacancy_until"] = g.s["day"] + 14
    co.refresh_candidates(g, comp)
    return "Job ad placed. %d candidates applied - see 'jobmarket'." % len(comp["candidates"])


@cmd("Staff & training", "fire <E> [now|cancel]")
def cmd_fire(g, pid, comp, args, rest):
    """Dismiss an employee with one month notice ('now' only after 3 warnings)."""
    need(args, "Usage: fire <E> [now|cancel]")
    e = find(comp["employees"], args[0], "employee")
    opt = args[1].lower() if len(args) > 1 else ""
    if e.get("temp"):
        from . import commands_temp
        return commands_temp.cmd_endtemp(g, pid, comp, [e["id"]], e["id"])
    if opt == "cancel":
        need(e.get("leaving") is not None and not e.get("resigned"), "%s is not under notice from you" % e["name"])
        e["leaving"] = None
        e["morale"] = max(0, e["morale"] - 5)
        return "Dismissal of %s withdrawn. They stay, but it left a mark." % e["name"]
    need(e.get("leaving") is None, "%s already leaves on %s" % (e["name"], fmt_day(e["leaving"])))
    if e["status"] == "pending" or opt == "now":
        need(e["status"] == "pending" or e.get("warnings", 0) >= 3,
             "Immediate dismissal is only allowed after 3 official warnings ('talk %s warn'). Normal notice is one month." % e["id"])
        co.remove_employee(comp, e)
        for other in comp["employees"].values():
            other["morale"] = max(0, other["morale"] - 2)
        return "%s was dismissed with immediate effect%s." % (e["name"], "" if e["status"] == "pending" else " (for repeated misconduct)")
    e["leaving"] = g.s["day"] + data.CONTRACT_NOTICE_DAYS
    e["resigned"] = False
    e["morale"] = max(0, e["morale"] - 30)
    for other in comp["employees"].values():
        if other is not e:
            other["morale"] = max(0, other["morale"] - 3)
    co.sent(g, comp, e["name"], "Notice of termination", "Your employment ends after the one month notice period, on %s." % fmt_day(e["leaving"]))
    return "%s was given one month notice and leaves on %s. They keep working (with less enthusiasm) and are paid until then. ('fire %s cancel' to undo)" % (
        e["name"], fmt_day(e["leaving"]), e["id"])


@cmd("Staff & training", "wage <E> <amount>")
def cmd_wage(g, pid, comp, args, rest):
    """Change an employee's monthly wage."""
    need(len(args) >= 2, "Usage: wage <E> <amount>")
    e = find(comp["employees"], args[0], "employee")
    new = int(to_amount(args[1]))
    diff = (new - e["wage"]) / float(e["wage"])
    e["morale"] = max(0, min(100, e["morale"] + int(diff * 150)))
    e["wage"] = new
    return "%s now earns %s per month (morale %d)." % (e["name"], money(new), e["morale"])


@cmd("Staff & training", "promote <E>")
def cmd_promote(g, pid, comp, args, rest):
    """Promote an apprentice (skill 2+ with a field certificate) to technician."""
    need(args, "Usage: promote <E>")
    e = find(comp["employees"], args[0], "employee")
    need(e["role"] == "apprentice", "Only apprentices can be promoted")
    need(e["skill"] >= 2 and any(x in [f["cert"] for f in data.FIELDS.values()] for x in e["certs"]),
         "Needs skill 2+ and a field certificate (train them first)")
    e["role"] = "technician"
    e["wage"] = max(e["wage"], int(data.WAGES["technician"] * (0.9 + 0.08 * e["skill"]) / 10) * 10)
    e["morale"] = min(100, e["morale"] + 15)
    return "%s is now a technician earning %s." % (e["name"], money(e["wage"]))


@cmd("Staff & training", "courses")
def cmd_courses(g, pid, comp, args, rest):
    """Available training courses."""
    rows = [[k, v["name"], money(v["cost"]), "%d days" % v["days"], ", ".join(CERT_SHORT.get(x, x) for x in v["requires"]) or "-"]
            for k, v in data.COURSES.items()]
    return table(["Id", "Course", "Cost", "Duration", "Requires"], rows) + "\ntrain <employee> <course-id>   (courses start on Mondays)"


@cmd("Staff & training", "train <E> <course>")
def cmd_train(g, pid, comp, args, rest):
    """Send an employee on a course."""
    need(len(args) >= 2, "Usage: train <E> <course>")
    e = find(comp["employees"], args[0], "employee")
    course = args[1].lower()
    need(course in data.COURSES, "Unknown course (see 'courses')")
    need(not e.get("temp"), "%s is a temp from the agency; the agency trains its own people." % e["name"])
    info = data.COURSES[course]
    need(not e.get("training"), "%s is already booked on a course" % e["name"])
    need(course in ("skill", "office") or course not in e["certs"], "%s already has this certificate" % e["name"])
    need(not (course == "skill" and e["skill"] >= 5), "Already at maximum skill")
    missing = [r for r in info["requires"] if r not in e["certs"]]
    need(not missing, "%s first needs: %s" % (e["name"], ", ".join(data.COURSES[m]["name"] for m in missing)))
    need(comp["cash"] >= info["cost"], "Not enough cash")
    start = next_monday(g.s["day"])
    full = ""
    if random.random() < 0.15:
        start += 7
        full = " (the first session was fully booked)"
    end = add_workdays(start, info["days"] - 1)
    e["training"] = {"course": course, "start": start, "end": end}
    co.ledger(g, comp, -info["cost"], "Training %s" % e["name"], pl="cost")
    return "%s booked on '%s' from %s to %s%s. They are unavailable for work then." % (e["name"], info["name"], fmt_day(start), fmt_day(end), full)


# ======================================================================= FIELDS
@cmd("Technical fields", "fields", aliases=("tree",))
def cmd_fields(g, pid, comp, args, rest):
    """The technical branch tree and what you need to unlock each branch."""
    have_c = set()
    for e in comp["employees"].values():
        if e["status"] == "active":
            have_c |= set(e["certs"])
    rows = []
    for f, info in data.FIELDS.items():
        if f in comp["fields"]:
            st = c("UNLOCKED", "green")
        elif f in comp["licenses"]:
            st = c("license pending until %s" % fmt_day(comp["licenses"][f])[4:], "yellow")
        else:
            miss = [data.FIELDS[p]["name"] for p in info["requires"] if p not in comp["fields"]]
            if info["cert"] not in have_c:
                miss.append("employee with %s" % CERT_SHORT[info["cert"]])
            st = c("available - 'unlock %s'" % f, "cyan") if not miss else "needs " + ", ".join(miss)
        rows.append([f, info["name"], ", ".join(data.FIELDS[p]["name"] for p in info["requires"]) or "-",
                     CERT_SHORT[info["cert"]], money(info["license"]), st])
    return table(["Id", "Branch", "Builds on", "Cert", "License", "Status"], rows)


@cmd("Technical fields", "unlock <field>")
def cmd_unlock(g, pid, comp, args, rest):
    """Apply for a license to work in a new technical branch."""
    need(args, "Usage: unlock <field>")
    f = args[0].lower()
    need(f in data.FIELDS, "Unknown field")
    info = data.FIELDS[f]
    need(f not in comp["fields"] and f not in comp["licenses"], "Already unlocked or pending")
    miss = [p for p in info["requires"] if p not in comp["fields"]]
    need(not miss, "First unlock: %s" % ", ".join(miss))
    need(any(info["cert"] in e["certs"] and e["status"] == "active" for e in comp["employees"].values()),
         "You need an employee with '%s' (train or hire one)" % data.COURSES[info["cert"]]["name"])
    need(comp["cash"] >= info["license"], "Not enough cash")
    co.ledger(g, comp, -info["license"], "License %s" % info["name"], pl="cost")
    comp["licenses"][f] = add_workdays(g.s["day"], 5)
    return "License application for %s filed. Granted on %s." % (info["name"], fmt_day(comp["licenses"][f]))


# ======================================================================= FINANCE
@cmd("Finance", "finance", aliases=("fin", "money"))
def cmd_finance(g, pid, comp, args, rest):
    """Cash, debts, receivables, monthly costs and recent transactions."""
    mc = co.monthly_costs(g, comp)
    rec = sum(i["amount"] for i in comp["invoices"].values() if i["status"] == "sent")
    dep = sum(d["amount"] for d in comp["deposits"].values())
    pay = sum(b["amount"] for b in comp["bills"].values() if b["status"] == "unpaid")
    lines = [header("Finance - %s" % comp["name"]),
             "Cash: %s   Overdraft limit: %s   Loans: %s at %d loan(s) - see 'bank'" % (
                 money(comp["cash"]), money(bank.state(comp)["overdraft"]), money(bank.debt(comp)),
                 sum(1 for l in bank.state(comp)["loans"].values() if l["status"] == "active")),
             "Open invoices (receivable): %s   Payments to process: %s   Supplier bills: %s" % (money(rec), money(dep), money(pay)),
             "Monthly costs: %s (wages %s, vehicles %s, rent %s, interest %s)" % (
                 money(sum(mc.values())), money(mc["wages"]), money(mc["vehicles"]), money(mc["rent"]), money(mc["interest"])),
             "Tax owed or to be filed (estimate): %s   - see 'taxes'" % money(taxes.liabilities(comp)),
             "Company valuation (public estimate): %s" % money(co.valuation(g, comp)), "", c("Recent transactions", "b")]
    for l in comp["ledger"][-15:]:
        lines.append("  %s  %12s  %s" % (fmt_day(l["day"])[4:], money(l["amount"]), l["text"]))
    return "\n".join(lines)


@cmd("Finance", "payments", aliases=("receivables",))
def cmd_payments(g, pid, comp, args, rest):
    """Received payments waiting to be processed, and open invoices."""
    out = [header("Received payments (process with 'process')")]
    out.append(table(["Id", "Invoice", "Amount", "Received"], [[d["id"], d["invoice"], money(d["amount"]), fmt_day(d["day"])[4:]] for d in comp["deposits"].values()])
               if comp["deposits"] else "none")
    out.append(header("Open invoices"))
    from . import commands_collect, commands_court
    rows = []
    for i in comp["invoices"].values():
        if i["status"] == "sent":
            late = g.s["day"] > i["due"]
            rows.append([i["id"], comp["customers"][i["customer"]]["name"][:22], money(i["amount"]),
                         c(fmt_day(i["due"])[4:], "red") if late else fmt_day(i["due"])[4:], i["reminders"],
                         c("court %s" % i["id"], "red") if not commands_court.why_not(g, i) else
                         c("collect %s" % i["id"], "red") if not commands_collect.why_not(g, i) else ""])
        elif i["status"] == "collector":
            rows.append([i["id"], comp["customers"][i["customer"]]["name"][:22], money(i["amount"]), fmt_day(i["due"])[4:], i["reminders"], "with debt collector"])
        elif i["status"] == "court":
            from . import commands_court
            rows.append([i["id"], comp["customers"][i["customer"]]["name"][:22], money(i["court"]["total"] - i["court"]["paid"]), fmt_day(i["due"])[4:], i["reminders"],
                         "court: " + i["court"]["status"]])
    out.append(table(["Invoice", "Customer", "Amount", "Due", "Reminders", ""], rows) if rows else "none")
    return "\n".join(out)


@cmd("Finance", "process [all|D]")
def cmd_process(g, pid, comp, args, rest):
    """Book received customer payments into your bank account."""
    need(comp["deposits"], "No payments to process")
    keys = list(comp["deposits"]) if not args or args[0] == "all" else [args[0].upper()]
    total = 0
    for k in keys:
        d = find(comp["deposits"], k, "payment")
        co.ledger(g, comp, d["amount"], "Payment %s" % d["invoice"])
        total += d["amount"]
        del comp["deposits"][d["id"]]
    return "Processed %d payment(s): %s added to cash." % (len(keys), money(total))


@cmd("Finance", "invoices")
def cmd_invoices(g, pid, comp, args, rest):
    """All invoices."""
    rows = [[i["id"], i["wo"], comp["customers"][i["customer"]]["name"][:22], money(i["amount"]), fmt_day(i["due"])[4:], i["status"]]
            for i in comp["invoices"].values()]
    return table(["Invoice", "WO", "Customer", "Amount", "Due", "Status"], rows) if rows else "No invoices yet."


@cmd("Finance", "remind <INV>")
def cmd_remind(g, pid, comp, args, rest):
    """Send a payment reminder for an overdue invoice."""
    need(args, "Usage: remind <invoice>")
    i = find(comp["invoices"], args[0], "invoice")
    need(i["status"] == "sent", "Invoice is %s" % i["status"])
    need(g.s["day"] >= i["due"] - 2, "The invoice is not due yet (%s)" % fmt_day(i["due"]))
    days = i.setdefault("reminder_days", [])
    need(not days or days[-1] != g.s["day"], "You already sent a reminder for %s today" % i["id"])
    i["reminders"] += 1
    days.append(g.s["day"])
    if i["reminders"] > i.get("ignores", 0):          # this reminder works
        i["pay_day"] = min(i["pay_day"], add_workdays(g.s["day"], random.randint(2, 6 + 3 * min(3, i["reminders"]))))
    cu = comp["customers"][i["customer"]]
    co.sent(g, comp, cu["email"], "Reminder invoice %s" % i["id"], "Our invoice of %s was due %s. Please pay." % (money(i["amount"]), fmt_day(i["due"])))
    from . import commands_collect
    if not commands_collect.why_not(g, i):
        return "Reminder sent to %s. This customer has ignored %d reminders: you can send the debt collector ('collect %s')." % (
            cu["email"], commands_collect.ignored(i, g.s["day"]), i["id"])
    return "Reminder sent to %s." % cu["email"]


@cmd("Finance", "bills")
def cmd_bills(g, pid, comp, args, rest):
    """Supplier bills you have to pay."""
    rows = [[b["id"], b["supplier"], b["po"], money(b["amount"]),
             c(fmt_day(b["due"])[4:], "red") if g.s["day"] > b["due"] else fmt_day(b["due"])[4:], b["status"]]
            for b in comp["bills"].values() if b["status"] == "unpaid"]
    return table(["Bill", "Supplier", "PO", "Amount", "Due", "Status"], rows) if rows else "No unpaid bills."


@cmd("Finance", "pay <B|all>")
def cmd_pay(g, pid, comp, args, rest):
    """Pay supplier bills."""
    need(args, "Usage: pay <bill|all>")
    bills = [b for b in comp["bills"].values() if b["status"] == "unpaid"] if args[0] == "all" else [find(comp["bills"], args[0], "bill")]
    paid = 0
    for b in sorted(bills, key=lambda b: b["due"]):
        if b["status"] != "unpaid" or comp["cash"] < b["amount"]:
            continue
        b["status"] = "paid"
        co.ledger(g, comp, -b["amount"], "Bill %s %s" % (b["id"], b["supplier"]))
        b2b.bill_paid(g, comp, b)
        paid += b["amount"]
    need(paid, "Nothing paid (not enough cash?)")
    return "Paid %s." % money(paid)


# ======================================================================= GROUP
@cmd("Group & acquisitions", "companies", aliases=("group",))
def cmd_companies(g, pid, comp, args, rest):
    """Your companies. The active one is marked *."""
    p = g.s["players"][pid]
    rows = []
    for cid in p["companies"]:
        x = g.s["companies"][cid]
        rows.append([("*" if cid == p["active"] else " ") + cid, x["name"], x["hq"], ", ".join(x["fields"]), money(x["cash"]),
                     len(x["employees"]), int(x["reputation"]), money(co.valuation(g, x))])
    return table(["Id", "Name", "HQ", "Fields", "Cash", "Staff", "Rep", "Value"], rows) + "\nswitch <id> to manage another company"


@cmd("Group & acquisitions", "switch <C>")
def cmd_switch(g, pid, comp, args, rest):
    """Manage another company in your group."""
    need(args, "Usage: switch <company>")
    p = g.s["players"][pid]
    need(args[0].upper() in p["companies"], "You don't own %s" % args[0])
    p["active"] = args[0].upper()
    return "Now managing %s." % g.s["companies"][p["active"]]["name"]


@cmd("Group & acquisitions", "transfer <amount> <C>")
def cmd_transfer(g, pid, comp, args, rest):
    """Move cash between your companies."""
    need(len(args) >= 2, "Usage: transfer <amount> <company>")
    amt = to_amount(args[0])
    other = find(g.s["companies"], args[1], "company")
    need(other["owner"] == pid and other["id"] != comp["id"], "You can only transfer to your own other companies")
    need(comp["cash"] >= amt, "Not enough cash")
    co.ledger(g, comp, -amt, "Transfer to %s" % other["name"])
    co.ledger(g, other, amt, "Transfer from %s" % comp["name"])
    return "Transferred %s to %s." % (money(amt), other["name"])


@cmd("Group & acquisitions", "lend <E> <C>")
def cmd_lend(g, pid, comp, args, rest):
    """Move an employee to a sister company."""
    need(len(args) >= 2, "Usage: lend <employee> <company>")
    e = find(comp["employees"], args[0], "employee")
    other = find(g.s["companies"], args[1], "company")
    need(other["owner"] == pid and other["id"] != comp["id"], "Only to your own companies")
    del comp["employees"][e["id"]]
    for w in comp["workorders"].values():
        if e["id"] in w["crew"]:
            w["crew"].remove(e["id"])
    other["employees"][e["id"]] = e
    return "%s now works for %s." % (e["name"], other["name"])


@cmd("Group & acquisitions", "found <name> | <field> | <city> | <capital>")
def cmd_found(g, pid, comp, args, rest):
    """Start a sister company (EUR 12,000 + capital from the active company). Any branch your group already masters' prerequisites for."""
    parts = [p.strip() for p in rest.split("|")]
    need(len(parts) == 4, "Usage: found <name> | <field> | <city> | <capital>")
    name, field, city, cap = parts[0], parts[1].lower(), match_city(parts[2]), to_amount(parts[3])
    need(field in data.FIELDS, "Unknown field")
    gfields = set(f for x in g.group(comp) for f in x["fields"])
    miss = [p for p in data.FIELDS[field]["requires"] if p not in gfields]
    need(not miss, "Your group first needs: %s" % ", ".join(miss))
    need(cap >= 10000, "Minimum starting capital EUR 10,000")
    need(comp["cash"] >= cap + 12000, "Not enough cash (%s needed)" % money(cap + 12000))
    co.ledger(g, comp, -(cap + 12000), "Founding %s" % name)
    new = co.new_company(g, pid, name, field, city, cash=cap)
    new["parent"] = comp["id"]
    g.s["players"][pid]["companies"].append(new["id"])
    g.news("%s founded sister company %s (%s) in %s." % (comp["name"], name, data.FIELDS[field]["name"], city))
    return "Founded %s (%s). Use 'switch %s'. Sister companies refer customers to each other and can subcontract work." % (name, new["id"], new["id"])


@cmd("Group & acquisitions", "market", aliases=("businesses",))
def cmd_market(g, pid, comp, args, rest):
    """Businesses for sale, and other players' companies (public information only)."""
    rows = [[b["id"], b["name"], b["city"], ", ".join(b["fields"]), len(b["employees"]), b["reputation"], money(b["asking"])]
            for b in g.s["world"]["market"].values()]
    out = [header("Businesses for sale"), table(["Id", "Name", "City", "Fields", "Staff", "Rep", "Asking"], rows)]
    others = [x for x in g.s["companies"].values() if x["owner"] != pid]
    if others:
        out.append(header("Companies of other players (make an offer to see their books)"))
        out.append(table(["Id", "Name", "Owner", "City", "Fields", "Staff", "Rep", "Est. value"],
                         [[x["id"], x["name"], g.s["players"][x["owner"]]["name"], x["hq"], ", ".join(x["fields"]),
                           len(x["employees"]), int(x["reputation"]), money(co.valuation(g, x))] for x in others]))
    out.append("offer <id> <price> to buy (paid by your active company)")
    return "\n".join(out)


@cmd("Group & acquisitions", "offer <BIZ|C> <price>")
def cmd_offer(g, pid, comp, args, rest):
    """Make a takeover offer for a business or a friend's company."""
    need(len(args) >= 2, "Usage: offer <business|company> <price>")
    key = args[0].upper()
    price = to_amount(args[1])
    need(comp["cash"] >= price, "%s does not have %s in cash (consider 'loan')" % (comp["name"], money(price)))
    ofid = g.new_id("OF")
    if key in g.s["world"]["market"]:
        biz = g.s["world"]["market"][key]
        g.s["world"]["offers"][ofid] = {"id": ofid, "kind": "npc", "buyer": comp["id"], "target": key, "price": price,
                                        "status": "pending", "counter": None, "respond": add_workdays(g.s["day"], random.randint(1, 3))}
        return "Offer %s of %s for %s sent. The owner will respond within a few days." % (ofid, money(price), biz["name"])
    target = find(g.s["companies"], key, "business or company")
    need(target["owner"] != pid, "You already own that company")
    g.s["world"]["offers"][ofid] = {"id": ofid, "kind": "player", "buyer": comp["id"], "target": target["id"], "price": price,
                                    "status": "pending", "counter": None}
    owner = g.s["players"][target["owner"]]["name"]
    g.out(target["owner"], c("TAKEOVER OFFER %s: %s (%s) offers %s for your company %s. "
                             "'offers', 'accept %s', 'counter %s <price>' or 'decline %s'. "
                             "While the offer is open they may inspect your books." % (
                                 ofid, comp["name"], g.s["players"][pid]["name"], money(price), target["name"], ofid, ofid, ofid), "magenta", "b"))
    return "Offer %s sent to %s. You can now 'inspect %s' (due diligence)." % (ofid, owner, target["id"])


@cmd("Group & acquisitions", "offers")
def cmd_offers(g, pid, comp, args, rest):
    """Takeover offers you made or received."""
    rows = []
    mine = set(g.s["players"][pid]["companies"])
    for of in g.s["world"]["offers"].values():
        if of["status"] not in ("pending", "countered"):
            continue
        tgt_name = g.s["world"]["market"][of["target"]]["name"] if of["kind"] == "npc" and of["target"] in g.s["world"]["market"] else \
            g.s["companies"].get(of["target"], {}).get("name", "?")
        if of["buyer"] in mine:
            rows.append([of["id"], "outgoing", tgt_name, money(of["price"]), of["status"] + (" %s" % money(of["counter"]) if of["counter"] else "")])
        elif of["kind"] == "player" and of["target"] in mine:
            rows.append([of["id"], "INCOMING from %s" % g.s["companies"][of["buyer"]]["name"], tgt_name, money(of["price"]),
                         of["status"] + (" %s" % money(of["counter"]) if of["counter"] else "")])
    return table(["Offer", "Direction", "Company", "Price", "Status"], rows) if rows else "No open offers."


def _get_offer(g, key):
    of = find(g.s["world"]["offers"], key, "offer")
    need(of["status"] in ("pending", "countered"), "Offer is %s" % of["status"])
    return of


@cmd("Group & acquisitions", "accept <OF>")
def cmd_accept(g, pid, comp, args, rest):
    """Accept a takeover offer for your company, or a counter offer on your bid."""
    need(args, "Usage: accept <offer>")
    of = _get_offer(g, args[0])
    mine = g.s["players"][pid]["companies"]
    if of["buyer"] in mine:
        need(of["status"] == "countered", "Wait for an answer first")
        if of["kind"] == "npc":
            biz = g.s["world"]["market"].get(of["target"])
            need(biz, "That business is no longer for sale")
            buyer = g.s["companies"][of["buyer"]]
            need(buyer["cash"] >= of["counter"], "Not enough cash in %s" % buyer["name"])
            g._buy_npc(buyer, biz, of["counter"], of)
            return g.take_events(buyer)
        g._transfer_company(of, of["counter"])
        return "Deal done."
    need(of["kind"] == "player" and of["target"] in mine, "That offer is not for you")
    need(of["status"] == "pending", "You made a counter offer; wait for the buyer")
    g._transfer_company(of, of["price"])
    return "You accepted the offer."


@cmd("Group & acquisitions", "decline <OF>")
def cmd_decline(g, pid, comp, args, rest):
    """Decline (or withdraw) a takeover offer."""
    need(args, "Usage: decline <offer>")
    of = _get_offer(g, args[0])
    mine = g.s["players"][pid]["companies"]
    need(of["buyer"] in mine or of["target"] in mine, "That offer has nothing to do with you")
    of["status"] = "declined"
    other = g.s["companies"].get(of["target"] if of["buyer"] in mine else of["buyer"])
    if of["kind"] == "player" and other:
        g.out(other["owner"], c("Offer %s was declined." % of["id"], "yellow"))
    return "Offer %s declined." % of["id"]


@cmd("Group & acquisitions", "counter <OF> <price>")
def cmd_counter(g, pid, comp, args, rest):
    """Counter a takeover offer (as seller), or re-bid on a business (as buyer)."""
    need(len(args) >= 2, "Usage: counter <offer> <price>")
    of = _get_offer(g, args[0])
    price = to_amount(args[1])
    mine = g.s["players"][pid]["companies"]
    if of["kind"] == "player" and of["target"] in mine:
        of["status"] = "countered"
        of["counter"] = price
        buyer = g.s["companies"][of["buyer"]]
        g.out(buyer["owner"], c("Counter offer on %s: %s wants %s. 'accept %s' or 'decline %s'." % (
            of["id"], g.s["companies"][of["target"]]["name"], money(price), of["id"], of["id"]), "magenta"))
        return "Counter offer of %s sent." % money(price)
    need(of["buyer"] in mine, "That offer is not yours")
    if of["kind"] == "npc":
        of["price"] = price
        of["status"] = "pending"
        of["counter"] = None
        of["respond"] = add_workdays(g.s["day"], random.randint(1, 2))
        return "New bid of %s sent." % money(price)
    of["price"] = price
    of["status"] = "pending"
    of["counter"] = None
    target = g.s["companies"][of["target"]]
    g.out(target["owner"], c("Offer %s raised to %s for %s. 'accept %s'." % (of["id"], money(price), target["name"], of["id"]), "magenta"))
    return "Raised your offer to %s." % money(price)


@cmd("Group & acquisitions", "inspect <C>", aliases=("duediligence",))
def cmd_inspect(g, pid, comp, args, rest):
    """Look at the books of a company you made an offer for (due diligence)."""
    need(args, "Usage: inspect <company>")
    target = find(g.s["companies"], args[0], "company")
    mine = g.s["players"][pid]["companies"]
    allowed = target["owner"] == pid or any(
        of["kind"] == "player" and of["target"] == target["id"] and of["buyer"] in mine and of["status"] in ("pending", "countered")
        for of in g.s["world"]["offers"].values())
    need(allowed, "Company information is private. Make an offer first ('offer %s <price>')." % target["id"])
    mc = co.monthly_costs(g, target)
    lines = [header("Due diligence: %s" % target["name"]),
             "Cash %s, loan %s, valuation %s, reputation %d" % (money(target["cash"]), money(target["loan"]), money(co.valuation(g, target)), target["reputation"]),
             "Fields: %s" % ", ".join(target["fields"]),
             "Monthly costs %s" % money(sum(mc.values())),
             "Open work orders: %d worth %s" % (
                 sum(1 for w in target["workorders"].values() if w["status"] in ("planning", "scheduled", "in_progress")),
                 money(sum(w["price"] for w in target["workorders"].values() if w["status"] in ("planning", "scheduled", "in_progress")))),
             "Receivables %s, unpaid bills %s" % (
                 money(sum(i["amount"] for i in target["invoices"].values() if i["status"] == "sent")),
                 money(sum(b["amount"] for b in target["bills"].values() if b["status"] == "unpaid"))),
             "Staff: " + ", ".join("%s (%s, skill %d)" % (e["name"], e["role"], e["skill"]) for e in target["employees"].values()),
             "Vehicles: " + ", ".join(data.VEHICLES[v["type"]]["name"] for v in target["vehicles"].values())]
    return "\n".join(lines)


# ======================================================================= WORLD
@cmd("World & multiplayer", "news [n]", no_company=True)
def cmd_news(g, pid, comp, args, rest):
    """Global news: regulations, new and discontinued systems, acquisitions, tenders."""
    n = int(args[0]) if args else 15
    items = g.s["world"]["news"][-n:]
    return "\n".join("%s  %s" % (c(fmt_day(i["day"])[4:], "dim"), i["text"]) for i in items) or "No news yet."


@cmd("World & multiplayer", "regs", aliases=("regulations",), no_company=True)
def cmd_regs(g, pid, comp, args, rest):
    """Regulations currently in force."""
    act = world.active_regs(g)
    soon = world.upcoming_regs(g)
    out = []
    if soon:
        out.append(header("Announced (not in force yet)"))
        for rid, starts in soon:
            reg = data.REGULATIONS[rid]
            out.append("%s from %s (in %d days)\n  %s\n  Prepare: %s" % (c(reg["name"], "b"), fmt_day(starts), starts - g.s["day"], reg["on"], reg.get("prepare", "-")))
    if not act:
        out.append("No special regulations are in force right now.")
        return "\n".join(out)
    out.append(header("Regulations in force"))
    for rid in act:
        reg = data.REGULATIONS[rid]
        out.append("%s (since %s)\n  %s" % (c(reg["name"], "b"), fmt_day(g.s["world"]["regs"][rid]["since"]), reg["on"]))
    return "\n".join(out)


@cmd("World & multiplayer", "tenders", no_company=True)
def cmd_tenders(g, pid, comp, args, rest):
    """Public tenders everybody can bid on."""
    rows = []
    for t in g.s["world"]["tenders"].values():
        if t["status"] == "open" or g.s["day"] - t["deadline"] < 20:
            my = t["bids"].get(comp["id"]) if comp else None
            rows.append([t["id"], t["title"][:60], data.FIELDS[data.JOBS[t["job"]]["field"]]["name"], fmt_day(t["deadline"])[4:],
                         t["status"] if t["status"] == "open" else "won by %s (%s)" % (t["winner"], money(t["price"])),
                         money(my) if my else "-"])
    return (table(["Id", "Tender", "Field", "Closes", "Status", "Your bid"], rows) if rows else "No tenders right now.") + \
        "\nbid <tender> <price>   (lowest valid bid wins; outside contractors bid too)"


@cmd("World & multiplayer", "bid <T> <price>")
def cmd_bid(g, pid, comp, args, rest):
    """Bid on a public tender."""
    need(len(args) >= 2, "Usage: bid <tender> <price>")
    t = find(g.s["world"]["tenders"], args[0], "tender")
    need(t["status"] == "open", "Tender is closed")
    job = data.JOBS[t["job"]]
    need(job["field"] in comp["fields"], "You need a %s license to bid" % data.FIELDS[job["field"]]["name"])
    price = to_amount(args[1])
    t["bids"][comp["id"]] = price
    fair = t["fair"]
    return "Bid of %s placed on %s (%d units of %s, about %d labour hours). Result on %s." % (
        money(price), t["id"], t["units"], job["name"], job["hours"] * t["units"], fmt_day(t["deadline"])) + \
        ("" if price < fair * 2 else c(" That looks very high.", "yellow"))


@cmd("World & multiplayer", "leaderboard", aliases=("lb", "scores"), no_company=True)
def cmd_leaderboard(g, pid, comp, args, rest):
    """Public ranking of all players."""
    rows = []
    for p_id, p in g.s["players"].items():
        comps = [g.s["companies"][x] for x in p["companies"]]
        if not comps:
            continue
        val = sum(co.valuation(g, x) for x in comps)
        rep = sum(x["reputation"] for x in comps) / len(comps)
        rows.append([p["name"], len(comps), ", ".join(x["name"] for x in comps)[:50], int(rep), val])
    rows.sort(key=lambda r: -r[4])
    return table(["Player", "Companies", "Names", "Rep", "Group value"], [r[:4] + [money(r[4])] for r in rows])


@cmd("World & multiplayer", "players", aliases=("who",), no_company=True)
def cmd_players(g, pid, comp, args, rest):
    """Who is in this game."""
    rows = [[p["name"], "online" if x in g.connected else "offline", "ready" if p["ready"] else "playing", len(p["companies"])]
            for x, p in g.s["players"].items()]
    return table(["Player", "Connection", "Day", "Companies"], rows)


@cmd("World & multiplayer", "say <text>", aliases=("chat", "all"), no_company=True)
def cmd_say(g, pid, comp, args, rest):
    """Chat with the other players."""
    need(rest, "Usage: say <text>")
    g.out(None, c("<%s> " % g.s["players"][pid]["name"], "magenta", "b") + rest)
    return ""


from . import commands_extra  # noqa: E402,F401  (registers contract, supplier, tax and staff commands)
from . import commands_bank  # noqa: E402,F401  (bank, calculations, RFQs and maps)
from . import commands_stock  # noqa: E402,F401  (stock room and apprentice pairing)
from . import commands_rental  # noqa: E402,F401  (renting vans and equipment for a period)
from . import commands_collect  # noqa: E402,F401  (debt collection)
from . import commands_court  # noqa: E402,F401  (court cases)
from . import commands_customer  # noqa: E402,F401  (reschedule requests, payment calls, maintenance on hold)
from . import commands_workshop  # noqa: E402,F401  (build your own systems and sell them wholesale)
from . import commands_temp  # noqa: E402,F401  (temporary staff from an agency)
from . import commands_valuation  # noqa: E402,F401  (valuations of companies for sale)
