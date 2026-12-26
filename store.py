"""SQLite storage, duplicate removal and ranking."""
import datetime as dt, sqlite3

from extract import parse

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls(id INTEGER PRIMARY KEY, stock TEXT, symbol TEXT, broker TEXT,
  rating TEXT, word TEXT, target REAL, date TEXT);
CREATE TABLE IF NOT EXISTS links(link TEXT, call_id INTEGER, site TEXT, headline TEXT, date TEXT,
  UNIQUE(link, call_id));
CREATE TABLE IF NOT EXISTS needs_checking(link TEXT PRIMARY KEY, headline TEXT, site TEXT,
  date TEXT, reason TEXT);
"""
CREATE_DONE = "CREATE TABLE IF NOT EXISTS done(query TEXT PRIMARY KEY)"
SAME_CALL_DAYS = 7


def open_db(path="calls.db"):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    db.execute(CREATE_DONE)
    return db


def add_item(db, item):
    """Save the facts from one headline. The same call from another site only adds a link."""
    if db.execute("SELECT 1 FROM links WHERE link=?", (item["link"],)).fetchone():
        return
    calls, problem = parse(item["title"])
    if problem:
        db.execute("INSERT OR IGNORE INTO needs_checking VALUES(?,?,?,?,?)",
                   (item["link"], item["title"], item["site"], item["date"], problem))
    day = dt.date.fromisoformat(item["date"])
    for c in calls:
        match = None
        for old in db.execute("SELECT * FROM calls WHERE stock=? AND broker=? AND rating=?",
                              (c["stock"], c["broker"], c["rating"])):
            close = abs((day - dt.date.fromisoformat(old["date"])).days) <= SAME_CALL_DAYS
            if close and (None in (old["target"], c["target"]) or old["target"] == c["target"]):
                match = old
                break
        if match:
            call_id = match["id"]
            # The earliest report is closest to the day of the broker's call.
            db.execute("UPDATE calls SET date=min(date,?), target=coalesce(target,?) WHERE id=?",
                       (item["date"], c["target"], call_id))
        else:
            call_id = db.execute(
                "INSERT INTO calls(stock,symbol,broker,rating,word,target,date) VALUES(?,?,?,?,?,?,?)",
                (c["stock"], c["symbol"], c["broker"], c["rating"], c["word"], c["target"],
                 item["date"])).lastrowid
        db.execute("INSERT OR IGNORE INTO links VALUES(?,?,?,?,?)",
                   (item["link"], call_id, item["site"], item["title"], item["date"]))


def ranking(db, days, today):
    """One vote per broker (its latest call). Most Buy brokers first, then most recent Buy."""
    since = (today - dt.timedelta(days=days)).isoformat()
    latest = {}
    for c in db.execute("SELECT * FROM calls WHERE date>=? ORDER BY date, id", (since,)):
        latest[(c["stock"], c["broker"])] = c
    rows = {}
    for (stock, _), c in latest.items():
        r = rows.setdefault(stock, {"stock": stock, "Buy": 0, "Hold": 0, "Sell": 0, "latest_buy": ""})
        r[c["rating"]] += 1
        if c["rating"] == "Buy":
            r["latest_buy"] = max(r["latest_buy"], c["date"])
    out = [r for r in rows.values() if r["Buy"]]
    out.sort(key=lambda r: (r["Buy"], r["latest_buy"]), reverse=True)
    return out
