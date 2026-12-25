"""Static game catalogues: technical fields, certifications, jobs, tools,
vehicles, product categories, regulations and cities. All brands and
companies are fictional."""

# --------------------------------------------------------------- technical tree
# Each field is a branch. A company can only unlock a field when all of its
# prerequisite fields are unlocked and an employee holds the field's certificate.
FIELDS = {
    "electrical": {"name": "Electrical", "requires": [], "license": 2500, "cert": "cert_electrical"},
    "plumbing":   {"name": "Plumbing", "requires": [], "license": 2500, "cert": "cert_plumbing"},
    "networking": {"name": "Networking", "requires": [], "license": 2000, "cert": "cert_networking"},
    "solar":      {"name": "Solar PV", "requires": ["electrical"], "license": 4000, "cert": "cert_solar"},
    "battery":    {"name": "Energy storage", "requires": ["solar"], "license": 5000, "cert": "cert_battery"},
    "ev":         {"name": "EV charging", "requires": ["electrical"], "license": 3500, "cert": "cert_ev"},
    "hvac":       {"name": "HVAC / climate", "requires": ["plumbing"], "license": 4500, "cert": "cert_hvac"},
    "heatpump":   {"name": "Heat pumps", "requires": ["hvac", "electrical"], "license": 6000, "cert": "cert_heatpump"},
    "security":   {"name": "Security systems", "requires": ["networking"], "license": 3500, "cert": "cert_security"},
    "smarthome":  {"name": "Smart buildings", "requires": ["security", "electrical"], "license": 5000, "cert": "cert_smarthome"},
}
ROOT_FIELDS = ["electrical", "plumbing", "networking"]

# --------------------------------------------------------------- training
COURSES = {
    "cert_electrical": {"name": "Electrical installer certificate", "requires": [], "cost": 1800, "days": 10},
    "cert_plumbing":   {"name": "Plumbing & gas installer certificate", "requires": [], "cost": 1600, "days": 10},
    "cert_networking": {"name": "Network technician certificate", "requires": [], "cost": 1200, "days": 5},
    "cert_solar":      {"name": "Solar PV installer", "requires": ["cert_electrical"], "cost": 1500, "days": 5},
    "cert_battery":    {"name": "Battery storage specialist", "requires": ["cert_solar"], "cost": 1300, "days": 4},
    "cert_ev":         {"name": "EV charger installer", "requires": ["cert_electrical"], "cost": 900, "days": 3},
    "cert_hvac":       {"name": "HVAC technician", "requires": ["cert_plumbing"], "cost": 2000, "days": 8},
    "cert_heatpump":   {"name": "Heat pump specialist", "requires": ["cert_hvac", "cert_electrical"], "cost": 1800, "days": 5},
    "cert_security":   {"name": "Security systems installer", "requires": ["cert_networking"], "cost": 1400, "days": 5},
    "cert_smarthome":  {"name": "Smart building integrator", "requires": ["cert_security", "cert_electrical"], "cost": 1500, "days": 4},
    "cert_fgas":       {"name": "F-gas handling certificate", "requires": [], "cost": 900, "days": 3},
    "cert_height":     {"name": "Working at height", "requires": [], "cost": 450, "days": 2},
    "skill":           {"name": "Advanced craftsmanship (+1 skill)", "requires": [], "cost": 2200, "days": 5},
    "office":          {"name": "Office & planning course (+1 skill, office staff)", "requires": [], "cost": 800, "days": 3},
}

# --------------------------------------------------------------- jobs
# hours = labour hours, crew = minimum crew, cargo = vehicle cargo class needed,
# system = product category installed (None = only generic materials), qty = units
JOBS = {
    "elec_sockets":  {"name": "Sockets & lighting", "field": "electrical", "hours": 6, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "multimeter"], "system": None, "materials": 250, "w_cons": 3, "w_biz": 2},
    "elec_fusebox":  {"name": "Fuse box upgrade", "field": "electrical", "hours": 8, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "multimeter"], "system": "fusebox", "materials": 150, "w_cons": 3, "w_biz": 1},
    "elec_rewire":   {"name": "Full rewiring", "field": "electrical", "hours": 60, "crew": 2, "cargo": 2,
                      "tools": ["basic_toolkit", "multimeter", "cable_puller", "core_drill"], "system": None,
                      "materials": 2600, "w_cons": 1, "w_biz": 1},
    "solar_pv":      {"name": "Solar PV system", "field": "solar", "hours": 24, "crew": 2, "cargo": 2, "roof": True,
                      "tools": ["basic_toolkit", "multimeter", "ladder_set", "roof_harness"], "system": "solar_kit",
                      "materials": 450, "w_cons": 4, "w_biz": 1},
    "solar_inverter": {"name": "Inverter replacement", "field": "solar", "hours": 4, "crew": 1, "cargo": 1,
                       "tools": ["basic_toolkit", "multimeter"], "system": "inverter", "materials": 80, "w_cons": 2, "w_biz": 1},
    "solar_roof_biz": {"name": "Commercial rooftop solar", "field": "solar", "hours": 120, "crew": 3, "cargo": 3, "roof": True,
                       "tools": ["basic_toolkit", "multimeter", "ladder_set", "roof_harness", "scaffolding"],
                       "system": "solar_kit", "qty": 6, "materials": 2500, "w_cons": 0, "w_biz": 2},
    "battery_home":  {"name": "Home battery", "field": "battery", "hours": 8, "crew": 2, "cargo": 2,
                      "tools": ["basic_toolkit", "multimeter"], "system": "battery", "materials": 200, "w_cons": 3, "w_biz": 1},
    "ev_charger":    {"name": "EV charger", "field": "ev", "hours": 6, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "multimeter", "core_drill"], "system": "ev_charger",
                      "materials": 220, "w_cons": 3, "w_biz": 1},
    "ev_fleet":      {"name": "Fleet charging plaza", "field": "ev", "hours": 80, "crew": 3, "cargo": 3,
                      "tools": ["basic_toolkit", "multimeter", "core_drill", "cable_puller"], "system": "ev_charger",
                      "qty": 6, "materials": 3500, "w_cons": 0, "w_biz": 2},
    "plumb_sink":    {"name": "Sink & taps", "field": "plumbing", "hours": 4, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "pipe_press"], "system": None, "materials": 320, "w_cons": 3, "w_biz": 1},
    "plumb_heater":  {"name": "Water heater", "field": "plumbing", "hours": 6, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "pipe_press"], "system": "water_heater", "materials": 140, "w_cons": 3, "w_biz": 1},
    "plumb_bathroom": {"name": "Bathroom renovation", "field": "plumbing", "hours": 70, "crew": 2, "cargo": 2,
                       "tools": ["basic_toolkit", "pipe_press", "core_drill"], "system": None, "materials": 4800,
                       "w_cons": 2, "w_biz": 1},
    "hvac_airco":    {"name": "Split air-conditioning", "field": "hvac", "hours": 8, "crew": 2, "cargo": 1, "fgas": True,
                      "tools": ["basic_toolkit", "vacuum_pump", "brazing_kit", "ladder_set"], "system": "airco",
                      "materials": 260, "w_cons": 3, "w_biz": 2},
    "hvac_boiler":   {"name": "Gas boiler replacement", "field": "hvac", "hours": 8, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "pipe_press"], "system": "boiler", "materials": 220, "w_cons": 4, "w_biz": 1},
    "heatpump_air":  {"name": "Air-to-water heat pump", "field": "heatpump", "hours": 24, "crew": 2, "cargo": 2, "fgas": True,
                      "tools": ["basic_toolkit", "pipe_press", "vacuum_pump", "brazing_kit"], "system": "heatpump",
                      "materials": 900, "w_cons": 4, "w_biz": 1},
    "net_cabling":   {"name": "Network cabling", "field": "networking", "hours": 16, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester", "cable_puller"], "system": None, "materials": 650,
                      "w_cons": 1, "w_biz": 3},
    "net_mesh":      {"name": "Wi-Fi mesh setup", "field": "networking", "hours": 3, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester"], "system": "mesh", "materials": 40, "w_cons": 4, "w_biz": 1},
    "net_office":    {"name": "Office network & fibre", "field": "networking", "hours": 40, "crew": 2, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester", "fiber_splicer", "cable_puller"],
                      "system": "network_rack", "materials": 1200, "w_cons": 0, "w_biz": 3},
    "sec_cctv":      {"name": "CCTV system", "field": "security", "hours": 10, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester", "ladder_set"], "system": "cctv",
                      "materials": 200, "w_cons": 2, "w_biz": 3},
    "sec_alarm":     {"name": "Alarm system", "field": "security", "hours": 8, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "multimeter"], "system": "alarm", "materials": 150, "w_cons": 3, "w_biz": 2},
    "smart_home":    {"name": "Smart home integration", "field": "smarthome", "hours": 16, "crew": 1, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester", "multimeter"], "system": "smart_hub",
                      "materials": 400, "w_cons": 3, "w_biz": 1},
    "smart_bms":     {"name": "Building management system", "field": "smarthome", "hours": 90, "crew": 2, "cargo": 1,
                      "tools": ["basic_toolkit", "network_tester", "multimeter", "cable_puller"], "system": "smart_hub",
                      "qty": 4, "materials": 3000, "w_cons": 0, "w_biz": 2},
}

# --------------------------------------------------------------- tools
TOOLS = {
    "basic_toolkit":        {"name": "Basic toolkit", "price": 450, "days": 2},
    "multimeter":           {"name": "Multimeter & installation tester", "price": 680, "days": 3},
    "cable_puller":         {"name": "Cable puller", "price": 650, "days": 5},
    "core_drill":           {"name": "Core drill", "price": 1400, "days": 7},
    "ladder_set":           {"name": "Ladder set", "price": 600, "days": 4},
    "roof_harness":         {"name": "Roof safety harness kit", "price": 900, "days": 7},
    "scaffolding":          {"name": "Mobile scaffolding", "price": 4200, "days": 14},
    "pipe_press":           {"name": "Pipe press tool", "price": 2600, "days": 10},
    "brazing_kit":          {"name": "Brazing kit", "price": 750, "days": 5},
    "vacuum_pump":          {"name": "Vacuum pump & gauges", "price": 1100, "days": 7},
    "refrigerant_recovery": {"name": "Refrigerant recovery unit", "price": 1900, "days": 12},
    "network_tester":       {"name": "Network certifier", "price": 1800, "days": 6},
    "fiber_splicer":        {"name": "Fibre splicer", "price": 6500, "days": 21},
}

# --------------------------------------------------------------- vehicles
# cargo: 1 = small parts, 2 = large equipment, 3 = commercial loads
VEHICLES = {
    "small_van":    {"name": "Compact van", "price": 24000, "days": 21, "seats": 2, "cargo": 1, "monthly": 450, "rent": 85, "electric": False},
    "large_van":    {"name": "Large van", "price": 38000, "days": 35, "seats": 3, "cargo": 2, "monthly": 600, "rent": 120, "electric": False},
    "ev_van":       {"name": "Electric van", "price": 42000, "days": 45, "seats": 2, "cargo": 1, "monthly": 260, "rent": 110, "electric": True},
    "ev_large_van": {"name": "Electric large van", "price": 56000, "days": 60, "seats": 3, "cargo": 2, "monthly": 330, "rent": 150, "electric": True},
    "box_truck":    {"name": "Box truck", "price": 62000, "days": 56, "seats": 3, "cargo": 3, "monthly": 950, "rent": 210, "electric": False},
    "crane_pickup": {"name": "Pickup with loading crane", "price": 78000, "days": 70, "seats": 3, "cargo": 3, "monthly": 1100, "rent": 260, "electric": False},
}

# --------------------------------------------------------------- products
CATEGORIES = {
    "fusebox":      {"name": "Fuse box", "cost": 350, "lead": (3, 7), "brands": ["Voltaris", "Stromwerk"]},
    "solar_kit":    {"name": "Solar panel kit (10 panels + inverter)", "cost": 4200, "lead": (10, 25), "brands": ["Sunforge", "Helion", "Lumetra"]},
    "inverter":     {"name": "Solar inverter", "cost": 1100, "lead": (5, 14), "brands": ["Sunforge", "Voltaris", "Helion"]},
    "battery":      {"name": "Home battery", "cost": 5200, "lead": (14, 35), "brands": ["Stromwerk", "Lumetra", "Cellara"]},
    "ev_charger":   {"name": "EV charger", "cost": 900, "lead": (5, 15), "brands": ["Chargio", "Voltaris", "Ampora"]},
    "water_heater": {"name": "Water heater", "cost": 700, "lead": (3, 8), "brands": ["Aqualis", "Thermacore"]},
    "airco":        {"name": "Split airco unit", "cost": 1500, "lead": (7, 14), "brands": ["Breezo", "Polaria", "Thermacore"]},
    "boiler":       {"name": "Gas boiler", "cost": 1900, "lead": (3, 10), "brands": ["Thermacore", "Aqualis"]},
    "heatpump":     {"name": "Heat pump", "cost": 7500, "lead": (14, 42), "brands": ["Polaria", "Thermacore", "Breezo"]},
    "mesh":         {"name": "Wi-Fi mesh set", "cost": 350, "lead": (2, 5), "brands": ["NetWeave", "Linkora"]},
    "network_rack": {"name": "Network rack & switches", "cost": 2800, "lead": (7, 14), "brands": ["NetWeave", "Linkora"]},
    "cctv":         {"name": "CCTV kit", "cost": 1400, "lead": (5, 10), "brands": ["Guardline", "Optivue"]},
    "alarm":        {"name": "Alarm panel kit", "cost": 900, "lead": (3, 8), "brands": ["Guardline", "Securo"]},
    "smart_hub":    {"name": "Smart building hub", "cost": 600, "lead": (4, 10), "brands": ["Hometric", "Linkora"]},
}

# --------------------------------------------------------------- regulations
# Regulations switch on and off over time. Effects:
#   demand     {field: multiplier on request volume}
#   tolerance  {field: multiplier on what customers are willing to pay (subsidy)}
#   ban        [job ids no longer allowed]
#   cert       {field: extra cert required in the crew}
#   tool       {"roof"|"fgas"|field: extra tool required}
#   wage       multiplier on wages, vehicle  multiplier on vehicle costs
#   product    multiplier on product prices, lez  low-emission zones active
#   notice     big changes are announced NOTICE_MONTHS before they come into force
#   prepare    what a company can do before it starts
NOTICE_MONTHS = 2
REGULATIONS = {
    "gas_boiler_ban": {"name": "Ban on new gas boilers",
                       "on": "The government bans installing new gas boilers. Heat pump demand soars.",
                       "off": "The gas boiler ban is reverted after a court ruling.",
                       "ban": ["hvac_boiler"], "demand": {"heatpump": 2.2, "hvac": 0.8}, "notice": True, "prepare": 'Finish or refuse gas boiler jobs before then; train staff and get ready for heat pump work.',
                       "chance": 0.004, "dur": (120, 400)},
    "solar_subsidy":  {"name": "Solar investment subsidy",
                       "on": "A new solar subsidy pays homeowners back part of their PV system.",
                       "off": "The solar subsidy budget is exhausted and the scheme is closed.",
                       "demand": {"solar": 1.6}, "tolerance": {"solar": 1.15}, "chance": 0.006, "dur": (60, 200)},
    "net_metering_end": {"name": "Net metering abolished",
                         "on": "Net metering for solar ends. Storing your own power becomes attractive.",
                         "off": "Parliament reinstates net metering for small producers.",
                         "demand": {"solar": 0.6, "battery": 1.9}, "notice": True, "prepare": 'Expect fewer solar requests and many more home battery requests.',
                       "chance": 0.003, "dur": (150, 500)},
    "fgas_rule":      {"name": "Strict F-gas regulation",
                       "on": "New F-gas rules: refrigerant work needs an F-gas certified technician and a recovery unit.",
                       "off": "The strict F-gas rules are relaxed again.",
                       "cert": {"hvac": "cert_fgas", "heatpump": "cert_fgas"}, "tool": {"fgas": "refrigerant_recovery"},
                       "notice": True, "prepare": 'Get an F-gas certificate for your HVAC and heat pump technicians and buy or rent a refrigerant recovery unit.',
                       "chance": 0.004, "dur": (200, 600)},
    "height_safety":  {"name": "Working-at-height decree",
                       "on": "Roof work now requires scaffolding and a working-at-height certificate.",
                       "off": "The working-at-height decree is withdrawn for small jobs.",
                       "cert": {"roof": "cert_height"}, "tool": {"roof": "scaffolding"}, "notice": True, "prepare": 'Roof work will need scaffolding and a working-at-height certificate: train your crew and buy or rent scaffolding.',
                       "chance": 0.004, "dur": (150, 500)},
    "min_wage":       {"name": "Minimum wage increase",
                       "on": "Wages rise 6% after a new collective labour agreement.",
                       "off": "The temporary wage supplement ends.",
                       "wage": 1.06, "notice": True, "prepare": 'Wages go up 6%: take that into account in your quotes and contracts.',
                       "chance": 0.003, "dur": (200, 700)},
    "fuel_tax":       {"name": "Fuel tax increase",
                       "on": "Fuel tax goes up. Running combustion vans costs 30% more.",
                       "off": "The fuel tax increase is reverted.",
                       "vehicle": 1.3, "notice": True, "prepare": 'Combustion vans will cost 30% more to run; consider electric vans.',
                       "chance": 0.004, "dur": (90, 300)},
    "ev_grant":       {"name": "EV charging grant",
                       "on": "A national grant pays for home and business EV chargers.",
                       "off": "The EV charging grant ends.",
                       "demand": {"ev": 1.8}, "tolerance": {"ev": 1.1}, "chance": 0.005, "dur": (60, 240)},
    "lez":            {"name": "Low-emission zones",
                       "on": "Big cities introduce zero-emission zones: combustion vans risk a EUR 500 fine on every working day there.",
                       "off": "Zero-emission zones are postponed.",
                       "lez": True, "notice": True, "prepare": 'Combustion vans may still enter Port Avelin, Merrowfield, Brightwater and Stonebridge, but each working day there has a 25% chance of a EUR 500 fine. Buy or rent electric vans to avoid it.',
                       "chance": 0.003, "dur": (200, 800)},
    "smart_meter":    {"name": "Smart meter rollout",
                       "on": "A national smart meter rollout boosts smart building and electrical work.",
                       "off": "The smart meter rollout is finished.",
                       "demand": {"smarthome": 1.6, "electrical": 1.2}, "chance": 0.004, "dur": (90, 300)},
    "energy_crisis":  {"name": "Energy crisis",
                       "on": "Energy prices explode. Demand for heat pumps, solar and batteries rises, but product prices go up 15%.",
                       "off": "Energy prices normalise.",
                       "demand": {"heatpump": 1.4, "solar": 1.4, "battery": 1.3}, "product": 1.15, "chance": 0.002, "dur": (90, 250)},
    "cyber_act":      {"name": "Cyber security act for cameras",
                       "on": "Connected cameras must be installed by certified network technicians.",
                       "off": "The camera cyber security act is repealed.",
                       "cert": {"security": "cert_networking"}, "demand": {"security": 1.2}, "notice": True, "prepare": 'Connected cameras will need a network-certified technician: train your security crew.',
                       "chance": 0.003, "dur": (150, 500)},
}

# --------------------------------------------------------------- geography
# The made-up Republic of Kaldoria. Coordinates are in km; see geography.py
# for districts, streets and buildings.
COUNTRY = "Republic of Kaldoria"
CITIES = {
    "Port Avelin": (60, 40), "Merrowfield": (130, 60), "Northpine": (165, 18), "Westmarch": (18, 75),
    "Ironvale": (232, 58), "Dunhaven": (42, 112), "Brightwater": (112, 128), "Oakmere": (182, 108),
    "Riverton": (72, 165), "Stonebridge": (150, 178), "Highcrest": (214, 168), "Kestrel Bay": (24, 192),
    "Ashford": (96, 212), "Greywick": (202, 232), "Elmsworth": (138, 252), "Saltmere": (52, 250),
}
CITY_SIZE = {"Port Avelin": 5, "Merrowfield": 4, "Brightwater": 4, "Stonebridge": 4, "Dunhaven": 3, "Oakmere": 3,
             "Riverton": 3, "Highcrest": 3, "Ashford": 3, "Ironvale": 2, "Northpine": 2, "Westmarch": 2,
             "Kestrel Bay": 2, "Greywick": 2, "Elmsworth": 2, "Saltmere": 2}
LEZ_CITIES = ["Port Avelin", "Merrowfield", "Brightwater", "Stonebridge"]
LEZ_FINE = 500           # a combustion van in a zero-emission zone risks this fine per working day
LEZ_FINE_CHANCE = 0.25
DEFAULT_CITY = "Brightwater"
# saves from version 1.0/1.1 used real cities; they are moved to Kaldoria
OLD_CITIES = {"Amsterdam": "Port Avelin", "Rotterdam": "Merrowfield", "Den Haag": "Brightwater", "Utrecht": "Brightwater",
              "Eindhoven": "Stonebridge", "Groningen": "Northpine", "Tilburg": "Riverton", "Almere": "Westmarch",
              "Breda": "Ashford", "Nijmegen": "Highcrest", "Apeldoorn": "Oakmere", "Haarlem": "Dunhaven",
              "Arnhem": "Ironvale", "Amersfoort": "Oakmere", "Zwolle": "Greywick", "Leiden": "Kestrel Bay",
              "Maastricht": "Elmsworth", "Dordrecht": "Saltmere", "Ede": "Riverton", "Delft": "Dunhaven"}

HOURLY_MARKET_RATE = 65
WAGES = {"technician": 3400, "apprentice": 2100, "office": 2900}

# --------------------------------------------------------------- maintenance
# One maintenance visit job per field. They are not requested on their own;
# they are created automatically by maintenance contracts.
_MAINT_TOOL = {"electrical": "multimeter", "plumbing": "pipe_press", "networking": "network_tester",
               "solar": "multimeter", "battery": "multimeter", "ev": "multimeter", "hvac": "vacuum_pump",
               "heatpump": "vacuum_pump", "security": "network_tester", "smarthome": "network_tester"}
for _f, _tool in _MAINT_TOOL.items():
    JOBS["maint_" + _f] = {"name": "Maintenance visit (%s)" % FIELDS[_f]["name"], "field": _f, "hours": 4,
                           "crew": 1, "cargo": 1, "tools": ["basic_toolkit", _tool], "system": None,
                           "materials": 0, "w_cons": 0, "w_biz": 0, "maint": True,
                           "fgas": _f in ("hvac", "heatpump")}

# --------------------------------------------------------------- suppliers
# price/lead are multipliers, late = chance of a late delivery, max_disc = best
# contract discount (%), scale = 90-day spend that earns the full discount.
SUPPLIERS = {
    "techwholesale": {"name": "TechWholesale BV", "sells": "products", "price": 1.00, "lead": 1.00, "late": 0.15, "max_disc": 12, "scale": 30000},
    "quickparts":    {"name": "QuickParts Express", "sells": "products", "price": 1.07, "lead": 0.60, "late": 0.05, "max_disc": 6, "scale": 20000},
    "budgetbulk":    {"name": "BudgetBulk Trading", "sells": "products", "price": 0.95, "lead": 1.35, "late": 0.30, "max_disc": 8, "scale": 40000},
    "toolpro":       {"name": "ToolPro Supply", "sells": "tools", "price": 1.00, "lead": 1.00, "late": 0.10, "max_disc": 10, "scale": 8000},
    "fleetdealer":   {"name": "Fleet Dealer", "sells": "vehicles", "price": 1.00, "lead": 1.00, "late": 0.10, "max_disc": 7, "scale": 60000},
}
DEFAULT_SUPPLIER = {"products": "techwholesale", "tools": "toolpro", "vehicles": "fleetdealer"}
# apprentices can travel to a job on their own, so more people can work on a site than the van has seats
PT_FARE_KM = 0.20           # public transport ticket per km (there and back is paid both ways)
PT_FARE_MIN = 5.0           # cheapest day ticket
OWN_TRANSPORT_KM = 0.23     # mileage allowance per km for using their own car or scooter
TRAVEL_MODES = {"van": "in the van", "public": "by public transport", "own": "with own transport"}
# overtime: when a job falls behind its planned time the crew stays longer to catch up
OVERTIME_MAX = 2            # hours per person per day
OVERTIME_RATE = 1.25        # paid at 125% of the normal hourly wage
WORK_HOURS_MONTH = 21.7 * 8
CONTRACT_NOTICE_DAYS = 31   # every contract ends one month (31 days) after notice is given

# --------------------------------------------------------------- taxes
VAT_RATE = 0.21            # charged on invoices, reclaimable on goods you buy
PAYROLL_TAX_RATE = 0.25    # part of gross wages withheld and paid to the tax office
CIT_BRACKET = 200000       # corporate income tax: 19% up to this profit, 25.8% above
CIT_LOW, CIT_HIGH = 0.19, 0.258
ACCOUNTANT_FEE = 300       # per month, files and pays all returns on time
TAX_FINES = {"vat": 350, "payroll": 150, "cit": 1500}


# --------------------------------------------------------------- more jobs and products (1.12)
# Every field got at least five more jobs. qty_range makes the size of a job vary
# per request (labour and materials grow with it); unit names what is counted.
def _job(name, field, hours, crew, cargo, tools, system, materials, w_cons, w_biz, **kw):
    d = {"name": name, "field": field, "hours": hours, "crew": crew, "cargo": cargo, "tools": tools,
         "system": system, "materials": materials, "w_cons": w_cons, "w_biz": w_biz}
    d.update(kw)
    return d


_BT, _MM, _CP, _CD, _LS, _RH, _SC, _PP, _BK, _VP, _NT, _FS = (
    "basic_toolkit", "multimeter", "cable_puller", "core_drill", "ladder_set", "roof_harness", "scaffolding",
    "pipe_press", "brazing_kit", "vacuum_pump", "network_tester", "fiber_splicer")

JOBS.update({
    # electrical
    "elec_outdoor":     _job("Garden & outdoor lighting", "electrical", 8, 1, 1, [_BT, _MM], None, 380, 3, 1, qty_range=(1, 3), unit="garden zone"),
    "elec_kitchen":     _job("Kitchen group & induction hob", "electrical", 5, 1, 1, [_BT, _MM], "induction_hob", 120, 3, 1),
    "elec_smoke":       _job("Linked smoke detectors", "electrical", 4, 1, 1, [_BT, _MM, _LS], "smoke_detector", 40, 3, 2, qty=5, qty_range=(3, 12), unit="detector"),
    "elec_inspection":  _job("Electrical safety inspection", "electrical", 4, 1, 1, [_BT, _MM], None, 20, 2, 3),
    "elec_led_retrofit": _job("LED lighting retrofit", "electrical", 16, 2, 1, [_BT, _MM, _LS], "led_panel", 150, 0, 3, qty=20, qty_range=(10, 60), unit="fitting"),
    "elec_emergency":   _job("Emergency lighting", "electrical", 10, 1, 1, [_BT, _MM, _LS], "emergency_light", 120, 0, 2, qty=8, qty_range=(4, 24), unit="fitting"),
    "elec_generator":   _job("Backup generator connection", "electrical", 16, 2, 2, [_BT, _MM, _CP], "generator", 600, 0, 1),
    # plumbing
    "plumb_leak":       _job("Leak detection & repair", "plumbing", 3, 1, 1, [_BT, _PP], None, 60, 4, 2),
    "plumb_toilet":     _job("Toilet replacement", "plumbing", 4, 1, 1, [_BT, _PP], "toilet", 90, 3, 1, qty_range=(1, 3), unit="toilet"),
    "plumb_shower":     _job("Walk-in rain shower", "plumbing", 12, 1, 1, [_BT, _PP, _CD], "shower", 450, 3, 1),
    "plumb_softener":   _job("Water softener", "plumbing", 4, 1, 1, [_BT, _PP], "softener", 80, 2, 1),
    "plumb_drain":      _job("Drain unblocking & camera check", "plumbing", 3, 1, 1, [_BT], None, 30, 3, 2),
    "plumb_kitchen":    _job("Kitchen plumbing & dishwasher", "plumbing", 6, 1, 1, [_BT, _PP], None, 280, 3, 1),
    "plumb_risers":     _job("Riser pipe replacement", "plumbing", 50, 2, 2, [_BT, _PP, _CD], None, 3200, 0, 2, qty_range=(2, 6), qty=3, unit="floor"),
    # networking
    "net_access_points": _job("Business Wi-Fi access points", "networking", 8, 1, 1, [_BT, _NT, _LS], "access_point", 150, 0, 3, qty=4, qty_range=(2, 16), unit="access point"),
    "net_fibre_home":   _job("Fibre into the home", "networking", 4, 1, 1, [_BT, _NT, _FS], None, 120, 2, 0),
    "net_home_office":  _job("Home office network", "networking", 4, 1, 1, [_BT, _NT], None, 150, 3, 0),
    "net_server_room":  _job("Server room & UPS", "networking", 30, 2, 2, [_BT, _NT, _CP, _MM], "ups", 900, 0, 2),
    "net_patch":        _job("Patch cabinet clean-up", "networking", 8, 1, 1, [_BT, _NT], None, 250, 0, 3),
    "net_survey":       _job("Wi-Fi site survey & advice", "networking", 5, 1, 1, [_BT, _NT], None, 0, 1, 2),
    # solar
    "solar_optimisers": _job("Panel optimisers", "solar", 6, 2, 1, [_BT, _MM, _LS, _RH], "optimiser", 60, 2, 1, roof=True, qty=10, qty_range=(6, 24), unit="panel"),
    "solar_extend":     _job("Extra solar panels", "solar", 8, 2, 2, [_BT, _MM, _LS, _RH], "solar_panel", 150, 3, 1, roof=True, qty=6, qty_range=(4, 12), unit="panel"),
    "solar_clean":      _job("Panel cleaning & inspection", "solar", 4, 1, 1, [_BT, _LS, _RH], None, 30, 2, 1, roof=True),
    "solar_carport":    _job("Solar carport", "solar", 40, 2, 3, [_BT, _MM, _LS, _CD], "solar_kit", 1800, 1, 1),
    "solar_monitor":    _job("Energy monitoring", "solar", 3, 1, 1, [_BT, _MM], "energy_meter", 40, 2, 2),
    "solar_flat_roof":  _job("Flat-roof solar (business)", "solar", 50, 3, 3, [_BT, _MM, _LS, _RH, _SC], "solar_kit", 1600, 0, 2, roof=True, qty=3, qty_range=(2, 8), unit="kit"),
    # energy storage
    "battery_biz":      _job("Commercial battery storage", "battery", 40, 2, 3, [_BT, _MM], "battery_rack", 1500, 0, 2),
    "battery_backup":   _job("Backup power switch", "battery", 5, 1, 1, [_BT, _MM], "backup_switch", 80, 2, 1),
    "battery_extend":   _job("Battery capacity extension", "battery", 4, 2, 2, [_BT, _MM], "battery_module", 40, 2, 1, qty_range=(1, 3), unit="module"),
    "battery_ems":      _job("Energy management system", "battery", 6, 1, 1, [_BT, _MM], "ems_controller", 80, 2, 2),
    "battery_check":    _job("Battery health check", "battery", 3, 1, 1, [_BT, _MM], None, 0, 2, 1),
    "battery_balcony":  _job("Plug-in balcony battery", "battery", 2, 1, 1, [_BT, _MM], "balcony_battery", 30, 2, 0),
    # EV charging
    "ev_double":        _job("Double charger at the driveway", "ev", 9, 1, 1, [_BT, _MM, _CD], "ev_charger", 320, 2, 1, qty=2),
    "ev_balancer":      _job("Load balancing module", "ev", 3, 1, 1, [_BT, _MM], "load_balancer", 40, 3, 1),
    "ev_fast":          _job("DC fast charger", "ev", 30, 2, 3, [_BT, _MM, _CD, _CP], "dc_charger", 2200, 0, 1),
    "ev_carpark":       _job("Car park charging (apartments)", "ev", 40, 2, 2, [_BT, _MM, _CD, _CP], "ev_charger", 1800, 0, 2, qty=6, qty_range=(4, 16), unit="charger"),
    "ev_groundworks":   _job("Cable run & ground works", "ev", 10, 2, 2, [_BT, _CD], None, 700, 2, 1),
    "ev_v2h":           _job("Bidirectional charger (V2H)", "ev", 8, 1, 1, [_BT, _MM, _CD], "v2h_charger", 260, 1, 0),
    # HVAC
    "hvac_multisplit":  _job("Multi-split air-conditioning", "hvac", 14, 2, 2, [_BT, _VP, _BK, _LS], "airco", 420, 2, 2, fgas=True, qty=2, qty_range=(2, 5), unit="room"),
    "hvac_ventilation": _job("Heat-recovery ventilation", "hvac", 16, 2, 2, [_BT, _CD, _LS], "ventilation", 650, 2, 1),
    "hvac_boiler_fix":  _job("Boiler repair", "hvac", 3, 1, 1, [_BT, _PP], None, 120, 4, 1),
    "hvac_underfloor":  _job("Underfloor heating", "hvac", 30, 2, 2, [_BT, _PP], None, 2400, 2, 1, qty_range=(1, 3), unit="floor"),
    "hvac_vrf":         _job("VRF office climate system", "hvac", 60, 3, 3, [_BT, _VP, _BK, _LS], "vrf", 2500, 0, 2, fgas=True),
    "hvac_radiators":   _job("Radiator replacement", "hvac", 6, 1, 1, [_BT, _PP], "radiator", 80, 3, 1, qty=3, qty_range=(2, 8), unit="radiator"),
    # heat pumps
    "heatpump_hybrid":  _job("Hybrid heat pump", "heatpump", 12, 2, 2, [_BT, _PP, _VP, _BK], "hybrid_hp", 400, 4, 1, fgas=True),
    "heatpump_ground":  _job("Ground-source heat pump", "heatpump", 50, 3, 3, [_BT, _PP, _VP, _BK, _CD], "ground_hp", 3800, 1, 1),
    "heatpump_water":   _job("Heat pump water heater", "heatpump", 8, 1, 2, [_BT, _PP], "hp_boiler", 160, 3, 1),
    "heatpump_cascade": _job("Commercial heat pump cascade", "heatpump", 60, 3, 3, [_BT, _PP, _VP, _BK], "heatpump", 3000, 0, 2, fgas=True, qty=2, qty_range=(2, 4), unit="unit"),
    "heatpump_service": _job("Heat pump service & F-gas check", "heatpump", 4, 1, 1, [_BT, _VP], None, 40, 3, 1, fgas=True),
    "heatpump_buffer":  _job("Buffer tank & hydraulics", "heatpump", 10, 1, 2, [_BT, _PP], "buffer_tank", 300, 2, 1),
    # security
    "sec_access":       _job("Access control with badges", "security", 20, 2, 1, [_BT, _NT, _MM], "access_control", 400, 0, 3, qty=4, qty_range=(2, 10), unit="door"),
    "sec_smartlock":    _job("Smart locks", "security", 3, 1, 1, [_BT], "smart_lock", 20, 3, 1, qty_range=(1, 4), unit="door"),
    "sec_fire":         _job("Fire alarm system", "security", 24, 2, 1, [_BT, _MM, _LS], "fire_panel", 800, 0, 2),
    "sec_intercom":     _job("Video intercom", "security", 6, 1, 1, [_BT, _NT], "intercom", 90, 3, 2),
    "sec_monitoring":   _job("Alarm monitoring connection", "security", 2, 1, 1, [_BT, _NT], None, 60, 2, 2),
    "sec_gate":         _job("Automatic gate & barrier", "security", 16, 2, 2, [_BT, _MM, _CD], "gate_motor", 500, 1, 2),
    # smart buildings
    "smart_lighting":   _job("Smart lighting", "smarthome", 6, 1, 1, [_BT, _MM, _LS], "smart_light", 60, 3, 1, qty=10, qty_range=(6, 30), unit="light point"),
    "smart_blinds":     _job("Motorised blinds", "smarthome", 6, 1, 1, [_BT, _MM, _LS], "blind_motor", 60, 3, 1, qty=4, qty_range=(2, 12), unit="window"),
    "smart_thermostat": _job("Smart thermostats & zoning", "smarthome", 4, 1, 1, [_BT, _MM], "thermostat", 40, 4, 1, qty_range=(1, 6), unit="zone"),
    "smart_meeting":    _job("Meeting room AV & control", "smarthome", 16, 1, 1, [_BT, _NT, _MM], "av_kit", 300, 0, 3, qty_range=(1, 4), unit="room"),
    "smart_energy":     _job("Building energy dashboard", "smarthome", 12, 1, 1, [_BT, _NT, _MM], "energy_meter", 120, 0, 2, qty=3, qty_range=(2, 8), unit="meter"),
    "smart_voice":      _job("Voice control & scenes", "smarthome", 4, 1, 1, [_BT, _NT], None, 80, 3, 0),
})

# sizes of the existing jobs vary too
for _k, _r, _u in (("elec_sockets", (1, 4), "room"), ("solar_pv", (1, 2), "kit"), ("solar_roof_biz", (4, 12), "kit"),
                   ("ev_charger", (1, 2), "charger"), ("ev_fleet", (4, 16), "charger"), ("plumb_sink", (1, 3), "tap point"),
                   ("net_cabling", (1, 4), "floor"), ("net_mesh", (1, 2), "set"), ("sec_cctv", (1, 3), "camera set"),
                   ("hvac_airco", (1, 2), "room"), ("smart_bms", (2, 8), "zone"), ("plumb_bathroom", (1, 2), "bathroom"),
                   ("elec_rewire", (1, 2), "floor")):
    JOBS[_k]["qty_range"], JOBS[_k]["unit"] = _r, _u

CATEGORIES.update({
    "induction_hob":   {"name": "Induction hob", "cost": 850, "lead": (3, 8), "brands": ["Voltaris", "Kookwerk"]},
    "smoke_detector":  {"name": "Linked smoke detector", "cost": 55, "lead": (2, 5), "brands": ["Guardline", "Securo"]},
    "led_panel":       {"name": "LED panel fitting", "cost": 75, "lead": (3, 7), "brands": ["Lumetra", "Brightfield"]},
    "emergency_light": {"name": "Emergency light fitting", "cost": 110, "lead": (3, 8), "brands": ["Brightfield", "Securo"]},
    "generator":       {"name": "Standby generator", "cost": 6800, "lead": (14, 35), "brands": ["Stromwerk", "Powerdyne"]},
    "toilet":          {"name": "Wall-hung toilet set", "cost": 390, "lead": (3, 8), "brands": ["Aqualis", "Porcelux"]},
    "shower":          {"name": "Rain shower set", "cost": 620, "lead": (4, 10), "brands": ["Aqualis", "Porcelux", "Thermacore"]},
    "softener":        {"name": "Water softener", "cost": 1050, "lead": (5, 12), "brands": ["Aqualis", "Puraflow"]},
    "access_point":    {"name": "Wi-Fi access point", "cost": 260, "lead": (3, 8), "brands": ["NetWeave", "Linkora", "Airpath"]},
    "ups":             {"name": "UPS & server rack", "cost": 3400, "lead": (7, 18), "brands": ["NetWeave", "Powerdyne"]},
    "optimiser":       {"name": "Panel optimiser", "cost": 65, "lead": (4, 10), "brands": ["Sunforge", "Helion"]},
    "solar_panel":     {"name": "Solar panel", "cost": 210, "lead": (5, 14), "brands": ["Sunforge", "Helion", "Lumetra"]},
    "energy_meter":    {"name": "Energy monitor", "cost": 230, "lead": (2, 6), "brands": ["Hometric", "Voltaris"]},
    "battery_rack":    {"name": "Commercial battery rack", "cost": 21000, "lead": (21, 45), "brands": ["Cellara", "Stromwerk"]},
    "backup_switch":   {"name": "Backup power switch", "cost": 620, "lead": (5, 12), "brands": ["Stromwerk", "Voltaris"]},
    "battery_module":  {"name": "Battery module", "cost": 2300, "lead": (10, 25), "brands": ["Stromwerk", "Lumetra", "Cellara"]},
    "ems_controller":  {"name": "Energy management controller", "cost": 480, "lead": (4, 10), "brands": ["Hometric", "Cellara"]},
    "balcony_battery": {"name": "Plug-in balcony battery", "cost": 1400, "lead": (3, 10), "brands": ["Cellara", "Sunforge"]},
    "load_balancer":   {"name": "Load balancing module", "cost": 340, "lead": (3, 8), "brands": ["Chargio", "Ampora"]},
    "dc_charger":      {"name": "DC fast charger", "cost": 26000, "lead": (25, 50), "brands": ["Ampora", "Chargio"]},
    "v2h_charger":     {"name": "Bidirectional charger", "cost": 5200, "lead": (15, 35), "brands": ["Chargio", "Ampora", "Voltaris"]},
    "ventilation":     {"name": "Heat-recovery ventilation unit", "cost": 2700, "lead": (7, 18), "brands": ["Breezo", "Polaria"]},
    "vrf":             {"name": "VRF outdoor unit & cassettes", "cost": 17500, "lead": (20, 45), "brands": ["Polaria", "Breezo", "Thermacore"]},
    "radiator":        {"name": "Low-temperature radiator", "cost": 240, "lead": (3, 9), "brands": ["Thermacore", "Calorix"]},
    "hybrid_hp":       {"name": "Hybrid heat pump", "cost": 4100, "lead": (10, 25), "brands": ["Polaria", "Thermacore", "Calorix"]},
    "ground_hp":       {"name": "Ground-source heat pump", "cost": 11500, "lead": (20, 45), "brands": ["Polaria", "Calorix"]},
    "hp_boiler":       {"name": "Heat pump water heater", "cost": 2200, "lead": (7, 18), "brands": ["Aqualis", "Calorix"]},
    "buffer_tank":     {"name": "Buffer tank", "cost": 880, "lead": (5, 12), "brands": ["Thermacore", "Aqualis"]},
    "access_control":  {"name": "Badge reader & door controller", "cost": 520, "lead": (5, 12), "brands": ["Guardline", "Securo"]},
    "smart_lock":      {"name": "Smart lock", "cost": 260, "lead": (2, 6), "brands": ["Securo", "Hometric"]},
    "fire_panel":      {"name": "Fire alarm panel kit", "cost": 2600, "lead": (7, 18), "brands": ["Guardline", "Flamesafe"]},
    "intercom":        {"name": "Video intercom set", "cost": 380, "lead": (3, 8), "brands": ["Optivue", "Guardline"]},
    "gate_motor":      {"name": "Gate motor & barrier", "cost": 2300, "lead": (7, 20), "brands": ["Securo", "Gatewise"]},
    "smart_light":     {"name": "Smart light point", "cost": 55, "lead": (2, 6), "brands": ["Hometric", "Lumetra"]},
    "blind_motor":     {"name": "Blind motor", "cost": 230, "lead": (4, 10), "brands": ["Hometric", "Shadeline"]},
    "thermostat":      {"name": "Smart thermostat", "cost": 260, "lead": (2, 6), "brands": ["Hometric", "Thermacore"]},
    "av_kit":          {"name": "Meeting room AV kit", "cost": 3600, "lead": (7, 16), "brands": ["Optivue", "Linkora"]},
})
# short codes for product names (e.g. "Sunforge SP-3"); unique per category
CAT_CODE = {"induction_hob": "IH", "smoke_detector": "SD", "led_panel": "LP", "emergency_light": "EL", "generator": "GN",
            "toilet": "WC", "shower": "RS", "softener": "WS", "access_point": "AP", "ups": "UPS", "optimiser": "OP",
            "solar_panel": "SP", "energy_meter": "EM", "battery_rack": "BR", "backup_switch": "BS", "battery_module": "BM",
            "ems_controller": "EMS", "balcony_battery": "BB", "load_balancer": "LB", "dc_charger": "DC", "v2h_charger": "V2H",
            "ventilation": "HRV", "vrf": "VRF", "radiator": "RD", "hybrid_hp": "HY", "ground_hp": "GS", "hp_boiler": "HPB",
            "buffer_tank": "BT", "access_control": "AC", "smart_lock": "SL", "fire_panel": "FA", "intercom": "IC",
            "gate_motor": "GM", "smart_light": "LT", "blind_motor": "BL", "thermostat": "TH", "av_kit": "AV"}

# which field each product category belongs to (for specialist suppliers)
CATEGORY_FIELD = {}
for _jid, _j in JOBS.items():
    if _j["system"]:
        CATEGORY_FIELD.setdefault(_j["system"], _j["field"])

# combined orders: things customers like to have done together
COMBOS = [("solar_pv", "battery_home"), ("solar_pv", "ev_charger"), ("solar_pv", "solar_monitor"), ("battery_home", "battery_ems"),
          ("heatpump_air", "hvac_underfloor"), ("heatpump_air", "heatpump_buffer"), ("heatpump_air", "hvac_radiators"),
          ("heatpump_hybrid", "smart_thermostat"), ("plumb_bathroom", "plumb_toilet"), ("plumb_bathroom", "plumb_shower"),
          ("plumb_bathroom", "elec_sockets"), ("plumb_kitchen", "elec_kitchen"), ("elec_rewire", "elec_fusebox"),
          ("elec_rewire", "elec_smoke"), ("ev_charger", "ev_balancer"), ("ev_charger", "elec_fusebox"),
          ("net_office", "net_access_points"), ("net_office", "sec_access"), ("net_server_room", "net_patch"),
          ("sec_cctv", "sec_alarm"), ("sec_alarm", "sec_monitoring"), ("sec_access", "sec_intercom"), ("sec_fire", "elec_emergency"),
          ("smart_home", "smart_lighting"), ("smart_home", "smart_blinds"), ("smart_home", "smart_thermostat"),
          ("smart_bms", "smart_energy"), ("elec_led_retrofit", "elec_emergency"), ("hvac_ventilation", "smart_thermostat"),
          ("solar_roof_biz", "battery_biz"), ("ev_fleet", "ev_balancer"), ("hvac_vrf", "smart_bms")]

SUPPLIERS.update({
    "voltline":   {"name": "VoltLine Distribution", "sells": "products", "price": 1.03, "lead": 0.75, "late": 0.08, "max_disc": 10, "scale": 25000,
                   "fields": ["electrical", "solar", "battery", "ev"]},
    "aquatherm":  {"name": "AquaTherm Supply", "sells": "products", "price": 1.02, "lead": 0.80, "late": 0.10, "max_disc": 10, "scale": 25000,
                   "fields": ["plumbing", "hvac", "heatpump"]},
    "netsecure":  {"name": "NetSecure Distribution", "sells": "products", "price": 1.01, "lead": 0.80, "late": 0.08, "max_disc": 9, "scale": 20000,
                   "fields": ["networking", "security", "smarthome"]},
})
# stock: how likely a supplier carries a product (carry), how many it keeps (depth),
# and the delivery time in working days when it is on the shelf (stock_days).
SUPPLY = {"techwholesale": {"carry": 0.85, "depth": 1.0, "stock_days": 2},
          "quickparts":    {"carry": 0.65, "depth": 0.5, "stock_days": 1},
          "budgetbulk":    {"carry": 0.75, "depth": 1.6, "stock_days": 4},
          "voltline":      {"carry": 0.97, "depth": 1.3, "stock_days": 1},
          "aquatherm":     {"carry": 0.97, "depth": 1.3, "stock_days": 1},
          "netsecure":     {"carry": 0.97, "depth": 1.3, "stock_days": 1}}


def job_hours(job_id, qty=None):
    """Labour hours of a job for a number of units (bigger jobs take longer, with some economy of scale)."""
    j = JOBS[job_id]
    base = j.get("qty", 1)
    qty = qty or base
    if qty == base:
        return j["hours"]
    return max(1, int(round(j["hours"] * (0.25 + 0.75 * qty / float(base)))))


def job_materials(job_id, qty=None):
    j = JOBS[job_id]
    base = j.get("qty", 1)
    qty = qty or base
    return round(j["materials"] * (0.3 + 0.7 * qty / float(base)), 2) if qty != base else j["materials"]
