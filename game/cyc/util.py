"""Small helpers: dates, formatting, tables, colours and random name generation."""
import datetime
import math
import os
import random
import sys

START_DATE = datetime.date(2027, 1, 4)  # a Monday
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# ---------------------------------------------------------------- colours
_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None
if os.name == "nt":
    os.system("")  # enables ANSI escape handling in the Windows console

CODES = {"b": "1", "dim": "2", "red": "31", "green": "32", "yellow": "33",
         "blue": "34", "magenta": "35", "cyan": "36"}


def c(text, *styles):
    """Wrap text in colour markers. Rendering happens in render() so the
    server can send plain markers and each client decides on colour."""
    if not styles:
        return str(text)
    return "\x01%s\x02%s\x03" % (",".join(styles), text)


def render(text, color=None):
    color = _COLOR if color is None else color
    out = []
    i = 0
    stack = []
    while i < len(text):
        ch = text[i]
        if ch == "\x01":
            j = text.index("\x02", i)
            styles = text[i + 1:j].split(",")
            stack.append(styles)
            if color:
                out.append("\033[" + ";".join(CODES.get(s, "0") for s in styles) + "m")
            i = j + 1
        elif ch == "\x03":
            if stack:
                stack.pop()
            if color:
                out.append("\033[0m")
                for st in stack:
                    out.append("\033[" + ";".join(CODES.get(s, "0") for s in st) + "m")
            i += 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def strip(text):
    return render(text, color=False)


# ---------------------------------------------------------------- dates
def date_of(day):
    return START_DATE + datetime.timedelta(days=day)


MONTH_DAYS = 31     # the game counts a month as 31 days


def add_months(day, n=1):
    """n months later, counting a month as 31 days."""
    return day + MONTH_DAYS * n


def days_too_late(day, wanted):
    """Customers accept a date up to one month after the date they asked for; this is how many days later than that it is."""
    if wanted is None or day is None:
        return 0
    return max(0, day - add_months(wanted, 1))


def fmt_day(day):
    if day is None:
        return "-"
    d = date_of(day)
    return "%s %02d-%02d-%d" % (WEEKDAYS[d.weekday()], d.day, d.month, d.year)       # European: day-month-year


_WORKDAY = {}


def is_workday(day):
    w = _WORKDAY.get(day)
    if w is None:
        w = _WORKDAY[day] = date_of(day).weekday() < 5
    return w


def next_workday(day):
    while not is_workday(day):
        day += 1
    return day


def add_workdays(day, n):
    """Return the day that is n working days after `day` (real delivery time)."""
    d = day
    while n > 0:
        d += 1
        if is_workday(d):
            n -= 1
    return next_workday(d)


def next_monday(day):
    d = day + 1
    while date_of(d).weekday() != 0:
        d += 1
    return d


def parse_day(text, today):
    """Accepts +N (working days), DD-MM-YYYY (or DD/MM/YYYY), YYYY-MM-DD, 'today', 'tomorrow' or 'mon'..'fri'."""
    t = text.strip().lower()
    if t in ("today", "now"):
        return today
    if t == "tomorrow":
        return next_workday(today + 1)
    if t.startswith("+"):
        return add_workdays(today, int(t[1:]))
    for i, w in enumerate(WEEKDAYS):
        if t == w.lower():
            d = today + 1
            while date_of(d).weekday() != i:
                d += 1
            return d
    d = None
    parts = t.replace("/", "-").replace(".", "-").split("-")
    try:
        if len(parts) == 3 and len(parts[0]) == 4:
            d = datetime.date(int(parts[0]), int(parts[1]), int(parts[2]))      # 2027-03-17
        elif len(parts) == 3:
            y = int(parts[2])
            d = datetime.date(y + 2000 if y < 100 else y, int(parts[1]), int(parts[0]))   # 17-03-2027 (European)
    except ValueError:
        d = None
    if d is None:
        raise ValueError("Unknown date '%s'. Use DD-MM-YYYY, +N, tomorrow or mon..fri" % text)
    return (d - START_DATE).days


# ---------------------------------------------------------------- formatting
def money(v):
    sign = "-" if v < 0 else ""
    return "%sEUR %s" % (sign, "{:,.0f}".format(abs(v)))


def table(headers, rows, max_width=None):
    rows = [[strip_or(x) for x in r] for r in rows]
    vis = [[len(strip(x)) for x in r] for r in rows]
    widths = [len(h) for h in headers]
    for r in vis:
        for i, w in enumerate(r):
            widths[i] = max(widths[i], w)
    if max_width:
        widths = [min(w, max_width) for w in widths]
    line = "  ".join(c(h.ljust(widths[i]), "b") for i, h in enumerate(headers))
    out = [line, c("  ".join("-" * w for w in widths), "dim")]
    for r, v in zip(rows, vis):
        cells = []
        for i, x in enumerate(r):
            cells.append(x + " " * max(0, widths[i] - v[i]))
        out.append("  ".join(cells).rstrip())
    return "\n".join(out)


def strip_or(x):
    return "" if x is None else str(x)


def header(title):
    return c("== %s ==" % title, "b", "cyan")


def bar(value, maximum=100, width=10):
    filled = int(round(width * max(0, min(value, maximum)) / float(maximum)))
    return "[" + "#" * filled + "." * (width - filled) + "]"


def poisson(lam):
    if lam <= 0:
        return 0
    L = math.exp(-lam)
    k, p = 0, 1.0
    while True:
        p *= random.random()
        if p <= L:
            return k
        k += 1


# ---------------------------------------------------------------- names
FIRST = ["Jan", "Sanne", "Daan", "Emma", "Lucas", "Julia", "Sem", "Tess", "Noah", "Lisa",
         "Bram", "Eva", "Finn", "Anna", "Milan", "Sara", "Thijs", "Lotte", "Ruben", "Fleur",
         "Mohamed", "Yasmin", "Kevin", "Priya", "Tom", "Nina", "Luuk", "Iris", "Omar", "Mila",
         "Jesse", "Roos", "Stijn", "Zoe", "Ahmed", "Lena", "Max", "Femke", "Pieter", "Chloe"]
LAST = ["de Jong", "Jansen", "de Vries", "van den Berg", "Bakker", "Visser", "Smit", "Meijer",
        "de Boer", "Mulder", "Bos", "Vos", "Peters", "Hendriks", "van Leeuwen", "Dekker",
        "Brouwer", "de Wit", "Dijkstra", "Smits", "de Graaf", "van der Meer", "Kok", "Jacobs",
        "Yilmaz", "El Amrani", "Novak", "Schouten", "Willems", "Hoekstra"]
BIZ_PREFIX = ["North", "Delta", "Prime", "Green", "Urban", "Polder", "Rapid", "Solid", "Blue",
              "Summit", "Bright", "Core", "Nova", "Iron", "Oak", "River", "Metro", "Apex"]
BIZ_KIND = ["Logistics", "Dental Clinic", "Bakery", "Real Estate", "School", "Hotel",
            "Supermarket", "Office Park", "Sports Club", "Garage", "Care Home", "Brewery",
            "Housing Corp.", "Restaurant", "Printing", "Warehouse", "Library", "Gym"]
STREETS = ["Kerkstraat", "Dorpsstraat", "Stationsweg", "Molenweg", "Schoolstraat", "Lindelaan",
           "Parkweg", "Julianastraat", "Beatrixlaan", "Industrieweg", "Havenkade", "Eikenlaan",
           "Wilhelminastraat", "Nieuwstraat", "Marktplein", "Rozengracht"]


def person_name():
    return "%s %s" % (random.choice(FIRST), random.choice(LAST))


def business_name():
    return "%s %s" % (random.choice(BIZ_PREFIX), random.choice(BIZ_KIND))


def street():
    return "%s %d" % (random.choice(STREETS), random.randint(1, 180))


def email_for(name, domain=None):
    base = name.lower().replace(" ", ".").replace("..", ".")
    base = "".join(ch for ch in base if ch.isalnum() or ch == ".")
    if domain is None:
        domain = random.choice(["mail.nl", "inbox.com", "post.nl", "webmail.eu"])
    return "%s@%s" % (base, domain)


def phone():
    return "06-%08d" % random.randint(10000000, 99999999)


def domain_for(biz):
    return biz.lower().replace(" ", "").replace(".", "") + ".nl"
