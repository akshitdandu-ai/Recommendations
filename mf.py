"""Mutual fund holdings from the monthly portfolio spreadsheets that fund houses publish.

Files live in mf_files/<fund house>/<YYYY-MM>/. Six houses are downloaded automatically.
For the others, save the spreadsheet there yourself and press "Refresh now".
"""
import calendar, datetime as dt, io, os, re, statistics, time, urllib.parse, urllib.request, zipfile

from extract import STOCKS, HERE

FILES = os.path.join(HERE, "mf_files")
# The 10 large fund houses, with the page that lists their files where automatic download works.
HOUSES = {
    "SBI": "https://www.sbimf.com/portfolios",
    "ICICI Prudential": None,
    "HDFC": "https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio",
    "Nippon India": "https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures",
    "Kotak": None,
    "Aditya Birla Sun Life": "https://mutualfund.adityabirlacapital.com/forms-and-downloads/portfolio",
    "UTI": "https://www.utimf.com/downloads/consolidate-all-portfolio-disclosure",
    "Axis": None,
    "Mirae": "https://www.miraeassetmf.co.in/downloads/portfolio", "Tata": None,
}
NOT_EQUITY = re.compile(r"\b(index|etf|exchange traded|nifty|sensex|fof|fund of funds?|gold|silver|hybrid|"
                        r"balanced|arbitrage|multi asset|asset alloca\w+|equity savings|debt|liquid)\b", re.I)
# Kotak and Tata refuse automated visits; ICICI Prudential and Axis lists could not be read.
# Debt scheme files are not worth downloading.
DEBT = re.compile(r"liquid|overnight|gilt|bond|duration|money market|credit|sdl|float|psu|fixed (maturity|term)|fmp", re.I)
CORPORATE_ACTION_FACTORS = (1.5, 2, 3, 4, 5, 6, 10)

SCHEMA = """
CREATE TABLE IF NOT EXISTS mf_holdings(house TEXT, month TEXT, scheme TEXT, isin TEXT, name TEXT,
  qty REAL, value REAL, pct REAL);
CREATE TABLE IF NOT EXISTS mf_status(house TEXT PRIMARY KEY, message TEXT);
"""


# ---------------------------------------------------------------- reading spreadsheets
def sheets(data):
    """Yield the rows of every sheet, for both old and new Excel files."""
    if data[:2] == b"PK":
        import openpyxl
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        for sheet in book.worksheets:
            yield [list(r) for r in sheet.iter_rows(values_only=True)]
    else:
        import xlrd
        for sheet in xlrd.open_workbook(file_contents=data).sheets():
            yield [sheet.row_values(i) for i in range(sheet.nrows)]


def scheme_name(top_rows):
    cells = [str(c).strip() for r in top_rows for c in r if isinstance(c, str) and c.strip()]
    for i, c in enumerate(cells):
        if c.upper().startswith("SCHEME NAME") and i + 1 < len(cells):
            return cells[i + 1].split("(")[0].strip()
    for c in cells:
        if c.upper().startswith("SCHEME:"):
            return c[7:].split("(")[0].strip()
    for c in cells:
        if re.search(r"\b(fund|etf)\b", c, re.I) and not c.lower().endswith("mutual fund"):
            return c.split("(")[0].strip()
    return None


def read_scheme(rows):
    """Return (scheme, [(isin, name, qty, value, pct)]) or None if this is not an equity scheme."""
    for n, row in enumerate(rows[:30]):
        head = [str(c or "").lower() for c in row]
        isin = next((i for i, c in enumerate(head) if c.strip() == "isin"), None)
        qty = next((i for i, c in enumerate(head) if "quantity" in c), None)
        if isin is None or qty is None:
            continue
        name = next(i for i, c in enumerate(head) if "name" in c)
        value = next(i for i, c in enumerate(head) if "value" in c)
        pct = next((i for i, c in enumerate(head) if re.search(r"%\s*(to|of)\b", c)),
                   next(i for i, c in enumerate(head) if "%" in c))
        break
    else:
        return None
    scheme = scheme_name(rows[:n])
    if not scheme or NOT_EQUITY.search(scheme):
        return None
    held = []
    for r in rows[n + 1:]:
        if len(r) <= max(isin, qty, name, value, pct):
            continue
        code = str(r[isin] or "").strip()
        # Indian company shares only: ISINs look like INE......01..
        if re.fullmatch(r"INE\w{4}01\w{3}", code) and all(isinstance(r[i], (int, float)) for i in (qty, value, pct)):
            held.append((code, str(r[name]).strip(), float(r[qty]), float(r[value]), float(r[pct])))
    total = sum(h[4] for h in held)
    if total <= 1.5:  # some files store 9.5% as 0.095
        held = [(*h[:4], h[4] * 100) for h in held]
        total *= 100
    return (scheme, held) if total >= 65 else None  # an equity scheme is mostly shares


def split_schemes(rows):
    """Cut a sheet at each "SCHEME:" line; an ordinary one-scheme sheet stays whole."""
    starts = [i for i, r in enumerate(rows) if any(str(c or "").startswith("SCHEME:") for c in r)]
    if len(starts) < 2:
        return [rows]
    return [rows[a:b] for a, b in zip(starts, starts[1:] + [len(rows)])]


def read_file(path):
    with open(path, "rb") as f:
        data = f.read()
    if path.lower().endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(data))
        parts = [z.read(n) for n in z.namelist() if n.lower().endswith((".xls", ".xlsx"))]
    else:
        parts = [data]
    for part in parts:
        for rows in sheets(part):
            for block in split_schemes(rows):
                found = read_scheme(block)
                if found:
                    yield found


# ---------------------------------------------------------------- downloading
def month_ends(today, count=3):
    day = today.replace(day=1)
    for _ in range(count):
        day -= dt.timedelta(days=1)
        yield day
        day = day.replace(day=1)


def is_monthly_file(url, end):
    u = urllib.parse.unquote(url).lower()
    if "fortnight" in u or "monthly" not in u or not re.search(r"\.(xlsx?|zip)", u):
        return False
    d, m, y = end.day, end.month, end.year
    mon = calendar.month_abbr[m].lower()
    return bool(re.search(rf"{d}{m:02d}{y}|{d}(?:st|th)?[-_ ]+{mon}[a-z]*[-_ ]+(?:{y}|{y % 100}(?!\d))", u))


def wanted_scheme(title):
    return not NOT_EQUITY.search(title) and not DEBT.search(title)


def save(url, folder):
    """Download one file. A file already on disk is never fetched again."""
    name = urllib.parse.unquote(os.path.basename(urllib.parse.urlparse(url).path))
    target = os.path.join(folder, name)
    if os.path.exists(target):
        return
    time.sleep(3)
    req = urllib.request.Request(urllib.parse.quote(url, safe=":/?=&%._-~"),
                                 headers={"User-Agent": "personal-news-reader"})
    with urllib.request.urlopen(req, timeout=180) as r:
        data = r.read()
    os.makedirs(folder, exist_ok=True)
    with open(target, "wb") as f:
        f.write(data)


# Each function returns the file addresses for one month, using the fund house's own page.
def from_links(page, end):
    links = page.eval_on_selector_all("a", "els => els.map(e => e.href)")
    return [x for x in links if is_monthly_file(x, end)][:1]


def from_hdfc(page, end):
    files = page.evaluate("""async ([year, month]) => {
        const form = new FormData();
        form.append('year', year); form.append('month', month); form.append('type', 'monthly');
        const r = await fetch('https://cms.hdfcfund.com/en/hdfc/api/v2/disclosures/monthfortportfolio',
                              {method: 'POST', body: form});
        return (await r.json()).data.files.map(f => [f.title, f.file.url]);
    }""", [str(end.year), str(end.month)])
    return [url for title, url in files if wanted_scheme(title)]


def from_mirae(page, end):
    rows = page.evaluate("""async () => {
        const r = await fetch('/AjaxService/GetDownloadsData', {method: 'POST',
            headers: {'content-type': 'application/json'},
            body: JSON.stringify({request: {modulename: 'portfolio_tab1', pgno: 1, pgsize: 600}})});
        return (await r.json()).Data.map(x => [x.Title, x.URL]);
    }""")
    month = f"{end.day}(st|th)? {calendar.month_name[end.month]} {end.year}"
    return [urllib.parse.urljoin(page.url, url) for title, url in rows
            if re.search(month, title, re.I) and wanted_scheme(title.split(" for ", 1)[-1])]


def from_uti(page, end):
    """UTI's file link only appears after choosing the year and month."""
    name = calendar.month_name[end.month]
    page.reload(timeout=60000)
    page.wait_for_timeout(8000)
    for placeholder, value in (("Select Year", str(end.year)), ("select ", name)):
        page.locator(f'input[placeholder="{placeholder}"]').first.click()
        page.wait_for_timeout(800)
        page.locator("[role=option]").filter(has_text=value).first.click()
        page.wait_for_timeout(800)
    page.get_by_role("button", name="Get Portfolio").click()
    page.wait_for_timeout(6000)
    with page.expect_download(timeout=60000) as download:
        page.get_by_role("link", name=f"Open file: Consolidated Portfolio {name} {end.year}").click()
    return [download.value.url]


FETCHERS = {"HDFC": from_hdfc, "Mirae": from_mirae, "UTI": from_uti}


def download(log=lambda t: None):
    """Fetch the last two months for the houses that allow it."""
    notes, today = {}, dt.date.today()
    wanted = list(month_ends(today))
    auto = {h: u for h, u in HOUSES.items() if u}
    for h in HOUSES:
        if h not in auto:
            notes[h] = f"not automatic: save files in mf_files/{h}/YYYY-MM/"
    done = lambda h, e: os.path.exists(os.path.join(FILES, h, f"{e:%Y-%m}", ".complete"))
    missing = {h: u for h, u in auto.items() if not all(done(h, e) for e in wanted[:2])}
    if not missing:
        return notes
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for house, page_url in missing.items():
                log(f"mutual funds: {house}")
                try:
                    page = browser.new_page()
                    answer = page.goto(page_url, timeout=60000)
                    if answer and answer.status in (401, 403, 429):
                        notes[house] = f"blocked (HTTP {answer.status})"
                        continue
                    page.wait_for_timeout(8000)
                    got = 0
                    for end in wanted:
                        folder = os.path.join(FILES, house, f"{end:%Y-%m}")
                        if got == 2:
                            break
                        if done(house, end):
                            got += 1
                            continue
                        urls = FETCHERS.get(house, from_links)(page, end)
                        for url in urls:
                            save(url, folder)
                        if urls:
                            open(os.path.join(folder, ".complete"), "w").close()
                            got += 1
                    if got < 2:
                        notes[house] = f"found {got} of the 2 months"
                except Exception as e:  # one broken site does not stop the others
                    notes[house] = f"{type(e).__name__}: {str(e)[:150]}"
                time.sleep(3)
            browser.close()
    except Exception as e:
        for house in missing:
            notes[house] = f"browser not available ({type(e).__name__}); see README"
    return notes


# ---------------------------------------------------------------- loading and counting
def load(db, notes=None):
    """Read every file in mf_files into the database."""
    db.executescript(SCHEMA)
    db.execute("DELETE FROM mf_holdings")
    db.execute("DELETE FROM mf_status")
    notes = dict(notes or {})
    for house in HOUSES:
        base = os.path.join(FILES, house)
        months = sorted(m for m in os.listdir(base) if re.fullmatch(r"\d{4}-\d{2}", m)) if os.path.isdir(base) else []
        loaded = []
        for month in months[-2:]:
            count = 0
            for name in sorted(os.listdir(os.path.join(base, month))):
                if name.startswith("."):
                    continue
                try:
                    for scheme, held in read_file(os.path.join(base, month, name)):
                        count += 1
                        db.executemany("INSERT INTO mf_holdings VALUES(?,?,?,?,?,?,?,?)",
                                       [(house, month, scheme, *h) for h in held])
                except Exception as e:
                    notes[house] = f"could not read {name}: {type(e).__name__}"
            if count:
                loaded.append(f"{month}: {count} equity schemes")
        if loaded:
            notes[house] = "; ".join(loaded) + (f" ({notes[house]})" if house in notes else "")
        notes.setdefault(house, f"no files: save them in mf_files/{house}/YYYY-MM/")
    db.executemany("INSERT INTO mf_status VALUES(?,?)", notes.items())
    db.commit()


def update(db, log=lambda t: None):
    load(db, download(log))


def plain(name):
    """Company name without punctuation and "Ltd", so spellings can be compared."""
    words = re.sub(r"[^a-z0-9& ]", " ", name.lower().replace("&", " and ")).split()
    return " ".join(w for w in words if w not in ("ltd", "limited", "the", "and"))


def factor(old_rows, new_rows):
    """1 normally; 2 after a 1:1 bonus or a 2-for-1 split, and so on."""
    price = lambda rows: statistics.median(r["value"] / r["qty"] for r in rows if r["qty"])
    if not any(r["qty"] for r in old_rows) or not any(r["qty"] for r in new_rows):
        return 1
    ratio = price(old_rows) / price(new_rows)
    return next((f for f in CORPORATE_ACTION_FACTORS if ratio >= 1.4 and abs(ratio - f) / f <= 0.12), 1)


def holdings(db):
    """Holdings by stock, for the latest month and the one before it."""
    db.executescript(SCHEMA)
    month = db.execute("SELECT max(month) FROM mf_holdings").fetchone()[0]
    if not month:
        return None
    y, m = map(int, month.split("-"))
    before = f"{y - 1}-12" if m == 1 else f"{y}-{m - 1:02d}"
    official = {}
    for pattern, name, _ in STOCKS:
        official[plain(name)] = name
    for path_name, name in _nicknames():
        official[plain(path_name)] = name
    rows = db.execute("SELECT * FROM mf_holdings WHERE month IN (?,?)", (month, before)).fetchall()
    by_isin = {r["isin"]: official[plain(r["name"])] for r in rows if plain(r["name"]) in official}
    stocks = {}
    for r in rows:
        stock = by_isin.get(r["isin"]) or official.get(plain(r["name"]))
        if stock:
            stocks.setdefault(stock, {month: [], before: []})[r["month"]].append(r)
    houses = {}
    for r in db.execute("SELECT DISTINCT house, month FROM mf_holdings"):
        houses.setdefault(r["month"], set()).add(r["house"])
    return {"month": month, "before": before, "stocks": stocks,
            "now": houses.get(month, set()), "both": houses.get(month, set()) & houses.get(before, set())}


def _nicknames():
    import csv
    with open(os.path.join(HERE, "stocks.csv"), encoding="utf-8") as f:
        for row in csv.DictReader(f):
            for n in filter(None, (row["nicknames"] or "").split("|")):
                yield n, row["name"]


def for_stock(data, stock):
    """Counts for one stock, plus a line per scheme. Changes are judged on number of shares."""
    both = data["stocks"].get(stock, {data["month"]: [], data["before"]: []})
    new, old = both[data["month"]], both[data["before"]]
    split = factor(old, new)
    schemes, totals = {}, {}
    for label, rows, times in (("old", old, split), ("new", new, 1)):
        for r in rows:
            s = schemes.setdefault((r["house"], r["scheme"]), {"old": 0, "new": 0, "old_pct": 0, "new_pct": 0})
            s[label] += r["qty"] * times
            s[label + "_pct"] += r["pct"]
            t = totals.setdefault(r["house"], {"old": 0, "new": 0})
            t[label] += r["qty"] * times
    compared = [t for h, t in totals.items() if h in data["both"]]
    return {"held": len({r["house"] for r in new}),
            "added": sum(t["new"] > t["old"] * 1.0005 for t in compared),
            "cut": sum(t["new"] < t["old"] * 0.9995 for t in compared),
            "split": split, "schemes": schemes}
