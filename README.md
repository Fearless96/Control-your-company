# Control your Company

A management game for 1–4 players. You run a technical installation
company: you answer quote requests, haggle with customers, plan installations,
order equipment with real delivery times, hire and train staff, and grow into
new technical branches. Later you buy other businesses, start sister companies,
or take over your friends' companies.

## Download & install

Get the latest `ControlYourCompany-x.y.z.zip` from the
[Releases page](https://github.com/Fearless96/Control-your-company/releases), extract it, then:

| System | Install | Uninstall |
|---|---|---|
| Windows | double-click `Install-Windows.bat` (installs Python automatically if needed) | Start menu → *Uninstall Control your Company*, Windows Settings → Apps, or `Uninstall-Windows.bat` |
| macOS / Linux | `sh install.sh` | `sh uninstall.sh` |

Saved games are kept outside the program folder and are only deleted if you say so when uninstalling.

### Android

Download `ControlYourCompany-Android.apk` from the
[Releases page](https://github.com/Fearless96/Control-your-company/releases) on your phone or tablet and open it.
Android asks once to allow installing apps from your browser or file manager; allow it and tap *Install*.
Android 7 or newer, about 12 MB.

The Android app is the same game with the same window, laid out for a small screen.
It runs completely on the phone (the Python game engine runs in [Pyodide](https://pyodide.org)) and works offline. Games are saved on the phone;
uninstalling the app deletes its saves.

On a phone the screens are laid out in one column: tables become cards, mail opens as its own view with a back link,
the planning board shows one day at a time (tap a job to plan it) and the layout follows the phone when you turn it.

Multiplayer works on Android too, together with computers: *Host multiplayer* turns the phone into the host (keep the app open
while you host, the game runs on your phone), *Join* finds games on your Wi-Fi or takes the host's address.
The app does the networking itself (`android/src/.../Net.java`) and the game side is `game/cyc/mobile.py`.

## The game window

The game opens in its own window, built on our FieldPlan work order app with a teal and amber colour scheme:

- A sidebar with every part of your company: dashboard, mail, requests, calculations, quotes, customers, work orders, planning board, purchasing, staff, technical fields, contracts, finance, bank and taxes.
- **Drawn maps**: the country map of Kaldoria with coast, rivers, lakes, forests, roads, your HQ and the other players, and a street plan of every city with its districts, houses, apartment blocks, offices, parks and your customers. Scroll to zoom, drag to move, click a city or a customer.
- **Planning board**: one week with an 8-hour timeline per person. Drag a work order onto an employee at the hour it should start; the crew, a free van that fits and the start time are set for you, and taken time slots are refused. A Deliveries row shows in colour when materials, stock, vans and rentals arrive, and jobs whose materials come later are marked.
- **Calculation editor**: change quantities, costs and prices in the lines, set the rate, markup, discount, start date and how long the price is valid.
- Buttons for everything, plus a command line at the top that accepts every text command (`Console` shows the full output).
- Light and dark mode, and reports at the end of each day.
- Multiplayer (host and join) works in the window too.

The window uses Edge or Chrome in app mode if they are installed, otherwise your default browser. It only listens on your own computer. Prefer the classic text version? Start it with `--text`, or choose **W** in the text menu to open the window from there.

## What's in the game

- **Requests & quotes**: customers (consumers and businesses) e-mail quote requests. Make an `estimate`, send a `quote`; customers accept, haggle (counter offers) or refuse. You can `refuse` requests too.
- **Calculations**: `calc new R1` builds the costing behind a quote, much like planning a work order:
  - Lines for labour, travel, products, materials and site access, plus your own extra lines.
  - You set the labour rate, markup, discount or a fixed price, the start date and how long the price stays valid.
  - `calcs` shows every calculation with its send-by and valid-until dates, and a checklist warns you about problems.
  - Miss the date and the request is gone.
- **Months**: the game counts a month as 31 days for everything that runs for a month, such as notice periods, the start-date tolerance and regulation announcements. Rent, wages and taxes still follow the calendar months.
- **Start dates**: in a quote, customers accept a start up to one month (31 days) after the date they asked for; later makes them complain and less likely to accept. Once they accepted, the promised start of the work order is the agreed date: planning up to 31 days after it is fine (for example promised 1 November, planned 15 November), later brings a complaint and a less happy customer. The request window and the work order page show until when the customer accepts a start, and the work order list marks orders planned past the 31 days in the Problems column (for example `+5d past 31 days`; also in the `wo` list).
- **Apprentices travelling on their own** (`travel <WO> <E> van|public|own`, or the choice under the apprentice on the work order page): an apprentice can go to the job by public transport or with their own transport, so they need no seat in the van and 3 people can work on a site with a 2-seat van. Public transport costs a day ticket (EUR 0.20 per km both ways, at least EUR 5) and is slower, so part of the day is lost to travelling; own transport costs a mileage allowance of EUR 0.23 per km both ways. The work order page shows how many van seats are taken.
- **Overtime**: when a job falls behind its planned time (a slacking employee, a slow start), the crew stays up to 2 hours longer that day to catch up, paid at 125% of their hourly wage. So jobs stay in their slot and only rarely run over. The work order page shows the overtime hours.
- **Priority when jobs collide**: every night the planning is checked. Running jobs keep their time; then the jobs closest to (or past) their deadline - the agreed start + 31 days - go first, with jobs that were already missed more than once before them. A job that already missed its slot is never pushed further back by newer jobs.
- **Jobs that run over**: a job that runs over keeps going; a later job of the same crew or van that it now overlaps is moved to the first free time (the customer gets the new appointment) instead of being dropped. A job that was missed is planned again automatically. A job only goes back to *To plan* (as missed) when it cannot work for a reason you have to fix (no van, a van that is too small, no crew...); waiting for materials or a delivery just moves it to the day they arrive.
- **One-time step back (1.19.5)**: saved games that existed when 1.19.5 first runs go back one game day the first time they are loaded (when a previous day was kept, from 1.19.3 on), and the planning repair is applied to that day. New games and games you rolled back yourself are not touched.
- **The game keeps running**: every screen, the menu included, keeps the game alive; it only quits when the game window is closed (or after 45 minutes without any sign of the window).
- **Back to To plan**: drag a planned job from the planning board back on the *To plan* column (or `unplan <WO>`). The customer is told a new date follows, and whatever was rented for that job is cancelled: a booking that has not started is cancelled free of charge, a running rental is collected at the end of the day.
- **Rebalance the agenda** (`rebalance`, or *⇤ Rebalance* on the planning board; done once automatically when a saved game is loaded): overlaps are fixed, future jobs move forward back to back into the gaps (never before the date the customer asked for or before the materials arrive, never later than they were; customers get the new appointment), and every planned job gets what it needs on its days.
- **Vans and equipment arranged by a rebalance** (only then - nothing is rented by itself when you plan new work or overnight; rentals that belong to a job do move along when the job moves): a job keeps its van when it is big enough and there on all its days; otherwise it gets one of your own vans that is free then, or a van of the right type (big enough, a seat for everyone riding along, electric first in a zero-emission city) is rented for exactly the job's days. Equipment you do not own, that is not rented and that is not delivered before the job starts, is rented for the job's days.
- **Zero-emission zones**: combustion vans may enter, but each working day there has a 25% chance of a EUR 500 fine.
- **Work keeps to its planned time**: a job only works inside its planned window for the day (8 h of work with 2 people = 4 h), never into the time of the next job. If someone is missing it does less that day; overtime and the planning catch up. The nightly check never pushes jobs that still fit: only a job that really clashes moves, into the first free gap, so one move can no longer push a whole row of jobs.
- **Tools in the planning**: a tool you have only one of counts like a crew member or a van: two jobs that both need it are never planned at the same time. (Before, both were planned side by side; on the day one crew had the tool and the other job was marked "busy on another job all day" and pushed again and again.) Existing planning is repaired when the game is loaded.
- **Rentals move with the job**: when a planned job is moved (automatically by the planning check, by you, or by swapping time slots), what was rented for it moves along. A booking that has not been delivered gets the new dates; a rental that is already running is extended or shortened to the new last day, or, when the job now starts later, collected at the end of today and booked again for the new dates.
- **RFQs tidy themselves up**: requests for quotation are removed from the list automatically once their quote is past its valid-until date, the subcontracted job is finished, they were declined or refused, the other company never answered, or the work order is no longer open. Accepted RFQs stay while the subcontractor is still working.
- **Version check**: the game now always sees the newest version straight after it is published.
- **Roll back a day**: the game keeps the last 7 game days of every save (from 1.19.3 on). On the start screen, *⟲ 1 day back* next to a save (or under Host multiplayer for multiplayer games) returns it to the end of the previous game day.
- **Withdrawn complaints**: when a work order is moved back to within a month of the agreed start, the customer withdraws their date complaint and the satisfaction it cost comes back. Saved games from before 1.18.4 are checked once on loading: date complaints made by the old check (which used the wrong date) are withdrawn.
- **Dates and times** are shown the European way: day-month-year (`15-11-2027`) and a 24-hour clock. Date fields take dd-mm-yyyy (with a calendar button), and commands accept `15-11-2027`, `15/11/2027`, `+5`, `tomorrow` or `mon`..`fri`.
  - Some customers answer after your price expired and still want it. Then you `calc honour`, `calc requote` or `calc decline`.
- **Companies asking companies for quotes**:
  - Some customers ask several companies, including the other players, for a quote. The lowest good offer wins.
  - You can ask outside contractors or other players' companies to quote for your work orders (`rfq`) and subcontract the work to them.
  - Contractors also ask you to quote for their jobs.
- **Bank & loans**:
  - The central bank rate moves every six weeks, so loans taken at different moments have different interest rates.
  - Choose a variable rate or fix it for 1, 3 or 5 years. The rate also depends on your credit rating (A–E).
  - Missed installments and staying over your overdraft limit lead to a bankruptcy hearing.
  - Call the bank (`bank talk`) to postpone the hearing, pause payments, raise your overdraft or restructure your debt.
- **The Republic of Kaldoria**: a made-up country with 16 cities. Each city has districts, streets, houses, apartment blocks, offices and industrial estates (`map`, `map <city>`). Customers live at real addresses in it. High floors and city-centre parking take extra time on site.
- **Work orders & planning**: accepted quotes become work orders. `order` the materials, `assign` a crew, pick a `vehicle`, `schedule` the date, `notify` the customer and `brief` the crew. Check the `plan` and the `calendar`.
- **Planning by the hour**: a working day has 8 hours (08:00-16:00). A job takes its work hours divided by the number of people on it (a 6-hour job with two people takes 3 hours). Plan the start time too (`schedule WO1 2027-02-03 10:00`). A person or van that is already planned at that time cannot be planned again: the game tells you the first free time (`schedule WO1 first`). One van can do several jobs a day, one after another. `book WO1 <date> <time> crew=E1,E2 vehicle=auto` plans everything in one go.
- **Missed planning**: when planned work does not happen (materials missing, no van, the customer not home...), the work order gets a red *missed* tag with the day, time and reason, in the work order list (with a *Missed* tab), on the work order page and in `wo`. Replan it (*Replan at first free time*) and the tag turns grey (*missed earlier*); the history stays.
- **Real lead times**: products take 2–42 working days to arrive, vehicles 3–14 weeks, courses start on Mondays, new hires have a notice period, and suppliers are sometimes late.
- **Contacts**: an inbox and outbox, e-mail templates, phone calls to customers and workers, cold calling (`prospect`), `advertise`, and your own customer records with addresses and contact details (`customer add`).
- **Purchasing**: tools, equipment, vehicles (buy or rent) and products for stock. Bought vehicles, tools and equipment are paid when they are delivered, not when you order them; the purchase order shows what you will pay on delivery.
- **Stock room** (`stock`): see what is in stock, what open work orders still need (reserved) and what is on order. Set a minimum per product, order the shortfall with one click (`stock order`), or let the game reorder automatically (`stock auto on`). Ordering materials for a work order takes systems from stock first.
- **Sell stock** (`sellstock <product> [qty] accept`, or *Sell* in the stock room): sell products you do not need to a stock buyer, for example end-of-life systems. You see their offer first; active products bring 60-80% of the new price, end-of-life products 45-65% and discontinued ones 20-45%. Stock reserved for work orders is not sold.
- **Last stock of discontinued products**: when a product is discontinued it is no longer made, but suppliers that still have it on the shelf keep selling it until it runs out (they do not refill it). Purchasing lists these below the current products as *discontinued · last N at suppliers*, and you can order them for stock or for a work order as usual (`supply <product>` shows who has it).
- **Companies looking for discontinued products** (`wanted`, `sellwanted <WR> [qty]`, or the list in the stock room): when a product you still have is no longer made, repair and maintenance companies that need it ask for it now and then. They pay close to, or even above, the last price (75-130%), far more than a stock buyer. You get their request by mail; it stays open for 5 working days and the sale is invoiced like a normal customer.
- **Workshop** (`workshop`): design systems of your own (`design <category> basic|standard|premium [name]`) in the fields you have a license for. Development costs money and takes a few weeks. Then build units from parts (`build <D> <qty>`, parts paid now, a few days per batch) and offer them to other installation companies and shops at your own price (`retail <D> <price>`). The cheaper and better your system is compared with the brands they normally buy, and the better your reputation, the more they order. Orders are shipped from your stock and invoiced automatically.
- **Renting for a period**: rent a van or a piece of equipment between two dates (`rent large_van 2027-03-01 2027-03-05`, `rent tool core_drill +3 +6`). It is delivered on the first day and collected after the last day; you pay per day while you have it, and cancelling before the first day is free (`rentals`, `rent cancel <id>`). On a work order, *Rent for this job* fills in the job's dates and books it for that work order (`for=WO12`): a rented van goes on the job, and the rental is listed with that work order under *For* in Purchase orders, Rentals and Vehicles.
- **Apprentices with a technician**: `pair <apprentice> <technician>` makes the apprentice come along whenever you plan that technician, and they learn twice as fast next to their own technician. `assign WO1 +E3` adds someone to a crew without replacing it. On the planning board, drop a job on an apprentice to add them to the crew.
- **Staff**: a job market, wage negotiations, training and certificates, promotions and morale.
- **Temporary staff** (`temps`, `hiretemp <T> <working days>`, `extendtemp`, `endtemp`): book people from the FlexForce Staffing agency for 1 to 60 working days. They start the next working day, you plan them like your own staff, and they leave by themselves. The agency charges an hourly rate (more than a wage, but no notice period, payroll tax or training) and bills every Friday.
- **Money**: invoices, received payments to process, supplier bills, late fees and credit hold.
- **Debt collection**: some customers pay late or ignore your reminders (`remind`, at most one a day). When an invoice is more than 7 days overdue and the customer ignored 3 reminders (2 days to react to each), hand it to the debt collector (`collect <INV>`, or the *Debt collector* button under Finance). It costs a EUR 45 file fee and 10% of what is recovered. The customer pays in full, pays part, or the invoice is written off as a bad debt, and they are marked as a bad payer.
- **Court**: when an invoice is more than 25 days overdue, or the debt collector could not recover all of it, take it to court (`court <INV>`, or *Court* under Finance). You pay the court fee (EUR 125 / 300 / 600 by the size of the claim); some customers then pay at once. Otherwise the judge rules within 2-3 weeks that they owe the claim plus the court fee and statutory interest, and you discuss how much they pay per week: they make an offer, you ask for more (`court <INV> ask <amount>`), they counter up to 3 times, then you accept (`court <INV> accept`) or let the judge decide (`court <INV> judge`, EUR 50). The payments come in every week. When the customer misses payments you can have their goods seized (`court <INV> seize`, bailiff visit EUR 95): the bailiff lists what they found, such as vehicles, stock, a coffee machine, cash, valuables, a TV or a stereo, with the average price of each. You pick what to sell (`court <INV> sell <#|all>`, or *Sell* per item in the window); each sale brings between 10% below and 10% above the average price, cash counts in full, and anything above the debt goes back to the customer. `court <INV> stop` returns the rest and restarts the payment plan. Or let the bailiff collect the rest (`court <INV> bailiff`, 15% fee, sometimes they find nothing); after two missed payments the bailiff steps in if you do not choose within 10 days. `courtcases` lists your cases.
- **Calling about payment**: phone a customer whose invoice is overdue (`call <INV>`, `call <CU>`, `paycall <INV|CU>`, or *☎ Call* under Finance and on the customer page). Most promise to pay within a few days, some ask for more time, and stubborn ones refuse or do not answer. A call counts as a reminder; you can call once a day per invoice, and a broken promise shows up as news.
- **Customers asking for another date or time**: now and then a customer mails that the planned day or start time does not suit them and asks for another one. Accept it (`reschedule <WO> accept`), offer another date and time (`reschedule <WO> <date> [HH:MM]`) or decline (`reschedule <WO> decline`), also from the banner on the work order page. Saying yes makes them happier; saying no, or not answering before the planned day, costs satisfaction. When another work order is planned exactly on the date and time they ask for and takes just as long, you can swap the two time slots (`reschedule <WO> swap`, or *Swap with* on the banner): both customers get their new appointment and both crews get the new instructions. If the crews would clash, each crew stays in its own time slot and does the other job (same field only).
- **No maintenance for customers who don't pay**: when a maintenance contract customer has overdue invoices (or is with the debt collector or in court), you can refuse maintenance until they pay (`contract refuse <MC>`, or *Refuse maintenance* on the Contracts page). A planned visit is cancelled, no visits are missed and there are no complaints meanwhile. Once everything is paid the visits start again by themselves (or `contract resume <MC>`).
- **Customer search**: search the customer database on customer number (`CU12` or just `12`), name, city, street, contact or phone, on the Customers page or with `customers <search>`.
- **Technical branches**: Electrical → Solar → Energy storage, EV charging; Plumbing → HVAC → Heat pumps; Networking → Security → Smart buildings.
- **Lots to sell**: every branch has 7-10 kinds of jobs (94 in all, from leak repairs and smoke detectors to DC fast chargers, VRF climate systems, ground-source heat pumps, access control and meeting room AV) and more than 50 kinds of products from several brands. See `jobs`.
- **Varied requests**: jobs come in different sizes (3 or 30 light points, 2 or 16 access points, 1 to 3 floors) and labour, materials and prices grow with the size. Customers add wishes: urgent, price-driven, top quality, flexible about the date, or call before you come.
- **Combined orders**: some customers want several things in one quote, e.g. solar panels with a home battery and an EV charger, or a bathroom with a new toilet and shower. You quote one total price (the estimate and calculation cover every part); when they accept, every part becomes its own work order, linked as one combined order, with the price shared out over them.
- **A changing world**: regulations come into force and get reverted again (gas boiler ban, subsidies, F-gas rules, low-emission zones…). Big rule changes (zero-emission zones, gas boiler ban, F-gas rules, working-at-height decree, camera cyber security act, end of net metering, wage rise, fuel tax) are announced 2 months (62 days) before they come into force: you get a mail with what you can do to prepare, reminders 30 and 7 days before, and they are listed under *Coming regulations* on the News page (`regs`). New product generations come out and older ones are discontinued.
- **Contracts** (all end one month, 31 days, after notice):
  - Maintenance contracts with customers bring a monthly fee, and the game creates the maintenance visits for you.
  - Discount contracts with suppliers have a minimum monthly purchase. Renegotiate the discount any time with the *Renegotiate* button on the Contracts & suppliers page (`supplier renegotiate <SC> <discount %>`): the supplier answers within a few days. The more you bought from them lately the more they give, a higher discount raises the minimum, they may come back with a counter offer, and asking for less always works and lowers the minimum. Your current discount stays until they answer.
  - Employees (dismissal or resignation) also work out one month's notice.
- **Suppliers with their own stock**: six product wholesalers: a standard one, a fast-but-pricey one, a cheap-but-slow one, and three specialists (VoltLine for electrical/solar/storage/EV, AquaTherm for plumbing/HVAC/heat pumps, NetSecure for networking/security/smart buildings). Every supplier carries its own range and keeps its own stock: from the shelf it delivers in 1-4 working days, otherwise the product comes from the factory and the lead time depends on the supplier. Stock runs out as you and the rest of the market buy, and is refilled after a while. `supply <product|WO>` (or the order dialog) shows who has it in stock, the price and the delivery time; without `supplier=` the standard wholesaler is used, or the fastest one when it is much slower. Suppliers e-mail you a year before a product or component is discontinued, with reminders at 90 and 30 days.
- **Taxes**:
  - VAT is filed quarterly, payroll tax monthly and corporate income tax yearly.
  - Filing late means fines, then estimated assessments, and tax audits if it keeps happening.
  - Paying late means penalties and interest, then the tax office seizes the money from your account (and your reputation suffers).
  - Hire an accountant or office staff to handle it all.
- **Staff performance**: employees may slack off. Spot it in low output reports, then `review` them, `visit` the job site, and `talk` (motivate, warn or praise). After three official warnings you can dismiss someone on the spot.
- **Time control**: `jump` skips ahead to the next moment that needs you, `jump <date>` fast-forwards, and `wait N` lets several days pass. In multiplayer, everyone votes with `jump`.
- **Grow**: buy businesses that are for sale, `found` sister companies that refer customers to each other, `subcontract` work and move cash and staff between them. Bid on public `tenders`.
- **Valuation** (`valuation <business or company>`, or *Valuation* on the Group & market page): a valuation firm values a company you want to buy (fee EUR 450-2,500, report by mail in 2-4 working days). It lists cash, vans and their state, tools, staff, licenses, reputation, loyal customers, the order book and hidden debts, gives a fair value range and compares it with the asking price. Businesses for sale can hide unpaid supplier bills; you take those over when you buy without checking.

Type `guide` in the game for a walkthrough and `help` for every command.

## Multiplayer (up to 4 players)

One player chooses **Host multiplayer game**, friends choose **Join multiplayer game**, much like a co-op lobby.

- On the same network the game is found automatically.
- Over the internet, forward TCP port 47474 on the host's router, or use a virtual LAN such as Tailscale, ZeroTier or Radmin VPN, and join with the host's IP address.
- A day ends when every player has typed `end`. The host can `/force` the day, `/kick` players and `/save`.
- Global news (regulations, new and discontinued systems, tenders, acquisitions) and the `leaderboard` are visible to everyone. Everything inside your own company stays private.
- To buy a friend's company, make an `offer`. While the offer is open you may `inspect` their books. They can `accept`, `counter` or `decline`.

## Automatic updates

Each time the game starts it compares its version with `game/VERSION` on the `main` branch of this repository. If a newer version exists, it downloads it and restarts. You can turn this off under Settings.

To release a new version:

1. Change the game.
2. Raise the number in `game/VERSION`.
3. Push to `main`.

GitHub Actions then runs the tests on Windows, macOS and Linux and publishes a new release with the installer zip and the Android app. Every installed copy updates itself the next time it starts.

The Android app updates itself the same way: at start it checks `game/VERSION`, downloads the new game files in the background and offers *Restart now*.
A new APK is only needed when the Android app itself changes (`android/`); then raise `apk` in `android/app.json` and the app shows a *Download* button that opens the release.
The APK in `android/release` is signed with the project's signing key, which is not in this repository. Rebuild it with:

```bash
ANDROID_HOME=~/Android/Sdk PYODIDE_DIR=path/to/pyodide/package \
ANDROID_KEYSTORE=cyc-release.jks ANDROID_KEYSTORE_PASS=... python3 tools/build_apk.py
```

or store the key as the repository secrets `ANDROID_KEYSTORE_B64` (base64 of the file) and `ANDROID_KEYSTORE_PASS`; the release workflow then builds the APK itself.

## Development

```bash
python3 game/main.py --no-update     # play from the source tree (opens the window)
python3 game/main.py --no-update --text   # classic text version
python3 -m unittest discover -s tests -v
python3 tools/build_zip.py            # builds dist/ControlYourCompany-<version>.zip
```

Pure Python 3.7+, no dependencies.
