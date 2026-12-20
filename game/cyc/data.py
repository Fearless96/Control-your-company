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
REGULATIONS = {
    "gas_boiler_ban": {"name": "Ban on new gas boilers",
                       "on": "The government bans installing new gas boilers. Heat pump demand soars.",
                       "off": "The gas boiler ban is reverted after a court ruling.",
                       "ban": ["hvac_boiler"], "demand": {"heatpump": 2.2, "hvac": 0.8}, "chance": 0.004, "dur": (120, 400)},
    "solar_subsidy":  {"name": "Solar investment subsidy",
                       "on": "A new solar subsidy pays homeowners back part of their PV system.",
                       "off": "The solar subsidy budget is exhausted and the scheme is closed.",
                       "demand": {"solar": 1.6}, "tolerance": {"solar": 1.15}, "chance": 0.006, "dur": (60, 200)},
    "net_metering_end": {"name": "Net metering abolished",
                         "on": "Net metering for solar ends. Storing your own power becomes attractive.",
                         "off": "Parliament reinstates net metering for small producers.",
                         "demand": {"solar": 0.6, "battery": 1.9}, "chance": 0.003, "dur": (150, 500)},
    "fgas_rule":      {"name": "Strict F-gas regulation",
                       "on": "New F-gas rules: refrigerant work needs an F-gas certified technician and a recovery unit.",
                       "off": "The strict F-gas rules are relaxed again.",
                       "cert": {"hvac": "cert_fgas", "heatpump": "cert_fgas"}, "tool": {"fgas": "refrigerant_recovery"},
                       "chance": 0.004, "dur": (200, 600)},
    "height_safety":  {"name": "Working-at-height decree",
                       "on": "Roof work now requires scaffolding and a working-at-height certificate.",
                       "off": "The working-at-height decree is withdrawn for small jobs.",
                       "cert": {"roof": "cert_height"}, "tool": {"roof": "scaffolding"}, "chance": 0.004, "dur": (150, 500)},
    "min_wage":       {"name": "Minimum wage increase",
                       "on": "Wages rise 6% after a new collective labour agreement.",
                       "off": "The temporary wage supplement ends.",
                       "wage": 1.06, "chance": 0.003, "dur": (200, 700)},
    "fuel_tax":       {"name": "Fuel tax increase",
                       "on": "Fuel tax goes up. Running combustion vans costs 30% more.",
                       "off": "The fuel tax increase is reverted.",
                       "vehicle": 1.3, "chance": 0.004, "dur": (90, 300)},
    "ev_grant":       {"name": "EV charging grant",
                       "on": "A national grant pays for home and business EV chargers.",
                       "off": "The EV charging grant ends.",
                       "demand": {"ev": 1.8}, "tolerance": {"ev": 1.1}, "chance": 0.005, "dur": (60, 240)},
    "lez":            {"name": "Low-emission zones",
                       "on": "Big cities introduce zero-emission zones: only electric vans may enter.",
                       "off": "Zero-emission zones are postponed.",
                       "lez": True, "chance": 0.003, "dur": (200, 800)},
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
                       "cert": {"security": "cert_networking"}, "demand": {"security": 1.2}, "chance": 0.003, "dur": (150, 500)},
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
CONTRACT_NOTICE_DAYS = 30   # every contract ends one month after notice is given

# --------------------------------------------------------------- taxes
VAT_RATE = 0.21            # charged on invoices, reclaimable on goods you buy
PAYROLL_TAX_RATE = 0.25    # part of gross wages withheld and paid to the tax office
CIT_BRACKET = 200000       # corporate income tax: 19% up to this profit, 25.8% above
CIT_LOW, CIT_HIGH = 0.19, 0.258
ACCOUNTANT_FEE = 300       # per month, files and pays all returns on time
TAX_FINES = {"vat": 350, "payroll": 150, "cit": 1500}
