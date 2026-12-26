"""Start the tool:  python3 app.py   then use the page at http://127.0.0.1:8000"""
import datetime as dt, html, threading, time, urllib.parse, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import mf
from collect import collect, IST
from store import DEFAULT_PATH, add_item, latest_calls, open_db, ranking

PORT = 8000
PERIODS = (7, 30, 90, 180)
DISCLAIMER = "Counts of published broker calls, not investment advice."
SOURCE = "Google News search"
busy = threading.Lock()
progress = {"text": ""}


def refresh(db_path=DEFAULT_PATH):
    """Collect new headlines and save them. Only one refresh runs at a time."""
    if not busy.acquire(blocking=False):
        return
    try:
        db = open_db(db_path)
        try:
            progress["text"] = "starting"
            done = {r[0] for r in db.execute("SELECT query FROM done")}
            items, errors, finished = collect(180, done, lambda t: progress.update(text=t.strip()))
            before = db.execute("SELECT count(*) FROM calls").fetchone()[0]
            for it in sorted(items, key=lambda x: x["date"]):
                add_item(db, it)
            db.executemany("INSERT OR IGNORE INTO done VALUES(?)", [(q,) for q in finished])
            new = db.execute("SELECT count(*) FROM calls").fetchone()[0] - before
            record(db, len(items), new, "; ".join(errors[-3:]))
            mf.update(db, lambda t: progress.update(text=t))
        except Exception as e:  # show the problem on the page instead of dying
            db.rollback()
            record(db, 0, 0, f"{type(e).__name__}: {e}")
        finally:
            db.close()
    finally:
        progress["text"] = ""
        busy.release()


def record(db, headlines, new_calls, error):
    db.execute("INSERT INTO runs(finished,headlines,new_calls,error) VALUES(?,?,?,?)",
               (dt.datetime.now(IST).isoformat(timespec="minutes"), headlines, new_calls, error))
    db.commit()


def daily():
    """Refresh when the last one is a day old, checking every few minutes."""
    while True:
        db = open_db()
        last = db.execute("SELECT max(finished) FROM runs").fetchone()[0]
        db.close()
        if not last or dt.datetime.now(IST) - dt.datetime.fromisoformat(last) >= dt.timedelta(days=1):
            refresh()
        time.sleep(300)


E = html.escape


def ago(day, today):
    if not day:
        return "–"
    n = (today - dt.date.fromisoformat(day)).days
    return "today" if n == 0 else "1 day ago" if n == 1 else f"{n} days ago"


def money(value):
    if not value:
        return "–"
    whole, _, rest = f"{value:.2f}".partition(".")
    head, tail = whole[:-3], whole[-3:]
    while len(head) > 2:  # Indian grouping: 1,23,456
        tail, head = head[-2:] + "," + tail, head[:-2]
    whole = f"{head},{tail}" if head else tail
    return "₹" + whole + ("" if rest == "00" else "." + rest)


def when(stamp):
    return dt.datetime.fromisoformat(stamp).strftime("%d %b %Y, %H:%M IST") if stamp else "never"


def page(title, body):
    refreshing = f"<meta http-equiv='refresh' content='15'>" if busy.locked() else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">{refreshing}
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{E(title)}</title>
<style>
 body{{font:15px/1.45 system-ui,sans-serif;margin:24px auto;max-width:1150px;padding:0 16px;color:#1d2126}}
 table{{border-collapse:collapse;width:100%;margin:12px 0}} th,td{{border-bottom:1px solid #dde1e6;padding:7px 9px;text-align:left;vertical-align:top}}
 th{{background:#f3f5f7;font-size:13px}} a{{color:#0b57d0}} .note{{color:#5f6770;font-size:13px}}
 .warn{{background:#fff6dc;padding:8px 12px;border-radius:6px}} .bar{{display:flex;gap:16px;flex-wrap:wrap;align-items:center}}
 .wide{{overflow-x:auto}} input,select,button{{font:inherit;padding:4px 8px}}
</style></head><body><p class="warn"><strong>{DISCLAIMER}</strong></p>{body}</body></html>"""


def table(headers, rows, empty):
    if not rows:
        return f"<p>{E(empty)}</p>"
    head = "".join(f"<th>{E(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<div class='wide'><table><tr>{head}</tr>{body}</table></div>"


def fund_cell(data, stock):
    if not data:
        return "–"
    f = mf.for_stock(data, stock)
    if not (f["held"] or f["cut"]):
        return "none of the loaded houses"
    houses = "house holds" if f["held"] == 1 else "houses hold"
    return f"{f['held']} fund {houses} it, {f['added']} added, {f['cut']} cut"


def month_name(month):
    return dt.date.fromisoformat(month + "-01").strftime("%B %Y")


def fund_note(data):
    if not data:
        return "Mutual funds: no portfolio files loaded yet."
    return (f"Mutual fund data is for {month_name(data['month'])}; {len(data['now'])} of {len(mf.HOUSES)} "
            f"fund houses loaded. Added/cut compares share numbers with {month_name(data['before'])}. "
            "Equity schemes only; does not affect ranking.")


def fund_table(db, name):
    data = mf.holdings(db)
    out = f"<h2>Mutual funds</h2><p class='note'>{E(fund_note(data))}</p>"
    if not data:
        return out
    info = mf.for_stock(data, name)
    if info["split"] != 1:
        out += (f"<p class='note'>Looks like a bonus issue or split ({info['split']}×): earlier share "
                "numbers are adjusted so it does not count as buying.</p>")
    rows = []
    for (house, scheme), s in sorted(info["schemes"].items(), key=lambda x: -x[1]["new_pct"]):
        if house not in data["both"]:
            change = "no earlier month"
        elif not s["old"]:
            change = "new holding"
        elif not s["new"]:
            change = "sold all"
        else:
            moved = (s["new"] - s["old"]) / s["old"] * 100
            change = "no change" if abs(moved) < 0.05 else f"{'added' if moved > 0 else 'cut'} {abs(moved):.1f}% of shares"
        points = f"{s['new_pct'] - s['old_pct']:+.2f}" if house in data["both"] else "–"
        rows.append([E(house), E(scheme), f"{s['new_pct']:.2f}%", points, E(change)])
    return out + table(["Fund house", "Scheme", "% of portfolio", "Change in % points", "Shares"], rows,
                       "No loaded equity scheme holds this stock.")


def status(db):
    last = db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    worked = db.execute("SELECT max(finished) FROM runs WHERE headlines>0").fetchone()[0]
    total = db.execute("SELECT count(*) FROM calls").fetchone()[0]
    error = E(last["error"]) if last and last["error"] else "none"
    out = "<h2>Source status</h2>" + table(
        ["Source", "Last worked", "Calls saved", "New in last refresh", "Error in last refresh"],
        [[SOURCE, when(worked), total, last["new_calls"] if last else 0, error]], "")
    sites = db.execute("SELECT site, count(DISTINCT call_id) n, max(date) d FROM links "
                       "GROUP BY site ORDER BY n DESC").fetchall()
    out += f"<details><summary>Calls by news site ({len(sites)})</summary>" + table(
        ["Site (found through Google News)", "Calls", "Newest article"],
        [[E(s["site"]), s["n"], E(s["d"])] for s in sites], "No calls yet.") + "</details>"
    db.executescript(mf.SCHEMA)
    funds = db.execute("SELECT * FROM mf_status ORDER BY rowid").fetchall()
    out += f"<details><summary>Fund house files</summary>" + table(
        ["Fund house", "What loaded"], [[E(r["house"]), E(r["message"])] for r in sorted(funds, key=lambda r: r["house"])],
        "Not loaded yet.") + "</details>"
    waiting = db.execute("SELECT count(*) FROM needs_checking").fetchone()[0]
    oldest = db.execute("SELECT min(date) FROM calls").fetchone()[0]
    return out + (f"<p><a href='/check'>Needs checking ({waiting})</a>: headlines that were unclear and "
                  f"are not counted.</p><p class='note'>Oldest call collected: {E(oldest or '–')}.</p>")


def home(db, days, q, today):
    options = "".join(f"<option value='{d}'{' selected' if d == days else ''}>Last {d} days</option>"
                      for d in PERIODS)
    last = db.execute("SELECT max(finished) FROM runs").fetchone()[0]
    state = f"Refreshing now ({E(progress['text'])})…" if busy.locked() else f"Last update: {when(last)}"
    body = f"""<h1>Most-recommended Indian stocks</h1><div class="bar">
<form method="get"><select name="days" onchange="this.form.submit()">{options}</select>
<input name="q" value="{E(q)}" placeholder="Search stock name"> <button>Search</button></form>
<form method="post" action="/refresh"><button{' disabled' if busy.locked() else ''}>Refresh now</button></form>
<span class="note">{state}</span></div>"""
    rows = ranking(db, days, today, include_no_buy=bool(q))
    if q:
        rows = [r for r in rows if q.lower() in (r["stock"] + " " + r["symbol"]).lower()]
    funds = mf.holdings(db)
    link = lambda r: (f"<a href='/stock?{E(urllib.parse.urlencode({'name': r['stock'], 'days': days}))}'>"
                      f"{E(r['stock'])}</a>")
    body += table(
        ["Rank", "Stock", "Brokers saying Buy", "Hold / Sell", "Latest Buy call", "Oldest counted call",
         "Average Buy target", "Mutual funds"],
        [[r["rank"] or "–", link(r), r["Buy"], f"{r['Hold']} / {r['Sell']}", ago(r["latest_buy"], today),
          ago(r["oldest_buy"], today), money(r["average_target"]), E(fund_cell(funds, r["stock"]))] for r in rows],
        "No calls found for this period or search.")
    body += "<p class='note'>Ages are counted from the article date, which can be later than the broker's call.</p>"
    body += f"<p class='note'>{E(fund_note(funds))}</p>"
    return page("Most-recommended stocks", body + status(db))


def stock_page(db, name, days, today):
    since = (today - dt.timedelta(days=days)).isoformat()
    counted = {c["id"] for (stock, _), c in latest_calls(db, days, today).items() if stock == name}
    rows = []
    for c in db.execute("SELECT * FROM calls WHERE stock=? AND date>=? ORDER BY date DESC, id DESC",
                        (name, since)):
        links = db.execute("SELECT * FROM links WHERE call_id=? ORDER BY date", (c["id"],)).fetchall()
        articles = "<br>".join(
            f"<a href='{E(l['link'])}' target='_blank' rel='noopener noreferrer'>{E(l['site'] or 'article')}</a>: "
            f"{E(l['headline'])}" for l in links if l["link"].startswith("https://"))
        rows.append([E(c["broker"]), f"{E(c['rating'])} <span class='note'>“{E(c['word'])}”</span>",
                     money(c["target"]), "–",
                     f"{E(c['date'])}<br><span class='note'>article date</span>", ago(c["date"], today),
                     "yes" if c["id"] in counted else "no, replaced by a newer call", articles])
    body = (f"<p><a href='/?days={days}'>← Back to ranking</a></p><h1>{E(name)}</h1>"
            f"<p class='note'>Calls in the last {days} days.</p>")
    body += table(["Broker", "Rating", "Target", "Price at call", "Date", "Age", "Counted", "Articles"],
                  rows, "No calls in this period.")
    return page(name, body + fund_table(db, name))


def check_page(db):
    rows = db.execute("SELECT * FROM needs_checking ORDER BY date DESC LIMIT 500").fetchall()
    body = "<p><a href='/'>← Back to ranking</a></p><h1>Needs checking</h1><p class='note'>Not counted. Newest 500.</p>"
    body += table(["Date", "Why", "Headline", "Site"], [
        [E(r["date"]), E(r["reason"]),
         f"<a href='{E(r['link'])}' target='_blank' rel='noopener noreferrer'>{E(r['headline'])}</a>"
         if r["link"].startswith("https://") else E(r["headline"]), E(r["site"])] for r in rows],
        "Nothing to check.")
    return page("Needs checking", body)


class Handler(BaseHTTPRequestHandler):
    def local(self):
        """Only answer this computer's browser, not other websites."""
        allowed = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
        origin = self.headers.get("Origin")
        return self.headers.get("Host") in allowed and (
            not origin or urllib.parse.urlparse(origin).netloc in allowed)

    def do_GET(self):
        if not self.local():
            return self.send_error(403)
        url = urllib.parse.urlparse(self.path)
        args = dict(urllib.parse.parse_qsl(url.query))
        days = int(args["days"]) if args.get("days") in map(str, PERIODS) else 90
        today = dt.datetime.now(IST).date()
        db = open_db()
        try:
            if url.path == "/":
                out = home(db, days, args.get("q", "").strip(), today)
            elif url.path == "/stock":
                out = stock_page(db, args.get("name", ""), days, today)
            elif url.path == "/check":
                out = check_page(db)
            else:
                return self.send_error(404)
        finally:
            db.close()
        data = out.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if not self.local() or self.path != "/refresh":
            return self.send_error(403)
        threading.Thread(target=refresh, daemon=True).start()
        time.sleep(0.3)  # so the page we return to already says "Refreshing"
        self.send_response(303)
        self.send_header("Location", "/")
        self.end_headers()

    def log_message(self, *args):
        pass


def main():
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    threading.Thread(target=daily, daemon=True).start()
    address = f"http://127.0.0.1:{PORT}"
    print(f"Open {address} in your browser. Press Ctrl+C to stop.")
    webbrowser.open(address)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
