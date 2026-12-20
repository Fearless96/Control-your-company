"""The made-up Republic of Kaldoria: an ASCII country map, and for every city
its districts, streets, houses, apartment blocks, offices and industrial
units. Layouts are generated from the city name, so every player in a
multiplayer game sees exactly the same country."""
import random

from . import data
from .util import c, header

STREET_NAMES = ["Linden", "Harbour", "Mill", "Church", "Station", "Market", "Willow", "Chestnut", "Kings", "Queens",
                "Bridge", "Castle", "Orchard", "Meadow", "Foundry", "Canal", "Rose", "Beacon", "Garden", "Elm",
                "Juniper", "Copper", "Lantern", "Sailor", "Weaver", "Hazel", "Falcon", "Granite", "Clover", "Amber",
                "Heron", "Tannery", "Ropewalk", "Saffron", "Thistle", "Ferry", "Windmill", "Quarry", "Laurel", "Cedar"]
SUFFIX = ["Street", "Lane", "Road", "Avenue", "Way", "Close", "Crescent", "Square", "Row", "Drive"]
DISTRICTS = [("Old Town", "centre"), ("Harbour Quarter", "mixed"), ("North End", "residential"),
             ("Riverside", "apartments"), ("Market District", "centre"), ("Garden Suburb", "residential"),
             ("University Quarter", "apartments"), ("Station Quarter", "mixed"), ("Business Park", "office"),
             ("Industrial Estate", "industrial"), ("Hillside", "residential"), ("New Docks", "apartments")]
BLOCK_NAMES = ["Tower", "Court", "Heights", "House", "Residences", "Flats", "Point", "Gardens"]
OFFICE_NAMES = ["Plaza", "Centre", "Office Park", "Trade House", "Works", "Campus"]


def layout(city):
    """Districts -> streets -> buildings for a city (deterministic)."""
    rng = random.Random("kaldoria:" + city)
    size = data.CITY_SIZE.get(city, 2)
    n = 3 + size
    picks = [DISTRICTS[0]] + rng.sample(DISTRICTS[1:], n - 1)
    used = set()
    out = []
    for dname, kind in picks:
        streets = []
        for _ in range(rng.randint(3, 4 + size // 2)):
            while True:
                name = "%s %s" % (rng.choice(STREET_NAMES), rng.choice(SUFFIX))
                if name not in used:
                    used.add(name)
                    break
            if kind in ("residential",) or (kind in ("mixed", "centre") and rng.random() < 0.5):
                b = {"type": "house", "numbers": rng.randint(30, 180)}
            elif kind == "apartments" or (kind in ("mixed", "centre") and rng.random() < 0.6):
                floors = rng.randint(4, 6 + size * 3)
                b = {"type": "apartment", "block": "%s %s" % (name.split()[0], rng.choice(BLOCK_NAMES)),
                     "floors": floors, "per_floor": rng.randint(4, 8), "number": rng.randint(1, 60)}
            elif kind == "office" or kind == "centre":
                b = {"type": "office", "block": "%s %s" % (name.split()[0], rng.choice(OFFICE_NAMES)),
                     "units": rng.randint(6, 40), "number": rng.randint(1, 90)}
            else:
                b = {"type": "industrial", "units": rng.randint(8, 50)}
            b["street"] = name
            streets.append(b)
        out.append({"name": dname, "kind": kind, "streets": streets})
    return out


def random_address(city, ctype, rng=random):
    """Pick an address that suits a consumer or business customer."""
    districts = layout(city)
    want = ["house", "apartment"] if ctype == "consumer" else ["office", "industrial"]
    options = [(d, s) for d in districts for s in d["streets"] if s["type"] in want]
    if not options:
        options = [(d, s) for d in districts for s in d["streets"]]
    d, s = rng.choice(options)
    info = {"district": d["name"], "building": s["type"], "floor": 0, "centre": d["kind"] == "centre"}
    if s["type"] == "house":
        addr = "%s %d" % (s["street"], rng.randint(1, s["numbers"]))
    elif s["type"] == "apartment":
        floor = rng.randint(0, s["floors"] - 1)
        info["floor"] = floor
        addr = "Apt %d.%02d, %s, %s %d" % (floor, rng.randint(1, s["per_floor"]), s["block"], s["street"], s["number"])
    elif s["type"] == "office":
        addr = "Unit %d, %s, %s %d" % (rng.randint(1, s["units"]), s["block"], s["street"], s["number"])
    else:
        addr = "Unit %d, %s" % (rng.randint(1, s["units"]), s["street"])
    info["street"] = addr
    return info


def site_hours_lost(cust):
    """Time lost per working day at the site: parking in the centre, carrying gear up floors."""
    if not cust:
        return 0.0
    lost = 0.25 if cust.get("centre") else 0.0
    if cust.get("building") == "apartment":
        lost += min(1.0, 0.1 * cust.get("floor", 0))
    return lost


def migrate_city(name):
    if name in data.CITIES:
        return name
    return data.OLD_CITIES.get(name, data.DEFAULT_CITY)


# ------------------------------------------------------------------ ASCII maps
W, H = 66, 24
X_KM, Y_KM = 4.0, 11.5


def _cell(x, y):
    return int(round(x / X_KM)) + 2, int(round(y / Y_KM)) + 1


def country_map(comp=None, g=None):
    grid = [["~"] * W for _ in range(H)]
    cities = data.CITIES
    for row in range(H):
        for col in range(W):
            x, y = (col - 2) * X_KM, (row - 1) * Y_KM
            d = min(((x - cx) ** 2 + ((y - cy) * 0.9) ** 2) ** 0.5 for cx, cy in cities.values())
            wobble = 8 * ((col * 7 + row * 13) % 5) / 5.0
            if d < 34 + wobble:
                grid[row][col] = " "
    for _ in range(3):   # smooth the coastline: fill specks of water, drop specks of land
        nxt = [row[:] for row in grid]
        for row in range(H):
            for col in range(W):
                land = sum(1 for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                           if (dr or dc) and 0 <= row + dr < H and 0 <= col + dc < W and grid[row + dr][col + dc] == " ")
                if grid[row][col] == "~" and land >= 5:
                    nxt[row][col] = " "
                elif grid[row][col] == " " and land <= 2:
                    nxt[row][col] = "~"
        grid = nxt
    # roads to the two nearest cities
    names = list(cities)
    for a in names:
        near = sorted(names, key=lambda b: (cities[a][0] - cities[b][0]) ** 2 + (cities[a][1] - cities[b][1]) ** 2)[1:3]
        for b in near:
            (c1, r1), (c2, r2) = _cell(*cities[a]), _cell(*cities[b])
            steps = max(abs(c2 - c1), abs(r2 - r1), 1)
            for i in range(1, steps):
                cc, rr = c1 + (c2 - c1) * i // steps, r1 + (r2 - r1) * i // steps
                if 0 <= rr < H and 0 <= cc < W and grid[rr][cc] == " ":
                    grid[rr][cc] = "."
    legend = []
    for i, name in enumerate(sorted(cities)):
        key = chr(ord("A") + i)
        col, row = _cell(*cities[name])
        mark = "@" if comp and comp["hq"] == name else key
        grid[row][col] = mark
        extra = []
        if comp:
            n = sum(1 for cu in comp["customers"].values() if cu["city"] == name)
            if n:
                extra.append("%d customer%s" % (n, "" if n == 1 else "s"))
            if comp["hq"] == name:
                extra.insert(0, "HQ")
            else:
                from . import world
                extra.append("%d km" % world.distance(comp["hq"], name))
        if name in data.LEZ_CITIES:
            extra.append("ZE-zone")
        legend.append("%s %-12s %s" % (c(mark, "b"), name, c(", ".join(extra), "dim")))
    lines = [header("Map of the %s" % data.COUNTRY)]
    lines += ["  " + "".join(r).replace("~", c("~", "blue")) for r in grid]
    lines.append("  ~ sea   . main road   @ your headquarters   ZE-zone = zero-emission zone when that rule is in force")
    half = (len(legend) + 1) // 2
    for i in range(half):
        left = legend[i]
        right = legend[i + half] if i + half < len(legend) else ""
        from .util import strip
        lines.append("  " + left + " " * max(2, 48 - len(strip(left))) + right)
    lines.append("Type 'map <city>' for districts, streets and buildings.")
    return "\n".join(lines)


def city_map(city, comp=None):
    from . import world
    lay = layout(city)
    lines = [header("%s, %s" % (city, data.COUNTRY))]
    tags = []
    if city in data.LEZ_CITIES:
        tags.append("zero-emission zone possible")
    if comp:
        tags.append("%d km from your HQ" % world.distance(comp["hq"], city))
    if tags:
        lines.append(c(", ".join(tags), "dim"))
    # schematic: districts as blocks
    boxes = ["[%s]" % d["name"] for d in lay]
    for i in range(0, len(boxes), 3):
        lines.append("  " + "  ".join("%-22s" % b for b in boxes[i:i + 3]))
    for d in lay:
        note = {"centre": "city centre - paid parking, slow access", "apartments": "high-rise living",
                "residential": "family houses", "office": "offices", "industrial": "workshops and warehouses",
                "mixed": "mixed houses, flats and shops"}[d["kind"]]
        lines.append(c(d["name"], "b") + c("  (%s)" % note, "dim"))
        for s in d["streets"]:
            if s["type"] == "house":
                desc = "houses no. 1-%d" % s["numbers"]
            elif s["type"] == "apartment":
                desc = "%s at no. %d: %d floors, %d apartments" % (s["block"], s["number"], s["floors"], s["floors"] * s["per_floor"])
            elif s["type"] == "office":
                desc = "%s at no. %d: %d office units" % (s["block"], s["number"], s["units"])
            else:
                desc = "%d industrial units" % s["units"]
            lines.append("  %-20s %s" % (s["street"], desc))
    if comp:
        here = [cu for cu in comp["customers"].values() if cu["city"] == city]
        if here:
            lines.append(c("Your customers in %s:" % city, "b"))
            for cu in here[:25]:
                lines.append("  %-6s %-24s %s" % (cu["id"], cu["name"][:24], cu["street"]))
    return "\n".join(lines)
