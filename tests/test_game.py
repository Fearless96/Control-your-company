"""Smoke tests: a bot plays the game for a long time, every command gets
exercised, and a multiplayer session runs over real sockets."""
import os
import random
import socket
import sys
import tempfile
import threading
import time
import json


def fmt(day):
    from cyc.util import date_of
    d = date_of(day)
    return '%02d-%02d-%d' % (d.day, d.month, d.year)
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "game"))
os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp()
os.environ["APPDATA"] = os.environ["XDG_DATA_HOME"]

from cyc import engine, world, data, net, storage, bank, b2b, geography, VERSION  # noqa: E402
from cyc.engine import Game, COMMANDS  # noqa: E402
from cyc.util import strip  # noqa: E402
from cyc import company as co  # noqa: E402


def run(g, pid, line):
    out = strip(g.execute(pid, line))
    assert "Internal error" not in out, out
    return out


def bot_day(g, pid):
    comp = g.active(pid)
    for inv in list(comp["invoices"].values()):
        if inv["status"] == "sent" and g.s["day"] > inv["due"] and (not inv.get("reminder_days") or g.s["day"] - inv["reminder_days"][-1] >= 3):
            out = run(g, pid, "remind %s" % inv["id"])
            if "debt collector" in out:
                run(g, pid, "collect %s" % inv["id"])
    if comp["deposits"]:
        run(g, pid, "process")
    b = bank.state(comp)
    if comp["cash"] < -3000:
        grade, offs, limit = bank.offers(g, comp)
        if limit >= 1000:
            run(g, pid, "loan %d fixed5" % min(limit, -comp["cash"] + 15000))
        elif b["hearing"] is not None:
            run(g, pid, "bank talk postpone")
            run(g, pid, "bank talk restructure")
        else:
            run(g, pid, "bank talk overdraft")
    if any(b["status"] == "unpaid" for b in comp["bills"].values()) and comp["cash"] > 0:
        run(g, pid, "pay all")
    for w in comp["workorders"].values():
        if w["status"] in ("scheduled", "in_progress") and (not w["vehicle"] or w["vehicle"] not in comp["vehicles"]) and comp["vehicles"]:
            run(g, pid, "vehicle %s %s" % (w["id"], max(comp["vehicles"], key=lambda v: data.VEHICLES[comp["vehicles"][v]["type"]]["cargo"])))
        if w["status"] in ("scheduled", "in_progress") and not w["po"] and not w["materials_ready"]:
            run(g, pid, "order %s" % w["id"])
    for r in list(comp["requests"].values()):
        if r["status"] == "open":
            if world.job_banned(g, r["job"]):
                run(g, pid, "refuse %s" % r["id"])
                continue
            est = strip(g.execute(pid, "estimate %s" % r["id"]))
            if "Requirements missing" in est and ("license" in est or "nobody has" in est or len(comp["workorders"]) > 12):
                run(g, pid, "refuse %s" % r["id"])
                continue
            fair = world.fair_price(g, r["job"], r["model"], r["qty"])
            m = g.s["world"]["products"].get(r["model"]) if r["model"] else None
            extra = ""
            if m and m["status"] == "discontinued":
                extra = " model=%s" % world.successor(g, m)["id"]
            run(g, pid, "quote %s %d%s" % (r["id"], fair * random.uniform(0.85, 1.15), extra))
    for q in list(comp["quotes"].values()):
        if q["status"] == "countered":
            run(g, pid, random.choice(["quote accept %s", "quote counter %s 99999", "quote withdraw %s"]) % q["id"]
                if random.random() < 0.3 else "quote accept %s" % q["id"])
        if q["status"] == "late":
            act = random.choice(["calc honour %s", "quote honour %s", "calc decline %s", "calc requote %s 99999"])
            run(g, pid, act % (q.get("calc") or q["id"]))
    for rq in list(comp["rfqs"].values()):
        if rq["status"] == "quoted":
            run(g, pid, "rfq accept %s" % rq["id"])
    techs = [e["id"] for e in comp["employees"].values() if e["role"] != "office" and e["status"] == "active"]
    vans = list(comp["vehicles"])
    for w in list(comp["workorders"].values()):
        if w["status"] == "planning":
            m = g.s["world"]["products"].get(w["model"]) if w["model"] else None
            if m and m["status"] == "discontinued" and not w["po"]:
                run(g, pid, "model %s %s" % (w["id"], world.successor(g, m)["id"]))
            if not w["po"] and not w["materials_ready"]:
                run(g, pid, "order %s" % w["id"])
            if techs:
                run(g, pid, "assign %s %s" % (w["id"], " ".join(techs[:3])))
            if vans:
                best = max(vans, key=lambda v: data.VEHICLES[comp["vehicles"][v]["type"]]["cargo"])
                run(g, pid, "vehicle %s %s" % (w["id"], best))
            po = comp["pos"].get(w["po"])
            d = max(g.s["day"], po["promised"] if po else g.s["day"])
            out = run(g, pid, "schedule %s +%d" % (w["id"], max(1, d - g.s["day"])))
            if "Cannot plan" in out:
                run(g, pid, "schedule %s first" % w["id"])
            run(g, pid, "notify %s" % w["id"])
            run(g, pid, "brief %s" % w["id"])
            out = run(g, pid, "plan %s" % w["id"])
            for t in data.TOOLS:
                if data.TOOLS[t]["name"] + " (MISSING)" in out and comp["cash"] > 5000:
                    run(g, pid, "buy tool %s" % t)
            if "too small" in out or "zero-emission" in out:
                kind = "ev_large_van" if "zero-emission" in out else "large_van"
                run(g, pid, "rent %s 15" % kind)
                vid = max(comp["vehicles"], key=lambda v: int(v[1:]))
                run(g, pid, "vehicle %s %s" % (w["id"], vid))
        elif w["status"] == "completed":
            run(g, pid, "invoice %s" % w["id"])
            cu = comp["customers"].get(w["customer"])
            if cu and cu.get("wants_contract") and cu["wants_contract"] in comp["fields"]:
                fee = 60
                run(g, pid, "contract offer %s %s %d" % (cu["id"], cu["wants_contract"], fee))
                cu["wants_contract"] = None
    if comp["deposits"]:
        run(g, pid, "process")
    if any(b["status"] == "unpaid" for b in comp["bills"].values()) and comp["cash"] > 0:
        run(g, pid, "pay all")
    for i in comp["invoices"].values():
        if i["status"] == "sent" and g.s["day"] > i["due"]:
            run(g, pid, "remind %s" % i["id"])
    t = comp["tax"]
    if any(r["status"] in ("open", "estimated") for r in t["returns"].values()):
        run(g, pid, "tax file all")
    if any(b["status"] == "unpaid" for b in t["bills"].values()) and comp["cash"] > 0:
        run(g, pid, "tax pay all")
    for mc in comp["contracts"].values():
        if mc["status"] == "countered":
            run(g, pid, "contract accept %s" % mc["id"])
    for e in comp["employees"].values():
        if e["perf"] and sum(p[2] for p in e["perf"][-5:]) < 0.8 * sum(p[1] for p in e["perf"][-5:]):
            if g.s["day"] - e.get("bot_talk", -99) > 15:
                e["bot_talk"] = g.s["day"]
                run(g, pid, "review %s" % e["id"])
                run(g, pid, "talk %s motivate" % e["id"])


EXTRA = ["status", "inbox", "read all", "outbox", "customers", "requests all", "quotes all", "jobs", "wo all",
         "calendar 5", "shop tools", "shop vehicles", "shop products", "shop products heatpump", "purchases all",
         "assets", "staff", "jobmarket", "courses", "fields", "finance", "payments", "invoices", "bills",
         "companies", "market", "offers", "news 5", "regs", "tenders", "leaderboard", "players", "help", "guide",
         "help quote", "help finance", "time", "prospect", "advertise 300", "vacancy", "say hello",
         "contracts all", "suppliers", "taxes", "help taxes", "help contracts",
         "map", "map Port Avelin", "map kestrel", "bank", "calcs", "calcs all", "rfqs all", "rfq list", "help calc", "help bank"]


class SinglePlayer(unittest.TestCase):
    def test_long_game(self):
        random.seed(7)
        g = Game(mode="single")
        pid = g.add_player("Tester")
        g.connected = {pid}
        g.create_company_for(pid, "Test Techniek", "electrical", "Brightwater")
        comp = g.active(pid)
        tech, appr = list(comp["employees"])
        from cyc import scheduling as sch
        for day in range(420):
            bot_day(g, pid)
            if day % 10 == 0:
                self.assertFalse([(w["id"], h["id"]) for w, h, _ in sch.overlaps(g, g.active(pid)) if h], "the planning never overlaps")
            if day % 7 == 0:
                run(g, pid, random.choice(EXTRA))
                cu = next(iter(comp["customers"]))
                run(g, pid, "call %s" % cu)
                run(g, pid, "email %s promo" % cu)
                e = next(iter(comp["employees"]), None)
                if e:
                    run(g, pid, "call %s" % e)
                run(g, pid, "msg staff good work everyone")
            if day == 20:
                run(g, pid, 'customer add name="Jan de Vries" type=consumer city=Brightwater street="Kerkstraat 4" email=jan@example.nl phone=0612345678')
                run(g, pid, "customer edit %s notes=VIP" % list(comp["customers"])[-1])
                run(g, pid, "request add %s elec_sockets" % list(comp["customers"])[-1])
                run(g, pid, "rent large_van 10")
                run(g, pid, "train %s cert_electrical" % appr)
                run(g, pid, "loan 20000 fixed3")
                out = run(g, pid, "loan 5000")
                self.assertIn("approved", out)
                run(g, pid, "bank")
                run(g, pid, "bank talk overdraft")
                run(g, pid, "bank talk holiday")
                ln = list(bank.state(comp)["loans"])[-1]
                run(g, pid, "repay %s 1000" % ln)
                run(g, pid, "map")
                run(g, pid, "map %s" % comp["hq"])
            if day in (22, 80, 160):
                r = next((r for r in comp["requests"].values() if r["status"] == "open"), None)
                if r:
                    out = run(g, pid, "calc new %s" % r["id"])
                    ca = out.split()[1]
                    run(g, pid, 'calc line %s add "Crane hire" 1 250' % ca)
                    run(g, pid, "calc rate %s 70" % ca)
                    run(g, pid, "calc markup %s 30" % ca)
                    run(g, pid, "calc discount %s 5" % ca)
                    run(g, pid, "calc line %s set 1 qty 9" % ca)
                    run(g, pid, "calc line %s del 3" % ca)
                    run(g, pid, "calc valid %s +3" % ca)
                    run(g, pid, "calc %s" % ca)
                    run(g, pid, "calc send %s" % ca)
                w = next((w for w in comp["workorders"].values() if w["status"] == "planning"), None)
                if w:
                    f = data.JOBS[w["job"]]["field"]
                    sub = next((s for s in b2b.contractors(g).values() if f in s["fields"]), None)
                    if sub:
                        out = run(g, pid, "rfq %s %s" % (w["id"], sub["id"]))
                        self.assertIn("RFQ", out)
            if day == 60:
                cand = next(iter(comp["candidates"]), None)
                if cand:
                    run(g, pid, "hire %s" % cand)
                run(g, pid, "train %s cert_solar" % tech)
            if day == 120:
                run(g, pid, "unlock solar")
                run(g, pid, "promote %s" % appr)
            if day == 150 and comp["cash"] > 40000:
                run(g, pid, "found Sol BV | solar | Brightwater | 10000")
            if day == 30:
                cu = list(comp["customers"])[0]
                run(g, pid, "contract offer %s electrical 60 visits=2" % cu)
                run(g, pid, "supplier contract techwholesale 3")
                run(g, pid, "order X1 supplier=quickparts")
                run(g, pid, "buy product %s 1 supplier=budgetbulk" % next(iter(g.s["world"]["products"])))
            if day == 90:
                for mc in list(comp["contracts"].values()):
                    run(g, pid, "contract %s" % mc["id"])
                for sc in list(comp["supplier_contracts"].values()):
                    if sc["status"] == "countered":
                        run(g, pid, "supplier accept %s" % sc["id"])
                e = list(comp["employees"])[-1]
                run(g, pid, "talk %s motivate" % e)
                run(g, pid, "fire %s" % e)
                run(g, pid, "fire %s cancel" % e)
                run(g, pid, "jump")
                run(g, pid, "jump +3")
                run(g, pid, "wait 2")
            if day == 300:
                for mc in list(comp["contracts"].values()):
                    if mc["status"] == "active":
                        run(g, pid, "contract end %s" % mc["id"])
                for sc in list(comp["supplier_contracts"].values()):
                    if sc["status"] == "active":
                        run(g, pid, "supplier end %s" % sc["id"])
            for w in comp["workorders"].values():
                if w["status"] == "in_progress" and random.random() < 0.05:
                    run(g, pid, "visit %s" % w["id"])
            if day == 200:
                b = next(iter(g.s["world"]["market"]))
                run(g, pid, "offer %s %d" % (b, g.s["world"]["market"][b]["asking"]))
            for t in g.s["world"]["tenders"].values():
                if t["status"] == "open" and comp["id"] not in t["bids"] and data.JOBS[t["job"]]["field"] in comp["fields"]:
                    run(g, pid, "bid %s %d" % (t["id"], t["fair"]))
            run(g, pid, "end")
            for _, text in g.drain():
                assert "Internal error" not in text
        t = comp["tax"]
        print("taxes: %d returns, fines %d, late %d, contracts %d" % (
            len(t["returns"]), sum(1 for b in t["bills"].values() if "fine" in b["text"].lower()), t["late_count"], len(comp["contracts"])))
        done = sum(1 for w in comp["workorders"].values() if w["status"] in ("invoiced", "paid"))
        self.assertGreater(done, 5, "bot should complete jobs")
        print("\nafter %d days: cash %s, reputation %.0f, %d jobs invoiced, %d companies, regs %s" % (
            g.s["day"], int(comp["cash"]), comp["reputation"], done, len(g.s["players"][pid]["companies"]), world.active_regs(g)))
        # save/load round-trip
        storage.save_game(g.s, "unit")
        g2 = Game(storage.load_game("unit"))
        self.assertEqual(g2.s["day"], g.s["day"])

    def test_bank_bankruptcy_and_postpone(self):
        random.seed(3)
        g = Game(mode="single")
        pid = g.add_player("Broke")
        g.connected = {pid}
        g.create_company_for(pid, "Broke BV", "plumbing", "Saltmere")
        comp = g.active(pid)
        cid = comp["id"]
        comp["cash"] = -60000
        b = bank.state(comp)
        for _ in range(30):
            run(g, pid, "end")
            comp["cash"] = min(comp["cash"], -60000)
            if b["hearing"] is not None:
                break
        self.assertIsNotNone(b["hearing"], "a hearing is scheduled when deep in the red")
        hearing = b["hearing"]
        for _ in range(5):
            b["talks"] = {}
            out = run(g, pid, "bank talk postpone")
            if "moves to" in out:
                break
        out = run(g, pid, "bank talk restructure")
        while g.s["day"] <= max(hearing, b["hearing"] or 0) and cid in g.s["companies"]:
            run(g, pid, "end")
        if comp["cash"] < -b["overdraft"]:
            self.assertNotIn(cid, g.s["companies"], "bankrupt company is removed")
            self.assertTrue(g.s["players"][pid]["companies"], "player gets a fresh start")
        run(g, pid, "status")

    def test_interest_rate_moves_and_old_save(self):
        g = Game(mode="single")
        pid = g.add_player("R")
        g.connected = {pid}
        g.create_company_for(pid, "Rate BV", "electrical", "Brightwater")
        comp = g.active(pid)
        run(g, pid, "loan 10000 variable")
        ln = next(iter(bank.state(comp)["loans"].values()))
        rates = set()
        for _ in range(200):
            g.advance(1)
            rates.add(bank.base_rate(g))
        self.assertGreater(len(rates), 1, "the central bank moves its rate")
        self.assertAlmostEqual(ln["rate"], round(bank.base_rate(g) + ln["margin"], 2))
        self.assertLess(ln["principal"], 10000, "installments are paid")
        # a v1.1 save: Dutch cities and a single loan
        s = g.s
        comp2 = dict(comp)
        comp2.pop("bank")
        comp2["loan"] = 15000
        comp2["hq"] = "Utrecht"
        for cu in comp2["customers"].values():
            cu["city"] = "Rotterdam"
            for k in ("building", "floor", "district", "centre"):
                cu.pop(k, None)
        comp2.pop("calcs")
        comp2.pop("rfqs")
        s["companies"][comp["id"]] = comp2
        g2 = Game(s)
        c2 = g2.s["companies"][comp["id"]]
        self.assertEqual(c2["hq"], "Brightwater")
        self.assertIn(next(iter(c2["customers"].values()))["city"], data.CITIES)
        self.assertEqual(bank.debt(c2), 15000)
        g2.advance(40)
        run(g2, pid, "status")
        run(g2, pid, "bank")

    def test_maps(self):
        m = geography.country_map()
        self.assertIn("Kaldoria", m)
        for city in data.CITIES:
            cm = geography.city_map(city)
            self.assertIn(city, cm)
        addr = geography.random_address("Port Avelin", "consumer")
        self.assertIn(addr["building"], ("house", "apartment"))

    def test_every_command_handles_bad_input(self):
        g = Game(mode="single")
        pid = g.add_player("Fuzz")
        g.connected = {pid}
        g.create_company_for(pid, "Fuzz BV", "plumbing", "Ashford")
        for name in COMMANDS:
            for args in ("", " X999", " X999 abc", " 1 2 3", " all"):
                if name in ("wait", "end"):
                    continue
                run(g, pid, name + args)


class Multiplayer(unittest.TestCase):
    def test_four_players_over_network(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        g = Game(mode="multi")
        server = net.Server(g, port, "mp_test", "alice")
        server.start()

        def connect(name):
            conn = socket.create_connection(("127.0.0.1", port))
            conn.sendall((json.dumps({"type": "hello", "name": name, "version": VERSION}) + "\n").encode())
            f = conn.makefile("r", encoding="utf-8")
            return conn, f

        def cmd(cl, line):
            conn, f = cl
            conn.sendall((json.dumps({"type": "cmd", "line": line}) + "\n").encode())
            notes = []
            while True:
                msg = json.loads(f.readline())
                if msg["type"] == "out":
                    return strip(msg["text"]), notes
                notes.append(strip(msg.get("text", "")))

        def read_welcome(cl):
            msg = json.loads(cl[1].readline())
            self.assertEqual(msg["type"], "welcome")

        clients = {}
        for i, n in enumerate(["alice", "bob", "carol", "dave"]):
            clients[n] = connect(n)
            read_welcome(clients[n])
            out, _ = cmd(clients[n], "newcompany %s Tech | %s | Brightwater" % (n.title(), data.ROOT_FIELDS[i % 3]))
            self.assertIn("Welcome", out)
        # a fifth player is refused
        extra = connect("eve")
        self.assertEqual(json.loads(extra[1].readline())["type"], "error")
        # privacy: bob cannot inspect alice's company without an offer
        alice_c = g.active("alice")["id"]
        out, _ = cmd(clients["bob"], "inspect %s" % alice_c)
        self.assertIn("private", out)
        out, _ = cmd(clients["bob"], "wo %s" % next(iter(g.active("alice")["customers"])))
        self.assertIn("No work order", out)
        # day only advances when all four are ready
        day = g.s["day"]
        for n in ["alice", "bob", "carol"]:
            cmd(clients[n], "end")
        self.assertEqual(g.s["day"], day)
        cmd(clients["dave"], "end")
        self.assertGreater(g.s["day"], day)
        # buying a friend's company
        bob_comp = g.active("bob")
        bob_comp["cash"] = 500000
        out, _ = cmd(clients["bob"], "offer %s 60000" % alice_c)
        self.assertIn("OF", out)
        of = out.split()[1]
        out, _ = cmd(clients["bob"], "inspect %s" % alice_c)
        self.assertIn("Due diligence", out)
        out, _ = cmd(clients["alice"], "counter %s 80000" % of)
        out, _ = cmd(clients["bob"], "accept %s" % of)
        self.assertEqual(g.s["companies"][alice_c]["owner"], "bob")
        self.assertTrue(g.s["players"]["alice"]["companies"], "seller gets a new company with the money")
        out, _ = cmd(clients["bob"], "companies")
        self.assertIn(alice_c, out)
        day = g.s["day"]
        for n in ["alice", "bob", "carol", "dave"]:
            cmd(clients[n], "jump")
        self.assertGreater(g.s["day"], day)
        # cross-company RFQ: carol asks dave (same field) to quote for a work order
        carol, dave = g.active("carol"), g.active("dave")
        if carol["fields"][0] not in dave["fields"]:
            dave["fields"].append(carol["fields"][0])
        cu = next(iter(carol["customers"]))
        job = next(j for j, x in data.JOBS.items() if x["field"] == carol["fields"][0] and not x.get("maint") and not x["system"])
        wo = engine.co.create_workorder(g, carol, cu, job, None, 1, 2000, g.s["day"] + 20, None)
        out, _ = cmd(clients["carol"], "rfq %s %s" % (wo["id"], dave["id"]))
        self.assertIn("RFQ", out)
        rfq_id = out.split()[3]
        r = next(r for r in dave["requests"].values() if r.get("rfq"))
        out, _ = cmd(clients["dave"], "quote %s 1500" % r["id"])
        self.assertIn("sent", out)
        self.assertEqual(carol["rfqs"][rfq_id]["status"], "quoted")
        out, _ = cmd(clients["carol"], "rfq accept %s" % rfq_id)
        self.assertIn("Subcontracted", out)
        self.assertEqual(wo["status"], "subcontracted")
        twv = g.s["companies"][dave["id"]]["workorders"][wo["sub"]["remote"][1]]
        engine.co.complete_workorder(g, dave, twv, [{"skill": 4}], g.s["day"])
        self.assertIn(wo["status"], ("completed", "invoiced"))
        out, _ = cmd(clients["dave"], "invoice %s" % twv["id"])
        bill = next(b for b in carol["bills"].values() if b.get("remote_invoice"))
        carol["cash"] += 10000
        cmd(clients["carol"], "pay %s" % bill["id"])
        self.assertTrue(dave["deposits"], "payment arrives at the subcontractor")
        out, notes = cmd(clients["carol"], "say hi all")
        out, _ = cmd(clients["alice"], "/force")
        self.assertIn("advance", out)
        for cl in clients.values():
            cl[0].close()
        time.sleep(0.2)
        server.stop()


class StockAndApprentices(unittest.TestCase):
    def _game(self):
        random.seed(11)
        g = Game(mode="single")
        pid = g.add_player("S")
        g.connected = {pid}
        g.create_company_for(pid, "Stock BV", "electrical", "Brightwater")
        return g, pid, g.active(pid)

    def test_rental_leaves_the_fleet_at_the_end_of_its_last_day(self):
        g, pid, comp = self._game()
        from cyc.util import date_of, add_workdays
        iso = lambda d: str(date_of(d))
        first, last = add_workdays(g.s["day"], 1), add_workdays(g.s["day"], 2)
        run(g, pid, "rent large_van %s %s" % (iso(first), iso(last)))
        run(g, pid, "rent tool core_drill %s %s" % (iso(first), iso(last)))
        vid = next(k for k, v in comp["vehicles"].items() if v.get("rental_until") is not None)
        rid = next(iter(comp["tool_rentals"]))
        while g.s["day"] < last:
            run(g, pid, "end")
        self.assertEqual(g.s["day"], last)
        self.assertEqual(comp["vehicles"][vid]["status"], "active", "still there during the last day")
        self.assertEqual(comp["tool_rentals"][rid]["status"], "active", "equipment usable on its last day")
        run(g, pid, "end")      # end of the last rental day
        self.assertNotIn(vid, comp["vehicles"], "gone from the fleet right after the last day")
        self.assertEqual(comp["tool_rentals"][rid]["status"], "ended")
        # returning early: collected at the end of today, after today's work
        run(g, pid, "rent large_van 3")
        vid = next(k for k, v in comp["vehicles"].items() if v.get("rental_until") is not None)
        self.assertIn("end of today", run(g, pid, "rent cancel %s" % vid))
        self.assertIn(vid, comp["vehicles"])
        run(g, pid, "end")
        self.assertNotIn(vid, comp["vehicles"])

    def test_rent_for_work_order(self):
        g, pid, comp = self._game()
        from cyc import company as co
        from cyc.util import date_of
        req = next(iter(comp["requests"].values()))
        wo = co.create_workorder(g, comp, req["customer"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 10)
        iso = lambda d: str(date_of(d))
        d = g.s["day"] + 3
        out = run(g, pid, "rent large_van %s %s for=%s" % (iso(d), iso(d + 2), wo["id"]))
        self.assertIn("Planned on %s" % wo["id"], out)
        vid = wo["vehicle"]
        self.assertEqual(comp["vehicles"][vid]["for_wo"], wo["id"])
        out = run(g, pid, "rent tool core_drill %s %s for=%s" % (iso(d), iso(d + 2), wo["id"]))
        self.assertIn("for %s" % wo["id"], out)
        self.assertTrue(any(r.get("for_wo") == wo["id"] for r in comp["tool_rentals"].values()))
        self.assertEqual(strip(run(g, pid, "rentals")).count(wo["id"]), 2)
        self.assertIn("No work order", run(g, pid, "rent large_van 3 for=WO999"))
        run(g, pid, "rent cancel %s" % vid)
        self.assertIsNone(wo["vehicle"], "cancelling takes the van off the job")

    def test_stock_room(self):
        g, pid, comp = self._game()
        m = next(p for p in g.s["world"]["products"].values() if p["status"] == "active")
        self.assertIn("empty", run(g, pid, "stock"))
        self.assertIn("Minimum stock", run(g, pid, "stock min %s 3" % m["id"]))
        out = run(g, pid, "stock")
        self.assertIn("order 3", out)
        self.assertIn("Ordered", run(g, pid, "stock order"))
        self.assertIn("Nothing is below", run(g, pid, "stock order"), "what is on order counts")
        for _ in range(60):
            run(g, pid, "end")
            if comp["inventory"].get(m["id"]):
                break
        self.assertEqual(comp["inventory"].get(m["id"]), 3)
        comp["inventory"][m["id"]] = 1
        run(g, pid, "stock auto on")
        before = len(comp["pos"])
        for _ in range(3):
            run(g, pid, "end")
        self.assertGreater(len(comp["pos"]), before, "automatic reordering orders the shortfall")
        self.assertIn("Ordered", run(g, pid, "stock order %s 2" % m["id"]))

    def test_apprentice_planned_with_technician(self):
        g, pid, comp = self._game()
        tech, appr = list(comp["employees"])
        self.assertEqual(comp["employees"][appr]["mentor"], tech, "the starting apprentice works with the technician")
        run(g, pid, "pair %s none" % appr)
        from cyc import company
        req = next(iter(comp["requests"].values()))
        w = company.create_workorder(g, comp, req["customer"], req["job"], req.get("model"), req.get("qty", 1), 1000, g.s["day"] + 10)
        wo = w["id"]
        run(g, pid, "assign %s %s" % (wo, tech))
        self.assertEqual(comp["workorders"][wo]["crew"], [tech])
        run(g, pid, "assign %s +%s" % (wo, appr))
        self.assertEqual(comp["workorders"][wo]["crew"], [tech, appr], "+ adds to the crew")
        run(g, pid, "assign %s %s" % (wo, appr))
        out = run(g, pid, "pair %s %s" % (appr, tech))
        self.assertIn("works with", out)
        out = run(g, pid, "assign %s %s" % (wo, tech))
        self.assertIn("comes along", out)
        self.assertEqual(comp["workorders"][wo]["crew"], [tech, appr])
        run(g, pid, "assign %s %s solo" % (wo, tech))
        self.assertEqual(comp["workorders"][wo]["crew"], [tech])
        self.assertIn("not an apprentice", run(g, pid, "pair %s %s" % (tech, appr)))
        self.assertIn("with", run(g, pid, "staff"))


    def test_apprentice_travels_on_their_own(self):
        import copy
        g, pid, comp = self._game()
        from cyc import company
        tech, appr = list(comp["employees"])
        a2 = copy.deepcopy(comp["employees"][appr])
        a2["id"], a2["name"] = "E99", "Second Apprentice"
        comp["employees"]["E99"] = a2
        veh = next(v for v in comp["vehicles"].values() if v["status"] == "active")
        veh["type"] = "small_van"                    # 2 seats
        cu = next(iter(comp["customers"]))
        w = company.create_workorder(g, comp, cu, "elec_fusebox", None, 1, 900, g.s["day"] + 2)
        w["materials_ready"] = True
        w["hours_total"] = 80                         # a few days of work
        run(g, pid, "assign %s %s %s E99 solo" % (w["id"], tech, appr))
        run(g, pid, "vehicle %s %s" % (w["id"], veh["id"]))
        day = g.s["day"] + 1
        _, crew, _ = company.wo_blockers(g, comp, w, day)
        self.assertEqual(len(crew), 2, "only 2 seats in the van")
        self.assertIn("Only apprentices", run(g, pid, "travel %s %s public" % (w["id"], tech)))
        out = run(g, pid, "travel %s E99 public" % w["id"])
        self.assertIn("by public transport", out)
        self.assertIn("2 of 2 seats", out)
        _, crew, _ = company.wo_blockers(g, comp, w, day)
        self.assertEqual(sorted(e["id"] for e in crew), sorted([tech, appr, "E99"]), "3 people on site")
        run(g, pid, "notify %s" % w["id"])
        run(g, pid, "brief %s" % w["id"])
        w["informed"] = True
        run(g, pid, "schedule %s tomorrow" % w["id"])
        n = len(comp["ledger"])
        run(g, pid, "end")
        run(g, pid, "end")
        tickets = [x for x in comp["ledger"][n:] if "Public transport ticket" in x["text"]]
        self.assertTrue(tickets, "the ticket is paid")
        self.assertAlmostEqual(-tickets[0]["amount"], company.travel_cost(comp, w, "public"))
        self.assertIn("with own transport", run(g, pid, "travel %s E99 own" % w["id"]))
        self.assertIn("in the van", run(g, pid, "travel %s E99 van" % w["id"]))
        self.assertNotIn("E99", w.get("travel", {}))

    def test_rent_between_dates(self):
        g, pid, comp = self._game()
        from cyc.util import fmt_day, add_workdays
        from cyc.util import date_of
        day = g.s["day"]
        start, end = add_workdays(day, 3), add_workdays(day, 6)
        iso = lambda d: str(date_of(d))
        out = run(g, pid, "rent large_van %s %s" % (iso(start), iso(end)))
        self.assertIn("Rented", out)
        vid = next(v for v in comp["vehicles"] if comp["vehicles"][v].get("rental_until"))
        self.assertEqual(comp["vehicles"][vid]["status"], "reserved")
        out = run(g, pid, "rent tool core_drill %s %s" % (iso(start), iso(end)))
        self.assertIn("Rented Core drill", out)
        self.assertIn("in the past", run(g, pid, "rent large_van 2020-01-01 2020-01-05"))
        self.assertIn("before the start", run(g, pid, "rent tool core_drill %s %s" % (iso(end), iso(start))))
        self.assertIn("booked", run(g, pid, "rentals"))
        cash = comp["cash"]
        while g.s["day"] < start:
            run(g, pid, "end")
        self.assertEqual(comp["vehicles"][vid]["status"], "active", "delivered on the first day")
        from cyc import commands_rental
        own = comp["tools"].get("core_drill", 0)
        self.assertEqual(commands_rental.tools_on(comp, g.s["day"]).get("core_drill", 0), own + 1)
        self.assertEqual(commands_rental.tools_on(comp, day).get("core_drill", 0), own, "not before the first day")
        while g.s["day"] <= end + 1:
            run(g, pid, "end")
        self.assertNotIn(vid, comp["vehicles"], "collected after the last day")
        self.assertEqual(commands_rental.tools_on(comp, g.s["day"]).get("core_drill", 0), own)
        self.assertLess(comp["cash"], cash)
        # cancelling before the start is free
        run(g, pid, "rent tool cable_puller +5 +8")
        rid = [r for r in comp["tool_rentals"].values() if r["status"] == "booked"][0]["id"]
        self.assertIn("cancelled", run(g, pid, "rent cancel %s" % rid))
        run(g, pid, "rent small_van 3")
        v2 = [v for v in comp["vehicles"].values() if v.get("rental_until")][0]
        self.assertEqual(v2["status"], "active", "rent for N days starts today")

    def test_hour_planning(self):
        g, pid, comp = self._game()
        from cyc import company, scheduling as sch
        from cyc.util import add_workdays, date_of
        tech, appr = list(comp["employees"])
        cu = next(iter(comp["customers"]))
        a = company.create_workorder(g, comp, cu, "elec_fusebox", None, 1, 900, g.s["day"] + 5)     # 8 hours of work
        b = company.create_workorder(g, comp, cu, "elec_sockets", None, 1, 700, g.s["day"] + 5)     # 6 hours of work
        for w in (a, b):
            w["materials_ready"] = True
        van = next(iter(comp["vehicles"]))
        day = add_workdays(g.s["day"], 2)
        iso = str(date_of(day))
        # hours are divided by the number of people
        run(g, pid, "assign %s %s solo" % (a["id"], tech))
        self.assertEqual(sch.hours_needed(g, comp, a), 8)
        run(g, pid, "assign %s %s %s" % (a["id"], tech, appr))
        self.assertEqual(sch.hours_needed(g, comp, a), 4, "two people: half the time")
        out = run(g, pid, "book %s %s 08:00 vehicle=%s" % (a["id"], iso, van))
        self.assertIn("08:00 until", out)
        self.assertEqual(sch.slots(g, comp, a), [(day, 0, 4)])
        # nobody can be planned twice at the same time
        out = run(g, pid, "book %s %s 10:00 crew=%s vehicle=%s" % (b["id"], iso, tech, van))
        self.assertIn("Cannot plan", out)
        self.assertIn("First free time", out)
        self.assertIsNone(b["scheduled"], "nothing changes when it clashes")
        # the same van can do a second job on the same day, after the first one
        out = run(g, pid, "book %s %s 12:00 crew=%s vehicle=%s" % (b["id"], iso, tech, van))
        self.assertNotIn("Cannot", out)
        self.assertEqual(b["vehicle"], van)
        self.assertEqual(sch.slots(g, comp, b)[0], (day, 4, 7), "6 work hours with 2 people = 3 hours")
        self.assertIn("Cannot", run(g, pid, "schedule %s %s 13:00" % (a["id"], iso)))
        out = run(g, pid, "schedule %s first" % a["id"])
        self.assertIn("scheduled", out)
        # both jobs are done on the planned day
        run(g, pid, "brief %s" % a["id"]); run(g, pid, "brief %s" % b["id"])
        run(g, pid, "notify %s" % a["id"]); run(g, pid, "notify %s" % b["id"])
        a["informed"] = b["informed"] = True
        for _ in range(6):
            run(g, pid, "end")
        self.assertEqual(b["status"], "completed", b)
        self.assertIn(a["status"], ("completed", "in_progress"))
        self.assertIn("08:00-16:00", COMMANDS["calendar"].__doc__)

    def test_missed_planning_is_tagged(self):
        g, pid, comp = self._game()
        from cyc import company
        tech = list(comp["employees"])[0]
        cu = next(iter(comp["customers"]))
        w = company.create_workorder(g, comp, cu, "elec_fusebox", None, 1, 900, g.s["day"] + 2)   # materials not ordered
        run(g, pid, "assign %s %s solo" % (w["id"], tech))
        run(g, pid, "schedule %s tomorrow 09:00" % w["id"])
        for _ in range(2):
            run(g, pid, "end")
        self.assertTrue(w.get("missed"), "the planned day was missed")
        self.assertIn("materials", w["missed"][0]["why"])
        self.assertEqual(w["missed"][0]["hour"], 1)
        self.assertTrue(company.missed_open(w, g.s["day"]))
        self.assertIn("MISSED", run(g, pid, "wo"))
        self.assertIn("MISSED", run(g, pid, "plan %s" % w["id"]))
        w["materials_ready"] = True
        run(g, pid, "schedule %s first" % w["id"])
        self.assertFalse(company.missed_open(w, g.s["day"]), "replanning deals with it")
        self.assertNotIn("MISSED x", run(g, pid, "wo"))
        self.assertTrue(w["missed"], "the history stays")


class DebtCollection(unittest.TestCase):
    def _unpaid(self, seed=5):
        random.seed(seed)
        g = Game(mode="single")
        pid = g.add_player("D")
        g.connected = {pid}
        g.create_company_for(pid, "Court BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import company
        cu = next(k for k, v in comp["customers"].items() if not v.get("company"))
        inv = company.create_invoice(g, comp, cu, 2000, "Work")
        inv["ignores"] = 99
        inv["pay_day"] = g.s["day"] + 10000
        return g, pid, comp, inv

    def test_court_and_weekly_payment_plan(self):
        g, pid, comp, inv = self._unpaid()
        self.assertIn("25 days overdue", run(g, pid, "court %s" % inv["id"]))
        while g.s["day"] <= inv["due"] + 25:
            run(g, pid, "end")
        cash = comp["cash"]
        out = run(g, pid, "court %s" % inv["id"])
        self.assertIn("taken to court", out)
        k = inv["court"]
        self.assertEqual(inv["status"], "court")
        self.assertEqual(comp["cash"], cash - k["fee"])
        self.assertAlmostEqual(k["total"], k["claim"] + k["fee"] + k["interest"], places=2)
        while k["status"] == "filed":
            run(g, pid, "end")
        self.assertEqual(k["status"], "judgment")
        self.assertTrue(any("JUDGMENT" in strip(m["subject"].upper()) for m in comp["inbox"]))
        offer = k["offer"]
        out = run(g, pid, "court %s ask %d" % (inv["id"], k["cap"] * 10))
        self.assertIn("too much", out)
        self.assertGreater(k["offer"], offer)
        run(g, pid, "court %s ask %d" % (inv["id"], k["cap"]))        # within what they can pay
        self.assertEqual(k["status"], "plan")
        self.assertEqual(k["weekly"], k["cap"])
        k["miss_chance"] = 0
        start = comp["cash"]
        for _ in range(8):
            run(g, pid, "end")
        self.assertGreater(k["paid"], 0)
        self.assertGreater(comp["cash"], start - 5000)
        for _ in range(200):
            if k["status"] == "done":
                break
            run(g, pid, "end")
        self.assertEqual(inv["status"], "paid")
        self.assertAlmostEqual(k["paid"], k["total"], places=2)

    def test_seize_and_sell_goods(self):
        from cyc import commands_court as cc
        g, pid, comp, inv = self._unpaid(seed=12)
        g.s["day"] = inv["due"] + 30
        run(g, pid, "court %s" % inv["id"])
        k = inv["court"]
        k["settles"] = False
        while k["status"] == "filed":
            run(g, pid, "end")
        run(g, pid, "court %s accept" % inv["id"])
        self.assertIn("only have goods seized", run(g, pid, "court %s seize" % inv["id"]))
        k["miss_chance"] = 1.0
        for _ in range(20):
            if k["status"] == "default":
                break
            run(g, pid, "end")
        self.assertEqual(k["status"], "default")
        cash = comp["cash"]
        out = run(g, pid, "court %s seize" % inv["id"])
        self.assertIn("Average price", out)
        self.assertEqual(k["status"], "seizure")
        self.assertAlmostEqual(comp["cash"], cash - cc.SEIZE_FEE, places=2)
        self.assertGreaterEqual(len(k["goods"]), 2)
        self.assertTrue(all(x["kind"] in cc.GOODS for x in k["goods"]))
        # every sale lands between 10% below and 10% above the average (cash exactly)
        owed = k["total"] - k["paid"]
        first = k["goods"][0]
        before = comp["cash"]
        run(g, pid, "court %s sell %d" % (inv["id"], first["n"]))
        if first["kind"] == "cash":
            self.assertEqual(first["sold"], first["avg"])
        else:
            self.assertTrue(first["avg"] * 0.9 - 0.01 <= first["sold"] <= first["avg"] * 1.1 + 0.01)
        self.assertAlmostEqual(comp["cash"] - before, min(first["sold"], owed), places=2)
        self.assertIn("No unsold item", run(g, pid, "court %s sell %d" % (inv["id"], first["n"])))
        if k["status"] == "seizure":
            run(g, pid, "court %s sell all" % inv["id"])
        self.assertIn(k["status"], ("done", "plan"), "paid off, or back to the payment plan")
        if k["status"] == "plan":
            self.assertEqual(k["missed"], 0)
        else:
            self.assertEqual(inv["status"], "paid")
        # the goods table catalogue covers everything that was asked for
        self.assertEqual(set(cc.GOODS), {"vehicle", "stock", "coffee", "cash", "valuables", "tv", "stereo"})

    def test_court_stop_seizure_and_bailiff_after_waiting(self):
        g, pid, comp, inv = self._unpaid(seed=13)
        g.s["day"] = inv["due"] + 30
        run(g, pid, "court %s" % inv["id"])
        k = inv["court"]
        k["settles"] = False
        while k["status"] == "filed":
            run(g, pid, "end")
        run(g, pid, "court %s accept" % inv["id"])
        k["missed"] = 1
        run(g, pid, "court %s seize" % inv["id"])
        self.assertIn("go back", run(g, pid, "court %s stop" % inv["id"]))
        self.assertEqual(k["status"], "plan")
        k["miss_chance"] = 1.0
        for _ in range(60):
            if k["status"] == "done":
                break
            run(g, pid, "end")
        self.assertEqual(k["status"], "done", "the bailiff acts when you do not choose")

    def test_court_judge_and_bailiff(self):
        g, pid, comp, inv = self._unpaid(seed=8)
        g.s["day"] = inv["due"] + 30
        k = None
        run(g, pid, "court %s" % inv["id"])
        k = inv["court"]
        k["settles"] = False
        while k["status"] == "filed":
            run(g, pid, "end")
        self.assertIn("The judge set", run(g, pid, "court %s judge" % inv["id"]))
        self.assertEqual(k["status"], "plan")
        self.assertGreaterEqual(k["weekly"], k["offer"])
        k["miss_chance"] = 1.0         # never pays: after two missed weeks the bailiff comes
        for _ in range(20):
            if k["status"] == "done":
                break
            run(g, pid, "end")
        self.assertEqual(k["status"], "done")
        self.assertIn(inv["status"], ("paid", "written off"))
        self.assertIn(inv["id"], run(g, pid, "courtcases"))

    def test_debt_collector(self):
        random.seed(5)
        g = Game(mode="single")
        pid = g.add_player("D")
        g.connected = {pid}
        g.create_company_for(pid, "Debt BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import company, commands_collect
        cu = next(iter(comp["customers"]))
        inv = company.create_invoice(g, comp, cu, 1000, "Work")
        inv["ignores"] = 99
        inv["pay_day"] = g.s["day"] + 10000
        self.assertIn("not due yet", run(g, pid, "collect %s" % inv["id"]) + run(g, pid, "remind %s" % inv["id"]))
        while g.s["day"] <= inv["due"]:
            run(g, pid, "end")
        out = run(g, pid, "collect %s" % inv["id"])
        self.assertIn("more than 7 days overdue", out)
        self.assertIn("ignored 3 reminders", out)
        run(g, pid, "remind %s" % inv["id"])
        self.assertIn("already sent a reminder", run(g, pid, "remind %s" % inv["id"]))
        for _ in range(2):
            for _ in range(3):
                run(g, pid, "end")
            run(g, pid, "remind %s" % inv["id"])
        while g.s["day"] <= inv["due"] + 7 or commands_collect.ignored(inv, g.s["day"]) < 3:
            run(g, pid, "end")
        self.assertEqual(inv["status"], "sent", "ignored reminders do not make them pay")
        self.assertIn("collect %s" % inv["id"], run(g, pid, "payments"))
        cash = comp["cash"]
        out = run(g, pid, "collect %s" % inv["id"])
        self.assertIn("handed to", out)
        self.assertEqual(inv["status"], "collector")
        self.assertLess(comp["cash"], cash, "file fee")
        self.assertTrue(comp["customers"][cu]["bad_payer"])
        for _ in range(40):
            run(g, pid, "end")
            if inv["status"] != "collector":
                break
        self.assertIn(inv["status"], ("paid", "partly paid", "written off"))
        self.assertTrue(any(m["from"] == commands_collect.COLLECTOR for m in comp["inbox"]))

    def test_normal_customers_react_to_a_reminder(self):
        random.seed(6)
        g = Game(mode="single")
        pid = g.add_player("D")
        g.connected = {pid}
        g.create_company_for(pid, "Debt BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import company
        cu = next(iter(comp["customers"]))
        inv = company.create_invoice(g, comp, cu, 1000, "Work")
        inv["ignores"] = 0
        inv["pay_day"] = g.s["day"] + 200
        while g.s["day"] <= inv["due"]:
            run(g, pid, "end")
        run(g, pid, "remind %s" % inv["id"])
        for _ in range(30):
            run(g, pid, "end")
        self.assertEqual(inv["status"], "paid")


class CustomerContact(unittest.TestCase):
    def _game(self, seed=21):
        random.seed(seed)
        g = Game(mode="single")
        pid = g.add_player("C")
        g.connected = {pid}
        g.create_company_for(pid, "Contact BV", "electrical", "Brightwater")
        return g, pid, g.active(pid)

    def _planned(self, g, pid, comp):
        from cyc import company as co
        from cyc.util import add_workdays
        req = next(iter(comp["requests"].values()))
        w = co.create_workorder(g, comp, req["customer"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 10)
        from cyc import world
        for t in world.job_requirements(g, req["job"])[1]:
            comp["tools"][t] = max(2, comp["tools"].get(t, 0))     # these tests plan jobs side by side
        run(g, pid, "schedule %s +5 08:00" % w["id"])
        self.assertEqual(w["scheduled"], add_workdays(g.s["day"], 5))
        return w

    def test_swap_time_slots_with_another_work_order(self):
        from cyc import company as co
        from cyc.util import add_workdays
        g, pid, comp = self._game(23)
        reqs = list(comp["requests"].values())
        req = reqs[0]
        tech = next(e for e in comp["employees"].values() if e["role"] == "technician")
        other_cu = co.random_customer(g, comp)
        w1 = co.create_workorder(g, comp, req["customer"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 10)
        w2 = co.create_workorder(g, comp, other_cu["id"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 10)
        for w, plus in ((w1, 5), (w2, 8)):
            run(g, pid, "assign %s %s" % (w["id"], tech["id"]))
            run(g, pid, "schedule %s +%d 08:00" % (w["id"], plus))
        d1, d2 = w1["scheduled"], w2["scheduled"]
        self.assertEqual((d1, d2), (add_workdays(g.s["day"], 5), add_workdays(g.s["day"], 8)))
        # the customer of w1 asks for exactly the time of w2
        w1["resched"] = {"status": "open", "kind": "date", "day": d2, "hour": 0, "why": "we are away", "asked": g.s["day"], "old_day": d1, "old_hour": 0}
        from cyc import commands_customer as cc
        self.assertEqual([o["id"] for o in cc.swap_candidates(g, comp, w1)], [w2["id"]])
        self.assertIn("reschedule %s swap" % w1["id"], run(g, pid, "reschedule %s accept" % w1["id"]))
        outbox = len(comp["outbox"])
        out = run(g, pid, "reschedule %s swap" % w1["id"])
        self.assertIn("Swapped", out)
        self.assertEqual((w1["scheduled"], w2["scheduled"]), (d2, d1))
        self.assertEqual(w1["resched"]["status"], "accepted")
        sent = comp["outbox"][outbox:]
        subjects = " | ".join(m["subject"] for m in sent)
        self.assertEqual(sum(1 for m in sent if m["subject"].startswith("New appointment")), 2, "both customers informed: " + subjects)
        self.assertEqual(sum(1 for m in sent if m["subject"].startswith("Change of plan")), len(w1["crew"]) + len(w2["crew"]), "the crew of both jobs is informed: " + subjects)
        self.assertTrue(w1["informed"] and w2["informed"] and w1["briefed"] and w2["briefed"])
        # a job that takes longer cannot simply trade places
        w3 = co.create_workorder(g, comp, other_cu["id"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 10)
        w3["hours_total"] = w1["hours_total"] * 3 + 8
        run(g, pid, "assign %s %s" % (w3["id"], tech["id"]))
        run(g, pid, "schedule %s +12 08:00" % w3["id"])
        w1["resched"] = {"status": "open", "kind": "date", "day": w3["scheduled"], "hour": 0, "why": "x", "asked": g.s["day"], "old_day": w1["scheduled"], "old_hour": 0}
        self.assertEqual(cc.swap_candidates(g, comp, w1), [])
        self.assertIn("same amount of time", run(g, pid, "reschedule %s swap %s" % (w1["id"], w3["id"])))

    def test_customer_asks_for_another_date(self):
        from cyc import commands_customer as cc
        g, pid, comp = self._game()
        w = self._planned(g, pid, comp)
        self.assertIn("no open request", run(g, pid, "reschedule %s accept" % w["id"]))
        cc._ask(g, comp, w, g.s["day"])
        r = w["resched"]
        self.assertTrue(any(m.get("ref") == w["id"] for m in comp["inbox"]))
        self.assertIn("customer asks", run(g, pid, "status"))
        out = run(g, pid, "reschedule %s accept" % w["id"])
        self.assertIn("confirmed", out)
        self.assertEqual((w["scheduled"], w["start_hour"]), (r["day"], r["hour"]))
        self.assertEqual(r["status"], "accepted")
        self.assertTrue(w["informed"])
        self.assertEqual(w["sat_adjust"], cc.ACCEPT_BONUS)
        # a second job: decline, and a third: never answer
        w2 = self._planned(g, pid, comp)
        cc._ask(g, comp, w2, g.s["day"])
        planned = w2["scheduled"]
        self.assertIn("stays on", run(g, pid, "reschedule %s decline" % w2["id"]))
        self.assertEqual(w2["scheduled"], planned)
        self.assertEqual(w2["sat_adjust"], -cc.DECLINE_PENALTY)
        w3 = self._planned(g, pid, comp)
        cc._ask(g, comp, w3, g.s["day"])
        while g.s["day"] < w3["scheduled"]:
            run(g, pid, "end")
        self.assertEqual(w3["resched"]["status"], "ignored")
        self.assertEqual(w3["sat_adjust"], -cc.IGNORE_PENALTY)

    def test_requests_happen_sometimes(self):
        from cyc import commands_customer as cc
        g, pid, comp = self._game()
        w = self._planned(g, pid, comp)
        random.seed(1)
        asked = 0
        for _ in range(400):
            w.pop("resched", None)
            cc.reschedule_daily(g, comp, g.s["day"] if g.s["day"] % 7 < 5 else g.s["day"] + 2)
            asked += bool(w.get("resched"))
        self.assertTrue(0 < asked < 30, asked)

    def test_call_customer_about_unpaid_invoice(self):
        g, pid, comp = self._game()
        from cyc import company
        cu = next(k for k, v in comp["customers"].items() if not v.get("company"))
        inv = company.create_invoice(g, comp, cu, 1000, "Work")
        inv["ignores"] = 0
        inv["pay_day"] = g.s["day"] + 10000
        self.assertIn("not overdue", run(g, pid, "call %s" % inv["id"]))
        g.s["day"] = inv["due"] + 3
        random.seed(3)
        out = run(g, pid, "call %s" % inv["id"])
        self.assertIn("today", run(g, pid, "call %s" % inv["id"]))
        self.assertEqual(inv["reminders"], 1, "a call counts as a reminder")
        for _ in range(10):
            if inv["pay_day"] < 10000:
                break
            g.s["day"] += 1
            out = run(g, pid, "paycall %s" % cu)
        self.assertLess(inv["pay_day"], g.s["day"] + 20, out)
        for _ in range(25):
            if inv["status"] == "paid":
                break
            run(g, pid, "end")
        self.assertEqual(inv["status"], "paid")
        self.assertIn("already paid", run(g, pid, "call %s" % inv["id"]))

    def test_refuse_maintenance_while_unpaid(self):
        g, pid, comp = self._game()
        from cyc import company
        cu = next(v for v in comp["customers"].values() if not v.get("company"))
        mc = {"id": "MC1", "customer": cu["id"], "field": "electrical", "job": "maint_electrical", "fee": 40, "visits": 2,
              "status": "active", "start": g.s["day"], "end": None, "next_visit": g.s["day"] + 1, "visit_wo": None, "missed": 0,
              "created": g.s["day"], "rounds": 0}
        comp["contracts"]["MC1"] = mc
        self.assertIn("no overdue invoices", run(g, pid, "contract refuse MC1"))
        inv = company.create_invoice(g, comp, cu["id"], 500, "Work")
        inv["ignores"] = 99
        inv["pay_day"] = g.s["day"] + 10000
        g.s["day"] = inv["due"] + 1
        mc["next_visit"] = g.s["day"]
        seen = []
        orig = g.company_event
        g.company_event = lambda cp, text, minor=False: (seen.append(strip(text)), orig(cp, text, minor))
        run(g, pid, "end")
        g.company_event = orig
        wo = comp["workorders"][mc["visit_wo"]]
        self.assertTrue(any("refuse this visit" in t for t in seen), seen)
        out = run(g, pid, "contract refuse MC1")
        self.assertIn("on hold", out)
        self.assertEqual(wo["status"], "cancelled")
        self.assertIsNone(mc["visit_wo"])
        self.assertIn("ON HOLD", run(g, pid, "contracts"))
        for _ in range(70):
            run(g, pid, "end")
        self.assertIsNone(mc["visit_wo"], "no visits while the bill is open")
        self.assertEqual(mc["missed"], 0)
        self.assertEqual(mc["status"], "active")
        for i in comp["invoices"].values():          # they pay everything they owe
            if i["customer"] == cu["id"] and i["status"] == "sent":
                i["pay_day"] = g.s["day"]
                i["ignores"] = 0
        run(g, pid, "end")
        run(g, pid, "end")
        self.assertNotIn("hold", mc)
        self.assertIsNotNone(mc["visit_wo"], "the held visit is planned once they pay")

    def test_search_customer_number(self):
        g, pid, comp = self._game()
        ids = sorted(comp["customers"], key=lambda k: int(k[2:]))
        one = comp["customers"][ids[0]]
        out = run(g, pid, "customers %s" % ids[0][2:])
        self.assertIn(one["name"][:24], out)
        self.assertEqual(sum(1 for cid in ids if cid + " " in out + " " or cid + "\n" in out), 1, out)
        self.assertIn(one["name"][:24], run(g, pid, "customers %s" % ids[0].lower()))
        self.assertIn("No customer matches", run(g, pid, "customers CU99999"))
        self.assertIn(one["name"][:24], run(g, pid, "customers %s" % one["city"]))


class CatalogueSuppliersAndCombinedOrders(unittest.TestCase):
    def _game(self, seed=31, field="electrical"):
        random.seed(seed)
        g = Game(mode="single")
        pid = g.add_player("P")
        g.connected = {pid}
        g.create_company_for(pid, "Combo BV", field, "Brightwater")
        return g, pid, g.active(pid)

    def test_every_field_has_many_jobs_and_products(self):
        from collections import Counter
        n = Counter(j["field"] for j in data.JOBS.values() if not j.get("maint"))
        for f in data.FIELDS:
            self.assertGreaterEqual(n[f], 7, f)
        g, pid, comp = self._game()
        cats = set(m["category"] for m in g.s["world"]["products"].values())
        self.assertEqual(cats, set(data.CATEGORIES))
        # an older save without the new products gets them on load
        w = g.s["world"]
        w["products"] = {k: m for k, m in w["products"].items() if m["category"] != "smart_lock"}
        g2 = Game(state=g.s)
        self.assertIn("smart_lock", set(m["category"] for m in g2.s["world"]["products"].values()))

    def test_job_size_varies_and_scales_labour(self):
        self.assertEqual(data.job_hours("smart_lighting", 10), data.JOBS["smart_lighting"]["hours"])
        self.assertGreater(data.job_hours("smart_lighting", 30), data.job_hours("smart_lighting", 10))
        self.assertGreater(data.job_materials("hvac_radiators", 8), data.job_materials("hvac_radiators", 3))
        from cyc import company as co
        sizes = set(co.random_qty("elec_led_retrofit") for _ in range(200))
        self.assertGreater(len(sizes), 5)
        lo, hi = data.JOBS["elec_led_retrofit"]["qty_range"]
        self.assertTrue(all(lo <= q <= hi for q in sizes))

    def test_suppliers_have_their_own_stock_and_lead_times(self):
        from cyc import supply
        g, pid, comp = self._game()
        m = next(x for x in g.s["world"]["products"].values() if x["category"] == "ev_charger" and x["status"] == "active")
        opts = {o["supplier"]: o for o in supply.options(g, m, 1)}
        self.assertEqual(opts["aquatherm"]["days"], None, "a plumbing specialist does not sell EV chargers")
        e = supply.entry(g, "voltline", m)
        e.update(carry=True, stock=5, refill=None)
        self.assertEqual(supply.quote(g, "voltline", m, 2)[0], data.SUPPLY["voltline"]["stock_days"])
        e["stock"] = 0
        days, how = supply.quote(g, "voltline", m, 2)
        self.assertGreater(days, data.SUPPLY["voltline"]["stock_days"])
        self.assertIn("out of stock", how)
        supply.take(g, "voltline", m, 0)
        self.assertIsNotNone(e["refill"], "an empty shelf gets refilled")
        # refilled after a while
        e["refill"] = g.s["day"]
        supply.daily(g, g.s["day"])
        self.assertEqual(e["stock"], e["target"])
        # an order takes from that stock and arrives quickly
        e["stock"] = e["target"] = 5
        out = run(g, pid, "buy product %s 2 supplier=voltline" % m["id"])
        self.assertIn("VoltLine", out)
        self.assertEqual(e["stock"], 3)
        po = list(comp["pos"].values())[-1]
        self.assertLessEqual(po["promised"] - g.s["day"], 3)
        # a supplier that does not carry it refuses and names the alternatives
        out = run(g, pid, "buy product %s 1 supplier=aquatherm" % m["id"])
        self.assertIn("cannot deliver", out)
        self.assertIn("supplier=", out)
        self.assertIn("Suppliers", run(g, pid, "supply %s" % m["id"]))

    def test_combined_order_one_quote_several_work_orders(self):
        from cyc import company as co
        g, pid, comp = self._game(field="electrical")
        cu = next(k for k, v in comp["customers"].items() if not v.get("company"))
        req = co.new_request(g, comp, cu, "elec_rewire", qty=2, extras=[{"job": "elec_smoke", "model": None, "qty": 8},
                                                                        {"job": "elec_fusebox", "model": None, "qty": 1}])
        self.assertEqual(len(co.request_items(req)), 3)
        mail = comp["inbox"][-1]
        self.assertIn("together in one quote", mail["body"])
        self.assertIn("+2", run(g, pid, "requests"))
        est = run(g, pid, "estimate %s" % req["id"])
        self.assertIn("COMBINED ORDER", est)
        self.assertIn("Linked smoke detectors", est)
        fair = co.request_fair(g, req)
        self.assertGreater(fair, world.fair_price(g, "elec_rewire", None, 2))
        out = run(g, pid, "quote %s %d" % (req["id"], round(fair * 0.8)))
        self.assertIn("Quote", out)
        q = next(x for x in comp["quotes"].values() if x["request"] == req["id"])
        self.assertEqual(len(q["models"]), 2)
        cl = comp["calcs"][q["calc"]]
        self.assertTrue(any("Linked smoke detectors" in l["desc"] for l in cl["lines"]))
        self.assertTrue(any(l["kind"] == "product" and l["qty"] == 8 for l in cl["lines"]))
        wo = co.accept_quote(g, comp, q)
        wos = [comp["workorders"][w] for w in wo["bundle"]]
        self.assertEqual([w["job"] for w in wos], ["elec_rewire", "elec_smoke", "elec_fusebox"])
        self.assertAlmostEqual(sum(w["price"] for w in wos), q["price"], places=2)
        self.assertEqual(wos[1]["qty"], 8)
        self.assertEqual(wos[0]["hours_total"], data.job_hours("elec_rewire", 2))
        self.assertTrue(all(w["model"] for w in wos[1:]))

    def test_requests_are_diverse(self):
        g, pid, comp = self._game(seed=4, field="electrical")
        comp["fields"] = list(data.FIELDS)
        for _ in range(120):
            run(g, pid, "end")
        reqs = list(comp["requests"].values())
        self.assertGreater(len(set(r["job"] for r in reqs)), 15)
        self.assertTrue(any(r.get("extras") for r in reqs), "some requests combine several jobs")
        self.assertTrue(any(r.get("wish") for r in reqs), "some customers have wishes")
        self.assertGreater(len(set((r["job"], r["qty"]) for r in reqs)), len(set(r["job"] for r in reqs)))


class SupplierRenegotiation(unittest.TestCase):
    def test_renegotiate_discount(self):
        random.seed(17)
        g = Game(mode="single")
        pid = g.add_player("R")
        g.connected = {pid}
        g.create_company_for(pid, "Reneg BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import contracts
        sc = contracts.request_contract(g, comp, "techwholesale", 3)
        contracts._answer_supplier(g, comp, sc)
        self.assertEqual(sc["status"], "active")
        old_min = sc["min_spend"]
        # buy a lot, then ask for more: agreed straight away
        comp["purchase_log"].append([g.s["day"], "techwholesale", 40000])
        out = run(g, pid, "supplier renegotiate %s 8" % sc["id"])
        self.assertIn("They answer by", out)
        self.assertIn("wait for their answer", run(g, pid, "supplier renegotiate %s 9" % sc["id"]))
        self.assertEqual(sc["discount"], 3, "the old discount stays until they answer")
        while sc.get("reneg"):
            run(g, pid, "end")
        self.assertEqual(sc["discount"], 8)
        self.assertGreater(sc["min_spend"], old_min)
        # too much: a counter proposal you can accept
        allowed, _ = contracts.allowed_discount(g, comp, "techwholesale")
        run(g, pid, "supplier renegotiate techwholesale %s" % min(30, allowed * 1.4 + 1))
        while sc["reneg"]["status"] == "requested":
            run(g, pid, "end")
        if sc.get("reneg"):
            self.assertEqual(sc["reneg"]["status"], "countered")
            counter = sc["reneg"]["counter"]
            self.assertIn("now gives", run(g, pid, "supplier accept %s" % sc["id"]))
            self.assertEqual(sc["discount"], counter)
        # asking for less always works and lowers the minimum
        before = sc["min_spend"]
        run(g, pid, "supplier renegotiate %s 2" % sc["id"])
        while sc.get("reneg"):
            run(g, pid, "end")
        self.assertEqual(sc["discount"], 2)
        self.assertLess(sc["min_spend"], before)
        self.assertIn("only renegotiate an active", run(g, pid, "supplier end %s" % sc["id"]) and run(g, pid, "supplier renegotiate %s 5" % sc["id"]))


class PayOnDelivery(unittest.TestCase):
    def test_vehicle_and_tool_paid_when_delivered(self):
        random.seed(21)
        g = Game(mode="single")
        pid = g.add_player("P")
        g.connected = {pid}
        g.create_company_for(pid, "Pay BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import data
        vkey = next(iter(data.VEHICLES))
        tkey = next(iter(data.TOOLS))
        cash = comp["cash"]
        out = run(g, pid, "buy vehicle %s" % vkey)
        self.assertIn("when it is delivered", out)
        run(g, pid, "buy tool %s 2" % tkey)
        self.assertEqual(comp["cash"], cash, "nothing is paid at order time")
        pos = [p for p in comp["pos"].values() if p["kind"] in ("vehicle", "tool")]
        self.assertEqual(len(pos), 2)
        tool_po = next(p for p in pos if p["kind"] == "tool")
        veh_po = next(p for p in pos if p["kind"] == "vehicle")
        paid_lines = lambda: [l for l in comp["ledger"] if "paid on delivery" in l["text"]]
        while tool_po["status"] == "ordered" or veh_po["status"] == "ordered":
            before = len(paid_lines())
            run(g, pid, "end")
            for po in (tool_po, veh_po):
                if po["status"] == "delivered":
                    self.assertTrue(po["paid"])
            if veh_po["status"] == "ordered":
                self.assertNotEqual(comp["vehicles"][veh_po["vehicle"]]["status"], "active")
                self.assertFalse(veh_po["paid"])
        lines = paid_lines()
        self.assertEqual(len(lines), 2, "each order is paid exactly once")
        self.assertAlmostEqual(sum(-l["amount"] for l in lines), tool_po["pay_on_delivery"] + veh_po["pay_on_delivery"], places=2)
        run(g, pid, "end")
        self.assertEqual(len(paid_lines()), 2)


class RegulationNotice(unittest.TestCase):
    def test_big_regulation_announced_two_months_ahead(self):
        random.seed(5)
        g = Game(mode="single")
        pid = g.add_player("N")
        g.connected = {pid}
        g.create_company_for(pid, "Notice BV", "electrical", "Brightwater")
        comp = g.active(pid)
        from cyc import data, world
        from cyc.util import date_of
        regs = g.s["world"]["regs"]
        saved = {k: v["chance"] for k, v in data.REGULATIONS.items()}
        try:
            for k in data.REGULATIONS:
                data.REGULATIONS[k]["chance"] = 1.0 if k == "lez" else 0.0
            g.s["day"] = max(g.s["day"], 20)
            day0 = g.s["day"]
            world.world_day(g, day0)
            r = regs["lez"]
            self.assertFalse(r["active"], "not in force yet, only announced")
            d0, d1 = date_of(day0), date_of(r["starts"])
            self.assertEqual(r["starts"] - day0, 62, "two months notice, a month counts as 31 days")
            self.assertIn("lez", [x[0] for x in world.upcoming_regs(g)])
            self.assertTrue(any("New regulation" in m["subject"] for m in comp["inbox"]))
            self.assertTrue(any("ANNOUNCED" in n["text"] for n in g.s["world"]["news"]))
            self.assertIn("Announced", run(g, pid, "regs"))
            self.assertFalse(world.lez_active(g))
            for d in range(day0 + 1, r["starts"]):
                world.world_day(g, d)
                self.assertFalse(r["active"])
            self.assertTrue(any("Reminder" in m["subject"] for m in comp["inbox"]), "reminders 30 and 7 days before")
            start = r["starts"]
            world.world_day(g, start)
            self.assertTrue(r["active"])
            self.assertTrue(world.lez_active(g))
            self.assertEqual(world.upcoming_regs(g), [])
            # small changes such as subsidies still start straight away
            data.REGULATIONS["lez"]["chance"] = 0.0
            data.REGULATIONS["solar_subsidy"]["chance"] = 1.0
            world.world_day(g, start + 1)
            self.assertTrue(regs["solar_subsidy"]["active"])
        finally:
            for k, v in saved.items():
                data.REGULATIONS[k]["chance"] = v


class WorkshopStockTempsValuation(unittest.TestCase):
    def _game(self, seed):
        random.seed(seed)
        g = Game(mode="single")
        pid = g.add_player("W")
        g.connected = {pid}
        g.create_company_for(pid, "Shop BV", "electrical", "Brightwater")
        comp = g.active(pid)
        comp["cash"] = 500000
        return g, pid, comp

    def test_design_build_and_sell_own_system(self):
        from cyc import commands_workshop as ws
        g, pid, comp = self._game(31)
        self.assertIn("You need the license", run(g, pid, "design heatpump"))
        cat = ws.can_design(comp)[0]
        cash = comp["cash"]
        out = run(g, pid, "design %s premium Spark One" % cat)
        self.assertIn("Development of Spark One", out)
        d = next(iter(comp["workshop"]["designs"].values()))
        self.assertLess(comp["cash"], cash)
        self.assertIn("still being developed", run(g, pid, "build %s 5" % d["id"]))
        while d["status"] != "ready":
            run(g, pid, "end")
        run(g, pid, "build %s 20" % d["id"])
        self.assertEqual(d["stock"], 0)
        for _ in range(30):
            if d["stock"]:
                break
            run(g, pid, "end")
        self.assertEqual(d["stock"], 20)
        self.assertIn("Buyers are", run(g, pid, "retail %s %d" % (d["id"], round(d["market"] * 0.8))))
        invoices = len(comp["invoices"])
        for _ in range(40):
            run(g, pid, "end")
        self.assertGreater(d["sold"], 0, "other companies order your system")
        self.assertEqual(d["sold"] + d["stock"], 20)
        self.assertGreater(len(comp["invoices"]), invoices)
        self.assertIn("Workshop", run(g, pid, "workshop"))
        # too expensive: nobody is interested
        d["price"] = d["market"] * 3
        self.assertEqual(ws.demand_chance(g, comp, d)[0], 0)

    def test_sell_stock(self):
        g, pid, comp = self._game(32)
        m = next(x for x in g.s["world"]["products"].values() if x["status"] == "active")
        comp["inventory"][m["id"]] = 6
        offer = run(g, pid, "sellstock %s 4" % m["id"])
        self.assertIn("per unit", offer)
        self.assertEqual(comp["inventory"][m["id"]], 6, "only an offer")
        o = comp["stock_offers"][m["id"]]
        cash = comp["cash"]
        run(g, pid, "sellstock %s 4 accept" % m["id"])
        self.assertEqual(comp["inventory"][m["id"]], 2)
        self.assertGreater(comp["cash"], cash + o["unit"] * 4 - 0.01)
        # end-of-life stock sells for less than active stock
        m["status"] = "discontinued"
        comp["stock_offers"] = {}
        o2 = __import__("cyc.commands_stock", fromlist=["x"]).stock_offer(g, comp, m["id"])
        self.assertLess(o2["unit"], o["unit"])
        self.assertIn("You can sell 1 to 2", run(g, pid, "sellstock %s 5" % m["id"]))

    def test_companies_looking_for_discontinued_items(self):
        from cyc import commands_stock as cs
        g, pid, comp = self._game(35)
        m = next(x for x in g.s["world"]["products"].values() if x["status"] == "active")
        comp["inventory"][m["id"]] = 5
        m["status"] = "discontinued"
        saved = cs.WANTED_CHANCE
        cs.WANTED_CHANCE = 1.0
        try:
            for _ in range(3):
                run(g, pid, "end")
        finally:
            cs.WANTED_CHANCE = saved
        reqs = [w for w in comp["wanted"].values() if w["status"] == "open"]
        self.assertEqual(len(reqs), 1, "one open request per product at a time")
        w = reqs[0]
        self.assertIn(w["id"], run(g, pid, "wanted"))
        self.assertIn("is looking for", run(g, pid, "sellstock %s" % m["id"]))
        self.assertTrue(any("Looking for" in x["subject"] for x in comp["inbox"]))
        # they pay much more than a stock buyer for a discontinued product
        self.assertGreater(w["unit"], cs.stock_offer(g, comp, m["id"])["unit"])
        invoices = len(comp["invoices"])
        qty = w["qty"]
        out = run(g, pid, "sellwanted %s" % w["id"])
        self.assertIn("Sold %d x" % qty, out)
        self.assertEqual(comp["inventory"][m["id"]], 5 - qty)
        self.assertEqual(len(comp["invoices"]), invoices + 1)
        self.assertEqual(w["status"], "sold")
        self.assertIn("is sold", run(g, pid, "sellwanted %s" % w["id"]))
        # active products do not get such requests
        m2 = next(x for x in g.s["world"]["products"].values() if x["status"] == "active")
        comp["inventory"][m2["id"]] = 3
        cs.WANTED_CHANCE = 1.0
        try:
            run(g, pid, "end")
        finally:
            cs.WANTED_CHANCE = saved
        self.assertFalse(any(x["product"] == m2["id"] for x in comp["wanted"].values()))

    def test_temp_from_agency(self):
        from cyc import commands_temp as ct
        g, pid, comp = self._game(33)
        out = run(g, pid, "temps")
        self.assertIn(ct.AGENCY, out)
        tid = next(iter(comp["temp_pool"]))
        rate = comp["temp_pool"][tid]["rate"]
        wages_before = co.monthly_costs(g, comp)["wages"]
        self.assertIn("works for you from", run(g, pid, "hiretemp %s 5" % tid))
        e = comp["employees"][tid]
        self.assertEqual(e["status"], "pending")
        self.assertEqual(co.monthly_costs(g, comp)["wages"], wages_before, "temps get no wage")
        self.assertIn("agency trains", run(g, pid, "train %s skill" % tid))
        for _ in range(12):
            if tid not in comp["employees"]:
                break
            run(g, pid, "end")
        self.assertNotIn(tid, comp["employees"], "the temp leaves by themselves")
        bills = [b for b in comp["bills"].values() if b["supplier"] == ct.AGENCY]
        self.assertTrue(bills)
        total_net = sum(b["amount"] for b in bills) / 1.21
        self.assertAlmostEqual(total_net, 5 * 8 * rate, delta=1)

    def test_valuation_of_business_for_sale(self):
        from cyc import commands_valuation as cv, world
        g, pid, comp = self._game(34)
        if not g.s["world"]["market"]:
            world._new_market_business(g)
        biz = next(iter(g.s["world"]["market"].values()))
        cv.hidden(g, biz)["debts"] = 12000
        cash = comp["cash"]
        out = run(g, pid, "valuation %s" % biz["id"])
        self.assertIn("will value", out)
        self.assertLess(comp["cash"], cash)
        v = next(iter(comp["valuations"].values()))
        while v["status"] == "pending":
            run(g, pid, "end")
        self.assertEqual(v["status"], "ready")
        rep = run(g, pid, "valuation %s" % v["id"])
        self.assertIn("Fair value", rep)
        self.assertIn("unpaid bills", rep)
        self.assertLessEqual(v["report"]["low"], v["report"]["fair"])
        self.assertTrue(any("Valuation report" in m["subject"] for m in comp["inbox"]))
        # buying it brings the hidden debts along
        new = co.company_from_market(g, pid, biz)
        self.assertTrue(any(b["amount"] == 12000 for b in new["bills"].values()))


class OneMonthDateTolerance(unittest.TestCase):
    def test_customers_accept_a_month_later_and_complain_after(self):
        from cyc.util import add_months, days_too_late
        random.seed(41)
        g = Game(mode="single")
        pid = g.add_player("M")
        g.connected = {pid}
        g.create_company_for(pid, "Month BV", "electrical", "Brightwater")
        comp = g.active(pid)
        req = next(r for r in comp["requests"].values() if r["status"] == "open")
        limit = add_months(req["desired"], 1)
        self.assertEqual(limit - req["desired"], 31, "a month counts as 31 days")
        self.assertEqual(days_too_late(limit, req["desired"]), 0)
        self.assertEqual(days_too_late(limit + 3, req["desired"]), 3)
        price = round(co.request_fair(g, req))
        q = {"id": "QX", "request": req["id"], "price": price, "start": req["desired"], "model": req["model"]}
        base = co.quote_ratio(g, comp, q)
        q["start"] = limit
        self.assertAlmostEqual(co.quote_ratio(g, comp, q), base, places=6, msg="up to a month later is fine")
        q["start"] = limit + 10
        self.assertGreater(co.quote_ratio(g, comp, q), base + 0.1, msg="more than a month later counts against the quote")
        # a work order planned more than a month after the wanted date: the customer complains
        q.update({"start": req["desired"], "status": "pending", "rounds": 0})
        comp["quotes"]["QX"] = q
        wo = co.accept_quote(g, comp, q)
        self.assertEqual(wo["desired"], req["desired"])
        from cyc.util import is_workday
        d = limit + 5
        while not is_workday(d):
            d += 1
        inbox = len(comp["inbox"])
        out = run(g, pid, "schedule %s %s" % (wo["id"], __import__("cyc.util", fromlist=["x"]).date_of(d).isoformat()))
        if "Cannot plan" not in out:
            self.assertIn("more than a month", out)
            self.assertTrue(any("Complaint" in m["subject"] for m in comp["inbox"][inbox:]))
            self.assertEqual(wo["sat_adjust"], -5)
            run(g, pid, "schedule %s %s" % (wo["id"], __import__("cyc.util", fromlist=["x"]).date_of(d).isoformat()))
            self.assertEqual(sum(1 for m in comp["inbox"] if "Complaint" in m["subject"]), 1, "one complaint per date")
        d2 = req["desired"] + 7
        while not is_workday(d2):
            d2 += 1
        out2 = run(g, pid, "schedule %s %s" % (wo["id"], __import__("cyc.util", fromlist=["x"]).date_of(d2).isoformat()))
        if "Cannot plan" not in out2:
            self.assertIn("within a month", out2)


class PlanningAgainstAgreedDate(unittest.TestCase):
    def test_promised_1_november_planned_15_november_is_fine(self):
        import datetime
        from cyc.util import parse_day, fmt_day, START_DATE
        random.seed(51)
        g = Game(mode="single")
        pid = g.add_player("P")
        g.connected = {pid}
        g.create_company_for(pid, "Date BV", "electrical", "Brightwater")
        comp = g.active(pid)
        day = lambda y, m, d: (datetime.date(y, m, d) - START_DATE).days
        g.s["day"] = day(2027, 9, 20)
        req = next(iter(comp["requests"].values()))
        req["desired"] = day(2027, 10, 4)           # what they first asked for
        q = {"id": "QD", "request": req["id"], "price": 1500, "start": day(2027, 11, 1), "model": req["model"], "status": "pending", "rounds": 0}
        comp["quotes"]["QD"] = q
        wo = co.accept_quote(g, comp, q)            # they accepted a start on 1 November
        self.assertEqual(wo["promised"], day(2027, 11, 1))
        self.assertEqual(fmt_day(wo["promised"]), "Mon 01-11-2027", "European date")
        self.assertEqual(parse_day("15-11-2027", g.s["day"]), day(2027, 11, 15))
        self.assertEqual(parse_day("15/11/2027", g.s["day"]), day(2027, 11, 15))
        self.assertEqual(parse_day("2027-11-15", g.s["day"]), day(2027, 11, 15))
        inbox = len(comp["inbox"])
        out = run(g, pid, "schedule %s 15-11-2027" % wo["id"])
        self.assertIn("Mon 15-11-2027", out)
        self.assertNotIn("more than a month", out)
        self.assertIn("14 day(s) after the agreed start", out)
        self.assertFalse(any("Complaint" in m["subject"] for m in comp["inbox"][inbox:]))
        out = run(g, pid, "schedule %s 02-12-2027" % wo["id"])     # 31 days later: still fine
        self.assertNotIn("more than a month", out)
        out = run(g, pid, "schedule %s 03-12-2027" % wo["id"])     # 32 days: one day too late
        self.assertIn("1 day(s) more than a month", out)
        from cyc.uistate import snapshot
        snap = snapshot(g, pid)["company"]["workorders"][wo["id"]]
        self.assertEqual(snap["_late"], 1, "marked in the work order list")
        run(g, pid, "schedule %s 02-12-2027" % wo["id"])
        self.assertEqual(snapshot(g, pid)["company"]["workorders"][wo["id"]]["_late"], 0)
        run(g, pid, "schedule %s 03-12-2027" % wo["id"])
        self.assertIn("+1d past 31 days", run(g, pid, "wo"))
        self.assertTrue(any("Complaint" in m["subject"] for m in comp["inbox"][inbox:]))


class RevokeInvalidComplaints(unittest.TestCase):
    def test_old_complaints_are_withdrawn_on_load_and_when_moved_back(self):
        import copy, datetime
        from cyc.util import START_DATE
        random.seed(52)
        g = Game(mode="single")
        pid = g.add_player("P")
        g.connected = {pid}
        g.create_company_for(pid, "Revoke BV", "electrical", "Brightwater")
        comp = g.active(pid)
        day = lambda y, m, d: (datetime.date(y, m, d) - START_DATE).days
        g.s["day"] = day(2027, 9, 20)
        req = next(iter(comp["requests"].values()))
        req["desired"] = day(2027, 10, 4)
        q = {"id": "QR", "request": req["id"], "price": 1500, "start": day(2027, 11, 1), "model": req["model"], "status": "pending", "rounds": 0}
        comp["quotes"]["QR"] = q
        wo = co.accept_quote(g, comp, q)
        # what the old check did: planned 15 November, complaint against 4 October
        wo["scheduled"], wo["hour"] = day(2027, 11, 15), 0
        wo["date_complained"] = wo["scheduled"]
        wo["sat_adjust"] = wo.get("sat_adjust", 0) - 5
        co.mail(g, comp, "Customer", co.COMPLAINT_SUBJECT + wo["id"], "...", ref=wo["id"])
        comp.pop("complaints_reviewed", None)
        g2 = Game(copy.deepcopy(g.s))
        w2 = g2.s["companies"][comp["id"]]["workorders"][wo["id"]]
        c2 = g2.s["companies"][comp["id"]]
        self.assertNotIn("date_complained", w2)
        self.assertEqual(w2["sat_adjust"], 0)
        self.assertTrue(any(m["subject"] == "[Withdrawn] " + co.COMPLAINT_SUBJECT + wo["id"] for m in c2["inbox"]))
        self.assertTrue(any(m["subject"] == "Date complaints withdrawn" for m in c2["inbox"]))
        Game(g2.s)       # only once per save
        self.assertEqual(sum(m["subject"] == "Date complaints withdrawn" for m in c2["inbox"]), 1)
        # a real complaint (33 days late) is taken back when the job is moved back within the month
        run(g2, pid, "schedule %s 03-12-2027" % wo["id"])
        self.assertEqual(w2["sat_adjust"], -5)
        run(g2, pid, "schedule %s 26-11-2027" % wo["id"])
        self.assertEqual(w2["sat_adjust"], 0)
        self.assertTrue(any(m["subject"].startswith("Complaint withdrawn") for m in c2["inbox"]))


class DiscontinuedSupplierStock(unittest.TestCase):
    def test_buy_discontinued_while_a_supplier_has_stock(self):
        from cyc import supply
        random.seed(53)
        g = Game(mode="single")
        pid = g.add_player("P")
        g.connected = {pid}
        g.create_company_for(pid, "Last Stock BV", "electrical", "Brightwater")
        comp = g.active(pid)
        m = next(x for x in g.s["world"]["products"].values() if x["status"] == "active")
        m["status"], m["discontinue_day"] = "discontinued", g.s["day"] - 10
        sups = supply.product_suppliers()
        for sup in sups:
            e = supply.entry(g, sup, m)
            e["carry"], e["stock"] = False, 0
        e = supply.entry(g, sups[0], m)
        e["carry"], e["stock"] = True, 5
        self.assertEqual(supply.left(g, m), 5)
        out = run(g, pid, "buy product %s 3" % m["id"])
        self.assertIn("Ordered", out)
        self.assertEqual(e["stock"], 2)
        out = run(g, pid, "stock order %s 2" % m["id"])
        self.assertIn("Ordered", out)
        self.assertEqual(supply.left(g, m), 0)
        out = run(g, pid, "buy product %s 1" % m["id"])
        self.assertIn("no supplier has it in stock", out)
        self.assertIn(m["id"], json.dumps(__import__("cyc.uistate", fromlist=["x"]).snapshot(g, pid)["world"]["products"]))    # still listed (recently discontinued)
        # a discontinued product is not refilled
        for _ in range(5):
            run(g, pid, "end")
        self.assertEqual(supply.left(g, m), 0)


class RfqCleanup(unittest.TestCase):
    def test_expired_and_fulfilled_rfqs_are_removed(self):
        from cyc import b2b, company as co
        random.seed(5)
        g = Game(mode="single"); pid = g.add_player("Rae"); g.connected = {pid}
        comp = g.create_company_for(pid, "Rfq BV", "electrical", "Brightwater")
        req = next(iter(comp["requests"].values()))
        ws = [co.create_workorder(g, comp, req["customer"], req["job"], req.get("model"), req.get("qty", 1), 1500, g.s["day"] + 20)
              for _ in range(3)]
        sub = next(k for k, x in b2b.contractors(g).items() if "electrical" in x["fields"])
        day = g.s["day"]
        rf = [b2b.create_rfq(g, comp, w, sub)[0] for w in ws]
        rf[0].update({"status": "quoted", "price": 900, "start": day + 5, "valid_until": day - 1})   # past its date
        rf[1].update({"status": "accepted"}); ws[1]["status"] = "completed"                      # fulfilled
        rf[2].update({"status": "quoted", "price": 900, "start": day + 5, "valid_until": day + 5})   # still valid
        gone = b2b.clean_rfqs(g, comp)
        self.assertNotIn(rf[0]["id"], comp["rfqs"])
        self.assertNotIn(rf[1]["id"], comp["rfqs"])
        self.assertIn(rf[2]["id"], comp["rfqs"], "a valid quote stays")
        self.assertEqual(len(gone), 2)
        # running subcontracted work keeps its RFQ until it is done; declined ones go
        rf[2]["status"] = "accepted"; ws[2]["status"] = "subcontracted"
        b2b.clean_rfqs(g, comp)
        self.assertIn(rf[2]["id"], comp["rfqs"])
        r4 = b2b.create_rfq(g, comp, ws[0], sub)[0]
        run(g, pid, "end")
        self.assertIn(rf[2]["id"], comp["rfqs"])
        r4["status"] = "declined"
        run(g, pid, "end")
        self.assertNotIn(r4["id"], comp["rfqs"], "cleaned every day")


class Overruns(unittest.TestCase):
    def _setup(self):
        from cyc.util import add_workdays
        random.seed(61)
        g = Game(mode="single")
        pid = g.add_player("O")
        g.connected = {pid}
        g.create_company_for(pid, "Overrun BV", "electrical", "Brightwater")
        comp = g.active(pid)
        tech, appr = list(comp["employees"])
        veh = next(iter(comp["vehicles"]))
        cu = next(iter(comp["customers"]))
        d1 = add_workdays(g.s["day"], 1)
        d2 = add_workdays(d1, 1)
        wos = []
        for d in (d1, d2):
            w = co.create_workorder(g, comp, cu, "elec_fusebox", None, 1, 900, d)
            w.update({"crew": [tech, appr], "vehicle": veh, "materials_ready": True, "informed": True, "briefed": True})
            wos.append(w)
        return g, pid, comp, wos, d1, d2

    def test_overrun_moves_the_next_job_to_the_first_free_time(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        self.assertFalse([1 for w, hit, _ in sch.overlaps(g, comp) if hit])
        # the first job turns out to be much bigger than planned and runs over into the next day
        g.s["day"] = d1
        w1["status"], w1["started"], w1["hours_total"] = "in_progress", d1, w1["hours_done"] + 40
        outbox = len(comp["outbox"])
        co.resolve_overruns(g, comp)
        self.assertEqual(w1["status"], "in_progress", "the job that runs over keeps going")
        self.assertEqual(w2["status"], "scheduled", "the next job is moved, not dropped")
        self.assertGreaterEqual(w2["scheduled"], sch.end_day(g, comp, w1), "after the job that ran over")
        self.assertTrue(any(m["subject"].startswith("New appointment for %s" % w2["id"]) for m in comp["outbox"][outbox:]))
        self.assertFalse([1 for w, hit, _ in sch.overlaps(g, comp) if hit])

    def test_started_job_is_pushed_back_not_taken_off(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        g.s["day"] = d1
        for w in (w1, w2):
            w.update({"status": "in_progress", "scheduled": d1, "started": d1, "start_hour": 0})
        w2["started"] = d1 + 0        # same start: the lower number keeps its place
        co.resolve_overruns(g, comp)
        self.assertEqual(w2["status"], "in_progress")
        self.assertTrue(w2.get("resume"))
        self.assertFalse([1 for w, hit, _ in sch.overlaps(g, comp) if hit])

    def test_no_overlaps_after_real_days(self):
        """The case from the planning board: a job that is behind is replanned from 08:00 on the new day
        and must not sit on top of a job planned later that morning."""
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        w1["hours_total"] = 16                              # exactly one day with two people
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])
        comp["employees"][w1["crew"][0]]["slacking"] = 5    # the technician slacks: the job falls behind
        while g.s["day"] < d2 + 3:
            run(g, pid, "end")
            self.assertFalse([(w["id"], h["id"]) for w, h, _ in sch.overlaps(g, comp) if h], "no overlaps on %d" % g.s["day"])
        self.assertTrue(w2["status"] == "planning" or w2["scheduled"] is None or w2.get("bumped") or w2["status"] != "scheduled")

    def test_overtime_keeps_a_job_in_its_slot(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        w1["hours_total"] = 15                              # one day with two people
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        run(g, pid, "notify %s" % w1["id"])
        run(g, pid, "brief %s" % w1["id"])
        tech = comp["employees"][w1["crew"][0]]
        tech["slacking"] = 5                                # loses 4 work hours; 2 h overtime makes up for it
        cash = comp["cash"]
        while g.s["day"] <= d1:
            run(g, pid, "end")
        self.assertIn(w1["status"], ("completed", "invoiced", "paid"), "finished in its own slot")
        self.assertEqual(w2["status"], "scheduled", "the next job keeps its slot")
        self.assertEqual(w2["scheduled"], d2)
        ot = [x for x in comp["ledger"] if x["text"].startswith("Overtime %s" % w1["id"])]
        self.assertTrue(ot, "overtime is paid")
        hourly = sum(co.hourly_wage(g, comp["employees"][e]) for e in w1["crew"])
        self.assertAlmostEqual(-ot[0]["amount"], round(2 * hourly * 1.25, 2), places=1)
        self.assertLessEqual(tech["overtime"], 2, "at most 2 hours a day")

    def test_jobs_missed_more_than_once_get_priority(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d2)))
        run(g, pid, "schedule %s %s 13:00" % (w2["id"], fmt(d2)))
        w2["missed"] = [{"day": 0, "hour": 0, "why": "x"}, {"day": 0, "hour": 0, "why": "y"}]
        w2["replanned"] = 1
        w1["hours_total"] = w1["hours_done"] + 16           # w1 grows into w2's time
        co.resolve_overruns(g, comp)
        self.assertEqual(w2["scheduled"], d2, "the job that was missed twice keeps its slot")
        self.assertEqual(w2.get("start_hour"), 5)
        self.assertNotEqual((w1["scheduled"], w1.get("start_hour")), (d2, 0), "the other job moves")
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])

    def test_work_stays_in_its_planned_time_and_nothing_moves(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        tech, appr = w1["crew"]
        comp["employees"][appr]["role"] = "technician"
        for w in (w1, w2):
            w["hours_total"] = 8.0                          # 8 h of work: 4 h with 2 people
            w["promised"] = d1
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 12:00" % (w2["id"], fmt(d1)))
        for w in (w1, w2):
            w["informed"] = w["briefed"] = True
        for e in comp["employees"].values():
            e["slacking"] = 0
        self.assertEqual([x[1:] for x in sch.slots(g, comp, w1)], [(0, 4)])
        # one of the two is on a course that day: the first job does less, but stops at 12:00
        comp["employees"][appr]["training"] = {"start": d1, "end": d1, "course": next(iter(data.COURSES))}
        while g.s["day"] < d1:
            run(g, pid, "end")
        out = strip(g.execute(pid, "end"))
        self.assertNotIn("busy", out)
        self.assertGreater(w2["hours_done"], 0, "the second job still got its planned time")
        self.assertNotIn("moved from", out)
        self.assertEqual(w2["scheduled"], d1, "nothing was moved")
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])

    def test_one_move_does_not_push_the_rest(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        w3 = co.create_workorder(g, comp, w1["customer"], "elec_fusebox", None, 1, 900, d2)
        w3.update({"crew": list(w1["crew"]), "vehicle": w1["vehicle"], "materials_ready": True, "informed": True, "briefed": True})
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        from cyc.util import add_workdays
        run(g, pid, "schedule %s %s 08:00" % (w3["id"], fmt(add_workdays(d2, 3))))
        planned = {w["id"]: (w["scheduled"], w["start_hour"]) for w in (w2, w3)}
        # w1 runs over into w2's time: only w2 moves, into a free gap; w3 keeps its time
        g.s["day"] = d1
        w1["status"], w1["started"], w1["hours_total"] = "in_progress", d1, w1["hours_done"] + 24
        w2["promised"] = d1 - 60                              # far past its deadline: it must still not push w3
        changes = co.resolve_overruns(g, comp)
        self.assertEqual((w3["scheduled"], w3["start_hour"]), planned[w3["id"]], "jobs that fit are never pushed")
        self.assertEqual(len([x for x in changes if "moved" in x]), 1, changes)
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])

    def test_rebalance_back_to_back(self):
        from cyc import scheduling as sch, provision
        from cyc.util import add_workdays
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        for w in (w1, w2):
            w["promised"] = d1
        far = add_workdays(d1, 6)
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 10:00" % (w2["id"], fmt(far)))
        end1 = sch.slots(g, comp, w1)[-1]
        out = run(g, pid, "rebalance")
        self.assertIn("Moved forward", out)
        self.assertEqual(sch.slots(g, comp, w2)[0][:2], (end1[0], end1[2]) if end1[2] < sch.HOURS else (add_workdays(end1[0], 1), 0),
                         "straight after the previous job")
        self.assertEqual(w1["scheduled"], d1, "the first job stays")
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])
        self.assertTrue(any(m["subject"] == "New appointment for %s" % w2["id"] for m in comp["outbox"]))
        # never before the date the customer asked for
        w2["promised"] = far
        run(g, pid, "schedule %s %s 10:00" % (w2["id"], fmt(add_workdays(far, 2))))
        provision.back_to_back(g, comp)
        self.assertGreaterEqual(w2["scheduled"], far)

    def test_vans_and_equipment_are_rented_for_the_planned_days(self):
        from cyc import scheduling as sch, provision, commands_rental as cr, world
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        # a job that needs a bigger van than you have: a van of the right type is rented for exactly its days
        big = next(j for j, x in data.JOBS.items() if x["cargo"] == 2 and x["field"] in comp["fields"] and not x["system"])
        w2["job"] = big
        w2["materials_ready"] = True
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        provision.equip_all(g, comp)
        v = comp["vehicles"][w2["vehicle"]]
        days = [d for d, _, _ in sch.slots(g, comp, w2)]
        self.assertGreaterEqual(data.VEHICLES[v["type"]]["cargo"], 2)
        self.assertEqual((v["rental_from"], v["rental_until"]), (min(days), max(days) + 1))
        self.assertEqual(v["for_wo"], w2["id"])
        # equipment the company does not own is rented for the job's days, unless it is delivered before
        _, tools = world.job_requirements(g, w2["job"])
        for t in tools:
            comp["tools"].pop(t, None)
        provision.equip_all(g, comp)
        for t in tools:
            r = [r for r in cr.state(comp).values() if r["tool"] == t and r.get("for_wo") == w2["id"]]
            self.assertTrue(r, "rented %s" % t)
            self.assertEqual((r[0]["start"], r[0]["end"]), (min(days), max(days)))
        n = len(cr.state(comp))
        provision.equip_all(g, comp)
        self.assertEqual(len(cr.state(comp)), n, "not rented twice")
        # a job without a van gets one of your own vans that is free then
        own = w1["vehicle"]
        w1["vehicle"] = None
        provision.equip_all(g, comp)
        self.assertEqual(w1["vehicle"], own)

    def test_only_a_rebalance_rents(self):
        from cyc import commands_rental as cr
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        big = next(j for j, x in data.JOBS.items() if x["cargo"] == 2 and x["field"] in comp["fields"] and not x["system"])
        w2["job"] = big
        vans, tools = len(comp["vehicles"]), len(cr.state(comp))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        run(g, pid, "end")
        self.assertEqual((len(comp["vehicles"]), len(cr.state(comp))), (vans, tools), "new work: nothing rented by itself")
        run(g, pid, "rebalance")
        self.assertGreater(len(comp["vehicles"]), vans, "the rebalance rents the van it needs")

    def test_combustion_van_in_a_zero_emission_zone_risks_a_fine(self):
        from cyc import world
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        g.s["world"]["regs"]["lez"].update({"active": True, "until": 10 ** 6})
        self.assertTrue(world.lez_active(g))
        cu = comp["customers"][w1["customer"]]
        cu["city"] = data.LEZ_CITIES[0]
        self.assertFalse(any("zero-emission" in b for b in co.wo_blockers(g, comp, w1, d1)[0]), "combustion vans may enter")
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        w1["informed"] = w1["briefed"] = True
        while g.s["day"] < d1:
            run(g, pid, "end")
        cash = comp["cash"]
        old = random.random
        random.random = lambda: 0.0
        try:
            out = strip(g.execute(pid, "end"))
        finally:
            random.random = old
        self.assertGreater(w1["hours_done"], 0, "the job was worked")
        fines = [l for l in comp["ledger"] if "Zero-emission zone fine" in l["text"]]
        self.assertEqual(len(fines), 1)
        self.assertEqual(fines[0]["amount"], -data.LEZ_FINE)

    def test_rental_moves_with_the_job(self):
        from cyc import scheduling as sch, commands_rental as cr
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        run(g, pid, "rent small_van %s %s for=%s" % (fmt(d2), fmt(d2), w2["id"]))
        vid = w2["vehicle"]
        tool = next(iter(data.TOOLS))
        run(g, pid, "rent tool %s %s %s for=%s" % (tool, fmt(d2), fmt(d2), w2["id"]))
        tr = next(r for r in cr.state(comp).values() if r.get("for_wo") == w2["id"])
        # the first job runs over: w2 is moved automatically, and its rentals go with it
        g.s["day"] = d1
        w1["status"], w1["started"], w1["hours_total"] = "in_progress", d1, w1["hours_done"] + 40
        w1["vehicle"] = next(v for v in comp["vehicles"] if v != vid)
        co.resolve_overruns(g, comp)
        days = [d for d, _, _ in sch.slots(g, comp, w2)]
        self.assertGreater(min(days), d2, "the job was moved later")
        self.assertEqual(w2["vehicle"], vid)
        v = comp["vehicles"][vid]
        self.assertEqual((v["rental_from"], v["rental_until"]), (min(days), max(days) + 1), "the van booking follows")
        self.assertEqual((tr["start"], tr["end"]), (min(days), max(days)), "the equipment booking follows")
        # a van that is already delivered: collected today and booked again for the new dates
        v["status"] = "active"
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(max(days) + 7)))
        self.assertEqual(v["rental_until"], g.s["day"] + 1)
        nv = comp["vehicles"][w2["vehicle"]]
        self.assertNotEqual(nv["id"], vid)
        self.assertEqual(nv["status"], "reserved")
        self.assertEqual(nv["rental_from"], w2["scheduled"])

    def test_back_to_plan_cancels_the_rentals(self):
        from cyc import commands_rental as cr
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w2["id"], fmt(d2)))
        out = run(g, pid, "rent small_van %s %s for=%s" % (fmt(d2), fmt(d2 + 1), w2["id"]))
        vid = w2["vehicle"]
        self.assertEqual(comp["vehicles"][vid]["status"], "reserved")
        run(g, pid, "rent tool %s %s %s for=%s" % (next(iter(data.TOOLS)), fmt(d2), fmt(d2), w2["id"]))
        out = run(g, pid, "unplan %s" % w2["id"])
        self.assertIn("back on 'To plan'", out)
        self.assertEqual(w2["status"], "planning")
        self.assertIsNone(w2["scheduled"])
        self.assertNotIn(vid, comp["vehicles"], "the van booking is cancelled")
        self.assertIsNone(w2["vehicle"])
        self.assertTrue(all(r["status"] == "cancelled" for r in cr.state(comp).values() if r.get("for_wo") == w2["id"]))
        self.assertTrue(any(m["subject"] == "Appointment %s" % w2["id"] for m in comp["outbox"]))
        # a rental that is already running is collected at the end of today
        run(g, pid, "schedule %s first" % w2["id"])
        run(g, pid, "rent small_van 3 for=%s" % w2["id"])
        v2 = w2["vehicle"]
        run(g, pid, "unplan %s" % w2["id"])
        self.assertEqual(comp["vehicles"][v2]["rental_until"], g.s["day"] + 1)
        # started work cannot go back
        w1.update({"status": "in_progress", "scheduled": g.s["day"], "started": g.s["day"]})
        self.assertIn("already started", run(g, pid, "unplan %s" % w1["id"]))

    def test_older_jobs_go_first_and_missed_jobs_come_back(self):
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        run(g, pid, "schedule %s %s 08:00" % (w1["id"], fmt(d1)))
        # w2 was taken off earlier (old version) and its deadline is long past
        w2.update({"status": "planning", "scheduled": None, "bumped": {"day": 0, "by": "WO1", "was": d1}})
        w2["promised"] = g.s["day"] - 40
        co.resolve_overruns(g, comp)
        self.assertEqual(w2["status"], "scheduled", "the missed job is planned again automatically")
        self.assertEqual(w2["scheduled"], g.s["day"], "and as early as possible: it goes before newer jobs")
        self.assertFalse([1 for w, h, _ in sch.overlaps(g, comp) if h])

    def test_existing_overlaps_are_rebalanced_once_on_loading(self):
        import copy
        from cyc import scheduling as sch
        g, pid, comp, (w1, w2), d1, d2 = self._setup()
        for w in (w1, w2):                     # stacked on top of each other (an old save)
            w.update({"status": "scheduled", "scheduled": d1, "start_hour": 0})
        self.assertTrue([1 for w, hit, _ in sch.overlaps(g, comp) if hit])
        comp.pop("rebalanced", None)
        g2 = Game(copy.deepcopy(g.s))
        c2 = g2.s["companies"][comp["id"]]
        self.assertFalse([1 for w, hit, _ in sch.overlaps(g2, c2) if hit], "the planning fits again")
        self.assertEqual(c2["workorders"][w1["id"]]["scheduled"], d1, "the first job keeps its place")
        self.assertGreaterEqual(c2["workorders"][w2["id"]]["scheduled"], d1)
        self.assertTrue(any(m["subject"] == "Planning rebalanced" for m in c2["inbox"]))
        self.assertTrue(any(m["subject"].startswith("New appointment") for m in c2["outbox"]))


class StaysRunning(unittest.TestCase):
    def test_menu_does_not_quit_and_closing_the_window_does(self):
        import tempfile, time as _t, threading
        from cyc import webui, storage
        tmp = tempfile.mkdtemp()
        old = {k: os.environ.get(k) for k in ("XDG_DATA_HOME", "APPDATA")}
        os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = tmp
        try:
            app = webui.make_app(storage.load_settings(), 0)
            self.assertGreaterEqual(webui.IDLE_LIMIT, 30 * 60, "a quiet menu or a hidden tab does not quit the game")
            app.BYE_GRACE = 0.3
            th = threading.Thread(target=app.watchdog, args=(webui.IDLE_LIMIT, 0.05), daemon=True)
            th.start()
            for _ in range(10):                      # heartbeats from the menu
                webui.route_api(app, "GET", "ping", {}, {})
                app.last_hit = _t.monotonic()
                _t.sleep(0.05)
            self.assertFalse(app.stopping.is_set())
            # a reload: goodbye, then the window is back quickly
            app.last_hit = _t.monotonic()
            webui.route_api(app, "POST", "bye", {}, {})
            _t.sleep(0.1)
            app.last_hit = _t.monotonic()
            _t.sleep(0.5)
            self.assertFalse(app.stopping.is_set(), "a reload does not quit")
            # the window is closed: goodbye and nothing after it
            webui.route_api(app, "POST", "bye", {}, {})
            th.join(3)
            self.assertTrue(app.stopping.is_set(), "closing the window quits")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class RollBack(unittest.TestCase):
    def test_previous_days_are_kept_and_rolled_back(self):
        import tempfile
        from cyc import storage
        tmp = tempfile.mkdtemp()
        old = {k: os.environ.get(k) for k in ("XDG_DATA_HOME", "APPDATA")}
        os.environ["XDG_DATA_HOME"] = os.environ["APPDATA"] = tmp
        storage._saved_day.clear()
        try:
            random.seed(71)
            g = Game(mode="single")
            pid = g.add_player("R")
            g.connected = {pid}
            g.create_company_for(pid, "Back BV", "electrical", "Brightwater")
            st = storage.load_settings()
            st["rollback_1195"] = []                  # the one-time rollback has already been done
            storage.save_settings(st)
            storage.save_game(g.s, "Back")
            self.assertRaises(ValueError, storage.rollback, "Back")
            d0 = g.s["day"]
            run(g, pid, "end")
            storage.save_game(g.s, "Back")
            storage.save_game(g.s, "Back")           # saving again on the same day keeps nothing extra
            d1 = g.s["day"]
            run(g, pid, "end")
            storage.save_game(g.s, "Back")
            self.assertEqual([d for d, _ in storage.backups("Back")], [d1, d0])
            self.assertEqual(storage.rollback("Back"), d1)
            self.assertEqual(storage.load_game("Back")["day"], d1)
            self.assertEqual(storage.rollback("Back"), d0)
            self.assertEqual(storage.load_game("Back")["day"], d0)
            self.assertEqual(storage.backups("Back"), [])
            for _ in range(10):                      # only the last 7 days are kept
                run(g, pid, "end")
                storage.save_game(g.s, "Back")
            self.assertEqual(len(storage.backups("Back")), storage.KEEP_DAYS)
            # games that existed when this version first ran go back one day, once
            st = storage.load_settings()
            st.pop("rollback_1195")
            storage.save_settings(st)
            expect = storage.backups("Back")[0][0]   # the end of the previous game day
            self.assertLess(expect, g.s["day"])
            self.assertEqual(storage.load_game("Back")["day"], expect)
            after = storage.load_game("Back")["day"]
            self.assertEqual(storage.load_game("Back")["day"], after, "only once")
            g2 = Game(mode="single")
            p2 = g2.add_player("N")
            g2.create_company_for(p2, "New BV", "electrical", "Brightwater")
            storage.save_game(g2.s, "New")
            run(g2, p2, "end")
            storage.save_game(g2.s, "New")
            self.assertEqual(storage.load_game("New")["day"], g2.s["day"], "new games are not rolled back")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            storage._saved_day.clear()


class GameWindow(unittest.TestCase):
    """The game window: a local web server that runs the same game commands."""

    def _start(self):
        from cyc import webui
        app = webui.make_app({"auto_update": False, "port": 47474}, 0)
        threading.Thread(target=app.httpd.serve_forever, daemon=True).start()
        self.addCleanup(app.shutdown)
        return app

    def _call(self, app, path, body=None, token=True):
        import urllib.request
        import urllib.error
        base = app.url.split("/?")[0]
        req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Token": app.token if token else "x"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if path.startswith("/api/") else raw)
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}") if path.startswith("/api/") else None

    def test_single_player_in_the_window(self):
        app = self._start()
        code, page = self._call(app, "/index.html")
        self.assertEqual(code, 200)
        self.assertIn(b"Control your Company", page)
        for f in ("/core.js", "/pages.js", "/maps.js", "/app.css", "/icon.svg"):
            self.assertEqual(self._call(app, f)[0], 200, f)
        # Windows may map .js to text/plain in the registry: the window would stay empty.
        import mimetypes
        import urllib.request
        old = mimetypes.guess_type
        mimetypes.guess_type = lambda *a, **k: ("text/plain", None)
        try:
            base = app.url.split("/?")[0]
            for f, want in (("/core.js", "text/javascript"), ("/app.css", "text/css"), ("/index.html", "text/html")):
                with urllib.request.urlopen(base + f, timeout=30) as r:
                    self.assertTrue(r.headers["Content-Type"].startswith(want), (f, r.headers["Content-Type"]))
        finally:
            mimetypes.guess_type = old
        self.assertEqual(self._call(app, "/../cyc/engine.py")[0], 404)
        self.assertEqual(self._call(app, "/api/home", token=False)[0], 403, "the key is required")
        code, home = self._call(app, "/api/home")
        self.assertEqual(code, 200)
        self.assertIsNone(home["session"])
        code, st = self._call(app, "/api/static")
        self.assertEqual(len(st["layouts"]), len(data.CITIES))
        code, r = self._call(app, "/api/new", {"name": "Win", "company": "Window BV", "field": "plumbing", "city": "Riverton"})
        self.assertEqual(code, 200, r)
        code, r = self._call(app, "/api/state")
        comp = r["state"]["company"]
        self.assertEqual(comp["name"], "Window BV")
        self.assertIn("_alerts", comp)
        req = next(iter(comp["requests"]))
        code, r = self._call(app, "/api/cmd", {"lines": ["calc new %s" % req]})
        self.assertIn("Calculation", strip(r["out"]))
        ca = next(iter(r["state"]["company"]["calcs"]))
        code, r = self._call(app, "/api/cmd", {"lines": ["calc rate %s 70" % ca, "calc send %s" % ca]})
        self.assertIn("sent", strip(r["out"]))
        for _ in range(5):
            code, r = self._call(app, "/api/cmd", {"lines": ["end"]})
        self.assertTrue(r["notes"], "day reports arrive as notes")
        self.assertGreater(r["state"]["day"], 0)
        code, n = self._call(app, "/api/notes?since=0")
        self.assertTrue(n["notes"])
        code, r = self._call(app, "/api/cmd", {"lines": ["nonsense"]})
        self.assertIn("Unknown command", strip(r["out"]))
        self.assertEqual(self._call(app, "/api/save", {})[0], 200)
        self.assertEqual(self._call(app, "/api/leave", {})[0], 200)
        code, home = self._call(app, "/api/home")
        self.assertIn("Window_BV", [x["name"] for x in home["saves"]])
        code, r = self._call(app, "/api/load", {"save": "Window_BV"})
        self.assertEqual(code, 200, r)
        self.assertGreater(self._call(app, "/api/state")[1]["state"]["day"], 0)

    def test_host_and_join_in_the_window(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        host, guest = self._start(), self._start()
        code, r = self._call(host, "/api/host", {"name": "Hosty", "game": "wintest", "port": port})
        self.assertEqual(code, 200, r)
        code, r = self._call(host, "/api/state")
        self.assertIsNone(r["state"]["company"])
        self.assertTrue(r["session"]["host"])
        code, r = self._call(host, "/api/cmd", {"lines": ["newcompany Host Co | electrical | Brightwater"]})
        self.assertEqual(r["state"]["company"]["name"], "Host Co")
        code, r = self._call(guest, "/api/join", {"name": "Guesty", "host": "127.0.0.1", "port": port})
        self.assertEqual(code, 200, r)
        code, r = self._call(guest, "/api/cmd", {"lines": ["newcompany Guest Co | plumbing | Ashford"]})
        self.assertEqual(r["state"]["company"]["name"], "Guest Co")
        self.assertEqual(len(r["state"]["players"]), 2)
        self.assertNotIn("Host Co", json.dumps(r["state"]["company"]), "company data stays private")
        day = r["state"]["day"]
        self._call(host, "/api/cmd", {"lines": ["end"]})
        code, r = self._call(guest, "/api/cmd", {"lines": ["end"]})
        time.sleep(0.3)
        code, r = self._call(guest, "/api/state")
        self.assertGreater(r["state"]["day"], day, "the day advances when both are ready")
        code, r = self._call(guest, "/api/cmd", {"lines": ["say hello from the window"]})
        time.sleep(0.3)
        code, n = self._call(host, "/api/notes?since=0")
        self.assertTrue(any("hello from the window" in x["text"] for x in n["notes"]))
        self._call(guest, "/api/leave", {})
        self._call(host, "/api/leave", {})


if __name__ == "__main__":
    unittest.main(verbosity=2)


class AndroidBridge(unittest.TestCase):
    """cyc.mobile is what the Android app (Pyodide) calls instead of the web server."""

    def test_single_player_through_bridge(self):
        from cyc import mobile
        self.assertEqual(mobile.init(), VERSION)
        call = lambda m, r, b=None, q=None: json.loads(mobile.handle(m, r, json.dumps(b) if b is not None else "", json.dumps(q or {})))
        home = call("GET", "home")
        self.assertEqual(home["code"], 200)
        self.assertEqual(home["data"]["platform"], "android")
        for route in ("join", "host", "discover"):
            r = call("POST" if route != "discover" else "GET", route, {"name": "x"})
            self.assertEqual(r["code"], 400)
            self.assertIn("Multiplayer", r["data"]["error"])
        self.assertEqual(call("POST", "new", {"name": "Sam", "company": "Bridge Test BV", "field": "electrical", "city": data.DEFAULT_CITY})["code"], 200)
        day = call("GET", "state")["data"]["state"]["day"]
        self.assertEqual(call("POST", "cmd", {"line": "end"})["code"], 200)
        self.assertEqual(call("GET", "state")["data"]["state"]["day"], day + 1)
        self.assertTrue(mobile.save_now())
        self.assertTrue(any(s["name"].startswith("Bridge_Test") for s in call("GET", "home")["data"]["saves"]))


class FakeAndroidNet:
    """Stand-in for the networking in the Android app (MainActivity.Net, Java),
    with the same calls and answers, so the phone side can be tested here."""
    CLOSED = "\x00"

    def __init__(self):
        import queue
        self.queue_mod = queue
        self.inbox = queue.Queue()
        self.conn = None
        self.events = queue.Queue()
        self.peers = {}
        self.server = None
        self.info = "{}"
        self.next_id = 0

    def localIp(self):
        return "127.0.0.1"

    # --- client
    def netConnect(self, host, port, hello):
        self.netClose()
        self.inbox = self.queue_mod.Queue()
        try:
            conn = socket.create_connection((host, int(port)), timeout=10)
            conn.sendall((hello + "\n").encode())
            f = conn.makefile("r", encoding="utf-8", newline="\n")
            first = f.readline()
            if not first:
                raise OSError("The host closed the connection.")
            conn.settimeout(None)
        except OSError as e:
            return json.dumps({"ok": False, "error": "Could not reach %s:%s (%s)" % (host, port, e)})
        self.conn = conn
        inbox = self.inbox

        def reader():
            try:
                for line in f:
                    inbox.put(line.rstrip("\n"))
            except OSError:
                pass
            inbox.put(self.CLOSED)
        threading.Thread(target=reader, daemon=True).start()
        return json.dumps({"ok": True, "first": first.strip()})

    def netSend(self, line):
        try:
            self.conn.sendall((line + "\n").encode())
            return ""
        except (OSError, AttributeError) as e:
            return str(e) or "closed"

    def netRecv(self, ms):
        try:
            return self.inbox.get(timeout=ms / 1000.0) if ms > 0 else self.inbox.get_nowait()
        except self.queue_mod.Empty:
            return ""

    def netClose(self):
        if self.conn:
            try:
                self.conn.close()
            except OSError:
                pass
            self.conn = None

    def netDiscover(self, ms):
        return "[]"

    # --- host
    def hostStart(self, port):
        try:
            srv = socket.socket()
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("0.0.0.0", int(port)))
            srv.listen(8)
        except OSError as e:
            return str(e)
        self.server = srv

        def accept():
            while True:
                try:
                    c, _ = srv.accept()
                except OSError:
                    return
                self.next_id += 1
                cid = self.next_id
                self.peers[cid] = c
                self.events.put({"c": cid, "t": "open"})
                threading.Thread(target=read, args=(cid, c), daemon=True).start()

        def read(cid, c):
            try:
                for line in c.makefile("r", encoding="utf-8", newline="\n"):
                    self.events.put({"c": cid, "t": "line", "d": line.rstrip("\n")})
            except OSError:
                pass
            self.peers.pop(cid, None)
            self.events.put({"c": cid, "t": "close"})
        threading.Thread(target=accept, daemon=True).start()
        return ""

    def hostPoll(self):
        out = []
        while True:
            try:
                out.append(self.events.get_nowait())
            except self.queue_mod.Empty:
                return json.dumps(out)

    def hostSend(self, cid, line):
        c = self.peers.get(cid)
        if c:
            try:
                c.sendall((line + "\n").encode())
            except OSError:
                pass

    def hostClose(self, cid):
        c = self.peers.get(cid)
        if c:
            try:
                c.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def hostStop(self):
        if self.server:
            self.server.close()
            self.server = None
        for c in list(self.peers.values()):
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass

    def hostInfo(self, j):
        self.info = j


class AndroidMultiplayer(unittest.TestCase):
    """Phones and computers in one game: the phone hosts, or the phone joins."""

    def setUp(self):
        from cyc import mobile
        self.m = mobile
        self.fake = FakeAndroidNet()
        mobile.init(self.fake)

    def tearDown(self):
        self.m.APP.end_session()
        self.m.init(None)

    def call(self, method, route, body=None):
        r = json.loads(self.m.handle(method, route, json.dumps(body) if body is not None else "", "{}"))
        if r["code"] != 200:
            raise AssertionError(r["data"]["error"])
        return r["data"]

    @staticmethod
    def free_port():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def test_phone_hosts_computer_joins(self):
        home = self.call("GET", "home")
        self.assertTrue(home["multiplayer"])
        port = self.free_port()
        self.call("POST", "host", {"name": "Phone", "game": "phonegame", "port": port})
        self.assertTrue(self.call("GET", "ping")["session"]["host"])
        lock = threading.Lock()
        stop = threading.Event()

        def pump():     # what mobile.js does every 250 ms
            while not stop.is_set():
                with lock:
                    self.m.pump()
                time.sleep(0.02)
        threading.Thread(target=pump, daemon=True).start()
        try:
            from cyc.webui import RemoteSession
            pc = RemoteSession("127.0.0.1", port, "Laptop")
            self.assertFalse(pc.host)
            self.assertIn("Welcome", strip(pc.command("newcompany Laptop Tech | plumbing | Brightwater")))
            with lock:
                out = self.call("POST", "cmd", {"line": "newcompany Phone Tech | electrical | Brightwater"})
            self.assertIn("Welcome", strip(out["out"]))
            self.assertEqual(pc.state()["day"], out["state"]["day"])
            day = out["state"]["day"]
            with lock:
                self.call("POST", "cmd", {"line": "end"})
            self.assertEqual(self.m.APP.session.server.g.s["day"], day)     # waits for the laptop
            pc.command("end")
            self.assertGreater(pc.state()["day"], day)
            with lock:
                self.assertGreater(self.call("GET", "state")["state"]["day"], day)
                notes = self.call("GET", "notes")["notes"]
            self.assertTrue(any("Laptop joined" in strip(n["text"]) for n in notes))
            self.assertIn('"players": 2', self.fake.info)
            pc.close()
        finally:
            stop.set()
            time.sleep(0.05)
        self.call("POST", "leave")
        self.assertTrue(any(s["name"] == "mp_phonegame" for s in self.call("GET", "home")["saves"]))

    def test_phone_joins_computer(self):
        port = self.free_port()
        g = Game(mode="multi")
        server = net.Server(g, port, "mp_pc", "Desk")
        server.start()
        self.call("POST", "join", {"name": "Phone", "host": "127.0.0.1", "port": port})
        info = self.call("GET", "ping")["session"]
        self.assertEqual(info["kind"], "multi")
        self.assertFalse(info["host"])
        out = self.call("POST", "cmd", {"line": "newcompany Pocket Tech | networking | Brightwater"})
        self.assertIn("Welcome", strip(out["out"]))
        self.assertEqual(g.active("phone")["name"], "Pocket Tech")
        notes = self.call("GET", "notes")["notes"]
        self.assertTrue(any("Welcome Phone" in strip(n["text"]) for n in notes))
        # wrong host / refused
        with self.assertRaises(AssertionError):
            self.call("POST", "join", {"name": "Phone2", "host": "127.0.0.1", "port": self.free_port()})
        server.stop()
