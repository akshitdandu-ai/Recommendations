"""Price, volume, 52-week range and foreign investor (FII) holding, read from screener.in."""
import csv, datetime as dt, html, json, os, re, time, urllib.error, urllib.parse, urllib.request

SITE = "https://www.screener.in"
GAP_SECONDS = 6              # screener.in refused after about 200 requests at 3 seconds
PAUSES = (120, 300, 600)     # when told "too many requests", wait and ask again
TOP = 50                     # always refreshed first; after them, whoever has waited longest
PAGE_DAYS = 7   # shareholding changes quarterly, so the company page is read once a week
HERE = os.path.dirname(os.path.abspath(__file__))
FIELDS = ("price", "date", "week", "volume", "volume_change", "low", "high",
          "fii", "fii_change", "quarter", "quarter_before")


def fetch(url, pauses=None):
    """One request. On "too many requests" waits and asks again, using up `pauses`."""
    while True:
        time.sleep(GAP_SECONDS)
        req = urllib.request.Request(url, headers={"User-Agent": "personal-news-reader"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or not pauses:
                raise
            time.sleep(pauses.pop(0))


def text(fragment):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", fragment)).split())


def plain(name):
    """A company name without "Ltd", "(India)" or punctuation, for exact comparison."""
    name = re.sub(r"\(.*?\)|\b(ltd|limited|the)\b", " ", name.lower().replace("&", " and "))
    return re.sub(r"[^a-z0-9]", "", name)


def find_symbol(stock, body):
    """The symbol whose company name is exactly this stock's; a near match is not used."""
    for hit in json.loads(body):
        m = re.match(r"/company/([^/]+)/", hit.get("url", ""))
        if m and plain(hit["name"]) == plain(stock):
            return m.group(1)
    return ""


def number(value):
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except ValueError:
        return None


def read_page(page):
    """Company id, 52-week range and the last two quarters of FII holding."""
    out = {"id": None, "high": None, "low": None, "fii": None, "fii_change": None,
           "quarter": None, "quarter_before": None}
    m = re.search(r'data-company-id="(\d+)"', page)
    out["id"] = m.group(1) if m else None
    m = re.search(r"High / Low\s*</span>(.*?)</li>", page, re.S)
    if m:
        values = [number(v) for v in re.findall(r'class="number">([^<]*)<', m.group(1))]
        if len(values) == 2:
            out["high"], out["low"] = values
    m = re.search(r'id="quarterly-shp".*?<table.*?</table>', page, re.S)
    if m:
        heads = [text(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", m.group(0), re.S)][1:]
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", m.group(0), re.S):
            cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if cells and cells[0].startswith("FII") and len(cells) == len(heads) + 1:
                now, before = number(cells[-1]), number(cells[-2])
                if len(heads) > 1 and now is not None and before is not None:
                    out.update(fii=now, fii_change=round(now - before, 2),
                               quarter=heads[-1], quarter_before=heads[-2])
    return out


def read_chart(body):
    """Last close, change over a week, and average daily volume against the week before."""
    sets = {d["metric"]: d["values"] for d in json.loads(body)["datasets"]}
    prices = [(d, number(v)) for d, v, *_ in sets.get("Price", []) if number(v)]
    volumes = [v for _, v, *_ in sets.get("Volume", []) if v is not None]
    if not prices:
        return None
    date, price = prices[-1]
    week_ago = (dt.date.fromisoformat(date) - dt.timedelta(days=7)).isoformat()
    earlier = [p for d, p in prices if d <= week_ago]
    out = {"price": price, "date": date, "closes": [p for _, p in prices], "volume": None,
           "week": round((price / earlier[-1] - 1) * 100, 2) if earlier else None,
           "volume_change": None}
    if len(volumes) >= 10:
        now, before = sum(volumes[-5:]) / 5, sum(volumes[-10:-5]) / 5
        out["volume"] = round(now)
        out["volume_change"] = round((now / before - 1) * 100, 1) if before else None
    return out


def table(db):
    db.execute("CREATE TABLE IF NOT EXISTS market (stock TEXT PRIMARY KEY, data TEXT, page TEXT, checked TEXT)")


def load(db):
    table(db)
    return {r[0]: json.loads(r[1]) for r in db.execute("SELECT stock, data FROM market") if r[1]}


def wanted(db, today):
    """Stocks with a Buy call in the last 180 days, most brokers first, with their symbols."""
    with open(os.path.join(HERE, "stocks.csv"), encoding="utf-8") as f:
        symbols = {r["name"]: r["symbol"] for r in csv.DictReader(f)}
    since = (today - dt.timedelta(days=180)).isoformat()
    rows = db.execute("SELECT stock FROM calls WHERE rating='Buy' AND date>=? GROUP BY stock "
                      "ORDER BY count(DISTINCT broker) DESC, max(date) DESC", (since,))
    return [(r[0], symbols.get(r[0], "")) for r in rows]   # "" is looked up on the site


def update(db, log=print, today=None, limit=None):
    """Refresh every wanted stock. Stops, keeping old figures, if the site says to slow down."""
    today = today or dt.date.today()
    table(db)
    failed, pauses = [], list(PAUSES)
    seen = {stock: m["date"] for stock, m in load(db).items()}
    ranked = wanted(db, today)
    # never fetched sorts first (""), then the oldest figures
    stocks = (ranked[:TOP] + sorted(ranked[TOP:], key=lambda s: seen.get(s[0], "")))[:limit]
    for i, (stock, symbol) in enumerate(stocks, 1):
        row = db.execute("SELECT data, page, checked FROM market WHERE stock=?", (stock,)).fetchone()
        page = json.loads(row[1]) if row and row[1] else None
        checked = row[2] if row else None
        try:
            if not page or (today - dt.date.fromisoformat(checked)).days >= PAGE_DAYS:
                symbol = symbol or find_symbol(stock, fetch(
                    f"{SITE}/api/company/search/?q={urllib.parse.quote(stock)}", pauses))
                if not symbol:
                    failed.append(stock)
                    continue
                page = read_page(fetch(f"{SITE}/company/{urllib.parse.quote(symbol)}/", pauses))
                checked = today.isoformat()
            if not page["id"]:
                failed.append(stock)
                continue
            chart = read_chart(fetch(f"{SITE}/api/company/{page['id']}/chart/?q=Price-Volume&days=30", pauses))
        except urllib.error.HTTPError as e:
            failed.append(stock)
            if e.code in (403, 429, 503):
                failed.append(f"stopped at {i} of {len(stocks)}: screener.in answered {e.code}")
                break
            continue
        except Exception as e:
            log(f"  {stock}: {type(e).__name__}")
            failed.append(stock)
            continue
        if chart:
            closes = chart.pop("closes")
            data = {k: chart.get(k, page.get(k)) for k in FIELDS}
            data["high"] = max(closes + [page["high"]]) if page["high"] else None
            data["low"] = min(closes + [page["low"]]) if page["low"] else None
            db.execute("INSERT OR REPLACE INTO market VALUES (?,?,?,?)",
                       (stock, json.dumps(data), json.dumps(page), checked))
            db.commit()
        if i % 50 == 0:
            log(f"  prices: {i} of {len(stocks)}")
    return failed


if __name__ == "__main__":
    import sys
    from store import open_db
    db = open_db()
    print(update(db, limit=int(sys.argv[1]) if len(sys.argv) > 1 else None))
